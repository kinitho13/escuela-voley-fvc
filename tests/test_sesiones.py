from datetime import datetime

from routers.auth import crear_access_token
import models


def _headers_usuario(db_session, username, rol, categoria=None):
    usuario = models.UsuarioModel(
        username=username,
        email=f"{username}@example.com",
        hashed_password="irrelevante-para-el-token",
        rol=rol,
        activo=True,
    )
    db_session.add(usuario)
    if categoria:
        deportista = models.AlumnoModel(
            documento=f"doc-{username}",
            nombre_completo="Deportista de prueba",
            categoria=categoria,
            activo=True,
        )
        db_session.add(deportista)
        db_session.flush()
        db_session.add(
            models.UsuarioAlumnoModel(
                usuario_id=usuario.id,
                alumno_id=deportista.id,
            )
        )
    db_session.commit()
    token = crear_access_token(data={"sub": username})
    return {"Authorization": f"Bearer {token}"}


def test_admin_puede_crear_editar_listar_y_eliminar_sesiones(client, auth_headers):
    creada = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-15",
            "fecha_hora": "2030-04-12T16:30:00",
            "descripcion": "Entrenamiento técnico",
        },
        headers=auth_headers,
    )
    assert creada.status_code == 201
    sesion = creada.json()
    assert sesion["categoria"] == "Sub-15"

    listado = client.get("/sesiones/", headers=auth_headers)
    assert [item["id"] for item in listado.json()] == [sesion["id"]]

    actualizada = client.put(
        f"/sesiones/{sesion['id']}",
        json={
            "categoria": "Sub-17",
            "fecha_hora": "2030-04-12T17:30:00",
            "descripcion": "",
        },
        headers=auth_headers,
    )
    assert actualizada.status_code == 200
    assert actualizada.json()["categoria"] == "Sub-17"
    assert actualizada.json()["descripcion"] is None

    eliminada = client.delete(f"/sesiones/{sesion['id']}", headers=auth_headers)
    assert eliminada.status_code == 204
    assert client.get("/sesiones/", headers=auth_headers).json() == []


def test_deportista_solo_consulta_sesiones_de_su_categoria(client, db_session):
    headers = _headers_usuario(db_session, "deportista-test", "alumno", "Sub-13")
    db_session.add_all(
        [
            models.SesionClaseModel(
                categoria="Sub-13",
                fecha_hora=datetime.fromisoformat("2030-05-01T10:00:00"),
            ),
            models.SesionClaseModel(
                categoria="Sub-17",
                fecha_hora=datetime.fromisoformat("2030-05-01T11:00:00"),
            ),
        ]
    )
    db_session.commit()

    respuesta = client.get("/sesiones/", headers=headers)
    assert respuesta.status_code == 200
    assert [item["categoria"] for item in respuesta.json()] == ["Sub-13"]


def test_acudiente_solo_ve_sesiones_y_asistencias_de_sus_deportistas(client, db_session):
    headers = _headers_usuario(db_session, "acudiente-sesiones", "acudiente", "Sub-13")
    vinculado = db_session.query(models.AlumnoModel).filter_by(documento="doc-acudiente-sesiones").one()
    otro = models.AlumnoModel(
        documento="otro-deportista",
        nombre_completo="Otra categoría",
        categoria="Sub-17",
        activo=True,
    )
    db_session.add(otro)
    db_session.flush()
    sesion_vinculada = models.SesionClaseModel(
        categoria="Sub-13",
        fecha_hora=datetime.fromisoformat("2030-05-01T10:00:00"),
    )
    sesion_ajena = models.SesionClaseModel(
        categoria="Sub-17",
        fecha_hora=datetime.fromisoformat("2030-05-01T11:00:00"),
    )
    db_session.add_all([sesion_vinculada, sesion_ajena])
    db_session.flush()
    db_session.add_all([
        models.AsistenciaModel(alumno_id=vinculado.id, sesion_id=sesion_vinculada.id, fecha=sesion_vinculada.fecha_hora.date(), presente=True),
        models.AsistenciaModel(alumno_id=otro.id, sesion_id=sesion_ajena.id, fecha=sesion_ajena.fecha_hora.date(), presente=False),
    ])
    vinculado_id = vinculado.id
    sesion_vinculada_id = sesion_vinculada.id
    db_session.commit()

    sesiones = client.get("/sesiones/", headers=headers)
    asistencias = client.get("/asistencias/", headers=headers)
    assert [item["categoria"] for item in sesiones.json()] == ["Sub-13"]
    assert [item["alumno_id"] for item in asistencias.json()] == [vinculado_id]
    assert asistencias.json()[0]["sesion_id"] == sesion_vinculada_id


def test_sesion_puede_tener_coach_encargado(client, auth_headers, db_session):
    coach = models.UsuarioModel(
        username="coach-sesion",
        email="coach-sesion@example.com",
        hashed_password="irrelevante",
        rol="entrenador",
        activo=True,
    )
    db_session.add(coach)
    db_session.commit()

    creada = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-15",
            "fecha_hora": "2030-04-12T16:30:00",
            "descripcion": "Entrenamiento técnico",
            "coach_id": coach.id,
        },
        headers=auth_headers,
    )
    assert creada.status_code == 201
    assert creada.json()["coach_id"] == coach.id
    assert creada.json()["coach"] == "coach-sesion"


def test_admin_puede_crear_sesiones_varias_por_varios_dias(client, auth_headers):
    creada = client.post(
        "/sesiones/masivas",
        json={
            "categoria": "Juvenil - Masculino",
            "fecha_inicio": "2030-06-03",
            "fecha_fin": "2030-06-14",
            "hora": "16:30:00",
            "dias_semana": [0, 2, 4],
            "descripcion": "Práctica semanal",
        },
        headers=auth_headers,
    )
    assert creada.status_code == 201
    sesiones = creada.json()
    assert len(sesiones) == 6
    assert [sesion["fecha_hora"] for sesion in sesiones] == [
        "2030-06-03T16:30:00",
        "2030-06-05T16:30:00",
        "2030-06-07T16:30:00",
        "2030-06-10T16:30:00",
        "2030-06-12T16:30:00",
        "2030-06-14T16:30:00",
    ]


def test_admin_puede_programar_sesiones_para_varias_categorias(client, auth_headers):
    creada = client.post(
        "/sesiones/masivas",
        json={
            "categorias": ["Sub-11", "Sub-13", "Sub-11"],
            "fecha_inicio": "2030-06-03",
            "fecha_fin": "2030-06-05",
            "hora": "16:30:00",
            "dias_semana": [0, 2],
        },
        headers=auth_headers,
    )

    assert creada.status_code == 201
    sesiones = creada.json()
    assert len(sesiones) == 4
    assert {(sesion["fecha_hora"], sesion["categoria"]) for sesion in sesiones} == {
        ("2030-06-03T16:30:00", "Sub-11"),
        ("2030-06-03T16:30:00", "Sub-13"),
        ("2030-06-05T16:30:00", "Sub-11"),
        ("2030-06-05T16:30:00", "Sub-13"),
    }


def test_coach_puede_programar_y_deportista_no_puede_modificar(client, db_session):
    coach_headers = _headers_usuario(db_session, "coach-test", "entrenador")
    deportista_headers = _headers_usuario(db_session, "alumno-test", "alumno", "Sub-11")
    datos = {
        "categoria": "Sub-11",
        "fecha_hora": "2030-06-02T09:00:00",
    }

    creada = client.post("/sesiones/", json=datos, headers=coach_headers)
    assert creada.status_code == 201
    assert creada.json()["coach_id"] is not None
    assert client.post("/sesiones/", json=datos, headers=deportista_headers).status_code == 403


def test_coach_solo_puede_modificar_sus_sesiones(client, db_session, auth_headers):
    coach_headers = _headers_usuario(db_session, "coach-owner", "entrenador")
    otro_coach_headers = _headers_usuario(db_session, "coach-other", "entrenador")
    owner = db_session.query(models.UsuarioModel).filter_by(username="coach-owner").one()
    otro_coach = db_session.query(models.UsuarioModel).filter_by(username="coach-other").one()
    owner_id = owner.id
    otro_coach_id = otro_coach.id
    sesion = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-13",
            "fecha_hora": "2030-06-02T09:00:00",
            "coach_id": owner_id,
        },
        headers=auth_headers,
    )
    assert sesion.status_code == 201
    sesion_id = sesion.json()["id"]

    ajena = client.put(
        f"/sesiones/{sesion_id}",
        json={
            "categoria": "Sub-13",
            "fecha_hora": "2030-06-02T10:00:00",
            "coach_id": otro_coach_id,
        },
        headers=otro_coach_headers,
    )
    assert ajena.status_code == 403
    assert client.delete(
        f"/sesiones/{sesion_id}", headers=otro_coach_headers
    ).status_code == 403

    propia = client.put(
        f"/sesiones/{sesion_id}",
        json={
            "categoria": "Sub-13",
            "fecha_hora": "2030-06-02T10:00:00",
        },
        headers=coach_headers,
    )
    assert propia.status_code == 200
    assert propia.json()["coach_id"] == owner_id

    asignar_sesion_ajena = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-13",
            "fecha_hora": "2030-06-02T11:00:00",
            "coach_id": otro_coach_id,
        },
        headers=coach_headers,
    )
    assert asignar_sesion_ajena.status_code == 403
