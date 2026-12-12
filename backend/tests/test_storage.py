import io
import zipfile

import pytest

from app import storage


def test_project_lifecycle_and_path_safety():
    project = storage.create_project("Lifecycle")
    try:
        storage.write_file(project["id"], "src/main.py", "print('hello')\n")
        assert "hello" in storage.read_text_file(project["id"], "src/main.py")
        tree = storage.project_tree(project["id"])
        assert tree["children"]

        with pytest.raises(ValueError):
            storage.write_file(project["id"], "../escape.txt", "nope")
        with pytest.raises(ValueError):
            storage.read_text_file(project["id"], "../../etc/passwd")
        absolute = storage.resolve_path(project["id"], "/etc/passwd")
        assert str(absolute).startswith(str(storage.files_root(project["id"]).resolve()))

        assert storage.delete_file(project["id"], "src/main.py") is True
        assert storage.delete_file(project["id"], "src/main.py") is False
    finally:
        assert storage.delete_project(project["id"]) is True
        assert storage.get_project(project["id"]) is None


def test_snapshots_and_restore():
    project = storage.create_project("Versions")
    try:
        storage.write_file(project["id"], "app.py", "version = 1\n")
        snapshot = storage.snapshot(project["id"], "manual checkpoint")
        assert snapshot["id"]
        storage.write_file(project["id"], "app.py", "version = 2\n")
        assert "version = 2" in storage.read_text_file(project["id"], "app.py")
        versions = storage.list_versions(project["id"])
        assert versions
        storage.restore_version(project["id"], versions[0]["id"])
        assert "version = 1" in storage.read_text_file(project["id"], "app.py")
    finally:
        storage.delete_project(project["id"])


def test_zip_roundtrip_and_kind_detection():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("index.html", "<!doctype html><html><body>hi</body></html>")
        archive.writestr("assets/app.js", "console.log(1);")
        archive.writestr("../evil.txt", "escape")
    project = storage.create_project("Imported")
    try:
        result = storage.import_zip(project["id"], buffer.getvalue())
        assert result["imported"] >= 2
        assert storage.detect_project_kind(project["id"]) == "web"
        exported = storage.export_zip(project["id"])
        with zipfile.ZipFile(io.BytesIO(exported)) as archive:
            names = archive.namelist()
        assert "index.html" in names
        assert all(".." not in name for name in names)
    finally:
        storage.delete_project(project["id"])


def test_kind_detection_for_native_projects():
    project = storage.create_project("Flutter")
    try:
        storage.write_file(project["id"], "pubspec.yaml", "name: demo\n")
        storage.write_file(project["id"], "lib/main.dart", "void main() {}\n")
        assert storage.detect_project_kind(project["id"]) == "flutter"
    finally:
        storage.delete_project(project["id"])
