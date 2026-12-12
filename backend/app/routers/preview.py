from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from .. import config, db, preview, storage

router = APIRouter(prefix="/api", tags=["preview"])


@router.get("/projects/{project_id}/preview")
def get_preview(project_id: str, theme: str = "light") -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    try:
        return preview.build_preview(project_id, theme)
    except preview.PreviewUnsupported as exc:
        raise HTTPException(422, {"code": "preview_unsupported", "message": str(exc)}) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/projects/{project_id}/preview/html", response_class=HTMLResponse)
def preview_html(project_id: str, theme: str = "light", access_token: str = "") -> HTMLResponse:
    """Serve the preview document so the iframe is same-origin and screenshot-capable."""
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    try:
        result = preview.build_preview(project_id, theme)
    except preview.PreviewUnsupported as exc:
        raise HTTPException(422, {"code": "preview_unsupported", "message": str(exc)}) from exc
    response = HTMLResponse(
        result["html"],
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src * data: blob: 'unsafe-inline' 'unsafe-eval'",
        },
    )
    # Authenticated previews need the iframe's asset requests to pass the
    # bearer-token middleware. A short-lived path-scoped cookie is set when the
    # preview document is opened with a valid access_token query parameter.
    if config.API_TOKEN and access_token == config.API_TOKEN:
        response.set_cookie(
            "codedoctor_preview",
            config.API_TOKEN,
            max_age=3600,
            path=f"/api/projects/{project_id}/raw",
            httponly=True,
            samesite="lax",
        )
    return response


@router.post("/projects/{project_id}/screenshots", status_code=201)
async def upload_screenshot(
    project_id: str,
    file: UploadFile = File(...),
    label: str = Form("mobile"),
) -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    data = await file.read()
    if len(data) > 12 * 1024 * 1024:
        raise HTTPException(413, "Screenshot exceeds 12 MB")
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
        raise HTTPException(400, "Screenshot must be a PNG or JPEG image")
    extension = ".png" if data.startswith(b"\x89PNG") else ".jpg"
    config.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{project_id}_{uuid.uuid4().hex[:10]}{extension}"
    target = config.SCREENSHOTS_DIR / filename
    target.write_bytes(data)
    safe_label = re.sub(r"[^A-Za-z0-9 _.-]", "", label)[:50] or "mobile"
    with db.db() as conn:
        cursor = conn.execute(
            "INSERT INTO screenshots(project_id, label, path) VALUES(?,?,?)",
            (project_id, safe_label, str(target.relative_to(config.DATA_DIR))),
        )
        screenshot_id = cursor.lastrowid
    return {
        "id": screenshot_id,
        "label": safe_label,
        "size": len(data),
        "url": f"/api/screenshots/{screenshot_id}/file",
    }


@router.get("/projects/{project_id}/screenshots")
def list_screenshots(project_id: str) -> dict:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT id, project_id, label, created_at FROM screenshots WHERE project_id = ? ORDER BY id DESC",
            (project_id,),
        ).fetchall()
    return {
        "screenshots": [
            {**dict(row), "url": f"/api/screenshots/{row['id']}/file"} for row in rows
        ]
    }


@router.get("/screenshots/{screenshot_id}/file")
def get_screenshot(screenshot_id: int) -> FileResponse:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM screenshots WHERE id = ?", (screenshot_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Screenshot not found")
    path = config.DATA_DIR / row["path"]
    if not path.is_file():
        raise HTTPException(404, "Screenshot file is missing")
    media = "image/png" if path.suffix == ".png" else "image/jpeg"
    return FileResponse(path, media_type=media, filename=path.name)
