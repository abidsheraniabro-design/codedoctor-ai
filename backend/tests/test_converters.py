import json

import pytest

from app.converters import conversion_matrix, convert_code, validate_output


def test_json_to_yaml_and_back():
    result = convert_code("data.json", '{"name": "CodeDoctor", "n": 2}', "yaml")
    assert "name: CodeDoctor" in result["code"]
    assert result["verified"] is True
    assert result["mode"] == "deterministic"

    back = convert_code("data.yaml", result["code"], "json")
    assert json.loads(back["code"])["n"] == 2
    assert back["verified"] is True


def test_xml_toml_csv_ini():
    xml = "<root><item id='1'>one</item><item id='2'>two</item></root>"
    as_json = convert_code("data.xml", xml, "json")
    assert json.loads(as_json["code"])["item"][0]["#text"] == "one"

    toml_out = convert_code("data.json", '{"title": "x", "count": 3}', "toml")
    assert 'title = "x"' in toml_out["code"]

    csv_out = convert_code("data.csv", "a,b\n1,2\n", "json")
    assert json.loads(csv_out["code"]) == [{"a": "1", "b": "2"}]

    ini_out = convert_code("settings.ini", "[owner]\nname = Zubair\n", "json")
    assert json.loads(ini_out["code"])["owner"]["name"] == "Zubair"
    assert ini_out["verified"] is True


def test_markdown_and_html_to_react():
    md = convert_code("notes.md", "# Title\n\nSome **bold** text.\n", "html")
    assert "<h1>" in md["code"]
    assert "<strong>" in md["code"]

    react = convert_code(
        "page.html",
        "<!doctype html><html><head><title>T</title></head><body><h1 class='x'>Hi</h1><img src='a.png' alt='a'></body></html>",
        "react",
    )
    assert "export default function" in react["code"]
    assert 'className="x"' in react["code"]
    assert "<img" in react["code"]


def test_css_to_scss():
    result = convert_code("style.css", "a { color: red; }\n", "scss")
    assert "color: red" in result["code"]


def test_unsupported_conversion_is_explicit():
    with pytest.raises(NotImplementedError):
        convert_code("app.py", "print('hi')\n", "java")


def test_invalid_source_data_fails_loudly():
    with pytest.raises(ValueError):
        convert_code("data.json", "{broken", "yaml")


def test_matrix_entries_are_validated():
    pairs = conversion_matrix()
    assert any(pair["source"] == "json" and pair["target"] == "yaml" for pair in pairs)
    assert all({"source", "target", "mode", "lossy"} <= set(pair) for pair in pairs)
    assert validate_output("data.json", '{"a": 1}', "json")["verified"] is True
    assert validate_output("data.json", "{broken", "json")["verified"] is False
