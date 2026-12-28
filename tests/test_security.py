from datetime import time

import pytest
from sqlalchemy import create_engine, text

from database import asegurar_tls_postgresql
from main import actualizar_esquema_token_version
from routers import auth as auth_router
import models


def test_fallos_de_login_limitan_por_ip_sin_desactivar_la_cuenta(
    client, db_session, auth_headers, monkeypatch
):
    monkeypatch.setattr(auth_router, "LOGIN_RATE_MAX_ATTEMPTS", 1)

    fallo = client.post(
        "/token",
        data={"username": "test-admin", "password": "incorrecta"},
    )
    bloqueado = client.post(
        "/token",
        data={"username": "test-admin", "password": "test-password"},
    )

    assert fallo.status_code == 401
    assert bloqueado.status_code == 429
    assert int(bloqueado.headers["retry-after"]) > 0
    usuario = db_session.query(models.UsuarioModel).filter_by(username="test-admin").one()
    assert usuario.activo is True
    assert db_session.query(models.LoginRateLimitModel).count() == 1
    assert auth_router._ip_hash(_request_from_ip("192.0.2.1")) != auth_router._ip_hash(
        _request_from_ip("192.0.2.2")
    )


def test_hash_nuevo_distingue_contrasenas_mas_largas_que_bcrypt():
    primera = "a" * 72 + "-primera"
    segunda = "a" * 72 + "-segunda"
    hash_guardado = auth_router.obtener_password_hash(primera)

    assert auth_router.verificar_password(primera, hash_guardado)
    assert not auth_router.verificar_password(segunda, hash_guardado)


def _request_from_ip(ip_address):
    from starlette.requests import Request

    return Request({
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/token",
        "headers": [],
        "client": (ip_address, 12345),
        "server": ("club.example", 80),
    })


def test_coach_solo_ve_deportistas_y_mediciones_de_sus_categorias(
    client, db_session, auth_headers
):
    juvenil = client.post(
        "/alumnos/",
        json={"documento": "security-juvenil", "nombre_completo": "Deportista Juvenil", "categoria": "Juvenil"},
        headers=auth_headers,
    ).json()
    mini = client.post(
        "/alumnos/",
        json={"documento": "security-mini", "nombre_completo": "Deportista Mini", "categoria": "Mini"},
        headers=auth_headers,
    ).json()
    for alumno in (juvenil, mini):
        response = client.post(
            "/evaluaciones/antropometricas",
            json={
                "alumno_id": alumno["id"],
                "fecha": "2030-04-08",
                "estatura_cm": 180,
                "peso_kg": 72,
                "masa_grasa_pct": 18.5,
            },
            headers=auth_headers,
        )
        assert response.status_code == 201
        asistencia = client.post(
            "/asistencias/",
            json={
                "alumno_id": alumno["id"],
                "fecha": "2030-04-08",
                "presente": True,
            },
            headers=auth_headers,
        )
        assert asistencia.status_code == 201

    coach = client.post(
        "/usuarios/",
        json={
            "username": "coach-seguridad",
            "email": "coach-seguridad@example.com",
            "password": "coach-password",
            "rol": "entrenador",
        },
        headers=auth_headers,
    )
    assert coach.status_code == 201
    administrador = db_session.query(models.UsuarioModel).filter_by(
        username="test-admin"
    ).one()
    db_session.add(models.HorarioCoachModel(
        coach_id=coach.json()["id"],
        dia_semana=0,
        categoria="Juvenil",
        hora_inicio=time(16, 0),
        hora_fin=time(17, 0),
        creado_por=administrador.id,
    ))
    db_session.commit()
    login = client.post(
        "/token",
        data={"username": "coach-seguridad", "password": "coach-password"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    deportistas = client.get("/alumnos/", headers=headers)
    medidas = client.get("/evaluaciones/antropometricas", headers=headers)
    asistencias = client.get("/asistencias/", headers=headers)
    assert [item["id"] for item in deportistas.json()] == [juvenil["id"]]
    assert [item["alumno_id"] for item in medidas.json()] == [juvenil["id"]]
    assert [item["alumno_id"] for item in asistencias.json()] == [juvenil["id"]]

    medicion_fuera_de_alcance = client.post(
        "/evaluaciones/antropometricas",
        json={
            "alumno_id": mini["id"],
            "fecha": "2030-05-08",
            "estatura_cm": 180,
            "peso_kg": 72,
            "masa_grasa_pct": 18.5,
        },
        headers=headers,
    )
    assert medicion_fuera_de_alcance.status_code == 404
    asistencia_fuera_de_alcance = client.post(
        "/asistencias/",
        json={
            "alumno_id": mini["id"],
            "fecha": "2030-05-08",
            "presente": True,
        },
        headers=headers,
    )
    assert asistencia_fuera_de_alcance.status_code == 404


def test_diagnostico_brevo_restringido_a_administradores(
    client, auth_headers, monkeypatch
):
    monkeypatch.setenv("BREVO_API_KEY", "")
    assert client.get("/diagnostico/brevo").status_code == 401
    assert client.get("/diagnostico/brevo", headers=auth_headers).status_code == 200

    coach = client.post(
        "/usuarios/",
        json={
            "username": "coach-diagnostico",
            "email": "coach-diagnostico@example.com",
            "password": "coach-password",
            "rol": "entrenador",
        },
        headers=auth_headers,
    )
    assert coach.status_code == 201
    login = client.post(
        "/token",
        data={"username": "coach-diagnostico", "password": "coach-password"},
    )
    assert login.status_code == 200
    coach_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/diagnostico/brevo", headers=coach_headers).status_code == 403


def test_migracion_token_version_preserva_usuarios_existentes():
    db_engine = create_engine("sqlite://")
    try:
        with db_engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE usuarios (id INTEGER PRIMARY KEY, username VARCHAR(50))"
            ))
            connection.execute(text(
                "INSERT INTO usuarios (id, username) VALUES (1, 'cuenta-existente')"
            ))

        actualizar_esquema_token_version(db_engine)
        with db_engine.connect() as connection:
            version = connection.execute(text(
                "SELECT token_version FROM usuarios WHERE id = 1"
            )).scalar_one()

        actualizar_esquema_token_version(db_engine)
        assert version == 0
    finally:
        db_engine.dispose()


def test_postgresql_en_produccion_exige_tls():
    secured = asegurar_tls_postgresql("postgresql://user:pass@db.example/app", "production")
    assert secured.query["sslmode"] == "require"

    with pytest.raises(RuntimeError, match="debe exigir TLS"):
        asegurar_tls_postgresql(
            "postgresql://user:pass@db.example/app?sslmode=disable",
            "production",
        )


def test_pwa_publica_solo_shell_y_respuestas_de_datos_no_se_cachean(client, auth_headers):
    login = client.get("/login")
    shell = client.get("/service-worker.js")
    manifest = client.get("/static/manifest.webmanifest")
    datos_privados = client.get("/auth/me", headers=auth_headers)

    assert login.status_code == 200
    assert "/static/manifest.webmanifest" in login.text
    assert shell.status_code == 200
    assert "SHELL_ASSETS" in shell.text
    assert "CACHEABLE_PATHS" in shell.text
    assert "/alumnos/" not in shell.text
    assert manifest.status_code == 200
    assert manifest.json()["start_url"] == "/login"
    assert datos_privados.headers["cache-control"] == "private, no-store"
    assert client.get("/health/db").status_code == 401
