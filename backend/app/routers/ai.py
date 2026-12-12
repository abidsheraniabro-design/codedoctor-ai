from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import ai_provider

router = APIRouter(prefix="/api", tags=["ai"])


class AISettings(BaseModel):
    provider: str = "custom"
    base_url: str = ""
    model: str = ""
    api_key: str | None = None


class AIFixRequest(BaseModel):
    filename: str = "snippet.txt"
    code: str
    instruction: str = ""
    issues: list[dict] = []


@router.get("/settings/ai")
def get_settings() -> dict:
    return ai_provider.public_ai_config()


@router.post("/settings/ai")
def save_settings(payload: AISettings) -> dict:
    if not payload.base_url.strip() and payload.provider not in ai_provider.PRESETS:
        raise HTTPException(400, "A base URL is required for a custom provider")
    return ai_provider.save_ai_config(payload.model_dump())


@router.delete("/settings/ai")
def delete_settings() -> dict:
    ai_provider.clear_ai_config()
    return {"cleared": True}


@router.post("/settings/ai/test")
def test_settings() -> dict:
    try:
        return ai_provider.test_connection()
    except ai_provider.AIError as exc:
        raise HTTPException(exc.status_code, {"code": exc.code, "message": str(exc)}) from exc


@router.post("/ai/fix")
def ai_fix(payload: AIFixRequest) -> dict:
    if not payload.code.strip():
        raise HTTPException(400, "Code is empty")
    try:
        return ai_provider.fix_code(payload.filename, payload.code, payload.issues, payload.instruction)
    except ai_provider.AIError as exc:
        raise HTTPException(exc.status_code, {"code": exc.code, "message": str(exc)}) from exc
