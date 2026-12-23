from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archstudio.app import create_app
from archstudio.config import Settings
from archstudio.model import Model
from archstudio.store import loads

REPO = Path(__file__).resolve().parents[2]
REFERENCE = REPO / "library" / "reference"


@pytest.fixture
def shop() -> Model:
    return loads((REFERENCE / "web-app.arch.yml").read_text())


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    code = tmp_path / "code"
    (code / "app").mkdir(parents=True)
    (code / "app" / "docker-compose.yml").write_text("services:\n  web:\n    image: nginx:1\n")
    (tmp_path / "secret").mkdir()
    (code / "leak").symlink_to(tmp_path / "secret")
    config = Settings(
        models_dir=tmp_path / "models", library_dir=REPO / "library", static_dir=tmp_path / "dist", source_roots=[code]
    )
    config.models_dir.mkdir()
    return TestClient(create_app(config))
