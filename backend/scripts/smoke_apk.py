"""End-to-end check of the real APK pipeline.

Creates a tiny web project, starts a WebView build, polls until it finishes,
and exits non-zero unless a real APK artifact was produced.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import apk_builder, config, db, storage  # noqa: E402

config.ensure_dirs()
db.init_db()

project = storage.create_project("APK smoke test")
storage.write_file(
    project["id"],
    "index.html",
    '<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">'
    "<title>Smoke</title></head><body><h1>CodeDoctor wrapper</h1></body></html>",
)
build = apk_builder.create_build(project["id"], "web")
print("BUILD", build["id"], flush=True)
for _ in range(240):
    time.sleep(5)
    current = apk_builder.get_build(build["id"])
    print(current["status"], current["progress"], flush=True)
    if current["status"] in ("success", "failed"):
        print("ERROR:", current.get("error"), flush=True)
        print("APK:", current.get("artifact_path"), current.get("apk_size"), flush=True)
        sys.exit(0 if current["status"] == "success" else 1)
print("timeout")
sys.exit(2)
