import base64

from app import config

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def test_health_meta_and_stats(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    meta = client.get("/api/meta").json()
    assert meta["name"] == "CodeDoctor AI"
    assert meta["languages"]
    assert "toolchain" in meta
    assert client.get("/api/stats").status_code == 200
    assert client.get("/api/languages").status_code == 200
    assert client.get("/api/conversions/matrix").json()["pairs"]


def test_project_file_and_scan_flow(client):
    created = client.post(
        "/api/projects",
        json={
            "name": "Flow",
            "files": [{"path": "app.py", "content": "value = None\nif value == None:\n    print(value)\n"}],
        },
    )
    assert created.status_code == 201
    project = created.json()
    project_id = project["id"]
    try:
        tree = client.get(f"/api/projects/{project_id}").json()["tree"]
        assert tree["children"]

        read = client.get(f"/api/projects/{project_id}/file/app.py")
        assert read.status_code == 200
        assert read.json()["language"] == "python"

        saved = client.put(f"/api/projects/{project_id}/file/app.py", json={"content": "value = 1\nif value == None:\n    pass\n"})
        assert saved.status_code == 200

        scan = client.post(f"/api/projects/{project_id}/scan")
        assert scan.status_code == 200
        body = scan.json()
        assert body["total"] >= 1
        issues = body["issues"]
        target = next(item for item in issues if item["rule"] == "python-is-none")
        assert target["autofixable"] == 1

        fixed = client.post(f"/api/issues/{target['id']}/fix", json={"mode": "deterministic"})
        assert fixed.status_code == 200
        fix_body = fixed.json()
        assert "is None" in fix_body["fixed_code"]
        assert fix_body["verification"]["verified"] is True

        applied = client.post(f"/api/issues/{target['id']}/accept", json={})
        assert applied.status_code == 200
        assert applied.json()["applied"] is True
        assert "is None" in client.get(f"/api/projects/{project_id}/file/app.py").json()["content"]

        versions = client.get(f"/api/projects/{project_id}/versions").json()["versions"]
        assert versions
        restored = client.post(f"/api/projects/{project_id}/versions/{versions[0]['id']}/restore")
        assert restored.status_code == 200
    finally:
        client.delete(f"/api/projects/{project_id}")


def test_autofix_preview_and_apply(client):
    project = client.post(
        "/api/projects",
        json={"name": "Autofix", "files": [{"path": "app.py", "content": "if x == None:\n    pass\n"}]},
    ).json()
    try:
        client.post(f"/api/projects/{project['id']}/scan")
        preview = client.post(f"/api/projects/{project['id']}/autofix/preview")
        assert preview.status_code == 200
        files = preview.json()["files"]
        assert files and "is None" in files[0]["proposed"]
        applied = client.post(f"/api/projects/{project['id']}/autofix/apply", json={"files": files})
        assert applied.status_code == 200
        assert applied.json()["count"] == 1
        assert "is None" in client.get(f"/api/projects/{project['id']}/file/app.py").json()["content"]
    finally:
        client.delete(f"/api/projects/{project['id']}")


def test_inline_scan_and_issue_filters(client):
    response = client.post("/api/scan/inline", json={"filename": "x.js", "content": "var a = 1;\ndebugger;\n"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 2
    assert set(body["counts"]) == {"critical", "high", "medium", "low"}


def test_conversion_api_and_validation(client):
    response = client.post("/api/convert", json={"filename": "data.json", "code": '{"a": 1}', "target": "yaml"})
    assert response.status_code == 200
    body = response.json()
    assert "a: 1" in body["code"]
    assert body["verified"] is True
    assert body["id"]

    invalid = client.post("/api/convert", json={"filename": "data.json", "code": "{broken", "target": "yaml"})
    assert invalid.status_code == 422

    unsupported = client.post("/api/convert", json={"filename": "app.py", "code": "print(1)\n", "target": "java"})
    assert unsupported.status_code == 422
    assert unsupported.json()["detail"]["code"] in {"ai_provider_required", "conversion_failed"}


def test_preview_and_screenshots(client):
    allowed = client.post(
        "/api/projects",
        json={"name": "Preview", "files": [{"path": "index.html", "content": "<!doctype html><html><head><title>P</title></head><body><h1>Hi</h1></body></html>"}]},
    ).json()
    blocked = client.post("/api/projects", json={"name": "Native only", "files": [{"path": "main.py", "content": "print(1)\n"}]}).json()
    try:
        preview = client.get(f"/api/projects/{allowed['id']}/preview")
        assert preview.status_code == 200
        html = preview.json()["html"]
        assert "viewport" in html
        assert f"/api/projects/{allowed['id']}/raw/" in html

        raw = client.get(f"/api/projects/{allowed['id']}/preview/html")
        assert raw.status_code == 200
        assert raw.headers["content-type"].startswith("text/html")

        missing = client.get(f"/api/projects/{blocked['id']}/preview")
        assert missing.status_code == 422
        assert missing.json()["detail"]["code"] == "preview_unsupported"

        upload = client.post(
            f"/api/projects/{allowed['id']}/screenshots",
            files={"file": ("shot.png", PNG, "image/png")},
            data={"label": "Standard Android"},
        )
        assert upload.status_code == 201
        shot = upload.json()
        assert shot["url"]
        assert client.get(shot["url"]).status_code == 200
        listing = client.get(f"/api/projects/{allowed['id']}/screenshots").json()["screenshots"]
        assert any(item["id"] == shot["id"] for item in listing)

        bad = client.post(
            f"/api/projects/{allowed['id']}/screenshots",
            files={"file": ("shot.png", b"not an image", "image/png")},
        )
        assert bad.status_code == 400
    finally:
        client.delete(f"/api/projects/{allowed['id']}")
        client.delete(f"/api/projects/{blocked['id']}")


def test_build_validation_fails_fast_without_entry(client):
    project = client.post("/api/projects", json={"name": "No entry", "files": [{"path": "main.py", "content": "print(1)\n"}]}).json()
    try:
        started = client.post(f"/api/projects/{project['id']}/builds", json={"build_type": "web"})
        assert started.status_code == 202
        build_id = started.json()["id"]
        import time
        state = None
        for _ in range(60):
            state = client.get(f"/api/builds/{build_id}").json()
            if state["status"] in ("success", "failed"):
                break
            time.sleep(0.25)
        assert state is not None
        assert state["status"] == "failed"
        assert "index.html" in (state.get("error") or "")
        logs = client.get(f"/api/builds/{build_id}/logs").json()["logs"]
        assert "Validating project structure" in logs
        assert client.get(f"/api/builds/{build_id}/apk").status_code == 404

        invalid = client.post(f"/api/projects/{project['id']}/builds", json={"build_type": "windows-exe"})
        assert invalid.status_code == 400
        assert client.get("/api/builds/toolchain").status_code == 200
    finally:
        client.delete(f"/api/projects/{project['id']}")


def test_ai_settings_and_not_configured(client):
    client.delete("/api/settings/ai")
    settings = client.get("/api/settings/ai").json()
    assert settings["configured"] is False
    assert "presets" in settings

    missing = client.post("/api/ai/fix", json={"filename": "a.py", "code": "print(1)\n"})
    assert missing.status_code == 409
    assert missing.json()["detail"]["code"] == "ai_not_configured"

    saved = client.post(
        "/api/settings/ai",
        json={"provider": "custom", "base_url": "http://127.0.0.1:9/v1", "model": "test", "api_key": "secret"},
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["configured"] is True
    assert body["has_key"] is True
    assert "secret" not in str(body)

    cleared = client.delete("/api/settings/ai")
    assert cleared.status_code == 200


def test_history_and_missing_resources(client):
    history = client.get("/api/history")
    assert history.status_code == 200
    assert "builds" in history.json()
    assert client.get("/api/projects/prj_missing").status_code == 404
    assert client.get("/api/builds/bld_missing").status_code == 404
    assert client.get("/api/issues/999999").status_code == 404


def test_bearer_token_protection(client, monkeypatch):
    monkeypatch.setattr(config, "API_TOKEN", "test-token")
    assert client.get("/api/stats").status_code == 401
    assert client.get("/api/health").status_code == 200
    authorized = client.get("/api/stats", headers={"Authorization": "Bearer test-token"})
    assert authorized.status_code == 200


def test_build_websocket_reports_missing_build(client):
    with client.websocket_connect("/api/ws/builds/bld_missing") as websocket:
        message = websocket.receive_json()
        assert message["type"] == "error"
        assert "not found" in message["message"].lower()


def test_preview_assets_with_token_cookie(client, monkeypatch):
    project = client.post(
        "/api/projects",
        json={"name": "Token preview", "files": [{"path": "index.html", "content": "<!doctype html><html><body>t</body></html>"}]},
    ).json()
    try:
        monkeypatch.setattr(config, "API_TOKEN", "preview-token")
        assert client.get(f"/api/projects/{project['id']}/preview/html").status_code == 401
        opened = client.get(
            f"/api/projects/{project['id']}/preview/html",
            params={"access_token": "preview-token"},
        )
        assert opened.status_code == 200
        raw = client.get(f"/api/projects/{project['id']}/raw/index.html")
        assert raw.status_code == 200
    finally:
        client.cookies.clear()
        monkeypatch.undo()
        client.delete(f"/api/projects/{project['id']}")
