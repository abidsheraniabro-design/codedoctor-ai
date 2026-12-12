"""Universal language detection driven by file extension plus light content
heuristics. This is intentionally data-driven so new languages are one line."""
from __future__ import annotations

from dataclasses import dataclass, asdict
import re


@dataclass(frozen=True)
class Language:
    id: str
    name: str
    mode: str  # code | markup | data | style | docs | config | text


_EXTENSIONS: dict[str, Language] = {}


def _register(ids: str, name: str, mode: str, extensions: list[str]) -> None:
    language = Language(ids, name, mode)
    for ext in extensions:
        _EXTENSIONS[ext.lower().lstrip(".")] = language


_register("c", "C", "code", ["c", "h"])
_register("cpp", "C++", "code", ["cpp", "cc", "cxx", "hpp", "hh", "hxx"])
_register("csharp", "C#", "code", ["cs", "csx"])
_register("python", "Python", "code", ["py", "pyw", "pyi"])
_register("java", "Java", "code", ["java"])
_register("javascript", "JavaScript", "code", ["js", "mjs", "cjs", "jsx"])
_register("typescript", "TypeScript", "code", ["ts", "mts", "cts", "tsx"])
_register("php", "PHP", "code", ["php", "phtml", "php3", "php4", "php5"])
_register("dart", "Dart", "code", ["dart"])
_register("kotlin", "Kotlin", "code", ["kt", "kts"])
_register("swift", "Swift", "code", ["swift"])
_register("go", "Go", "code", ["go"])
_register("rust", "Rust", "code", ["rs"])
_register("ruby", "Ruby", "code", ["rb", "rake", "gemspec"])
_register("sql", "SQL", "code", ["sql", "psql", "mysql"])
_register("shell", "Shell", "code", ["sh", "bash", "zsh", "fish"])
_register("lua", "Lua", "code", ["lua"])
_register("r", "R", "code", ["r", "rmd"])
_register("scala", "Scala", "code", ["scala", "sc"])
_register("perl", "Perl", "code", ["pl", "pm"])
_register("objectivec", "Objective-C", "code", ["m", "mm"])
_register("html", "HTML", "markup", ["html", "htm", "xhtml"])
_register("vue", "Vue", "markup", ["vue"])
_register("svelte", "Svelte", "markup", ["svelte"])
_register("xml", "XML", "markup", ["xml", "xsd", "xsl", "xslt", "svg", "plist"])
_register("css", "CSS", "style", ["css"])
_register("scss", "SCSS", "style", ["scss", "sass"])
_register("less", "Less", "style", ["less"])
_register("json", "JSON", "data", ["json", "jsonc", "geojson", "webmanifest"])
_register("yaml", "YAML", "data", ["yaml", "yml"])
_register("toml", "TOML", "data", ["toml"])
_register("markdown", "Markdown", "docs", ["md", "markdown", "mdx"])
_register("csv", "CSV", "data", ["csv", "tsv"])
_register("ini", "INI", "config", ["ini", "cfg", "conf", "properties"])
_register("envexample", "Environment", "config", ["env", "example"])
_register("dockerfile", "Dockerfile", "config", ["dockerfile"])
_register("gradle", "Gradle", "config", ["gradle"])
_register("text", "Plain text", "text", ["txt", "log", "md5", "sha256"])
_register("gitignore", "Git ignore", "config", ["gitignore"])
_register("makefile", "Makefile", "config", ["mk", "mak"])

SPECIAL_NAMES = {
    "dockerfile": Language("dockerfile", "Dockerfile", "config"),
    "makefile": Language("makefile", "Makefile", "config"),
    "gemfile": Language("ruby", "Ruby", "code"),
    "rakefile": Language("ruby", "Ruby", "code"),
    "podfile": Language("ruby", "Ruby", "code"),
    "gradlew": Language("shell", "Shell", "code"),
    "package.json": Language("json", "JSON", "data"),
    "tsconfig.json": Language("json", "JSON", "data"),
    "androidmanifest.xml": Language("xml", "XML", "markup"),
    ".gitignore": Language("gitignore", "Git ignore", "config"),
}


def _filename(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1].lower()


def language_for_path(path: str) -> Language:
    name = _filename(path)
    if name in SPECIAL_NAMES:
        return SPECIAL_NAMES[name]
    if "." not in name:
        return SPECIAL_NAMES.get(name, Language("text", "Plain text", "text"))
    ext = name.rsplit(".", 1)[-1]
    return _EXTENSIONS.get(ext, Language("text", "Plain text", "text"))


def detect_language(path: str, content: str = "") -> Language:
    """Return the best language guess. Content heuristics only fill gaps."""
    detected = language_for_path(path)
    if detected.id != "text" or not content.strip():
        return detected

    head = content[:2000]
    lowered = head.lower()
    if lowered.startswith("#!"):
        first = lowered.splitlines()[0]
        if "python" in first:
            return Language("python", "Python", "code")
        if "node" in first:
            return Language("javascript", "JavaScript", "code")
        if "bash" in first or "sh" in first:
            return Language("shell", "Shell", "code")
        if "ruby" in first:
            return Language("ruby", "Ruby", "code")
    if lowered.lstrip().startswith("<?php"):
        return Language("php", "PHP", "code")
    if re.match(r"^\s*<(!doctype html|html[\s>])", lowered):
        return Language("html", "HTML", "markup")
    if re.match(r"^\s*<!doctype svg|^\s*<svg", lowered):
        return Language("xml", "XML", "markup")
    if head.lstrip().startswith("{") or head.lstrip().startswith("["):
        return Language("json", "JSON", "data")
    if re.match(r"^\s*(def|class|import|from)\s+\w", head) and ":\n" in head:
        return Language("python", "Python", "code")
    if re.search(r"\b(interface|type|enum)\s+\w+", head) and re.search(r":\s*(string|number|boolean)\b", head):
        return Language("typescript", "TypeScript", "code")
    if re.search(r"\b(function|const|let|var|=>)\b", head) and ";" in head:
        return Language("javascript", "JavaScript", "code")
    if re.search(r"\bpublic\s+(class|interface)\b", head):
        return Language("java", "Java", "code")
    if re.search(r"\b(fn|let|mut|impl|use)\b", head) and "::" in head:
        return Language("rust", "Rust", "code")
    if re.search(r"^\s*package\s+main\b", head, re.M) and "func " in head:
        return Language("go", "Go", "code")
    if head.count(";") > 3 and re.search(r"\b(SELECT|INSERT|UPDATE|DELETE)\b", head, re.I):
        return Language("sql", "SQL", "code")
    return detected


def language_info() -> list[dict]:
    seen: dict[str, Language] = {}
    for language in list(_EXTENSIONS.values()) + list(SPECIAL_NAMES.values()):
        seen.setdefault(language.id, language)
    return [asdict(language) for language in sorted(seen.values(), key=lambda item: item.name)]


def extension_for(language_id: str) -> str:
    mapping = {
        "python": "py", "javascript": "js", "typescript": "ts", "java": "java",
        "kotlin": "kt", "dart": "dart", "c": "c", "cpp": "cpp", "csharp": "cs",
        "go": "go", "rust": "rs", "ruby": "rb", "php": "php", "swift": "swift",
        "sql": "sql", "html": "html", "css": "css", "scss": "scss",
        "json": "json", "yaml": "yaml", "xml": "xml", "toml": "toml",
        "markdown": "md", "csv": "csv", "ini": "ini", "text": "txt",
        "vue": "vue", "svelte": "svelte", "shell": "sh",
    }
    return mapping.get(language_id, "txt")
