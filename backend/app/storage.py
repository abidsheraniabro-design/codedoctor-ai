"""Project file storage.

Files live on disk under ``data/projects/<id>/files`` so binary assets,
build output and real project archives work. SQLite keeps a lightweight
index for fast listing, language detection and history.
"""
from __future__ import annotations

import io
import os
import shutil
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Iterable

from . import config, db
from .language import detect_language

IGNORED_DIRS = {".git", "node_modules", "__pycache__", ".gradle", "build", "dist", ".venv", ".next"}
MAX_ENTRIES = 5000
MAX_TOTAL_BYTES = config.MAX_PROJECT_MB * 1024 * 1024


def new_id(prefix: str = "prj") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def now_sql() -> str:
    return "datetime('now')"


def project_root(project_id: str) -> Path:
    return config.PROJECTS_DIR / project_id


def files_root(project_id: str) -> Path:
    return project_root(project_id) / "files"


def safe_relative(path: str) -> str:
    """Normalize a client-supplied relative path and reject traversal."""
    if not path or "\x00" in path:
        raise ValueError("Invalid empty path")
    normalized = path.replace("\\", "/").lstrip("/")
    pure = PurePosixPath(normalized)
    if pure.is_absolute() or any(part in ("..", "") for part in pure.parts):
        raise ValueError(f"Unsafe path: {path}")
    if any(part == "." for part in pure.parts):
        pure = PurePosixPath(*[part for part in pure.parts if part != "."])
    cleaned = str(pure)
    if len(cleaned) > 512:
        raise ValueError("Path is too long")
    return cleaned


def resolve_path(project_id: str, relative: str) -> Path:
    relative = safe_relative(relative)
    root = files_root(project_id).resolve()
    target = (root / relative).resolve()
    if root != target and root not in target.parents:
        raise ValueError("Path escapes the project root")
    return target


def _is_probably_text(path: str) -> bool:
    language = detect_language(path)
    return language.mode != "binary" and language.id != "text"


def _touch_project(conn, project_id: str) -> None:
    conn.execute("UPDATE projects SET updated_at = datetime('now') WHERE id = ?", (project_id,))


def create_project(name: str, description: str = "", kind: str = "generic") -> dict:
    project_id = new_id()
    with db.db() as conn:
        conn.execute(
            "INSERT INTO projects(id, name, description, kind) VALUES(?,?,?,?)",
            (project_id, name.strip() or "Untitled project", description.strip(), kind),
        )
    files_root(project_id).mkdir(parents=True, exist_ok=True)
    return get_project(project_id)  # type: ignore[return-value]


def get_project(project_id: str) -> dict | None:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            return None
        project = dict(row)
        project["files"] = [
            dict(item)
            for item in conn.execute(
                "SELECT path, language, size, updated_at FROM project_files WHERE project_id = ? ORDER BY path",
                (project_id,),
            ).fetchall()
        ]
        return project


def list_projects(limit: int = 100) -> list[dict]:
    with db.db() as conn:
        rows = conn.execute(
            """SELECT p.*,
                      (SELECT COUNT(*) FROM project_files f WHERE f.project_id = p.id) AS file_count,
                      (SELECT COUNT(*) FROM issues i WHERE i.project_id = p.id AND i.status = 'open') AS open_issues
               FROM projects p ORDER BY p.updated_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def delete_project(project_id: str) -> bool:
    with db.db() as conn:
        cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        found = cursor.rowcount > 0
    if found:
        shutil.rmtree(project_root(project_id), ignore_errors=True)
    return found


def write_file(project_id: str, path: str, content: str | bytes) -> dict:
    relative = safe_relative(path)
    target = resolve_path(project_id, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8") if isinstance(content, str) else content
    target.write_bytes(data)
    language = detect_language(relative, data[:4000].decode("utf-8", "ignore"))
    with db.db() as conn:
        conn.execute(
            """INSERT INTO project_files(project_id, path, language, size, updated_at)
               VALUES(?,?,?,?,datetime('now'))
               ON CONFLICT(project_id, path) DO UPDATE SET
                 language = excluded.language, size = excluded.size, updated_at = datetime('now')""",
            (project_id, relative, language.id, len(data)),
        )
        _touch_project(conn, project_id)
        _refresh_primary_language(conn, project_id)
    return {"path": relative, "language": language.id, "size": len(data)}


def _refresh_primary_language(conn, project_id: str) -> None:
    rows = conn.execute(
        "SELECT language, COUNT(*) AS count FROM project_files WHERE project_id = ? GROUP BY language ORDER BY count DESC",
        (project_id,),
    ).fetchall()
    for row in rows:
        if row["language"] not in ("text", "json", "markdown", "gitignore"):
            conn.execute(
                "UPDATE projects SET primary_language = ? WHERE id = ?",
                (row["language"], project_id),
            )
            return


def read_file(project_id: str, path: str) -> bytes:
    target = resolve_path(project_id, path)
    if not target.is_file():
        raise FileNotFoundError(path)
    return target.read_bytes()


def read_text_file(project_id: str, path: str) -> str:
    data = read_file(project_id, path)
    if b"\x00" in data[:1024]:
        raise ValueError("File is binary and cannot be opened in the text editor")
    return data.decode("utf-8", "replace")


def delete_file(project_id: str, path: str) -> bool:
    target = resolve_path(project_id, path)
    if not target.is_file():
        return False
    target.unlink()
    with db.db() as conn:
        conn.execute("DELETE FROM project_files WHERE project_id = ? AND path = ?", (project_id, path))
        _touch_project(conn, project_id)
    return True


def iter_project_files(project_id: str, include_ignored: bool = False) -> Iterable[tuple[str, Path]]:
    root = files_root(project_id)
    if not root.exists():
        return
    for directory, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if include_ignored or name not in IGNORED_DIRS]
        for filename in filenames:
            full = Path(directory) / filename
            yield full.relative_to(root).as_posix(), full


def project_tree(project_id: str) -> dict:
    root = files_root(project_id)
    tree = {"name": "root", "path": "", "type": "folder", "children": []}
    nodes: dict[str, dict] = {"": tree}
    for relative, full in sorted(iter_project_files(project_id)):
        parts = relative.split("/")
        current = ""
        for index, part in enumerate(parts):
            parent_path = current
            current = f"{current}/{part}" if current else part
            if index == len(parts) - 1:
                nodes[current] = {
                    "name": part,
                    "path": current,
                    "type": "file",
                    "size": full.stat().st_size,
                }
            else:
                if current not in nodes:
                    nodes[current] = {
                        "name": part,
                        "path": current,
                        "type": "folder",
                        "children": [],
                    }
            nodes[parent_path]["children"].append(nodes[current])
    tree["children"].sort(key=lambda node: (node["type"] != "folder", node["name"].lower()))
    return tree


def import_zip(project_id: str, payload: bytes) -> dict:
    if len(payload) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"Archive exceeds the {config.MAX_UPLOAD_MB} MB upload limit")
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise ValueError("Uploaded file is not a valid ZIP archive") from exc

    members = archive.infolist()
    if len(members) > MAX_ENTRIES:
        raise ValueError(f"Archive has too many entries (limit {MAX_ENTRIES})")
    total = sum(member.file_size for member in members)
    if total > MAX_TOTAL_BYTES:
        raise ValueError(f"Archive expands beyond the {config.MAX_PROJECT_MB} MB project limit")

    names: list[str] = []
    for member in members:
        if member.is_dir():
            continue
        raw = member.filename.replace("\\", "/")
        if "__MACOSX/" in raw or raw.startswith("."):
            continue
        if (member.external_attr >> 16) & 0o170000 == 0o120000:
            continue  # symlink
        names.append(raw)

    # Strip a single shared top-level folder (common when exporting a project).
    prefixes = {name.split("/")[0] for name in names if "/" in name}
    strip = ""
    if len(prefixes) == 1 and all("/" in name for name in names):
        candidate = next(iter(prefixes))
        if not any(name.split("/")[0] != candidate for name in names):
            strip = candidate + "/"

    imported = 0
    for member in members:
        if member.is_dir():
            continue
        raw = member.filename.replace("\\", "/")
        if strip and raw.startswith(strip):
            raw = raw[len(strip):]
        if raw.startswith("__MACOSX/") or raw.startswith(".") or raw.endswith("/"):
            continue
        try:
            relative = safe_relative(raw)
        except ValueError:
            continue
        try:
            data = archive.read(member)
        except (RuntimeError, zipfile.BadZipFile):
            continue
        if len(data) > 20 * 1024 * 1024:
            continue
        write_file(project_id, relative, data)
        imported += 1

    kind = detect_project_kind(project_id)
    with db.db() as conn:
        conn.execute("UPDATE projects SET kind = ? WHERE id = ?", (kind, project_id))
    return {"imported": imported, "kind": kind}


def export_zip(project_id: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for relative, full in iter_project_files(project_id):
            archive.write(full, relative)
    return buffer.getvalue()


def detect_project_kind(project_id: str) -> str:
    paths = {path for path, _ in iter_project_files(project_id)}
    lowered = {path.lower() for path in paths}
    if "pubspec.yaml" in lowered and "lib/main.dart" in lowered:
        return "flutter"
    if "android/app/build.gradle" in lowered or "android/app/build.gradle.kts" in lowered:
        if "package.json" in lowered and any("react-native" in path for path in lowered):
            return "react-native"
        if any(path.endswith(".kt") for path in lowered):
            return "android-kotlin"
        return "android-java"
    if "package.json" in lowered and any(path.endswith(("src/App.tsx", "src/App.jsx", "src/main.tsx", "src/main.jsx")) for path in lowered):
        return "web"
    if "index.html" in lowered:
        return "web"
    if any(path.endswith((".html", ".htm")) for path in lowered):
        return "web"
    return "generic"


def snapshot(project_id: str, label: str, kind: str = "snapshot") -> dict:
    config.VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{project_id}_{uuid.uuid4().hex[:10]}.zip"
    target = config.VERSIONS_DIR / filename
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for relative, full in iter_project_files(project_id):
            archive.write(full, relative)
    with db.db() as conn:
        cursor = conn.execute(
            "INSERT INTO versions(project_id, label, kind, snapshot_path) VALUES(?,?,?,?)",
            (project_id, label, kind, str(target.relative_to(config.DATA_DIR))),
        )
        version_id = cursor.lastrowid
    return {
        "id": version_id,
        "label": label,
        "kind": kind,
        "created_at": None,
        "size": target.stat().st_size,
    }


def list_versions(project_id: str) -> list[dict]:
    with db.db() as conn:
        return [
            dict(row)
            for row in conn.execute(
                "SELECT id, project_id, label, kind, created_at FROM versions WHERE project_id = ? ORDER BY id DESC",
                (project_id,),
            ).fetchall()
        ]


def restore_version(project_id: str, version_id: int) -> None:
    with db.db() as conn:
        row = conn.execute(
            "SELECT * FROM versions WHERE id = ? AND project_id = ?", (version_id, project_id)
        ).fetchone()
    if row is None:
        raise FileNotFoundError("Version not found")
    archive_path = config.DATA_DIR / row["snapshot_path"]
    if not archive_path.is_file():
        raise FileNotFoundError("Snapshot archive is missing")

    # Guard the current state before replacing anything.
    snapshot(project_id, "Auto: before restore", "restore-point")
    root = files_root(project_id)
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            try:
                relative = safe_relative(member.filename)
            except ValueError:
                continue
            write_file(project_id, relative, archive.read(member))
    with db.db() as conn:
        conn.execute("DELETE FROM project_files WHERE project_id = ? AND path NOT IN (SELECT path FROM project_files)", (project_id,))
        conn.execute("UPDATE projects SET updated_at = datetime('now'), kind = ? WHERE id = ?", (detect_project_kind(project_id), project_id))


def file_count(project_id: str) -> int:
    with db.db() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM project_files WHERE project_id = ?", (project_id,)).fetchone()
        return int(row["c"]) if row else 0
