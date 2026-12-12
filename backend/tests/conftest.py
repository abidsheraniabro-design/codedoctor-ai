import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="codedoctor-tests-"))
os.environ.setdefault("CODEDOCTOR_DATA_DIR", str(_TMP))
os.environ.setdefault("CODEDOCTOR_DB", str(_TMP / "test.db"))
os.environ.setdefault("CODEDOCTOR_SECRET", "unit-test-secret-key")
os.environ.setdefault("CODEDOCTOR_ENV", "test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import config  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return config.DATA_DIR


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def project(client):
    response = client.post(
        "/api/projects",
        json={
            "name": "Test project",
            "description": "Created by the automated test suite",
            "files": [
                {"path": "app.py", "content": "import os\n\npassword = 'super-secret-value'\nprint(password)\n"},
                {"path": "index.html", "content": "<!doctype html><html><body><h1>Hello</h1></body></html>"},
            ],
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
    yield created
    client.delete(f"/api/projects/{created['id']}")
