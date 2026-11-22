import pytest


@pytest.mark.parametrize("login_path", ["/token", "/auth/login"])
def test_login_grants_access_to_protected_endpoints(client, login_path):
    registration = client.post(
        "/auth/registro",
        json={
            "username": "test-admin",
            "email": "test-admin@example.com",
            "password": "test-password",
        },
    )
    assert registration.status_code == 201

    response = client.post(
        login_path,
        data={"username": "test-admin", "password": "test-password"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["access_token"]
    assert data["token_type"] == "bearer"

    headers = {"Authorization": f"Bearer {data['access_token']}"}
    assert client.get("/auth/me", headers=headers).status_code == 200
    assert client.get("/alumnos/", headers=headers).status_code == 200
    assert client.get("/planes/", headers=headers).status_code == 200
    assert client.get("/suscripciones/", headers=headers).status_code == 200
    assert client.get("/pagos/", headers=headers).status_code == 200
    assert client.get("/asistencias/", headers=headers).status_code == 200


def test_protected_endpoints_require_login(client):
    assert client.get("/alumnos/").status_code == 401
    assert client.get("/planes/").status_code == 401
    assert client.get("/suscripciones/").status_code == 401
    assert client.get("/pagos/").status_code == 401
    assert client.get("/asistencias/").status_code == 401


def test_registration_is_closed_after_first_admin(client):
    first = client.post(
        "/auth/registro",
        json={
            "username": "first-admin",
            "email": "first-admin@example.com",
            "password": "test-password",
        },
    )
    second = client.post(
        "/auth/registro",
        json={
            "username": "second-admin",
            "email": "second-admin@example.com",
            "password": "test-password",
        },
    )
    assert first.status_code == 201
    assert second.status_code == 403
