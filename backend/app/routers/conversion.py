from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import ai_provider, config, db
from ..converters import conversion_matrix, convert_code
from ..language import detect_language, language_info

router = APIRouter(prefix="/api", tags=["conversion"])


class ConvertRequest(BaseModel):
    filename: str
    code: str
    target: str
    project_id: str | None = None


@router.get("/languages")
def languages() -> dict:
    return {"languages": language_info()}


@router.get("/conversions/matrix")
def matrix() -> dict:
    return {"pairs": conversion_matrix(), "targets": sorted({item["target"] for item in conversion_matrix()})}


@router.post("/convert")
def convert(payload: ConvertRequest) -> dict:
    if not payload.code.strip():
        raise HTTPException(400, "Source code is empty")
    try:
        result = convert_code(payload.filename, payload.code, payload.target)
    except NotImplementedError as exc:
        ai = ai_provider.get_ai_config()
        if not ai.configured:
            raise HTTPException(
                422,
                {
                    "code": "ai_provider_required",
                    "message": str(exc),
                    "hint": "This conversion needs semantic understanding. Configure an AI provider in Settings, or use a deterministic format conversion.",
                },
            ) from exc
        try:
            result = ai_provider.convert_code(payload.filename, payload.code, payload.target)
        except ai_provider.AIError as ai_exc:
            raise HTTPException(ai_exc.status_code, {"code": ai_exc.code, "message": str(ai_exc)}) from ai_exc
    except ValueError as exc:
        raise HTTPException(422, {"code": "conversion_failed", "message": str(exc)}) from exc

    source_lang = detect_language(payload.filename, payload.code)
    with db.db() as conn:
        cursor = conn.execute(
            """INSERT INTO conversions(project_id, source_name, source_lang, target_lang, source_code, converted_code, notes, verified)
               VALUES(?,?,?,?,?,?,?,?)""",
            (
                payload.project_id, payload.filename, source_lang.id, payload.target,
                payload.code, result["code"],
                json.dumps({"notes": result.get("notes", ""), "limitations": result.get("limitations", [])}),
                1 if result.get("verified") else 0,
            ),
        )
        result["id"] = cursor.lastrowid
    result["project_id"] = payload.project_id
    return result


@router.get("/conversions")
def list_conversions(project_id: str | None = None, limit: int = 30) -> dict:
    with db.db() as conn:
        if project_id:
            rows = conn.execute(
                "SELECT id, project_id, source_name, source_lang, target_lang, notes, verified, created_at FROM conversions WHERE project_id = ? ORDER BY id DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, project_id, source_name, source_lang, target_lang, notes, verified, created_at FROM conversions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return {"conversions": [dict(row) for row in rows]}


@router.get("/conversions/{conversion_id}")
def get_conversion(conversion_id: int) -> dict:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM conversions WHERE id = ?", (conversion_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Conversion not found")
    result = dict(row)
    try:
        result["meta"] = json.loads(result.get("notes") or "{}")
    except json.JSONDecodeError:
        result["meta"] = {}
    return result
