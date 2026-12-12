from __future__ import annotations

import uuid
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from .. import ai_provider, db, storage
from ..analyzers import analyze_file, analyze_project, apply_deterministic_fix, build_diff, file_payloads, verify_fix
from ..analyzers.engine import SEVERITIES

router = APIRouter(prefix="/api", tags=["analysis"])


class InlineScan(BaseModel):
    filename: str
    content: str
    project_id: str | None = None
    store: bool = False


class FixRequest(BaseModel):
    mode: str = "deterministic"
    instruction: str = ""


class AcceptFix(BaseModel):
    fixed_code: str | None = None


class AutoFixApply(BaseModel):
    files: list[dict]


def _project_or_404(project_id: str) -> dict:
    project = storage.get_project(project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


def _issue_or_404(issue_id: int) -> dict:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM issues WHERE id = ?", (issue_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Issue not found")
    return dict(row)


def _store_scan(project_id: str, report: dict) -> str:
    scan_id = "scn_" + uuid.uuid4().hex[:14]
    with db.db() as conn:
        conn.execute("DELETE FROM issues WHERE project_id = ?", (project_id,))
        conn.execute(
            "INSERT INTO scans(id, project_id, issue_count, critical_count, high_count, medium_count, low_count) VALUES(?,?,?,?,?,?,?)",
            (
                scan_id, project_id, report["total"], report["counts"]["critical"],
                report["counts"]["high"], report["counts"]["medium"], report["counts"]["low"],
            ),
        )
        for item in report["issues"]:
            conn.execute(
                """INSERT INTO issues(project_id, scan_id, file_path, rule, title, severity, line, column,
                   explanation, suggestion, fixed_code, autofixable, status)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?, 'open')""",
                (
                    project_id, scan_id, item["file_path"], item["rule"], item["title"],
                    item["severity"], item["line"], item["column"], item["explanation"],
                    item["suggestion"], item["fixed_code"], 1 if item["autofixable"] else 0,
                ),
            )
    return scan_id


def _issues_for_scan(scan_id: str) -> list[dict]:
    with db.db() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM issues WHERE scan_id = ? ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, file_path, line",
            (scan_id,),
        ).fetchall()]


@router.post("/scan/inline")
def scan_inline(payload: InlineScan) -> dict:
    issues = analyze_file(payload.filename, payload.content)
    result = {
        "filename": payload.filename,
        "issues": issues,
        "total": len(issues),
        "counts": {severity: sum(1 for item in issues if item["severity"] == severity) for severity in SEVERITIES},
    }
    if payload.store and payload.project_id:
        _project_or_404(payload.project_id)
        report = {"issues": issues, "total": len(issues), "counts": result["counts"]}
        scan_id = _store_scan(payload.project_id, report)
        result["scan_id"] = scan_id
    return result


@router.post("/projects/{project_id}/scan")
def scan_project(project_id: str) -> dict:
    _project_or_404(project_id)
    report = analyze_project(file_payloads(project_id))
    scan_id = _store_scan(project_id, report)
    return {
        "scan_id": scan_id,
        "total": report["total"],
        "counts": report["counts"],
        "scanned_files": report["scanned"],
        "skipped_files": report["skipped"],
        "issues": _issues_for_scan(scan_id),
    }


@router.get("/projects/{project_id}/issues")
def list_issues(project_id: str, severity: str | None = None, status: str | None = Query(None)) -> dict:
    _project_or_404(project_id)
    query = "SELECT * FROM issues WHERE project_id = ?"
    params: list = [project_id]
    if severity:
        query += " AND severity = ?"
        params.append(severity)
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, file_path, line"
    with db.db() as conn:
        issues = [dict(row) for row in conn.execute(query, params).fetchall()]
    counts = {severity: sum(1 for item in issues if item["severity"] == severity) for severity in SEVERITIES}
    return {"issues": issues, "total": len(issues), "counts": counts}


@router.get("/issues/{issue_id}")
def get_issue(issue_id: int) -> dict:
    return _issue_or_404(issue_id)


@router.post("/issues/{issue_id}/fix")
def fix_issue(issue_id: int, payload: FixRequest) -> dict:
    item = _issue_or_404(issue_id)
    try:
        original = storage.read_text_file(item["project_id"], item["file_path"])
    except FileNotFoundError as exc:
        raise HTTPException(404, "The file for this issue no longer exists") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    if payload.mode == "ai":
        try:
            result = ai_provider.fix_code(
                item["file_path"], original,
                issues=[item],
                instruction=payload.instruction,
            )
        except ai_provider.AIError as exc:
            raise HTTPException(exc.status_code, {"code": exc.code, "message": str(exc)}) from exc
        fixed = result["fixed_code"]
        verification = result["verification"]
        summary = result["summary"]
        risks = result["remaining_risks"]
    else:
        try:
            fixed, summary = apply_deterministic_fix(item["rule"], original)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        verification = verify_fix(item["file_path"], fixed, item["rule"])
        risks = []

    diff = build_diff(original, fixed, item["file_path"])
    with db.db() as conn:
        conn.execute(
            "UPDATE issues SET fixed_code = ?, status = 'proposed' WHERE id = ?",
            (fixed, issue_id),
        )
    return {
        "issue": {**item, "fixed_code": fixed, "status": "proposed"},
        "fixed_code": fixed,
        "diff": diff,
        "verification": verification,
        "summary": summary,
        "remaining_risks": risks,
        "changed": fixed != original,
    }


@router.post("/issues/{issue_id}/accept")
def accept_fix(issue_id: int, payload: AcceptFix) -> dict:
    item = _issue_or_404(issue_id)
    fixed = payload.fixed_code if payload.fixed_code is not None else item.get("fixed_code")
    if not fixed:
        raise HTTPException(400, "No proposed fix exists for this issue")
    try:
        original = storage.read_text_file(item["project_id"], item["file_path"])
    except FileNotFoundError as exc:
        raise HTTPException(404, "The file for this issue no longer exists") from exc

    verification = verify_fix(item["file_path"], fixed, item["rule"])
    if not verification["verified"]:
        # Never write an unverified fix unless the user explicitly supplied content.
        if payload.fixed_code is None:
            raise HTTPException(
                422,
                {
                    "code": "fix_not_verified",
                    "message": "The proposed fix did not pass re-analysis, so it was not applied.",
                    "verification": verification,
                },
            )
    storage.snapshot(item["project_id"], f"Auto: before fixing {item['file_path']}", "restore-point")
    storage.write_file(item["project_id"], item["file_path"], fixed)
    remaining = analyze_file(item["file_path"], fixed)
    with db.db() as conn:
        conn.execute("UPDATE issues SET status = 'fixed', fixed_code = ? WHERE id = ?", (fixed, issue_id))
        # Mark other issues for the same rule/line as fixed if they disappeared.
        for entry in remaining:
            conn.execute(
                """UPDATE issues SET status = 'open' WHERE project_id = ? AND file_path = ? AND rule = ?
                   AND line = ? AND id != ?""",
                (item["project_id"], item["file_path"], entry["rule"], entry["line"], issue_id),
            )
    return {
        "applied": True,
        "diff": build_diff(original, fixed, item["file_path"]),
        "verification": verification,
        "remaining_in_file": remaining,
    }


@router.post("/projects/{project_id}/autofix/preview")
def autofix_preview(project_id: str) -> dict:
    _project_or_404(project_id)
    with db.db() as conn:
        issues = [dict(row) for row in conn.execute(
            "SELECT * FROM issues WHERE project_id = ? AND autofixable = 1 AND status != 'fixed'",
            (project_id,),
        ).fetchall()]
    by_file: dict[str, list[dict]] = defaultdict(list)
    for item in issues:
        by_file[item["file_path"]].append(item)

    results = []
    for path, file_issues in by_file.items():
        try:
            original = storage.read_text_file(project_id, path)
        except (FileNotFoundError, ValueError):
            continue
        proposed = original
        applied_rules: list[str] = []
        skipped: list[dict] = []
        for item in sorted(file_issues, key=lambda entry: entry["line"], reverse=True):
            if item["rule"] in applied_rules:
                continue
            try:
                candidate, _ = apply_deterministic_fix(item["rule"], proposed)
            except ValueError:
                skipped.append({"id": item["id"], "rule": item["rule"], "reason": "No deterministic fixer"})
                continue
            if candidate != proposed and verify_fix(path, candidate, item["rule"])["verified"]:
                proposed = candidate
                applied_rules.append(item["rule"])
            else:
                skipped.append({"id": item["id"], "rule": item["rule"], "reason": "Fix did not verify"})
        if proposed != original:
            results.append({
                "path": path,
                "original": original,
                "proposed": proposed,
                "diff": build_diff(original, proposed, path),
                "rules": applied_rules,
                "issue_ids": [item["id"] for item in file_issues if item["rule"] in applied_rules],
                "skipped": skipped,
            })
    return {"files": results, "file_count": len(results)}


@router.post("/projects/{project_id}/autofix/apply")
def autofix_apply(project_id: str, payload: AutoFixApply) -> dict:
    _project_or_404(project_id)
    if not payload.files:
        raise HTTPException(400, "No proposed files were supplied")
    storage.snapshot(project_id, "Auto: before auto-correct all", "restore-point")
    applied = []
    for entry in payload.files:
        path = str(entry.get("path", ""))
        content = entry.get("proposed", entry.get("content"))
        if not isinstance(content, str) or not path:
            raise HTTPException(400, "Each file needs a path and content")
        try:
            storage.write_file(project_id, path, content)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        report = analyze_file(path, content)
        applied.append({"path": path, "remaining_issues": len(report)})
    return {"applied": applied, "count": len(applied)}
