from routers.auth import crear_access_token
from routers import inscripciones
import models


def _crear_acceso(db_session, username, email, rol, alumno_ids):
    usuario = models.UsuarioModel(
        username=username,
        email=email,
        hashed_password="irrelevante-para-el-token",
        rol=rol,
        activo=True,
    )
    db_session.add(usuario)
    db_session.flush()
    db_session.add_all(
        models.UsuarioAlumnoModel(usuario_id=usuario.id, alumno_id=alumno_id)
        for alumno_id in alumno_ids
    )
    db_session.commit()
    token = crear_access_token({"sub": username, "ver": usuario.token_version})
    return usuario, {"Authorization": f"Bearer {token}"}


def test_restriccion_revoca_acceso_deportista_y_desvincula_solo_esa_ficha(
    client, auth_headers, db_session
):
    restringido = client.post(
        "/alumnos/",
        json={"documento": "10.123.456", "nombre_completo": "Deportista restringido"},
        headers=auth_headers,
    ).json()
    otro = client.post(
        "/alumnos/",
        json={"documento": "99887766", "nombre_completo": "Hermano"},
        headers=auth_headers,
    ).json()
    deportista, headers_deportista = _crear_acceso(
        db_session, "deportista-restringido", "deportista@example.com", "alumno", [restringido["id"]]
    )
    acudiente, headers_acudiente = _crear_acceso(
        db_session, "acudiente-restricciones", "acudiente@example.com", "acudiente",
        [restringido["id"], otro["id"]],
    )
    usuario_deportista_id = deportista.id
    usuario_acudiente_id = acudiente.id

    restriccion = client.post(
        "/alumnos/restricciones-acceso",
        json={"documento": "10123456"},
        headers=auth_headers,
    )

    assert restriccion.status_code == 201
    assert restriccion.json()["documento"] == "10123456"
    assert client.get("/auth/me", headers=headers_deportista).status_code == 401
    visible_para_acudiente = client.get("/alumnos/", headers=headers_acudiente)
    assert visible_para_acudiente.status_code == 200
    assert [item["id"] for item in visible_para_acudiente.json()] == [otro["id"]]

    usuarios = client.get("/usuarios/", headers=auth_headers).json()
    usuario_deportista = next(item for item in usuarios if item["id"] == usuario_deportista_id)
    usuario_acudiente = next(item for item in usuarios if item["id"] == usuario_acudiente_id)
    assert usuario_deportista["activo"] is False
    assert usuario_acudiente["activo"] is True
    assert usuario_acudiente["alumno_ids"] == [otro["id"]]

    duplicada = client.post(
        "/alumnos/restricciones-acceso",
        json={"documento": "10.123.456"},
        headers=auth_headers,
    )
    assert duplicada.status_code == 409


def test_restriccion_impide_nuevas_cuentas_y_puede_retirarse(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={"documento": "100200300", "nombre_completo": "Deportista"},
        headers=auth_headers,
    ).json()
    creada = client.post(
        "/alumnos/restricciones-acceso",
        json={"documento": alumno["documento"]},
        headers=auth_headers,
    )
    assert creada.status_code == 201

    acceso_deportista = client.post(
        "/usuarios/",
        json={
            "username": "acceso-deportista",
            "email": "deportista-nuevo@example.com",
            "password": "contrasena-segura",
            "rol": "alumno",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    acceso_acudiente = client.post(
        "/usuarios/",
        json={
            "username": "acceso-acudiente",
            "email": "acudiente-nuevo@example.com",
            "password": "contrasena-segura",
            "rol": "acudiente",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert acceso_deportista.status_code == 403
    assert acceso_acudiente.status_code == 403

    retirada = client.delete(
        f"/alumnos/restricciones-acceso/{alumno['documento']}",
        headers=auth_headers,
    )
    assert retirada.status_code == 204
    assert client.get("/alumnos/restricciones-acceso", headers=auth_headers).json() == []


def test_restricciones_solo_se_administran_por_administracion(client, db_session):
    token = crear_access_token({"sub": "coach-restricciones"})
    coach = models.UsuarioModel(
        username="coach-restricciones",
        email="coach-restricciones@example.com",
        hashed_password="irrelevante",
        rol="entrenador",
        activo=True,
    )
    db_session.add(coach)
    db_session.commit()
    headers = {"Authorization": f"Bearer {token}"}

    respuesta = client.get("/alumnos/restricciones-acceso", headers=headers)

    assert respuesta.status_code == 403


def test_restriccion_impide_inscripcion_publica(client, auth_headers, monkeypatch):
    monkeypatch.setattr(inscripciones, "validar_configuracion_smtp", lambda: 587)
    assert client.post(
        "/alumnos/restricciones-acceso",
        json={"documento": "100300400"},
        headers=auth_headers,
    ).status_code == 201

    respuesta = client.post(
        "/inscripciones/publica",
        json={
            "documento": "100.300.400",
            "nombre_completo": "Deportista restringido",
            "email": "deportista-restringido@example.com",
            "email_acudiente": "acudiente-restringido@example.com",
        },
    )

    assert respuesta.status_code == 403
