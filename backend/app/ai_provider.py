"""Provider-agnostic AI layer for OpenAI-compatible APIs.

Works with OpenAI, Azure-compatible gateways, OpenRouter, Groq, LM Studio,
Ollama's OpenAI endpoint and other compatible servers. Keys are encrypted at
rest; they are never returned by the API.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from typing import Any

import httpx

from . import db
from .analyzers.engine import analyze_file, build_diff
from .language import detect_language
from .security import decrypt_secret, encrypt_secret, mask_secret

PRESETS: dict[str, dict[str, str]] = {
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "requires_key": "yes",
    },
    "openrouter": {
        "label": "OpenRouter (compatible)",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-4o-mini",
        "requires_key": "yes",
    },
    "groq": {
        "label": "Groq (compatible)",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "requires_key": "yes",
    },
    "ollama": {
        "label": "Ollama (local)",
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5-coder:7b",
        "requires_key": "no",
    },
    "lmstudio": {
        "label": "LM Studio (local)",
        "base_url": "http://localhost:1234/v1",
        "model": "local-model",
        "requires_key": "no",
    },
    "custom": {
        "label": "Custom OpenAI-compatible endpoint",
        "base_url": "",
        "model": "",
        "requires_key": "optional",
    },
}

SETTINGS_KEY = "ai_config"
MAX_CONTEXT_CHARS = 60_000


@dataclass
class AIConfig:
    provider: str = ""
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    extra_headers: dict[str, str] | None = None

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model and (self.api_key or self.provider in ("ollama", "lmstudio", "custom")))


def get_ai_config() -> AIConfig:
    with db.db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (SETTINGS_KEY,)).fetchone()
    if not row or not row["value"]:
        return AIConfig()
    try:
        payload = json.loads(row["value"])
    except json.JSONDecodeError:
        return AIConfig()
    try:
        api_key = decrypt_secret(payload.get("api_key_enc", ""))
    except Exception:
        api_key = ""
    return AIConfig(
        provider=payload.get("provider", ""),
        base_url=payload.get("base_url", ""),
        model=payload.get("model", ""),
        api_key=api_key,
        extra_headers=payload.get("extra_headers") or None,
    )


def public_ai_config() -> dict:
    config = get_ai_config()
    return {
        "provider": config.provider,
        "base_url": config.base_url,
        "model": config.model,
        "has_key": bool(config.api_key),
        "masked_key": mask_secret(config.api_key),
        "configured": config.configured,
        "presets": PRESETS,
    }


def save_ai_config(payload: dict) -> dict:
    current = get_ai_config()
    api_key = payload.get("api_key")
    if api_key is None or api_key == "":
        encrypted = encrypt_secret(current.api_key) if current.api_key else ""
    else:
        encrypted = encrypt_secret(str(api_key))
    stored = {
        "provider": str(payload.get("provider", "custom"))[:40],
        "base_url": str(payload.get("base_url", "")).strip()[:500],
        "model": str(payload.get("model", "")).strip()[:200],
        "api_key_enc": encrypted,
        "extra_headers": payload.get("extra_headers") or None,
    }
    with db.db() as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (SETTINGS_KEY, json.dumps(stored)),
        )
    return public_ai_config()


def clear_ai_config() -> None:
    with db.db() as conn:
        conn.execute("DELETE FROM settings WHERE key = ?", (SETTINGS_KEY,))


class AIError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502, code: str = "ai_error"):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _headers(config: AIConfig) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    if config.extra_headers:
        for key, value in config.extra_headers.items():
            if isinstance(key, str) and isinstance(value, str):
                headers[key[:80]] = value[:500]
    return headers


def chat(messages: list[dict], *, config: AIConfig | None = None, json_mode: bool = True, max_tokens: int = 4096, temperature: float = 0.1) -> str:
    config = config or get_ai_config()
    if not config.configured:
        raise AIError("No AI provider is configured. Add an OpenAI-compatible provider in Settings.", 409, "ai_not_configured")
    base = config.base_url.rstrip("/")
    url = base + "/chat/completions"
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    last_error = ""
    for attempt in range(3):
        try:
            with httpx.Client(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
                response = client.post(url, headers=_headers(config), json=payload)
                if response.status_code == 400 and json_mode:
                    payload.pop("response_format", None)
                    continue
                if response.status_code >= 400:
                    detail = response.text[:500]
                    raise AIError(f"Provider returned HTTP {response.status_code}: {detail}", 502, "ai_provider_error")
                data = response.json()
                choices = data.get("choices") or []
                if not choices:
                    raise AIError("Provider response contains no choices", 502, "ai_empty_response")
                message = choices[0].get("message") or {}
                content = message.get("content")
                if not content:
                    raise AIError("Provider returned an empty message", 502, "ai_empty_response")
                return content
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            last_error = str(exc)
            time.sleep(1.5 * (attempt + 1))
        except AIError:
            raise
    raise AIError(f"Could not reach the AI provider after retries: {last_error}", 502, "ai_unreachable")


def extract_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError as exc:
            raise AIError(f"AI returned malformed JSON: {exc}", 502, "ai_invalid_json") from exc
    raise AIError("AI response did not contain a JSON object", 502, "ai_invalid_json")


def test_connection(config: AIConfig | None = None) -> dict:
    config = config or get_ai_config()
    if not config.configured:
        raise AIError("No AI provider is configured.", 409, "ai_not_configured")
    started = time.time()
    base = config.base_url.rstrip("/")
    try:
        with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
            response = client.get(base + "/models", headers=_headers(config))
            if response.status_code < 400:
                data = response.json()
                models = [item.get("id") for item in data.get("data", []) if item.get("id")][:20]
                return {"ok": True, "latency_ms": int((time.time() - started) * 1000), "models": models}
    except (httpx.HTTPError, ValueError):
        pass
    reply = chat(
        [{"role": "user", "content": "Reply with exactly: OK"}],
        config=config,
        json_mode=False,
        max_tokens=8,
    )
    return {"ok": "OK" in reply.upper(), "latency_ms": int((time.time() - started) * 1000), "models": []}


def _truncate(code: str, limit: int = MAX_CONTEXT_CHARS) -> str:
    if len(code) <= limit:
        return code
    return code[:limit] + "\n\n/* ... truncated by CodeDoctor AI context manager ... */"


def fix_code(filename: str, code: str, issues: list[dict] | None = None, instruction: str = "") -> dict:
    language = detect_language(filename, code)
    issue_lines = []
    for item in (issues or [])[:30]:
        issue_lines.append(
            f"- [{item.get('severity', 'medium')}] {item.get('title', 'issue')} at line {item.get('line', 1)}: "
            f"{item.get('explanation', '')}"
        )
    prompt = f"""You are a senior {language.name} engineer performing a minimal, safe bug fix.
Return strict JSON with this shape:
{{"summary": "what changed", "fixed_code": "the complete corrected file", "remaining_risks": ["..."]}}

Rules:
- Preserve behavior and formatting wherever possible.
- Never remove features, comments, license headers or unrelated code.
- Fix only the reported issues and any directly related syntax problem.
- If a fix is unsafe or needs project context, leave the code unchanged and explain in remaining_risks.
- Do not wrap fixed_code in markdown fences.

File: {filename}
Language: {language.name}
Detected issues:
{chr(10).join(issue_lines) or '- No structured issues supplied; fix clear syntax/logic defects only.'}
Additional user instruction: {instruction or 'none'}

Source code:
```{language.id}
{_truncate(code)}
```"""
    raw = chat([
        {"role": "system", "content": "You are CodeDoctor AI. You return only valid JSON and never invent APIs."},
        {"role": "user", "content": prompt},
    ])
    payload = extract_json(raw)
    fixed = payload.get("fixed_code")
    if not isinstance(fixed, str) or not fixed.strip():
        raise AIError("AI did not return a usable fixed_code", 502, "ai_invalid_fix")
    if len(fixed) > len(code) * 4 + 50_000:
        raise AIError("AI output is unexpectedly large and was rejected", 502, "ai_oversized_output")
    verification = verify_candidate(filename, fixed)
    return {
        "summary": str(payload.get("summary", "AI correction"))[:1000],
        "fixed_code": fixed,
        "diff": build_diff(code, fixed, filename),
        "verification": verification,
        "remaining_risks": [str(item)[:500] for item in (payload.get("remaining_risks") or [])][:20],
        "model": get_ai_config().model,
    }


def verify_candidate(filename: str, code: str) -> dict:
    report = analyze_file(filename, code)
    critical = [item for item in report if item["severity"] == "critical"]
    return {
        "verified": not critical,
        "remaining_issues": len(report),
        "critical_issues": critical[:10],
        "checked_by": "CodeDoctor static analysis engine",
    }


def convert_code(filename: str, code: str, target_language: str) -> dict:
    source = detect_language(filename, code)
    prompt = f"""Convert the following {source.name} code to {target_language}.
Return strict JSON:
{{"code": "complete converted source", "notes": "brief summary", "limitations": ["..."], "unsupported": ["..."]}}

Requirements:
- Produce runnable, idiomatic {target_language} where the source semantics allow it.
- List every feature that cannot be translated faithfully.
- Do not silently drop behavior. If the conversion is impossible, return an empty code string and explain why.
- Do not wrap code in markdown fences.

File: {filename}
Source code:
```{source.id}
{_truncate(code)}
```"""
    raw = chat([
        {"role": "system", "content": "You are a meticulous polyglot engineer. Return only valid JSON."},
        {"role": "user", "content": prompt},
    ], max_tokens=6000)
    payload = extract_json(raw)
    converted = payload.get("code")
    if not isinstance(converted, str) or not converted.strip():
        raise AIError(
            "The provider could not produce a faithful conversion for this language pair.",
            422,
            "ai_conversion_unsupported",
        )
    validation = verify_candidate(f"converted.{target_language}", converted)
    return {
        "source_language": source.id,
        "source_name": source.name,
        "target_language": target_language,
        "filename": f"converted.{target_language}",
        "code": converted,
        "notes": str(payload.get("notes", ""))[:1500],
        "limitations": [str(item)[:500] for item in (payload.get("limitations") or [])][:20],
        "unsupported": [str(item)[:500] for item in (payload.get("unsupported") or [])][:20],
        "verified": validation["verified"],
        "verification": validation,
        "mode": "ai",
    }
