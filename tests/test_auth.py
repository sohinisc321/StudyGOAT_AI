from concurrent.futures import ThreadPoolExecutor

import bcrypt
import pytest


def test_deactivated_account_cannot_use_existing_token(api_client):
    from sqlalchemy import update

    from backend.core import database
    from backend.models.user import User

    credentials = {"email": "inactive@example.com", "password": "offline-test-password"}
    registration = api_client.post("/auth/register", json=credentials)
    assert registration.status_code == 201
    account = registration.json()
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    assert api_client.get("/auth/me", headers=headers).status_code == 200

    async def deactivate():
        async with database.AsyncSessionLocal() as session:
            await session.execute(
                update(User).where(User.id == account["user_id"]).values(is_active=False)
            )
            await session.commit()

    api_client.portal.call(deactivate)

    for path in ("/auth/me", "/sessions/history"):
        response = api_client.get(path, headers=headers)
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
    assert api_client.post("/auth/login", json=credentials).status_code == 403


def test_concurrent_registration_creates_one_account(api_client):
    credentials = {"email": "duplicate@example.com", "password": "offline-test-password"}

    with ThreadPoolExecutor(max_workers=2) as executor:
        requests = [
            executor.submit(api_client.post, "/auth/register", json={**credentials, "email": email})
            for email in ("Duplicate@EXAMPLE.com", "duplicate@example.com")
        ]
        statuses = sorted(request.result().status_code for request in requests)

    assert statuses == [201, 409]
    assert api_client.post("/auth/login", json=credentials).status_code == 200


def test_account_casefolding_applies_to_registration_and_login(api_client):
    credentials = {"email": "  Straße@Example.com  ", "password": "offline-test-password"}
    response = api_client.post("/auth/register", json=credentials)
    assert response.status_code == 201
    assert response.json()["email"] == "strasse@example.com"
    assert api_client.post("/auth/register", json={**credentials, "email": "STRASSE@example.com"}).status_code == 409
    login = api_client.post("/auth/login", json={**credentials, "email": " STRASSE@example.COM "})
    assert login.status_code == 200
    assert login.json()["user_id"] == response.json()["user_id"]


def test_name_limit_and_login_password_byte_limit_precede_password_work(api_client, monkeypatch):
    def unexpected_work(*args):
        pytest.fail("Invalid input reached bcrypt.")

    monkeypatch.setattr("backend.routers.auth.hash_password", unexpected_work)
    monkeypatch.setattr("backend.routers.auth.verify_password", unexpected_work)
    credentials = {"email": "long@example.com", "password": "offline-test-password"}
    name = api_client.post("/auth/register", json={**credentials, "full_name": "a" * 101})
    assert name.status_code == 422
    assert name.json()["detail"][0]["loc"] == ["body", "full_name"]
    password = api_client.post("/auth/login", json={**credentials, "password": "é" * 2049})
    assert password.status_code == 422
    assert password.json()["detail"][0]["loc"] == ["body", "password"]


def test_name_and_legacy_login_password_accept_exact_limits(api_client):
    credentials = {"email": "boundary@example.com", "password": "a" * 72}
    response = api_client.post("/auth/register", json={**credentials, "full_name": " " + "é" * 100 + " "})
    assert response.status_code == 201 and response.json()["full_name"] == "é" * 100
    login = api_client.post("/auth/login", json={**credentials, "password": "a" * 72 + "é" * 2012})
    assert login.status_code == 200


@pytest.mark.parametrize("password", ["é" * 36, "a" * 72], ids=["multibyte", "ascii"])
def test_password_at_bcrypt_limit_can_register_and_sign_in(api_client, password):
    credentials = {"email": "boundary@example.com", "password": password}

    assert api_client.post("/auth/register", json=credentials).status_code == 201
    assert api_client.post("/auth/login", json=credentials).status_code == 200


@pytest.mark.parametrize("password", ["é" * 36 + "x", "a" * 73, "short"], ids=["multibyte", "ascii", "short"])
def test_registration_rejects_invalid_password_without_echoing_it(api_client, password):
    response = api_client.post("/auth/register", json={"email": "invalid@example.com", "password": password})

    assert response.status_code == 422
    assert password not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", "password"]
    assert set(response.json()["detail"][0]) == {"loc", "msg", "type"}


@pytest.mark.parametrize("action", ["register", "login"])
def test_auth_validation_omits_nested_submitted_values(api_client, action):
    secret = "test-password-must-not-be-reflected"
    response = api_client.post(f"/auth/{action}", json={"email": "invalid", "password": {"secret": secret}})

    assert response.status_code == 422
    assert secret not in response.text
    assert all(set(error) == {"loc", "msg", "type"} for error in response.json()["detail"])


def test_legacy_oversized_password_still_works_with_existing_hash(api_client):
    from backend.core import database
    from backend.models.user import User

    email = "legacy@example.com"
    legacy_password = "a" * 71 + "é" + "older-password-suffix"

    async def seed_legacy_account():
        digest = bcrypt.hashpw(legacy_password.encode("utf-8")[:72], bcrypt.gensalt())
        async with database.AsyncSessionLocal() as session:
            session.add(User(email=email, password_hash=digest.decode("utf-8")))
            await session.commit()

    api_client.portal.call(seed_legacy_account)

    assert api_client.post("/auth/login", json={"email": email, "password": legacy_password}).status_code == 200
    assert api_client.post("/auth/login", json={"email": email, "password": "wrong-password"}).status_code == 401
