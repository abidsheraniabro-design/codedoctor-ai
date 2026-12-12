"""Static analysis engine.

Every check here is real: language parsers, compiler diagnostics (parse-only,
never execution), AST inspection and conservative pattern rules. Nothing is
simulated and no issue is marked fixed without re-analysis.
"""
from __future__ import annotations

import ast
import configparser
import csv
import difflib
import io
import json
import os
import re
import resource
import shutil
import subprocess
import tempfile
import textwrap
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable

import yaml

from ..language import detect_language

SEVERITIES = ["critical", "high", "medium", "low"]
SEVERITY_SCORE = {"critical": 4, "high": 3, "medium": 2, "low": 1}
MAX_ISSUES_PER_FILE = 60

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}
DEPRECATED_HTML = {"center", "font", "marquee", "blink", "big", "strike", "tt"}
BUILTINS = set(dir(__builtins__)) if isinstance(__builtins__, dict) else set(dir(__builtins__))
PYTHON_BUILTINS = set(__import__("builtins").__dict__)


def issue(
    path: str,
    rule: str,
    title: str,
    severity: str,
    line: int,
    column: int,
    explanation: str,
    suggestion: str,
    fixed_code: str | None = None,
    autofixable: bool = False,
) -> dict:
    return {
        "file_path": path,
        "rule": rule,
        "title": title,
        "severity": severity if severity in SEVERITIES else "medium",
        "line": max(1, int(line or 1)),
        "column": max(1, int(column or 1)),
        "explanation": explanation.strip(),
        "suggestion": suggestion.strip(),
        "fixed_code": fixed_code,
        "autofixable": bool(autofixable and fixed_code is not None),
    }


def _dedupe(issues: Iterable[dict]) -> list[dict]:
    seen: set[tuple] = set()
    result: list[dict] = []
    for item in issues:
        key = (item["rule"], item["line"], item["column"], item["title"])
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result[:MAX_ISSUES_PER_FILE]


def _limit_resources() -> None:  # pragma: no cover - OS level behaviour
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (10, 15))
        resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024, 1024 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024, 16 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    except (ValueError, OSError):
        pass


def run_tool(command: list[str], cwd: str | None = None, timeout: int = 15) -> tuple[int, str]:
    """Run a parse-only compiler/linter with hard limits. Never uses a shell."""
    if shutil.which(command[0]) is None:
        return 127, f"{command[0]}: not installed"
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            preexec_fn=_limit_resources if os.name == "posix" else None,
            env={**os.environ, "LC_ALL": "C.UTF-8", "LANG": "C.UTF-8"},
        )
        return completed.returncode, (completed.stdout + completed.stderr)[:20000]
    except subprocess.TimeoutExpired:
        return 124, f"{command[0]} timed out after {timeout}s"
    except OSError as exc:
        return 126, str(exc)


# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------
def analyze_python(path: str, code: str) -> list[dict]:
    issues: list[dict] = []
    try:
        tree = ast.parse(code, filename=path)
    except SyntaxError as exc:
        issues.append(issue(
            path, "python-syntax", "Python syntax error", "critical",
            exc.lineno or 1, exc.offset or 1,
            f"Python cannot parse this file: {exc.msg}.",
            "Fix the highlighted syntax and re-run the scanner. "
            "The corrected snippet should parse with `python -m py_compile`.",
        ))
        return issues

    lines = code.splitlines()
    assigned: set[str] = set()
    loaded: dict[str, tuple[int, int]] = {}
    imported: dict[str, tuple[int, int, int]] = {}
    used_names: set[str] = set()

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.function_depth = 0

        def visit_Name(self, node: ast.Name) -> None:
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                assigned.add(node.id)
            else:
                loaded.setdefault(node.id, (node.lineno, node.col_offset + 1))
                used_names.add(node.id)
            self.generic_visit(node)

        def visit_arg(self, node: ast.arg) -> None:
            assigned.add(node.arg)
            self.generic_visit(node)

        def visit_Import(self, node: ast.Import) -> None:
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                imported[name] = (node.lineno, node.col_offset + 1, alias.name)
                assigned.add(name)
                used_names.add(alias.name)
            self.generic_visit(node)

        def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
            for alias in node.names:
                if alias.name == "*":
                    continue
                name = alias.asname or alias.name
                imported[name] = (node.lineno, node.col_offset + 1, alias.name)
                assigned.add(name)
            self.generic_visit(node)

        def visit_Global(self, node: ast.Global) -> None:
            assigned.update(node.names)
            self.generic_visit(node)

        def visit_Nonlocal(self, node: ast.Nonlocal) -> None:
            assigned.update(node.names)
            self.generic_visit(node)

        def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
            if node.name:
                assigned.add(node.name)
            self.generic_visit(node)

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            assigned.add(node.name)
            self.function_depth += 1
            for default in node.args.defaults + [d for d in node.args.kw_defaults if d]:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    issues.append(issue(
                        path, "python-mutable-default", "Mutable default argument", "high",
                        default.lineno, default.col_offset + 1,
                        "A mutable default is created once and shared between calls, "
                        "so data can leak across invocations.",
                        "Use `None` as the default and create the list/dict inside the function.",
                    ))
            self.generic_visit(node)
            self.function_depth -= 1

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Call(self, node: ast.Call) -> None:
            name = ""
            if isinstance(node.func, ast.Name):
                name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                name = node.func.attr
            if name in {"eval", "exec"}:
                issues.append(issue(
                    path, "security-dynamic-exec", f"Dangerous use of {name}()", "critical",
                    node.lineno, node.col_offset + 1,
                    f"`{name}()` executes arbitrary strings and can turn user input into remote code execution.",
                    "Remove dynamic execution or use a safe parser such as `ast.literal_eval` or `json.loads`.",
                ))
            if name == "system":
                issues.append(issue(
                    path, "security-os-system", "Shell command execution", "critical",
                    node.lineno, node.col_offset + 1,
                    "`os.system` passes a string to the host shell, enabling command injection.",
                    "Use `subprocess.run([...], shell=False)` with a validated argument list.",
                ))
            if name in {"loads", "load"} and isinstance(node.func, ast.Attribute):
                if getattr(node.func.value, "id", "") == "pickle":
                    issues.append(issue(
                        path, "security-pickle", "Unsafe pickle deserialization", "critical",
                        node.lineno, node.col_offset + 1,
                        "Loading untrusted pickle data can execute arbitrary code.",
                        "Use JSON or another data-only format for untrusted input.",
                    ))
            shell_true = any(
                keyword.arg == "shell"
                and isinstance(keyword.value, ast.Constant)
                and keyword.value.value is True
                for keyword in node.keywords
            )
            subprocess_call = name in {"run", "call", "Popen", "check_call", "check_output", "getoutput", "getstatusoutput"}
            if shell_true and subprocess_call:
                issues.append(issue(
                    path, "security-shell-true", "subprocess called with shell=True", "critical",
                    node.lineno, node.col_offset + 1,
                    "shell=True interprets the command through a shell and enables command injection.",
                    "Pass an argument list and keep `shell=False`.",
                ))
            self.generic_visit(node)

        def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:  # type: ignore[override]
            if node.type is None and node.lineno:
                line_text = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
                fixed = code.replace(line_text, line_text.replace("except:", "except Exception:"), 1) if "except:" in line_text else None
                issues.append(issue(
                    path, "python-bare-except", "Bare except clause", "medium",
                    node.lineno, node.col_offset + 1,
                    "A bare `except:` catches KeyboardInterrupt and SystemExit, hiding real failures.",
                    "Catch the specific exception, or at minimum `Exception`.",
                    fixed, fixed is not None,
                ))
            if node.name:
                assigned.add(node.name)
            self.generic_visit(node)

    Visitor().visit(tree)

    for name, (line, column) in loaded.items():
        if name in assigned or name in PYTHON_BUILTINS:
            continue
        if name in {"self", "cls"}:
            continue
        issues.append(issue(
            path, "python-undefined-name", f"Possible undefined name '{name}'", "high",
            line, column,
            f"`{name}` is loaded but never assigned, imported or declared in this module. "
            "This usually raises `NameError` at runtime.",
            f"Import or define `{name}` before use, or correct the typo.",
        ))

    for name, (line, column, target) in imported.items():
        if name not in used_names and not target.startswith("_"):
            issues.append(issue(
                path, "python-unused-import", f"Unused import '{name}'", "low",
                line, column,
                f"`{name}` is imported but never referenced in this file.",
                "Remove the import, or use it. Keep side-effect imports intentionally.",
            ))

    for index, line in enumerate(lines, 1):
        if re.search(r"==\s*None|!=\s*None", line):
            fixed = re.sub(r"==\s*None", "is None", re.sub(r"!=\s*None", "is not None", code))
            issues.append(issue(
                path, "python-is-none", "Use `is None` instead of `== None`", "low",
                index, line.find("None") + 1,
                "Identity comparison is the correct way to test for `None`; equality can be overridden.",
                "Replace `== None` with `is None` and `!= None` with `is not None`.",
                fixed, True,
            ))
        if re.search(r"\bprint\s*\(", line) and "debug" in line.lower():
            issues.append(issue(
                path, "python-debug-print", "Debug print left in code", "low",
                index, line.find("print") + 1,
                "Debug printing can leak data and slows production paths.",
                "Use structured logging and remove the temporary print.",
            ))
    return issues


# ---------------------------------------------------------------------------
# JavaScript / TypeScript
# ---------------------------------------------------------------------------
def analyze_javascript(path: str, code: str, language_id: str) -> list[dict]:
    issues: list[dict] = []
    extension = ".mjs" if re.search(r"^\s*(import|export)\s", code, re.M) else ".cjs"
    with tempfile.TemporaryDirectory(prefix="cd-js-") as temp:
        target = Path(temp) / ("snippet" + extension)
        target.write_text(code)
        if language_id == "javascript":
            code_rc, output = run_tool(["node", "--check", str(target)])
            if code_rc not in (0, 127):
                line = 1
                column = 1
                match = re.search(r":(\d+)\n", output)
                if match:
                    line = int(match.group(1))
                message = output.strip().splitlines()[0] if output.strip() else "JavaScript syntax error"
                issues.append(issue(
                    path, "js-syntax", "JavaScript syntax error", "critical",
                    line, column,
                    f"Node's parser rejected this file: {message}",
                    "Correct the syntax shown by the parser, then scan again.",
                ))
    issues.extend(_js_patterns(path, code))
    return issues


def _js_patterns(path: str, code: str) -> list[dict]:
    issues: list[dict] = []
    lines = code.splitlines()
    has_clear_interval = "clearInterval" in code
    for index, line in enumerate(lines, 1):
        stripped = line.strip()
        if re.search(r"(?<![=!<>])(==|!=)(?!=)", line) and not stripped.startswith("//"):
            issues.append(issue(
                path, "js-loose-equality", "Loose equality comparison", "low",
                index, line.find("==") + 1 if "==" in line else 1,
                "`==` performs type coercion and can produce surprising matches.",
                "Use strict equality (`===` / `!==`).",
            ))
        if re.search(r"\bvar\s+[A-Za-z_$]", line):
            issues.append(issue(
                path, "js-var", "`var` declaration", "low",
                index, line.find("var") + 1,
                "`var` is function-scoped and hoisted, which makes bugs harder to see.",
                "Use `let` or `const` in modern JavaScript.",
            ))
        if re.search(r"\beval\s*\(", line):
            issues.append(issue(
                path, "security-dynamic-exec", "Dangerous use of eval()", "critical",
                index, line.find("eval") + 1,
                "Evaluating strings as code enables injection and defeats CSP.",
                "Parse data with JSON or a real parser instead of evaluating it.",
            ))
        if re.search(r"\.innerHTML\s*=", line):
            issues.append(issue(
                path, "security-innerhtml", "Unsanitized innerHTML assignment", "high",
                index, line.find("innerHTML") + 1,
                "Writing untrusted strings with innerHTML enables cross-site scripting.",
                "Use textContent, or sanitize with a maintained library such as DOMPurify.",
            ))
        if re.search(r"document\.write\s*\(", line):
            issues.append(issue(
                path, "security-document-write", "document.write() usage", "high",
                index, line.find("document.write") + 1,
                "document.write can inject markup and break the document lifecycle.",
                "Build DOM nodes or render through your framework.",
            ))
        if re.search(r"\bsetInterval\s*\(", line) and not has_clear_interval:
            issues.append(issue(
                path, "js-leaking-interval", "Interval never cleared", "medium",
                index, line.find("setInterval") + 1,
                "A timer without clearInterval keeps running after the component is gone, leaking memory.",
                "Store the id and call clearInterval in cleanup/unmount.",
            ))
        if re.search(r"catch\s*\([^)]*\)\s*\{\s*\}", line):
            issues.append(issue(
                path, "js-empty-catch", "Empty catch block", "medium",
                index, line.find("catch") + 1,
                "Swallowing errors silently hides failures and makes debugging impossible.",
                "Log the error or handle/rethrow it explicitly.",
            ))
        if re.search(r"\bdebugger\s*;", line):
            issues.append(issue(
                path, "js-debugger", "`debugger` statement left in code", "low",
                index, line.find("debugger") + 1,
                "Execution pauses when devtools are open, which can freeze production sessions.",
                "Remove the debugger before shipping.",
            ))
    if "package.json" in path and re.search(r'"debug"\s*:', code):
        pass
    return issues


# ---------------------------------------------------------------------------
# C / C++
# ---------------------------------------------------------------------------
def analyze_c_family(path: str, code: str, language_id: str) -> list[dict]:
    issues: list[dict] = []
    extension = ".cpp" if language_id == "cpp" else ".c"
    compiler = "g++" if language_id == "cpp" else "gcc"
    with tempfile.TemporaryDirectory(prefix="cd-c-") as temp:
        target = Path(temp) / ("snippet" + extension)
        target.write_text(code)
        standard = "-std=c++17" if language_id == "cpp" else "-std=c11"
        rc, output = run_tool([compiler, "-fsyntax-only", standard, str(target)])
        if rc not in (0, 127):
            for match in re.finditer(rf"{re.escape(str(target))}:(\d+):(\d+):\s+(error|warning):\s+(.+)", output):
                line, column, kind, message = match.groups()
                issues.append(issue(
                    path, f"c-{kind}", f"C/C++ {kind}: {message[:90]}", "high" if kind == "error" else "medium",
                    int(line), int(column),
                    f"The compiler reports: {message}",
                    "Fix the reported declaration or type error and recompile.",
                ))
            if not issues:
                issues.append(issue(
                    path, "c-compiler", "Compiler rejected the source", "high", 1, 1,
                    output.strip()[:1200] or "The compiler returned a non-zero exit code.",
                    "Review the compiler output and correct the C/C++ source.",
                ))
    lines = code.splitlines()
    for index, line in enumerate(lines, 1):
        if re.search(r"\bstrcpy\s*\(|\bstrcat\s*\(|\bsprintf\s*\(|\bgets\s*\(", line):
            issues.append(issue(
                path, "c-unsafe-string", "Unsafe C string function", "high",
                index, max(1, line.find("(")),
                "Unbounded string functions can write past the destination buffer.",
                "Use bounded alternatives such as snprintf, strlcpy or std::string.",
            ))
        if re.search(r"\bmalloc\s*\([^)]*\)", line) and "free" not in code:
            issues.append(issue(
                path, "c-memory-leak", "Allocated memory may never be freed", "medium",
                index, line.find("malloc") + 1,
                "No matching free() was found in this file, which can leak memory.",
                "Free the allocation on every path, or use a smart pointer (C++).",
            ))
    return issues


# ---------------------------------------------------------------------------
# Web
# ---------------------------------------------------------------------------
class _HTMLAudit(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, int]] = []
        self.errors: list[tuple[str, int, int, str]] = []
        self.images = 0
        self.images_without_alt = 0
        self.inline_handlers = 0
        self.deprecated: list[tuple[str, int]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        line, column = self.getpos()
        attributes = dict(attrs)
        if tag == "img":
            self.images += 1
            if "alt" not in attributes:
                self.images_without_alt += 1
        if any(name.startswith("on") for name, _ in attrs):
            self.inline_handlers += 1
        if tag in DEPRECATED_HTML:
            self.deprecated.append((tag, line))
        if tag not in VOID_TAGS:
            self.stack.append((tag, line))

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_TAGS:
            return
        _line, column = self.getpos()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                unclosed = self.stack[index + 1:]
                for _unclosed_tag, unclosed_line in unclosed:
                    self.errors.append(("unclosed", unclosed_line, 1, _unclosed_tag))
                del self.stack[index:]
                return
        self.errors.append(("stray-close", self.getpos()[0], column + 1, tag))


def analyze_html(path: str, code: str) -> list[dict]:
    issues: list[dict] = []
    parser = _HTMLAudit()
    try:
        parser.feed(code)
    except Exception as exc:  # HTMLParser is forgiving but guard anyway
        issues.append(issue(path, "html-parse", "HTML parser error", "high", 1, 1, str(exc), "Fix the markup and re-scan."))
        return issues
    for kind, line, column, tag in parser.errors:
        title = f"Unclosed <{tag}> tag" if kind == "unclosed" else f"Unexpected closing </{tag}>"
        issues.append(issue(
            path, "html-unbalanced-tag", title, "medium", line, column,
            "The tag structure is unbalanced, so browsers may repair the DOM in surprising ways.",
            f"Close <{tag}> in the correct order, or remove the extra closing tag.",
        ))
    for tag, line in parser.stack:
        issues.append(issue(
            path, "html-unclosed-root", f"Unclosed <{tag}> tag", "medium", line, 1,
            f"<{tag}> is opened but never closed.",
            f"Add the matching </{tag}> tag.",
        ))
    if parser.images_without_alt:
        issues.append(issue(
            path, "html-img-alt", "Image missing alt text", "low", 1, 1,
            f"{parser.images_without_alt} image(s) have no alt attribute, which breaks accessibility.",
            "Add meaningful alt text, or alt=\"\" for decorative images.",
        ))
    if parser.inline_handlers:
        issues.append(issue(
            path, "html-inline-handler", "Inline event handler attribute", "medium", 1, 1,
            f"{parser.inline_handlers} inline event handler(s) make CSP hardening and testing harder.",
            "Attach listeners with addEventListener instead of onclick/onload attributes.",
        ))
    for tag, line in parser.deprecated:
        issues.append(issue(
            path, "html-deprecated-tag", f"Deprecated <{tag}> tag", "low", line, 1,
            f"<{tag}> is obsolete and may be removed by browsers.",
            "Replace it with CSS or semantic HTML.",
        ))
    if "<html" in code.lower() and not re.search(r"<html[^>]*\blang\s*=", code, re.I):
        issues.append(issue(
            path, "html-lang", "Missing lang attribute on <html>", "low", 1, 1,
            "Screen readers and search engines need the page language.",
            "Add lang=\"en\" (or the correct language) to the <html> element.",
        ))
    if re.search(r"<meta[^>]+name=[\"']viewport", code, re.I) is None and "<head" in code.lower():
        issues.append(issue(
            path, "html-viewport", "Missing responsive viewport meta tag", "low", 1, 1,
            "Without a viewport tag, mobile browsers render a desktop-width page and zoom out.",
            "Add <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">.",
        ))
    return issues


def analyze_css(path: str, code: str) -> list[dict]:
    issues: list[dict] = []
    depth = 0
    for index, line in enumerate(code.splitlines(), 1):
        depth += line.count("{") - line.count("}")
        if depth < 0:
            issues.append(issue(path, "css-brace", "Unexpected closing brace", "high", index, line.find("}") + 1,
                                "A closing brace appears without a matching opening brace.", "Remove the extra brace."))
            depth = 0
        if "!important" in line:
            issues.append(issue(path, "css-important", "`!important` overrides cascade", "low", index, line.find("!important") + 1,
                                "Overusing !important makes styles fragile and difficult to override.", "Increase selector specificity instead."))
        if re.search(r"expression\s*\(", line):
            issues.append(issue(path, "security-css-expression", "CSS expression() is executable", "critical", index, line.find("expression") + 1,
                                "Legacy CSS expressions execute JavaScript and are a security risk.", "Remove expression() and use normal CSS."))
    if depth > 0:
        issues.append(issue(path, "css-brace", "Unclosed CSS block", "high", len(code.splitlines()) or 1, 1,
                            f"{depth} opening brace(s) are not closed.", "Close every rule block."))
    return issues


def analyze_sql(path: str, code: str) -> list[dict]:
    issues: list[dict] = []
    for index, line in enumerate(code.splitlines(), 1):
        upper = line.upper()
        if re.search(r"\b(UPDATE|DELETE)\b", upper) and " WHERE " not in upper:
            issues.append(issue(path, "sql-missing-where", "UPDATE/DELETE without WHERE", "critical", index, 1,
                                "This statement affects every row in the table.", "Add a precise WHERE clause or wrap it in a transaction."))
        if re.search(r"\bSELECT\s+\*", upper):
            issues.append(issue(path, "sql-select-star", "SELECT * used", "low", index, 1,
                                "Selecting every column wastes bandwidth and breaks when schemas change.", "List only the columns you need."))
        if re.search(r"\bDROP\s+(TABLE|DATABASE)\b", upper) and "IF EXISTS" not in upper:
            issues.append(issue(path, "sql-drop", "Unsafe DROP statement", "high", index, 1,
                                "Dropping without IF EXISTS makes migrations fail on fresh databases.", "Use DROP ... IF EXISTS and review backups."))
        if re.search(r"['\"]\s*\+\s*\w+", line) and re.search(r"\b(SELECT|WHERE|INSERT|UPDATE)\b", upper):
            issues.append(issue(path, "security-sql-concat", "Possible SQL string concatenation", "critical", index, 1,
                                "Concatenating input into SQL enables injection.", "Use parameterized queries or an ORM."))
    return issues


# ---------------------------------------------------------------------------
# Data / config
# ---------------------------------------------------------------------------
def analyze_json(path: str, code: str) -> list[dict]:
    try:
        parsed = json.loads(code)
    except json.JSONDecodeError as exc:
        return [issue(path, "json-invalid", "Invalid JSON", "critical", exc.lineno, exc.colno,
                      f"JSON parsing failed: {exc.msg}.", "Remove the trailing comma/quote error or validate with a JSON formatter.")]
    fixed = json.dumps(parsed, indent=2, ensure_ascii=False) + "\n"
    if code.strip() and fixed.strip() != code.strip():
        return [issue(path, "json-format", "JSON is not consistently formatted", "low", 1, 1,
                      "Valid JSON, but indentation is inconsistent, which creates noisy diffs.",
                      "Format with 2-space indentation.", fixed, True)]
    return []


def analyze_yaml(path: str, code: str) -> list[dict]:
    try:
        parsed = yaml.safe_load(code)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        return [issue(path, "yaml-invalid", "Invalid YAML", "critical",
                      (mark.line + 1) if mark else 1, (mark.column + 1) if mark else 1,
                      f"YAML parsing failed: {exc}", "Fix indentation, quoting or anchors and re-scan.")]
    fixed = yaml.safe_dump(parsed, sort_keys=False, allow_unicode=True)
    if code.strip() and fixed.strip() != code.strip():
        return [issue(path, "yaml-format", "YAML is not consistently formatted", "low", 1, 1,
                      "Valid YAML, but formatting differs from canonical style.", "Apply canonical formatting.", fixed, True)]
    return []


def analyze_xml(path: str, code: str) -> list[dict]:
    try:
        ET.fromstring(code)
    except ET.ParseError as exc:
        line, column = getattr(exc, "position", (1, 0))
        return [issue(path, "xml-invalid", "Invalid XML", "critical", line, column + 1,
                      f"XML parsing failed: {exc}", "Close every element and escape special characters.")]
    return []


def analyze_toml(path: str, code: str) -> list[dict]:
    try:
        tomllib.loads(code)
    except tomllib.TOMLDecodeError as exc:
        match = re.search(r"line (\d+)", str(exc))
        return [issue(path, "toml-invalid", "Invalid TOML", "critical", int(match.group(1)) if match else 1, 1,
                      f"TOML parsing failed: {exc}", "Correct the key/value syntax and re-scan.")]
    return []


def analyze_csv(path: str, code: str) -> list[dict]:
    try:
        rows = list(csv.reader(io.StringIO(code)))
    except csv.Error as exc:
        return [issue(path, "csv-invalid", "Invalid CSV", "high", 1, 1, str(exc), "Escape delimiters correctly.")]
    issues: list[dict] = []
    if rows:
        width = len(rows[0])
        for index, row in enumerate(rows[1:], 2):
            if len(row) != width:
                issues.append(issue(path, "csv-columns", "Inconsistent column count", "medium", index, 1,
                                    f"Expected {width} columns but found {len(row)}.", "Quote fields containing the delimiter."))
    return issues


def analyze_ini(path: str, code: str) -> list[dict]:
    parser = configparser.ConfigParser()
    try:
        parser.read_string(code)
    except configparser.Error as exc:
        return [issue(path, "ini-invalid", "Invalid INI/config", "high", 1, 1, str(exc), "Fix section headers and key=value lines.")]
    return []


def analyze_markdown(path: str, code: str) -> list[dict]:
    issues: list[dict] = []
    for index, line in enumerate(code.splitlines(), 1):
        if line.count("```") % 2 == 1:
            issues.append(issue(path, "md-fence", "Unclosed code fence", "low", index, 1,
                                "A fenced code block is opened but never closed.", "Add the closing ``` line."))
        match = re.match(r"^\s*\[([^\]]+)\]\(([^)]+)\)", line)
        if match and match.group(2).strip() in ("", "#"):
            issues.append(issue(path, "md-link", "Empty link target", "low", index, match.start() + 1,
                                "The link has no destination.", "Provide a valid URL or remove the link."))
    return issues


def analyze_text(path: str, code: str) -> list[dict]:
    return []


# ---------------------------------------------------------------------------
# Cross-language security rules
# ---------------------------------------------------------------------------
SECRET_PATTERNS = [
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key"),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"), "GitHub token"),
    ("openai-key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"), "OpenAI-style API key"),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "Slack token"),
    ("private-key", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"), "Private key"),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "JWT token"),
]
ASSIGNMENT_SECRET = re.compile(
    r"(?i)\b(api[_-]?key|secret|password|passwd|token)\b\s*[:=]\s*['\"]([^'\"]{8,})['\"]"
)
PLACEHOLDER = re.compile(r"(?i)(your|example|sample|dummy|placeholder|changeme|xxx|\$\{|<[^>]+>|process\.env|os\.environ)")


def analyze_secrets(path: str, code: str) -> list[dict]:
    issues: list[dict] = []
    for index, line in enumerate(code.splitlines(), 1):
        for rule, pattern, label in SECRET_PATTERNS:
            if pattern.search(line):
                issues.append(issue(path, f"security-secret-{rule}", f"Hardcoded {label}", "critical", index, 1,
                                    "A credential-like value is committed in source, where anyone with repository access can read it.",
                                    "Revoke the secret, move it to environment variables or a secret manager, and rotate it."))
        match = ASSIGNMENT_SECRET.search(line)
        if match and not PLACEHOLDER.search(match.group(2)) and not line.strip().startswith(("#", "//")):
            issues.append(issue(path, "security-hardcoded-credential", "Hardcoded credential", "high", index, match.start() + 1,
                                f"The value assigned to `{match.group(1)}` looks like a real credential.",
                                "Load secrets from environment variables or a vault; never commit them."))
    return issues


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------
LANGUAGE_ANALYZERS = {
    "python": analyze_python,
    "javascript": analyze_javascript,
    "typescript": analyze_javascript,
    "c": analyze_c_family,
    "cpp": analyze_c_family,
    "html": analyze_html,
    "vue": analyze_html,
    "svelte": analyze_html,
    "css": analyze_css,
    "scss": analyze_css,
    "less": analyze_css,
    "sql": analyze_sql,
    "json": analyze_json,
    "yaml": analyze_yaml,
    "xml": analyze_xml,
    "toml": analyze_toml,
    "csv": analyze_csv,
    "ini": analyze_ini,
    "markdown": analyze_markdown,
}


def analyze_file(path: str, code: str) -> list[dict]:
    language = detect_language(path, code)
    issues: list[dict] = []
    analyzer = LANGUAGE_ANALYZERS.get(language.id)
    if analyzer:
        if language.id in ("javascript", "typescript"):
            issues.extend(analyzer(path, code, language.id))  # type: ignore[call-arg]
        elif language.id in ("c", "cpp"):
            issues.extend(analyzer(path, code, language.id))  # type: ignore[call-arg]
        else:
            issues.extend(analyzer(path, code))  # type: ignore[operator]
    if language.mode not in ("text",):
        issues.extend(analyze_secrets(path, code))
    return sorted(_dedupe(issues), key=lambda item: (item["line"], item["column"], item["rule"]))


def analyze_project(files: Iterable[tuple[str, str]]) -> dict:
    issues: list[dict] = []
    scanned = 0
    skipped = 0
    for path, code in files:
        if "\x00" in code[:1024]:
            skipped += 1
            continue
        scanned += 1
        issues.extend(analyze_file(path, code))
    counts = Counter(item["severity"] for item in issues)
    return {
        "issues": issues,
        "scanned": scanned,
        "skipped": skipped,
        "counts": {severity: counts.get(severity, 0) for severity in SEVERITIES},
        "total": len(issues),
    }


def build_diff(original: str, corrected: str, filename: str = "file") -> str:
    return "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            corrected.splitlines(keepends=True),
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
        )
    )


def apply_deterministic_fix(rule: str, code: str) -> tuple[str, str]:
    """Apply one safe, deterministic fix. Raises ValueError when impossible."""
    if rule == "json-format":
        return json.dumps(json.loads(code), indent=2, ensure_ascii=False) + "\n", "Reformatted JSON with 2-space indentation."
    if rule == "yaml-format":
        return yaml.safe_dump(yaml.safe_load(code), sort_keys=False, allow_unicode=True), "Reformatted YAML canonically."
    if rule == "python-is-none":
        fixed = re.sub(r"==\s*None", "is None", code)
        fixed = re.sub(r"!=\s*None", "is not None", fixed)
        return fixed, "Replaced None equality with identity comparison."
    if rule == "python-bare-except":
        return re.sub(r"^(\s*)except\s*:", r"\1except Exception:", code, flags=re.M), "Changed bare except to `except Exception`."
    raise ValueError(f"Rule '{rule}' has no deterministic fixer")


def verify_fix(path: str, fixed_code: str, rule: str) -> dict:
    """Re-analyze a proposed file and report whether the rule disappeared."""
    remaining = analyze_file(path, fixed_code)
    syntax_rules = {
        "python-syntax", "js-syntax", "c-error", "json-invalid", "yaml-invalid",
        "xml-invalid", "toml-invalid", "html-unbalanced-tag", "css-brace",
    }
    rule_still_present = any(item["rule"] == rule for item in remaining)
    blocking = [item for item in remaining if item["rule"] in syntax_rules or item["severity"] == "critical"]
    return {
        "verified": not rule_still_present and not blocking,
        "rule_resolved": not rule_still_present,
        "remaining_issues": len(remaining),
        "blocking_issues": blocking[:20],
    }


def file_payloads(project_id: str, max_bytes: int = 400_000) -> list[tuple[str, str]]:
    """Read every text file of a project for scanning (bounded size)."""
    from .. import storage

    payloads: list[tuple[str, str]] = []
    for relative, full in storage.iter_project_files(project_id):
        try:
            if full.stat().st_size > max_bytes:
                continue
            data = full.read_bytes()
        except OSError:
            continue
        if b"\x00" in data[:1024]:
            continue
        payloads.append((relative, data.decode("utf-8", "replace")))
    return payloads
