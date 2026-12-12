"""Security helpers: authenticated symmetric encryption for stored API keys."""
from __future__ import annotations

import base64
import hashlib
import os

from Crypto.Cipher import AES

from . import config


def _key() -> bytes:
    return hashlib.sha256(config.SECRET.encode("utf-8")).digest()


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    nonce = os.urandom(12)
    cipher = AES.new(_key(), AES.MODE_GCM, nonce=nonce)
    ciphertext, tag = cipher.encrypt_and_digest(plaintext.encode("utf-8"))
    return base64.b64encode(nonce + tag + ciphertext).decode("ascii")


def decrypt_secret(payload: str) -> str:
    if not payload:
        return ""
    raw = base64.b64decode(payload.encode("ascii"))
    if len(raw) < 29:
        raise ValueError("Encrypted secret is malformed")
    nonce, tag, ciphertext = raw[:12], raw[12:28], raw[28:]
    cipher = AES.new(_key(), AES.MODE_GCM, nonce=nonce)
    return cipher.decrypt_and_verify(ciphertext, tag).decode("utf-8")


def mask_secret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "•" * len(secret)
    return secret[:3] + "•" * max(4, len(secret) - 7) + secret[-4:]


def safe_int(value, default: int, minimum: int = 1, maximum: int = 100) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))
