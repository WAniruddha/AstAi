"""Private pilot storage settings. Paths are resolved on the server."""
import os
from pathlib import Path
import tomllib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator


class StorageConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    session_idle_minutes: PositiveInt = 30
    saved_days: PositiveInt = 30
    lease_seconds: PositiveInt = 120
    max_attempts: PositiveInt = 3
    job_lifetime_minutes: PositiveInt = 60
    cleanup_seconds: PositiveInt = 60

    @model_validator(mode="after")
    def check_intervals(self):
        if self.lease_seconds > 60 * self.job_lifetime_minutes:
            raise ValueError("Lease exceeds job lifetime")
        if self.cleanup_seconds > 60 * self.session_idle_minutes:
            raise ValueError("Cleanup interval exceeds session lifetime")
        return self


DEFAULT_WRITER_TIMEOUT = 45.0
MAX_WRITER_TIMEOUT = 90.0
MAX_GUIDE_USD = 0.10
MAX_OUTPUT_TOKENS = 3500


class WriterSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    enabled: bool = False
    model: Literal["glm-5.3-flash", "glm-5.3"] = "glm-5.3-flash"
    timeout_seconds: float = Field(default=DEFAULT_WRITER_TIMEOUT, gt=0, le=MAX_WRITER_TIMEOUT)
    max_cost_usd: float = Field(default=MAX_GUIDE_USD, gt=0, le=MAX_GUIDE_USD)
    max_output_tokens: int = Field(default=MAX_OUTPUT_TOKENS, gt=0, le=MAX_OUTPUT_TOKENS)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    storage: StorageConfig
    writer: WriterSettings = WriterSettings()


def settings() -> Settings:
    override = os.environ.get("ASTAI_CONFIG")
    path = Path(override) if override else Path("config/astai.toml")
    if not override and not path.exists():
        return Settings(storage=StorageConfig())
    with path.open("rb") as stream:
        return Settings.model_validate(tomllib.load(stream))


def storage_config() -> StorageConfig:
    return settings().storage


def storage_directory() -> Path:
    default = Path.home() / ".local" / "share" / "astai" / "private"
    return Path(os.environ.get("ASTAI_STORE_DIR", default)).expanduser().resolve()
