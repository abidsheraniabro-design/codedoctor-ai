from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import config, storage
from ..language import detect_language

router = APIRouter(prefix="/api/projects", tags=["projects"])


class NewFile(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = ""


class NewProject(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    files: list[NewFile] = []


class FileWrite(BaseModel):
    content: str


class FileCreate(BaseModel):
    path: str
    content: str = ""


@router.get("")
def list_projects() -> dict:
    return {"projects": storage.list_projects()}


@router.post("", status_code=201)
def create_project(payload: NewProject) -> dict:
    project = storage.create_project(payload.name, payload.description)
    for item in payload.files:
        try:
            storage.write_file(project["id"], item.path, item.content)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    kind = storage.detect_project_kind(project["id"])
    from .. import db

    with db.db() as conn:
        conn.execute("UPDATE projects SET kind = ? WHERE id = ?", (kind, project["id"]))
    return storage.get_project(project["id"])  # type: ignore[return-value]


@router.post("/import", status_code=201)
async def import_project(name: str = Form("Imported project"), file: UploadFile = File(...)) -> dict:
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Upload a .zip archive")
    payload = await file.read()
    if len(payload) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"Archive exceeds {config.MAX_UPLOAD_MB} MB")
    project = storage.create_project(name or file.filename or "Imported project")
    try:
        result = storage.import_zip(project["id"], payload)
    except ValueError as exc:
        storage.delete_project(project["id"])
        raise HTTPException(400, str(exc)) from exc
    return {**storage.get_project(project["id"]), "imported": result}  # type: ignore[dict-item]


@router.get("/{project_id}")
def get_project(project_id: str) -> dict:
    project = storage.get_project(project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    project["tree"] = storage.project_tree(project_id)
    return project


@router.delete("/{project_id}")
def delete_project(project_id: str) -> dict:
    if not storage.delete_project(project_id):
        raise HTTPException(404, "Project not found")
    return {"deleted": True}


@router.post("/{project_id}/upload", status_code=201)
async def upload_archive(project_id: str, file: UploadFile = File(...)) -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Upload a .zip archive")
    payload = await file.read()
    try:
        result = storage.import_zip(project_id, payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return result


@router.get("/{project_id}/files")
def list_files(project_id: str) -> dict:
    project = storage.get_project(project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return {"files": project["files"], "tree": storage.project_tree(project_id)}


@router.get("/{project_id}/file/{path:path}")
def read_file(project_id: str, path: str) -> dict:
    try:
        content = storage.read_text_file(project_id, path)
    except FileNotFoundError as exc:
        raise HTTPException(404, "File not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "path": path,
        "content": content,
        "language": detect_language(path, content).id,
    }


@router.put("/{project_id}/file/{path:path}")
def write_file(project_id: str, path: str, payload: FileWrite) -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    storage.snapshot(project_id, f"Auto: before saving {path}", "autosave")
    try:
        return storage.write_file(project_id, path, payload.content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{project_id}/files", status_code=201)
def create_file(project_id: str, payload: FileCreate) -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    try:
        return storage.write_file(project_id, payload.path, payload.content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/{project_id}/file/{path:path}")
def delete_file(project_id: str, path: str) -> dict:
    try:
        deleted = storage.delete_file(project_id, path)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not deleted:
        raise HTTPException(404, "File not found")
    return {"deleted": True}


@router.get("/{project_id}/download")
def download_zip(project_id: str) -> Response:
    project = storage.get_project(project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    data = storage.export_zip(project_id)
    safe = "".join(ch for ch in project["name"] if ch.isalnum() or ch in "-_ ") or "project"
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe.strip()}.zip"'},
    )


@router.get("/{project_id}/raw/{path:path}")
def raw_file(project_id: str, path: str) -> Response:
    """Serve project assets for the sandboxed preview iframe."""
    from pathlib import Path
    import mimetypes

    try:
        target = storage.resolve_path(project_id, path)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not target.is_file():
        raise HTTPException(404, "Asset not found")
    media_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    data = target.read_bytes()
    return Response(
        data,
        media_type=media_type,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
