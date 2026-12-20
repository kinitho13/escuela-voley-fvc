import pytest

from routers import auth as auth_router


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


def test_token_legacy_sin_version_sigue_vigente_hasta_cambiar_contrasena(
    client, auth_headers
):
    assert auth_headers["Authorization"].startswith("Bearer ")
    token_legacy = auth_router.crear_access_token({"sub": "test-admin"})
    assert client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token_legacy}"},
    ).status_code == 200


def test_login_acepta_mayusculas_y_minusculas_en_el_usuario(client):
    registration = client.post(
        "/auth/registro",
        json={
            "username": "test-admin",
            "email": "test-admin@example.com",
            "password": "test-password",
        },
    )
    assert registration.status_code == 201

    for username in ("TEST-ADMIN", "Test-Admin", "tESt-aDmIn"):
        response = client.post(
            "/token",
            data={"username": username, "password": "test-password"},
        )
        assert response.status_code == 200
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        assert client.get("/auth/me", headers=headers).json()["username"] == "test-admin"

    contraseña_mayusculas = client.post(
        "/token",
        data={"username": "TEST-ADMIN", "password": "Test-Password"},
    )
    assert contraseña_mayusculas.status_code == 401


def test_cambio_contrasena_requiere_sesion_y_no_permite_reutilizar(client, auth_headers):
    sin_sesion = client.post(
        "/auth/me/password",
        json={"new_password": "new-password"},
    )
    assert sin_sesion.status_code == 401

    misma_contrasena = client.post(
        "/auth/me/password",
        json={"new_password": "test-password"},
        headers=auth_headers,
    )
    assert misma_contrasena.status_code == 400

    actualizada = client.post(
        "/auth/me/password",
        json={"new_password": "new-password"},
        headers=auth_headers,
    )
    assert actualizada.status_code == 200
    assert client.get("/auth/me", headers=auth_headers).status_code == 401
    token_rotado = {
        "Authorization": f"Bearer {actualizada.json()['access_token']}"
    }
    assert client.get("/auth/me", headers=token_rotado).status_code == 200
    assert client.post(
        "/token",
        data={"username": "test-admin", "password": "test-password"},
    ).status_code == 401
    assert client.post(
        "/token",
        data={"username": "test-admin", "password": "new-password"},
    ).status_code == 200


def test_usuario_edita_datos_de_su_cuenta_y_recibe_token_actualizado(client, auth_headers):
    otro_usuario = client.post(
        "/usuarios/",
        json={
            "username": "otro-usuario",
            "email": "otro@example.com",
            "password": "other-password",
            "rol": "colaborador",
        },
        headers=auth_headers,
    )
    assert otro_usuario.status_code == 201

    sin_sesion = client.put(
        "/auth/me",
        json={"username": "nuevo-admin", "email": "nuevo@example.com"},
    )
    assert sin_sesion.status_code == 401

    duplicado = client.put(
        "/auth/me",
        json={"username": "OTRO-USUARIO", "email": "nuevo@example.com"},
        headers=auth_headers,
    )
    assert duplicado.status_code == 409
    correo_duplicado = client.put(
        "/auth/me",
        json={"username": "nuevo-admin", "email": "OTRO@example.com"},
        headers=auth_headers,
    )
    assert correo_duplicado.status_code == 409

    actualizacion = client.put(
        "/auth/me",
        json={"username": " nuevo-admin ", "email": "NUEVO@example.com"},
        headers=auth_headers,
    )
    assert actualizacion.status_code == 200
    datos = actualizacion.json()
    assert datos["username"] == "nuevo-admin"
    assert datos["email"] == "NUEVO@example.com"
    assert client.get("/auth/me", headers=auth_headers).status_code == 401

    token_actualizado = {"Authorization": f"Bearer {datos['access_token']}"}
    cuenta = client.get("/auth/me", headers=token_actualizado)
    assert cuenta.status_code == 200
    assert cuenta.json()["username"] == "nuevo-admin"
    assert client.post(
        "/token",
        data={"username": "nuevo-admin", "password": "test-password"},
    ).status_code == 200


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
    assert client.get("/auth/registro/disponible").json() == {"disponible": False}


def test_login_legacy_bcrypt_se_actualiza_sin_cambiar_la_clave(client, db_session):
    registration = client.post(
        "/auth/registro",
        json={
            "username": "legacy-user",
            "email": "legacy-user@example.com",
            "password": "test-password",
        },
    )
    assert registration.status_code == 201
    user = db_session.query(auth_router.models.UsuarioModel).filter_by(
        username="legacy-user"
    ).one()
    clave_antigua = "a" * 72 + "-sufijo-original"
    user.hashed_password = auth_router.bcrypt.hashpw(
        clave_antigua.encode("utf-8")[:72],
        auth_router.bcrypt.gensalt(),
    ).decode("utf-8")
    db_session.commit()

    login = client.post(
        "/token",
        data={"username": "legacy-user", "password": clave_antigua},
    )

    assert login.status_code == 200
    actualizado = db_session.query(auth_router.models.UsuarioModel).filter_by(
        username="legacy-user"
    ).one()
    assert actualizado.hashed_password.startswith(auth_router.PASSWORD_HASH_PREFIX)
    assert client.post(
        "/token",
        data={"username": "legacy-user", "password": "a" * 72 + "-otro-sufijo"},
    ).status_code == 401


def test_restablecimiento_de_contrasena_usa_clave_temporal_de_un_solo_uso(
    client, monkeypatch
):
    enviados = []
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "mailer@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")
    monkeypatch.setattr(
        auth_router,
        "enviar_correo",
        lambda destinatario, asunto, cuerpo: enviados.append((destinatario, asunto, cuerpo)),
    )
    registro = client.post(
        "/auth/registro",
        json={
            "username": "usuario-restablecer",
            "email": "usuario-restablecer@example.com",
            "password": "old-password",
        },
    )
    assert registro.status_code == 201

    solicitud = client.post(
        "/auth/password-reset/request",
        json={"email": "USUARIO-RESTABLECER@example.com"},
    )
    assert solicitud.status_code == 202
    assert solicitud.json()["mensaje"].startswith("Si existe una cuenta")
    assert enviados[0][0] == "usuario-restablecer@example.com"
    assert "https://" not in enviados[0][2]
    lineas_correo = enviados[0][2].splitlines()
    indice_temporal = lineas_correo.index("Tu contraseña temporal es:")
    contrasena_temporal = lineas_correo[indice_temporal + 1]
    assert contrasena_temporal not in solicitud.text
    token_anterior = client.post(
        "/token",
        data={"username": "usuario-restablecer", "password": "old-password"},
    ).json()["access_token"]
    assert client.post(
        "/token",
        data={"username": "usuario-restablecer", "password": contrasena_temporal},
    ).status_code == 401

    confirmado = client.post(
        "/auth/password-reset/confirm",
        json={
            "email": "usuario-restablecer@example.com",
            "temporary_password": contrasena_temporal,
            "new_password": "new-password",
        },
    )
    assert confirmado.status_code == 200
    assert client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token_anterior}"},
    ).status_code == 401
    assert client.post(
        "/token",
        data={"username": "usuario-restablecer", "password": "old-password"},
    ).status_code == 401
    assert client.post(
        "/token",
        data={"username": "usuario-restablecer", "password": "new-password"},
    ).status_code == 200
    assert client.post(
        "/auth/password-reset/confirm",
        json={
            "email": "usuario-restablecer@example.com",
            "temporary_password": contrasena_temporal,
            "new_password": "another-password",
        },
    ).status_code == 400
