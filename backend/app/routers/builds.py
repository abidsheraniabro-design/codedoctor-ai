from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import apk_builder, storage

router = APIRouter(prefix="/api", tags=["builds"])


class BuildRequest(BaseModel):
    build_type: str = "web"
    release: bool = False


@router.get("/builds/toolchain")
def toolchain() -> dict:
    status = apk_builder.toolchain_status()
    status["build_types"] = apk_builder.BUILD_TYPES
    return status


@router.get("/projects/{project_id}/builds")
def list_project_builds(project_id: str) -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    return {"builds": apk_builder.list_builds(project_id)}


@router.post("/projects/{project_id}/builds", status_code=202)
def start_build(project_id: str, payload: BuildRequest) -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    try:
        build = apk_builder.create_build(project_id, payload.build_type, payload.release)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return build  # type: ignore[return-value]


@router.get("/builds")
def list_builds(limit: int = 30) -> dict:
    return {"builds": apk_builder.list_builds(None, limit)}


@router.get("/builds/{build_id}")
def get_build(build_id: str) -> dict:
    build = apk_builder.get_build(build_id)
    if build is None:
        raise HTTPException(404, "Build not found")
    return build


@router.get("/builds/{build_id}/logs")
def get_logs(build_id: str) -> dict:
    if apk_builder.get_build(build_id) is None:
        raise HTTPException(404, "Build not found")
    return {"logs": apk_builder.build_logs(build_id)}


@router.get("/builds/{build_id}/apk")
def download_apk(build_id: str) -> FileResponse:
    try:
        path = apk_builder.artifact_path(build_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    build = apk_builder.get_build(build_id)
    name = (build or {}).get("artifact_name") or path.name
    return FileResponse(
        path,
        media_type="application/vnd.android.package-archive",
        filename=name,
    )


@router.websocket("/ws/builds/{build_id}")
async def build_log_socket(websocket: WebSocket, build_id: str) -> None:
    await websocket.accept()
    from .. import config

    if config.API_TOKEN and websocket.query_params.get("access_token") != config.API_TOKEN:
        await websocket.send_json({"type": "error", "message": "Unauthorized"})
        await websocket.close()
        return
    build = apk_builder.get_build(build_id)
    if build is None:
        await websocket.send_json({"type": "error", "message": "Build not found"})
        await websocket.close()
        return
    offset = 0
    last_status = ""
    try:
        while True:
            text = apk_builder.build_logs(build_id)
            if len(text) > offset:
                await websocket.send_json({"type": "log", "chunk": text[offset:]})
                offset = len(text)
            build = apk_builder.get_build(build_id)
            if build and build["status"] != last_status:
                last_status = build["status"]
                await websocket.send_json({
                    "type": "status",
                    "status": build["status"],
                    "progress": build["progress"],
                    "error": build.get("error"),
                    "download_url": build.get("download_url"),
                    "apk_size": build.get("apk_size"),
                })
            if build and build["status"] in ("success", "failed"):
                break
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass
