"""Session-local proposals from the supported AstroSage natal table."""

from __future__ import annotations

import subprocess
import sys

from pydantic import BaseModel

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 64
TIME_LIMIT = 10


class IntakeError(ValueError):
    """A content-free diagnostic suitable for the intake screen."""


class SourceValue(BaseModel):
    page: int
    label: str
    snippet: str
    value: str | None
    reason: str
    linked_to_natal_panel: bool = True


class ReviewField(BaseModel):
    suggested: str | None
    reason: str
    sources: list[SourceValue]


class BirthPreview(BaseModel):
    fields: dict[str, ReviewField]

    def value(self, key: str) -> str | None:
        return self.fields[key].suggested


def preview_pdf(data: bytes, *, timeout: float = TIME_LIMIT) -> BirthPreview:
    if len(data) > MAX_BYTES:
        raise IntakeError("Choose a PDF of 5 MiB or less.")
    if not data.startswith(b"%PDF-"):
        raise IntakeError("This file has no PDF header. Choose a PDF or enter the details manually.")
    # A blocked decoder cannot hold the UI past the deadline. Both pipes and the
    # decoder die with the child. No upload path, filename or document log is used.
    try:
        result = subprocess.run(
            [sys.executable, "-m", "astai.pdf_worker"], input=data, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        raise IntakeError("PDF reading timed out. Try a smaller text PDF or enter the details manually.") from None
    except OSError:
        raise IntakeError("The local PDF reader is unavailable. Enter the details manually.") from None
    if result.returncode == 2:
        # The worker emits only fixed application diagnostics on this channel.
        raise IntakeError(result.stdout.decode("utf-8"))
    if result.returncode:
        raise IntakeError("This PDF could not be read within the intake limits. Manual entry is available.")
    return BirthPreview.model_validate_json(result.stdout)
