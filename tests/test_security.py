import jwt
import pytest

from app.core.security import (create_access_token, decode_access_token, hash_password,
                               verify_password)

SECRET = "test-secret-test-secret-test-secret-123"


def test_password_is_hashed_and_verifiable():
    h = hash_password("password123")
    assert h != "password123"
    assert verify_password("password123", h)
    assert not verify_password("wrong-password", h)


def test_same_password_gives_different_hashes():
    assert hash_password("password123") != hash_password("password123")  # random salt


def test_token_round_trip_keeps_email_role_and_id():
    token = create_access_token(7, "a@b.com", "ADMIN", secret=SECRET)
    claims = decode_access_token(token, secret=SECRET)
    assert claims["sub"] == "a@b.com"
    assert claims["role"] == "ADMIN"
    assert claims["uid"] == 7


def test_token_signed_with_other_key_is_rejected():
    forged = create_access_token(7, "a@b.com", "ADMIN", secret="another-secret-another-secret-12345678")
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(forged, secret=SECRET)


def test_expired_token_is_rejected():
    token = create_access_token(7, "a@b.com", "USER", secret=SECRET, expires_minutes=-1)
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token, secret=SECRET)
