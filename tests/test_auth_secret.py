"""
A missing signing key must stop the app, not fall back to a public default.

Anyone who knows the key can sign a token that names another student, so a
built-in default is a data leak waiting to happen.
"""
import pytest

from src.api.main import create_app
from src.auth import decode_access_token, secret_key


def test_the_app_refuses_to_start_without_a_key(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY is not set"):
        create_app()


def test_a_blank_key_counts_as_missing(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "   ")
    with pytest.raises(RuntimeError, match="SECRET_KEY is not set"):
        secret_key()


def test_signing_and_reading_a_token_needs_the_key(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY is not set"):
        decode_access_token("any.token.here")


def test_a_set_key_starts_the_app(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "a-real-signing-key")
    assert secret_key() == "a-real-signing-key"
    assert create_app() is not None
