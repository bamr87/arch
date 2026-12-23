"""Settings, all from `ARCH_*` variables. `.env.example` lists every one."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO = Path(__file__).resolve().parents[3]


class NoFolder(LookupError):
    """The path is not a folder this server may read."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ARCH_", extra="ignore")

    models_dir: Path = REPO / "models"
    library_dir: Path = REPO / "library"
    static_dir: Path = REPO / "frontend" / "dist"
    source_roots: Annotated[list[Path], NoDecode] = []
    allowed_hosts: Annotated[list[str], NoDecode] = ["localhost", "127.0.0.1", "[::1]", "testserver"]
    allowed_origins: Annotated[list[str], NoDecode] = []
    read_only: bool = False
    max_body_mb: int = 20
    commit: str = "dev"
    built_at: str = ""

    @field_validator("source_roots", "allowed_hosts", "allowed_origins", mode="before")
    @classmethod
    def _commas(cls, value: object) -> object:
        return [x.strip() for x in value.split(",") if x.strip()] if isinstance(value, str) else value

    def folder(self, path: str) -> Path:
        """Resolve `root-name/sub/folder` strictly inside a configured source root."""
        name, _, rest = path.strip("/").partition("/")
        for root in self.source_roots:
            if root.name == name:
                base = root.resolve()
                full = (base / rest).resolve()
                if full.is_relative_to(base) and full.is_dir():
                    return full
        raise NoFolder(f"'{path}' is not a folder this server may read")


@lru_cache
def settings() -> Settings:
    return Settings()
