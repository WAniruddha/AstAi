"""Private pilot storage settings. Paths are resolved on the server."""
import os
from pathlib import Path
import tomllib

from pydantic import BaseModel, ConfigDict, PositiveInt, model_validator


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


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    storage: StorageConfig


def storage_config() -> StorageConfig:
    override = os.environ.get("ASTAI_CONFIG")
    path = Path(override) if override else Path("config/astai.toml")
    if not override and not path.exists():
        return StorageConfig()
    with path.open("rb") as stream:
        return Settings.model_validate(tomllib.load(stream)).storage


def storage_directory() -> Path:
    default = Path.home() / ".local" / "share" / "astai" / "private"
    return Path(os.environ.get("ASTAI_STORE_DIR", default)).expanduser().resolve()
