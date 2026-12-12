from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import apk_builder, config, db, storage
from ..ai_provider import get_ai_config
from ..language import language_info

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "CodeDoctor AI", "version": "1.0.0"}


@router.get("/meta")
def meta() -> dict:
    return {
        "name": "CodeDoctor AI",
        "version": "1.0.0",
        "languages": language_info(),
        "build_types": apk_builder.BUILD_TYPES,
        "toolchain": apk_builder.toolchain_status(),
        "ai_configured": get_ai_config().configured,
        "limits": {
            "upload_mb": config.MAX_UPLOAD_MB,
            "project_mb": config.MAX_PROJECT_MB,
            "build_timeout": config.BUILD_TIMEOUT,
        },
    }


@router.get("/stats")
def stats() -> dict:
    with db.db() as conn:
        projects = conn.execute("SELECT COUNT(*) AS c FROM projects").fetchone()["c"]
        scans = conn.execute("SELECT COUNT(*) AS c FROM scans").fetchone()["c"]
        bugs = conn.execute("SELECT COALESCE(SUM(issue_count), 0) AS c FROM scans").fetchone()["c"]
        fixed = conn.execute("SELECT COUNT(*) AS c FROM issues WHERE status = 'fixed'").fetchone()["c"]
        builds = conn.execute("SELECT COUNT(*) AS c FROM builds WHERE status = 'success'").fetchone()["c"]
        conversions = conn.execute("SELECT COUNT(*) AS c FROM conversions").fetchone()["c"]
        recent = conn.execute(
            "SELECT id, name, kind, primary_language, updated_at FROM projects ORDER BY updated_at DESC LIMIT 6"
        ).fetchall()
        severity = conn.execute(
            "SELECT severity, COUNT(*) AS count FROM issues GROUP BY severity"
        ).fetchall()
    return {
        "projects": projects,
        "scans": scans,
        "bugs_detected": bugs,
        "bugs_fixed": fixed,
        "successful_builds": builds,
        "conversions": conversions,
        "severity": {row["severity"]: row["count"] for row in severity},
        "recent_projects": [dict(row) for row in recent],
    }


@router.get("/projects/{project_id}/versions")
def versions(project_id: str) -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    return {"versions": storage.list_versions(project_id)}


@router.post("/projects/{project_id}/versions/{version_id}/restore")
def restore(project_id: str, version_id: int) -> dict:
    if storage.get_project(project_id) is None:
        raise HTTPException(404, "Project not found")
    try:
        storage.restore_version(project_id, version_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"restored": True, "project": storage.get_project(project_id)}


@router.get("/history")
def history(project_id: str | None = None, limit: int = 30) -> dict:
    with db.db() as conn:
        if project_id:
            builds = [dict(row) for row in conn.execute(
                "SELECT id, project_id, build_type, status, apk_size, error, created_at, finished_at FROM builds WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()]
            conversions = [dict(row) for row in conn.execute(
                "SELECT id, project_id, source_name, source_lang, target_lang, verified, created_at FROM conversions WHERE project_id = ? ORDER BY id DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()]
            screenshots = [dict(row) for row in conn.execute(
                "SELECT id, project_id, label, created_at FROM screenshots WHERE project_id = ? ORDER BY id DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()]
        else:
            builds = [dict(row) for row in conn.execute(
                "SELECT id, project_id, build_type, status, apk_size, error, created_at, finished_at FROM builds ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()]
            conversions = [dict(row) for row in conn.execute(
                "SELECT id, project_id, source_name, source_lang, target_lang, verified, created_at FROM conversions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()]
            screenshots = [dict(row) for row in conn.execute(
                "SELECT id, project_id, label, created_at FROM screenshots ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()]
    versions_list = storage.list_versions(project_id) if project_id else []
    for item in builds:
        if item["status"] == "success":
            item["download_url"] = f"/api/builds/{item['id']}/apk"
    for item in screenshots:
        item["url"] = f"/api/screenshots/{item['id']}/file"
    return {
        "versions": versions_list,
        "builds": builds,
        "conversions": conversions,
        "screenshots": screenshots,
    }
