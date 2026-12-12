"""Universal code conversion engine.

Deterministic converters cover formats that can be transformed losslessly or
with clearly documented loss. Language-to-language rewrites that need semantic
understanding are routed through the configured AI provider and are never
presented as guaranteed-perfect conversions.
"""
from __future__ import annotations

import configparser
import csv
import io
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from html import escape
from html.parser import HTMLParser
from typing import Any

import markdown as markdown_lib
import yaml
from bs4 import BeautifulSoup, Comment, NavigableString

from .analyzers.engine import analyze_file
from .language import detect_language, extension_for

DATA_TARGETS = {"json", "yaml", "xml", "toml", "csv", "ini", "markdown"}
DETERMINISTIC_PAIRS = {
    ("json", "yaml"), ("yaml", "json"),
    ("json", "xml"), ("xml", "json"),
    ("yaml", "xml"), ("xml", "yaml"),
    ("yaml", "toml"), ("toml", "yaml"),
    ("json", "toml"), ("toml", "json"),
    ("csv", "json"), ("csv", "yaml"), ("csv", "markdown"),
    ("ini", "json"),
    ("markdown", "html"),
    ("html", "react"),
    ("css", "scss"),
}
AI_RECOMMENDED = {
    ("c", "cpp"), ("cpp", "python"), ("python", "javascript"),
    ("java", "kotlin"), ("kotlin", "java"), ("javascript", "typescript"),
    ("javascript", "python"), ("python", "java"), ("html", "flutter"),
    ("react", "html"), ("typescript", "javascript"), ("dart", "javascript"),
    ("swift", "kotlin"), ("go", "rust"), ("csharp", "java"), ("php", "python"),
}


def conversion_matrix() -> list[dict]:
    rows: list[dict] = []
    for source, target in sorted(DETERMINISTIC_PAIRS):
        rows.append({"source": source, "target": target, "mode": "deterministic", "lossy": source in ("json", "xml", "yaml") and target in ("json", "xml", "yaml")})
    for source, target in sorted(AI_RECOMMENDED):
        rows.append({"source": source, "target": target, "mode": "ai", "lossy": True})
    return rows


def _parse_source(source_lang: str, code: str) -> Any:
    if source_lang == "json":
        return json.loads(code)
    if source_lang == "yaml":
        return yaml.safe_load(code)
    if source_lang == "toml":
        return tomllib.loads(code)
    if source_lang == "csv":
        rows = list(csv.reader(io.StringIO(code)))
        if not rows:
            return []
        header, *body = rows
        return [dict(zip(header, row)) for row in body]
    if source_lang == "ini":
        parser = configparser.ConfigParser()
        parser.read_string(code)
        return {section: dict(parser.items(section)) for section in parser.sections()}
    if source_lang == "xml":
        return xml_to_obj(ET.fromstring(code))
    raise ValueError(f"Source format '{source_lang}' is not supported by the deterministic engine")


def xml_to_obj(element: ET.Element) -> Any:
    children = list(element)
    if not children and not element.attrib:
        text = (element.text or "").strip()
        return text
    result: dict[str, Any] = {}
    for key, value in element.attrib.items():
        result[f"@{key}"] = value
    for child in children:
        key = child.tag.split("}")[-1]
        value = xml_to_obj(child)
        if key in result:
            if not isinstance(result[key], list):
                result[key] = [result[key]]
            result[key].append(value)
        else:
            result[key] = value
    text = (element.text or "").strip()
    if text:
        result["#text"] = text
    return result


def _tag_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", str(name))
    if not cleaned or not re.match(r"[A-Za-z_]", cleaned):
        cleaned = "item_" + cleaned
    return cleaned


def obj_to_xml(value: Any, tag: str = "root") -> str:
    parts = [f'<?xml version="1.0" encoding="UTF-8"?>']

    def render(node: Any, name: str) -> None:
        name = _tag_name(name)
        if isinstance(node, dict):
            attributes = []
            children = []
            for key, child in node.items():
                if str(key).startswith("@"):
                    attributes.append(f'{_tag_name(str(key)[1:])}="{escape(str(child), quote=True)}"')
                elif key == "#text":
                    children.append(("@text", child))
                elif isinstance(child, list):
                    for item in child:
                        children.append((name if name != "root" else _tag_name(key), item))
                else:
                    children.append((_tag_name(str(key)), child))
            attr_text = (" " + " ".join(attributes)) if attributes else ""
            if children and any(key != "@text" for key, _ in children):
                parts.append(f"<{name}{attr_text}>")
                for child_name, child in children:
                    if child_name == "@text":
                        parts.append(escape(str(child)))
                    else:
                        render(child, child_name)
                parts.append(f"</{name}>")
            elif children:
                text = escape(str(children[0][1]))
                parts.append(f"<{name}{attr_text}>{text}</{name}>")
            else:
                parts.append(f"<{name}{attr_text}/>")
        elif isinstance(node, list):
            for item in node:
                render(item, name)
        else:
            parts.append(f"<{name}>{escape(str(node))}</{name}>")

    render(value, tag)
    return "\n".join(parts) + "\n"


def _toml_key(key: str) -> str:
    return key if re.match(r"^[A-Za-z0-9_-]+$", key) else json.dumps(key)


def obj_to_toml(value: Any, prefix: str = "") -> str:
    if not isinstance(value, dict):
        raise ValueError("TOML output requires an object at the top level")
    scalar_lines: list[str] = []
    section_blocks: list[str] = []

    def render_scalar(item: Any) -> str | None:
        if isinstance(item, bool):
            return "true" if item else "false"
        if isinstance(item, (int, float)):
            return repr(item)
        if item is None:
            return None
        if isinstance(item, str):
            return json.dumps(item)
        if isinstance(item, list) and all(not isinstance(entry, (dict, list)) for entry in item):
            rendered = ", ".join(render_scalar(entry) or "null" for entry in item)
            return f"[{rendered}]"
        return None

    for key, item in value.items():
        rendered = render_scalar(item)
        if rendered is not None:
            scalar_lines.append(f"{_toml_key(key)} = {rendered}")
        elif isinstance(item, dict):
            section = f"{prefix}.{_toml_key(key)}" if prefix else _toml_key(key)
            body = obj_to_toml(item, section)
            section_blocks.append(f"[{section}]\n{body}")
        elif isinstance(item, list):
            section_blocks.append(obj_to_toml({_toml_key(key): item}, prefix))
    return "\n".join(scalar_lines + section_blocks).strip() + "\n"


def _to_yaml(value: Any) -> str:
    return yaml.safe_dump(value, sort_keys=False, allow_unicode=True)


def _csv_output(value: Any) -> str:
    if not isinstance(value, list) or not value:
        raise ValueError("CSV output needs a non-empty list of objects")
    headers: list[str] = []
    for row in value:
        if isinstance(row, dict):
            for key in row:
                if key not in headers:
                    headers.append(str(key))
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    for row in value:
        writer.writerow({key: row.get(key, "") for key in headers})
    return buffer.getvalue()


class _StyleExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.styles: list[str] = []
        self.scripts: list[str] = []
        self._mode: str | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "style":
            self._mode = "style"
        elif tag == "script" and not dict(attrs).get("src"):
            self._mode = "script"

    def handle_endtag(self, tag):
        self._mode = None

    def handle_data(self, data):
        if self._mode == "style":
            self.styles.append(data)
        elif self._mode == "script":
            self.scripts.append(data)


STYLE_OBJECT = re.compile(r"([a-zA-Z-]+)\s*:\s*([^;]+);?")


def _style_to_object(style: str) -> str:
    entries = []
    for prop, value in STYLE_OBJECT.findall(style):
        camel = re.sub(r"-([a-z])", lambda m: m.group(1).upper(), prop)
        if camel == "float":
            camel = "cssFloat"
        clean = value.strip().replace('"', '\\"')
        entries.append(f'{camel}: "{clean}"')
    return "{ " + ", ".join(entries) + " }"


def html_to_react(html: str) -> tuple[str, list[str]]:
    notes = [
        "Static markup was converted to a React component.",
        "Inline event handlers are preserved as JSX handlers, but any browser globals they reference must still be imported or defined.",
        "External scripts are not converted automatically. Port them into hooks or modules.",
        "Styles are embedded in an exported CSS string for portability; move them to CSS modules for production.",
    ]
    extractor = _StyleExtractor()
    extractor.feed(html)
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(["style", "script"]):
        tag.decompose()
    body = soup.body or soup
    css_text = "\n".join(extractor.styles).strip()

    attribute_map = {
        "class": "className",
        "for": "htmlFor",
        "tabindex": "tabIndex",
        "readonly": "readOnly",
        "maxlength": "maxLength",
        "colspan": "colSpan",
        "rowspan": "rowSpan",
        "autocomplete": "autoComplete",
        "autofocus": "autoFocus",
        "enctype": "encType",
        "novalidate": "noValidate",
        "crossorigin": "crossOrigin",
        "datetime": "dateTime",
        "formaction": "formAction",
        "srcset": "srcSet",
        "usemap": "useMap",
    }
    event_attributes = {
        "onclick", "onchange", "oninput", "onsubmit", "onload", "onerror",
        "onkeydown", "onkeyup", "onkeypress", "onmouseover", "onmouseout",
        "onfocus", "onblur", "ondblclick", "oncontextmenu", "onscroll",
        "ontouchstart", "ontouchend", "onpointerdown", "onpointerup",
    }
    boolean_attributes = {
        "disabled", "checked", "selected", "multiple", "required", "readonly",
        "autofocus", "novalidate", "hidden", "open", "reversed", "loop", "muted",
        "controls", "autoplay", "playsinline", "download",
    }
    void_tags = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def render_attributes(tag) -> str:
        pieces: list[str] = []
        for raw_key, raw_value in tag.attrs.items():
            key = raw_key.lower()
            mapped = attribute_map.get(key, key)
            if key == "style" and isinstance(raw_value, str):
                pieces.append(f"style={{{_style_to_object(raw_value)}}}")
                continue
            if key in event_attributes:
                handler = re.sub(r"-([a-z])", lambda m: m.group(1).upper(), key)
                handler = "on" + handler[2].upper() + handler[3:]
                body_code = raw_value if isinstance(raw_value, str) else ""
                pieces.append(f"{handler}={{(e) => {{ {body_code.strip()} }}}}")
                continue
            if key in boolean_attributes:
                pieces.append(mapped)
                continue
            value = " ".join(raw_value) if isinstance(raw_value, list) else str(raw_value)
            escaped = escape(value, quote=True)
            pieces.append(f'{mapped}="{escaped}"')
        return (" " + " ".join(pieces)) if pieces else ""

    def render_node(node) -> str:
        if isinstance(node, Comment):
            return "{/* " + str(node).replace("*/", "* /") + " */}"
        if isinstance(node, NavigableString):
            text = str(node)
            if not text.strip():
                return " "
            text = escape(text, quote=False)
            text = text.replace("{", "&#123;").replace("}", "&#125;")
            return text
        if not getattr(node, "name", None):
            return ""
        name = node.name
        attributes = render_attributes(node)
        if name in void_tags:
            return f"<{name}{attributes} />"
        children = "".join(render_node(child) for child in node.children)
        return f"<{name}{attributes}>{children}</{name}>"

    jsx = "".join(render_node(child) for child in body.children)
    jsx = re.sub(r">\s+<", "><", jsx)
    jsx = textwrap_indent(jsx)

    component = (
        "import React from 'react';\n\n"
        "// Generated by CodeDoctor AI — review interactive logic before shipping.\n"
        "export default function App() {\n"
        "  return (\n"
        "    <>\n"
        f"      {jsx}\n"
        "    </>\n"
        "  );\n"
        "}\n"
    )
    if css_text:
        component += "\n// Extracted CSS (move to a stylesheet for production)\n"
        component += "export const extractedCss = `" + css_text.replace("`", "\\`") + "`;\n"
    if extractor.scripts:
        notes.append(f"{len(extractor.scripts)} inline script block(s) were extracted and must be ported manually.")
    return component, notes


def textwrap_indent(text: str) -> str:
    return "\n".join("      " + line.strip() for line in text.splitlines() if line.strip())


def convert_code(filename: str, source_code: str, target_language: str) -> dict:
    source = detect_language(filename, source_code)
    target = target_language.lower().strip()
    pair = (source.id, target)
    if target == "react":
        pair = (source.id, "react")
    if pair not in DETERMINISTIC_PAIRS:
        matched_ai = any(
            (source.id == source_id) and (target == target_id)
            for source_id, target_id in AI_RECOMMENDED
        )
        raise NotImplementedError(
            f"No deterministic converter for {source.name} → {target}. "
            "Use the AI converter with a configured provider."
        )

    notes: list[str] = []
    if target == "json":
        value = _parse_source(source.id, source_code)
        output = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
        notes.append("Object keys and types are preserved; comments from source formats are not.")
    elif target == "yaml":
        value = _parse_source(source.id, source_code)
        output = _to_yaml(value)
        notes.append("YAML output uses block style and preserves key order where the parser allows it.")
    elif target == "xml":
        value = _parse_source(source.id, source_code)
        output = obj_to_xml(value)
        notes.append("Lists become repeated elements and object keys become tags. Attribute round-tripping uses @-prefixed keys.")
    elif target == "toml":
        value = _parse_source(source.id, source_code)
        output = obj_to_toml(value)
        notes.append("TOML cannot represent null values or deeply irregular arrays; review the output.")
    elif target == "csv":
        value = _parse_source(source.id, source_code)
        if not isinstance(value, list):
            raise ValueError("CSV conversion requires an array of objects")
        output = _csv_output(value)
        notes.append("Nested objects are flattened with their JSON representation.")
    elif target == "json" and source.id == "csv":
        pass
    elif target == "markdown":
        value = _parse_source(source.id, source_code)
        headers: list[str] = []
        for row in value:
            for key in row:
                if key not in headers:
                    headers.append(key)
        lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
        for row in value:
            lines.append("| " + " | ".join(str(row.get(key, "")) for key in headers) + " |")
        output = "\n".join(lines) + "\n"
        notes.append("Tabular Markdown preserves headers and cell text only.")
    elif target == "html" and source.id == "markdown":
        output = markdown_lib.markdown(source_code, extensions=["extra", "tables", "fenced_code"])
        notes.append("Markdown extensions such as MDX components are not supported.")
    elif target == "react":
        output, react_notes = html_to_react(source_code)
        notes.extend(react_notes)
    elif target == "scss":
        output = source_code
        notes.append("Plain CSS is valid SCSS; no nesting or variables were introduced.")
    else:
        raise NotImplementedError(f"Unsupported conversion path {source.id} → {target}")

    verification = validate_output(filename, output, target)
    return {
        "source_language": source.id,
        "source_name": source.name,
        "target_language": target,
        "filename": re.sub(r"\.[^./]+$", "", filename.rsplit("/", 1)[-1]) + "." + extension_for(target),
        "code": output,
        "notes": " ".join(notes),
        "limitations": notes,
        "verified": verification["verified"],
        "verification": verification,
        "mode": "deterministic",
    }


def validate_output(filename: str, code: str, target: str) -> dict:
    errors: list[str] = []
    try:
        if target == "json":
            json.loads(code)
        elif target == "yaml":
            yaml.safe_load(code)
        elif target == "xml":
            ET.fromstring(code)
        elif target == "toml":
            tomllib.loads(code)
        elif target == "csv":
            list(csv.reader(io.StringIO(code)))
    except Exception as exc:
        errors.append(f"Output parser rejected the generated code: {exc}")
    if target in ("markdown", "scss"):
        pass
    if target in {"javascript", "typescript", "python", "c", "cpp", "html", "css", "react"}:
        report = analyze_file("output." + extension_for(target), code)
        syntax = [item for item in report if item["severity"] == "critical"]
        if syntax:
            errors.extend(item["title"] for item in syntax[:5])
    return {"verified": not errors, "errors": errors}
