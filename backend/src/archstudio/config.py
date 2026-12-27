"""Settings, all from `ARCH_*` variables. `.env.example` lists every one."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO = Path(__file__).resolve().parents[3]
INSTANCE = REPO / "instance" / "models"  # a fork for another owner has their designs there


class NoFolder(LookupError):
    """The path is not a folder this server may read."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ARCH_", extra="ignore")

    models_dir: Path = INSTANCE if INSTANCE.is_dir() else REPO / "models"
    library_dir: Path = REPO / "library"
    static_dir: Path = REPO / "frontend" / "dist"
    source_roots: Annotated[list[Path], NoDecode] = []
    allowed_hosts: Annotated[list[str], NoDecode] = ["localhost", "127.0.0.1", "[::1]", "testserver"]
    allowed_origins: Annotated[list[str], NoDecode] = []
    read_only: bool = False
    max_body_mb: int = 20
    public_url: str = "http://127.0.0.1:8121"
    commit: str = "dev"
    built_at: str = ""

    @field_validator("source_roots", "allowed_hosts", "allowed_origins", mode="before")
    @classmethod
    def _commas(cls, value: object) -> object:
        return [x.strip() for x in value.split(",") if x.strip()] if isinstance(value, str) else value

    @field_validator("source_roots")
    @classmethod
    def _named(cls, value: list[Path]) -> list[Path]:
        # A root is addressed by its folder's name, and `.` has none until it is written out.
        return [p.expanduser().absolute() for p in value]

    def link(self, model_id: str, page: str = "", view: str = "", select: str = "") -> str:
        """The studio's address for a page of a model, with a view shown and something selected."""
        query = urlencode({k: v for k, v in (("view", view), ("select", select)) if v}, safe=",:/")
        path = "/".join(x for x in ("m", model_id, page) if x)
        return f"{self.public_url.rstrip('/')}/{path}{'?' + query if query else ''}"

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

    def find(self, name: str) -> str:
        """Where the code of a repository is, by its name: a source root, or a folder in one or in its `projects/`."""
        for root in self.source_roots:
            for path in (root, root / name, root / "projects" / name):
                if path.name.lower() == name.lower() and path.is_dir():
                    return "/".join((root.name, *path.relative_to(root).parts))
        return ""

    def folders(self, path: str = "") -> list[str]:
        """The source roots, or the folders inside one, each as a path `folder` takes."""
        if not path.strip("/"):
            return [r.name for r in self.source_roots]
        found = sorted(
            p.name
            for p in self.folder(path).iterdir()
            if p.is_dir() and not p.name.startswith(".") and not p.is_symlink()
        )
        return [f"{path.strip('/')}/{n}" for n in found if n != "node_modules"]


@lru_cache
def settings() -> Settings:
    return Settings()
