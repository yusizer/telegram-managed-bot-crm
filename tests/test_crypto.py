"""Token encryption at rest (Fernet)."""
from app import crypto


def test_roundtrip():
    enc = crypto.encrypt_token("123:abc-secret")
    assert enc != "123:abc-secret"  # actually encrypted
    assert crypto.decrypt_token(enc) == "123:abc-secret"


def test_can_decrypt():
    enc = crypto.encrypt_token("x")
    assert crypto.can_decrypt(enc) is True
    assert crypto.can_decrypt("not-a-real-token") is False
