"""Central configuration for CodeDoctor AI."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("CODEDOCTOR_DATA_DIR", str(BASE_DIR / "data"))).resolve()
PROJECTS_DIR = DATA_DIR / "projects"
BUILDS_DIR = DATA_DIR / "builds"
ARTIFACTS_DIR = DATA_DIR / "artifacts"
SCREENSHOTS_DIR = DATA_DIR / "screenshots"
VERSIONS_DIR = DATA_DIR / "versions"
TMP_DIR = DATA_DIR / "tmp"
DB_PATH = Path(os.getenv("CODEDOCTOR_DB", str(DATA_DIR / "codedoctor.db"))).resolve()

SECRET = os.getenv("CODEDOCTOR_SECRET", "dev-only-change-me")
ENV = os.getenv("CODEDOCTOR_ENV", "development")

MAX_UPLOAD_MB = int(os.getenv("CODEDOCTOR_MAX_UPLOAD_MB", "50"))
MAX_PROJECT_MB = int(os.getenv("CODEDOCTOR_MAX_PROJECT_MB", "200"))
BUILD_TIMEOUT = int(os.getenv("CODEDOCTOR_BUILD_TIMEOUT", "1200"))
MAX_CONCURRENT_BUILDS = int(os.getenv("CODEDOCTOR_MAX_BUILDS", "2"))

ANDROID_HOME = os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT") or ""
JAVA_HOME = os.getenv("JAVA_HOME") or ""
GRADLE_BIN = os.getenv("CODEDOCTOR_GRADLE", "gradle")
FLUTTER_BIN = os.getenv("CODEDOCTOR_FLUTTER", "flutter")
NODE_BIN = os.getenv("CODEDOCTOR_NODE", "node")

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CODEDOCTOR_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
    ).split(",")
    if origin.strip()
]

API_TOKEN = os.getenv("CODEDOCTOR_API_TOKEN", "")


def ensure_dirs() -> None:
    for directory in (
        DATA_DIR,
        PROJECTS_DIR,
        BUILDS_DIR,
        ARTIFACTS_DIR,
        SCREENSHOTS_DIR,
        VERSIONS_DIR,
        TMP_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def public_config() -> dict:
    return {
        "name": "CodeDoctor AI",
        "version": "1.0.0",
        "env": ENV,
        "max_upload_mb": MAX_UPLOAD_MB,
        "max_project_mb": MAX_PROJECT_MB,
        "build_timeout_seconds": BUILD_TIMEOUT,
        "ai_configured": False,
    }
