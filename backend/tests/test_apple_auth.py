"""Sign in with Apple: the API trusts an identity token only when Apple signed
it for our own app."""

import time

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwk, jwt

from app.api.v1.endpoints import auth as auth_endpoints
from app.core.config import settings

OUR_APP = "com.covershift.mobile"


def _rsa_pem():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    return private, public


class _Resp:
    def __init__(self, body):
        self._body = body
        self.status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


@pytest.fixture
def apple(monkeypatch):
    """Stand-in for Apple: one signing key, published as Apple's JWKS."""
    monkeypatch.setattr(settings, "APPLE_CLIENT_IDS", OUR_APP)
    monkeypatch.setitem(auth_endpoints._apple_keys, "keys", [])
    monkeypatch.setitem(auth_endpoints._apple_keys, "fetched", 0.0)

    private, public = _rsa_pem()
    public_jwk = {**jwk.construct(public, "RS256").to_dict(), "kid": "apple-key-1", "use": "sig"}
    monkeypatch.setattr(httpx, "get", lambda url, **_: _Resp({"keys": [public_jwk]}))

    def token(email, aud=OUR_APP, iss="https://appleid.apple.com", signing_key=private, verified="true"):
        claims = {"iss": iss, "aud": aud, "sub": "001234.abc", "email": email,
                  "email_verified": verified, "iat": int(time.time()), "exp": int(time.time()) + 600}
        return jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "apple-key-1"})

    return token


SIGNUP = {"role": "nurse", "phone": "+919800000002", "regNumber": "RN-1",
          "specialty": "General Nursing", "experience": "1-3 years"}


def test_new_apple_user_is_asked_to_register(client, apple):
    body = client.post("/api/v1/auth/apple", json={
        "identityToken": apple("abc@privaterelay.appleid.com"), "fullName": "Asha Nair",
    }).json()
    assert body["needsRegistration"] is True
    assert body["googleEmail"] == "abc@privaterelay.appleid.com"
    assert body["googleName"] == "Asha Nair"


def test_apple_signup_then_login(client, apple):
    tok = apple("abc@privaterelay.appleid.com")
    signup = client.post("/api/v1/auth/apple-signup", json={**SIGNUP, "identityToken": tok, "fullName": "Asha Nair"})
    assert signup.status_code == 201, signup.text

    login = client.post("/api/v1/auth/apple", json={"identityToken": tok})
    assert login.status_code == 200
    assert login.json()["userId"] == signup.json()["userId"]
    assert login.json()["role"] == "nurse"


def test_apple_signup_needs_a_name(client, apple):
    response = client.post("/api/v1/auth/apple-signup", json={**SIGNUP, "identityToken": apple("x@icloud.com")})
    assert response.status_code == 400


def test_token_for_another_app_is_rejected(client, apple):
    tok = apple("x@icloud.com", aud="com.someone.else")
    assert client.post("/api/v1/auth/apple", json={"identityToken": tok}).status_code == 401


def test_token_not_signed_by_apple_is_rejected(client, apple):
    forged_key, _ = _rsa_pem()
    tok = apple("x@icloud.com", signing_key=forged_key)
    assert client.post("/api/v1/auth/apple", json={"identityToken": tok}).status_code == 401


def test_wrong_issuer_is_rejected(client, apple):
    tok = apple("x@icloud.com", iss="https://evil.example.com")
    assert client.post("/api/v1/auth/apple", json={"identityToken": tok}).status_code == 401


def test_garbage_token_is_rejected(client, apple):
    assert client.post("/api/v1/auth/apple", json={"identityToken": "not-a-jwt"}).status_code == 401
