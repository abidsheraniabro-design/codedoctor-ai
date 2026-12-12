from app.analyzers import analyze_file, analyze_project, apply_deterministic_fix, build_diff, verify_fix


def rules_for(path: str, code: str) -> list[str]:
    return [item["rule"] for item in analyze_file(path, code)]


def test_python_security_and_style_rules():
    code = (
        "import os\n"
        "import pickle\n"
        "import subprocess\n\n"
        "API_KEY = 'sk-live-abcdefghijklmnopqrstuvwxyz123456'\n\n"
        "def load(raw):\n"
        "    return pickle.loads(raw)\n\n"
        "def run(cmd):\n"
        "    subprocess.call(cmd, shell=True)\n\n"
        "def check(value):\n"
        "    if value == None:\n"
        "        return os.system('echo hi')\n"
        "    try:\n"
        "        return 1\n"
        "    except:\n"
        "        return 0\n"
    )
    issues = analyze_file("danger.py", code)
    rules = {item["rule"] for item in issues}
    assert "security-pickle" in rules
    assert "security-shell-true" in rules
    assert "security-os-system" in rules
    assert "python-is-none" in rules
    assert "python-bare-except" in rules
    assert any(item["severity"] == "critical" for item in issues)
    assert issues == sorted(issues, key=lambda item: (item["line"], item["column"]))


def test_python_syntax_error_is_reported():
    issues = analyze_file("broken.py", "def nope(:\n    pass\n")
    assert any(item["rule"] == "python-syntax" and item["severity"] == "critical" for item in issues)


def test_javascript_rules():
    code = "var x = 1;\ndebugger;\ntry { run(); } catch (e) {}\ndocument.write('<b>hi</b>');\n"
    rules = {item["rule"] for item in analyze_file("app.js", code)}
    assert "js-var" in rules
    assert "js-debugger" in rules
    assert "js-empty-catch" in rules
    assert "security-document-write" in rules


def test_html_and_css_rules():
    html = "<html><head><title>t</title></head><body><img src='a.png'><center>old</center><div onclick='go()'>x</div></body></html>"
    html_rules = {item["rule"] for item in analyze_file("page.html", html)}
    assert "html-lang" in html_rules
    assert "html-viewport" in html_rules
    assert "html-img-alt" in html_rules
    assert "html-deprecated-tag" in html_rules
    assert "html-inline-handler" in html_rules
    css_rules = {item["rule"] for item in analyze_file("style.css", "a{color:red !important;}\n")}
    assert "css-important" in css_rules


def test_sql_and_data_format_rules():
    sql_rules = {item["rule"] for item in analyze_file("query.sql", "SELECT * FROM users WHERE id = 1;\nDELETE FROM logs;\n")}
    assert "sql-select-star" in sql_rules
    assert "sql-missing-where" in sql_rules
    assert any(item["rule"] == "json-invalid" for item in analyze_file("data.json", "{oops}"))
    assert any(item["rule"] == "yaml-invalid" for item in analyze_file("data.yaml", "a: [1, 2\n"))
    assert any(item["rule"] == "toml-invalid" for item in analyze_file("data.toml", "[broken\n"))


def test_secret_scanning():
    issues = analyze_file("config.py", "AWS_KEY = 'AKIAIOSFODNN7EXAMPLE'\n")
    assert any(item["rule"].endswith("aws-access-key") for item in issues)


def test_deterministic_fix_and_verification():
    fixed, summary = apply_deterministic_fix("python-is-none", "if value == None:\n    pass\n")
    assert "is None" in fixed and summary
    verification = verify_fix("app.py", fixed, "python-is-none")
    assert verification["verified"] is True
    assert verification["rule_resolved"] is True
    json_fixed, _ = apply_deterministic_fix("json-format", '{"a":1}')
    assert json_fixed == '{\n  "a": 1\n}\n'


def test_unfixable_rule_raises():
    try:
        apply_deterministic_fix("security-pickle", "pickle.loads(x)")
    except ValueError as exc:
        assert "pickle" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ValueError")


def test_diff_is_unified_and_real():
    diff = build_diff("a\nb\n", "a\nc\n", "file.txt")
    assert "a/file.txt" in diff
    assert "b/file.txt" in diff
    assert "-b" in diff and "+c" in diff


def test_project_analysis_skips_binary():
    report = analyze_project([("a.py", "x = 1\n"), ("image.png", "\x00\x01binary")])
    assert report["scanned"] >= 1
    assert "counts" in report and report["total"] == len(report["issues"])
