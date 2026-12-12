"""Mobile preview bundler.

Only real web projects can be rendered. The HTML is served from the project
and loaded inside a client-side iframe sandbox; no user code runs on the
backend. Unsupported project types get a precise explanation instead of a
fake mockup.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import storage

WEB_KINDS = {"web"}


class PreviewUnsupported(RuntimeError):
    pass


def find_entry(project_id: str) -> tuple[str, str]:
    """Return (entry relative path, web root relative prefix)."""
    files = {path for path, _ in storage.iter_project_files(project_id)}
    for candidate in ("index.html", "dist/index.html", "build/index.html", "www/index.html", "public/index.html"):
        if candidate in files:
            root = candidate.rsplit("/", 1)[0] + "/" if "/" in candidate else ""
            return candidate, root
    for candidate in sorted(files):
        if candidate.endswith("index.html"):
            root = candidate.rsplit("/", 1)[0] + "/" if "/" in candidate else ""
            return candidate, root
    raise PreviewUnsupported(
        "No index.html was found. The mobile preview renders built web apps. "
        "Upload the static build output (for example Vite's dist/ folder) or a single HTML file."
    )


def build_preview(project_id: str, theme: str = "light") -> dict:
    project = storage.get_project(project_id)
    if project is None:
        raise FileNotFoundError("Project not found")
    kind = project["kind"]
    entry, root = find_entry(project_id) if kind in WEB_KINDS or project["files"] else ("", "")
    if not entry:
        raise PreviewUnsupported(f"Project type '{kind}' cannot be rendered as a mobile web app.")

    html = storage.read_text_file(project_id, entry)
    base = f"/api/projects/{project_id}/raw/{root}"
    if "<base " not in html.lower():
        html = re.sub(
            r"(<head[^>]*>)",
            r"\1<base href=\"" + base + "\">",
            html,
            count=1,
            flags=re.I,
        )
        if "<base " not in html.lower():
            html = f"<base href=\"{base}\">" + html
    if 'name="viewport"' not in html.lower():
        html = re.sub(
            r"(<head[^>]*>)",
            r'\1<meta name="viewport" content="width=device-width, initial-scale=1">',
            html,
            count=1,
            flags=re.I,
        )

    # Optional theme class injection for projects built with CodeDoctor's preset.
    if theme in ("light", "dark"):
        html = html.replace("<body", f'<body data-codedoctor-theme="{theme}"', 1)

    warnings: list[str] = []
    if "<script" in html.lower():
        warnings.append("Project scripts run inside a sandboxed iframe in your browser, not on the server.")
    if not re.search(r"<meta[^>]+viewport", html, re.I):
        warnings.append("The project has no viewport meta tag; the preview injects one.")
    return {
        "html": html,
        "entry": entry,
        "root": root,
        "kind": kind,
        "warnings": warnings,
        "theme": theme,
    }
