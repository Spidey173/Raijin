from datetime import timedelta

from fastapi import status

from app.auth import create_access_token
from app.config import settings
from app.rate_limit import rate_limiter


def register(client, username="test_engineer", password="correct-horse-7"):
    return client.post("/auth/register", json={"username": username, "password": password})


def test_register_and_login_issue_user_record_token(unauthenticated_client):
    response = register(unauthenticated_client)
    assert response.status_code == status.HTTP_201_CREATED
    created = response.json()
    assert created["user_id"]
    assert created["expires_in_seconds"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    login_response = unauthenticated_client.post(
        "/auth/login", json={"username": "TEST_ENGINEER", "password": "correct-horse-7"}
    )
    assert login_response.status_code == status.HTTP_200_OK
    assert login_response.json()["user_id"] == created["user_id"]

    me_response = unauthenticated_client.get(
        "/auth/me", headers={"Authorization": f"Bearer {login_response.json()['access_token']}"}
    )
    assert me_response.status_code == status.HTTP_200_OK
    assert me_response.json()["user_id"] == created["user_id"]


def test_duplicate_registration_rejected(unauthenticated_client):
    assert register(unauthenticated_client).status_code == status.HTTP_201_CREATED
    response = register(unauthenticated_client)
    assert response.status_code == status.HTTP_409_CONFLICT


def test_wrong_password_rejected(unauthenticated_client):
    register(unauthenticated_client)
    response = unauthenticated_client.post(
        "/auth/login", json={"username": "test_engineer", "password": "wrong-password"}
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_legacy_token_route_requires_credentials(unauthenticated_client):
    response = unauthenticated_client.post("/auth/token", json={"user_id": "attacker"})
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_get_me_with_valid_jwt(unauthenticated_client):
    token = create_access_token("alice_tenant")
    response = unauthenticated_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"authenticated": True, "user_id": "alice_tenant"}


def test_tampered_jwt_rejected(unauthenticated_client):
    token = create_access_token("alice_tenant")
    tampered_token = token[:-5] + "ABCDE"
    response = unauthenticated_client.get("/auth/me", headers={"Authorization": f"Bearer {tampered_token}"})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert "invalid token" in response.json()["detail"].lower()


def test_expired_jwt_rejected(unauthenticated_client):
    expired_token = create_access_token("alice_tenant", expires_delta=timedelta(seconds=-10))
    response = unauthenticated_client.get("/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert "expired" in response.json()["detail"].lower()


def test_unauthenticated_identity_spoofing_blocked(unauthenticated_client):
    response = unauthenticated_client.get("/auth/me", headers={"X-User-ID": "admin"})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert "untrusted identity header" in response.json()["detail"].lower()


def test_missing_credentials_rejected_when_dev_mode_disabled(unauthenticated_client, monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_ANONYMOUS_DEV_MODE", False)
    response = unauthenticated_client.get("/auth/me")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_api_key_authentication_success(unauthenticated_client, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "super-secret-service-key")
    response = unauthenticated_client.get(
        "/auth/me", headers={"X-API-Key": "super-secret-service-key", "X-User-ID": "internal_cron_job"}
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["user_id"] == "internal_cron_job"


def test_invalid_api_key_rejected(unauthenticated_client, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "super-secret-service-key")
    response = unauthenticated_client.get("/auth/me", headers={"X-API-Key": "wrong-key"})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert "invalid api key" in response.json()["detail"].lower()


def test_auth_rate_limit_exceeded(unauthenticated_client, monkeypatch):
    rate_limiter.reset()
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT", 1)
    first = unauthenticated_client.post(
        "/auth/login", json={"username": "missing", "password": "wrong-password"}
    )
    second = unauthenticated_client.post(
        "/auth/login", json={"username": "missing", "password": "wrong-password"}
    )
    assert first.status_code == status.HTTP_401_UNAUTHORIZED
    assert second.status_code == status.HTTP_429_TOO_MANY_REQUESTS


def test_production_secret_validation(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "SECRET_KEY", "short")
    try:
        settings.validate_security_settings()
    except RuntimeError as error:
        assert "SECRET_KEY" in str(error)
    else:
        raise AssertionError("production accepted a short JWT secret")
