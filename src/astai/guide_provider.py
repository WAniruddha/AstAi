"""Opt-in standard Z.ai chat completions. No input records or response text enter metrics."""
import asyncio
from dataclasses import dataclass, field
import json
import os
import time

import httpx
from pydantic import ValidationError

from astai.storage_config import DEFAULT_WRITER_TIMEOUT, MAX_GUIDE_USD, MAX_OUTPUT_TOKENS, MAX_WRITER_TIMEOUT, settings
from astai.guide_writer import INSTRUCTION, ReportDraft, Section, Usage, validate_draft

ENDPOINT = "https://api.z.ai/api/paas/v4/chat/completions"
# Uncached input/output USD per million tokens. docs.z.ai/guides/overview/pricing
RATES = {"glm-5.3-flash": (0.15, 0.50), "glm-5.3": (1.40, 4.40)}
INPUT_LIMIT = 18000
BODY_LIMIT = 96000


@dataclass(frozen=True)
class Provider:
    enabled: bool = False
    model: str = "glm-5.3-flash"
    key: str = field(default="", repr=False)
    seconds: float = DEFAULT_WRITER_TIMEOUT
    max_cost: float = MAX_GUIDE_USD
    output_limit: int = MAX_OUTPUT_TOKENS

    @classmethod
    def configured(cls):
        cfg = settings().writer
        return cls(cfg.enabled, cfg.model, os.getenv("ZAI_API_KEY", ""), cfg.timeout_seconds,
                   cfg.max_cost_usd, cfg.max_output_tokens)

    @property
    def available(self):
        return (self.enabled and self.model in RATES and bool(self.key) and 0 < self.seconds <= MAX_WRITER_TIMEOUT
                and 0 < self.max_cost <= MAX_GUIDE_USD and 0 < self.output_limit <= MAX_OUTPUT_TOKENS)


def price(model, prompt, completion):
    a, b = RATES[model]
    return (a * prompt + b * completion) / 1_000_000


async def write(config: Provider, options: tuple[tuple[Section, ...], ...], *,
                transport=None) -> tuple[ReportDraft | None, Usage]:
    if not config.available:
        return None, Usage(errors=("provider_unavailable",))
    # Only controlled catalogue text and admitted symbolic IDs can cross this boundary.
    choices = [[item.model_dump(mode="json") for item in group] for group in options]
    messages = [{"role": "system", "content": INSTRUCTION},
                {"role": "user", "content": json.dumps({"options": choices}, ensure_ascii=False)}]
    attempts = inp = out = 0
    reserve = 0.0
    errors = []
    draft = None
    deadline = time.monotonic() + config.seconds
    try:
        async with asyncio.timeout(config.seconds), httpx.AsyncClient(
            transport=transport, trust_env=False, follow_redirects=False
        ) as client:
            for _ in range(2):
                payload = {"model": config.model, "messages": messages, "max_tokens": config.output_limit,
                           "thinking": {"type": "disabled"}, "response_format": {"type": "json_object"}}
                # A byte per token plus message framing is a conservative preflight budget.
                bound = len(json.dumps(payload, ensure_ascii=False).encode()) + 128
                reservation = price(config.model, bound, config.output_limit)
                if bound > INPUT_LIMIT or price(config.model, inp, out) + reserve + reservation > config.max_cost:
                    errors.append("budget_limit")
                    break
                attempts += 1
                reserve += reservation
                async with client.stream("POST", ENDPOINT, json=payload,
                        headers={"Authorization": "Bearer " + config.key, "Accept-Encoding": "identity"},
                        timeout=max(0.01, deadline - time.monotonic())) as response:
                    if response.status_code == 429:
                        errors.append("rate_limited")
                        if attempts == 1:
                            delay = response.headers.get("Retry-After", "1")
                            if len(delay) > 3 or not delay.isdecimal() or int(delay) > min(2, deadline - time.monotonic()):
                                break
                            await asyncio.sleep(int(delay))
                        continue
                    if response.status_code != 200:
                        errors.append("provider_http_error")
                        break
                    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                        errors.append("unsupported_encoding")
                        break
                    raw = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(raw) + len(chunk) > BODY_LIMIT:
                            errors.append("response_limit")
                            return None, Usage(attempts=attempts, input_tokens=inp, output_tokens=out,
                                estimated_usd=price(config.model, inp, out), unconfirmed_max_usd=reserve,
                                errors=tuple(errors))
                        raw.extend(chunk)
                try:
                    result = json.loads(raw)
                    usage = result["usage"]
                    a, b = usage["prompt_tokens"], usage["completion_tokens"]
                    if type(a) is not int or type(b) is not int or not (0 <= a <= bound and 0 <= b <= config.output_limit):
                        raise ValueError("usage")
                    inp += a
                    out += b
                    reserve = max(0, reserve - reservation)
                    if result.get("model") != config.model:
                        errors.append("model_mismatch")
                        break
                    content = result["choices"][0]["message"]["content"]
                    candidate = ReportDraft.model_validate_json(content)
                    validate_draft(candidate, options)
                except (ValidationError, TypeError, ValueError, KeyError, IndexError, RecursionError):
                    errors.append("invalid_draft_or_envelope")
                    messages = [*messages, {"role": "user", "content":
                        "Validation failed: invalid_draft_or_envelope. Return one complete supplied option per section."}]
                    continue
                draft = candidate
                break
    except (httpx.HTTPError, TimeoutError):
        errors.append("transport_or_timeout")
    return draft, Usage(attempts=attempts, input_tokens=inp, output_tokens=out,
                        estimated_usd=price(config.model, inp, out), unconfirmed_max_usd=reserve,
                        errors=tuple(errors))
