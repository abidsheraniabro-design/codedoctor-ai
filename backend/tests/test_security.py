from app.security import decrypt_secret, encrypt_secret, mask_secret
from app import ai_provider


def test_encrypt_roundtrip_and_unique_nonces():
    first = encrypt_secret("sk-test-123456")
    second = encrypt_secret("sk-test-123456")
    assert first != second
    assert decrypt_secret(first) == "sk-test-123456"
    assert decrypt_secret(second) == "sk-test-123456"
    assert decrypt_secret("") == ""


def test_mask_secret():
    assert mask_secret("") == ""
    masked = mask_secret("sk-1234567890abcdef")
    assert masked.startswith("sk-") and masked.endswith("cdef")
    assert "7890" not in masked


def test_ai_config_is_encrypted_at_rest():
    ai_provider.clear_ai_config()
    saved = ai_provider.save_ai_config({
        "provider": "custom",
        "base_url": "http://localhost:1234/v1",
        "model": "local-model",
        "api_key": "plain-secret-key",
    })
    assert saved["configured"] is True
    assert saved["has_key"] is True
    assert "plain-secret-key" not in str(saved)
    from app import db
    with db.db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (ai_provider.SETTINGS_KEY,)).fetchone()
    assert row is not None
    assert "plain-secret-key" not in row["value"]
    ai_provider.clear_ai_config()
    assert ai_provider.get_ai_config().configured is False
