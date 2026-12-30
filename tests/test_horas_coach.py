from datetime import date, datetime

from routers.auth import crear_access_token
import models


def _crear_coach(db_session, username="coach-horas"):
    coach = models.UsuarioModel(
        username=username,
        email=f"{username}@example.com",
        hashed_password="irrelevante-para-el-token",
        rol="entrenador",
        activo=True,
    )
    db_session.add(coach)
    db_session.commit()
    token = crear_access_token(data={"sub": username})
    return coach, {"Authorization": f"Bearer {token}"}


def test_admin_asigna_horario_coach_y_compara_horas_trabajadas(
    client, auth_headers, db_session
):
    coach, coach_headers = _crear_coach(db_session)
    coach_id = coach.id
    username_coach = coach.username
    horario = client.post(
        "/horas-coach/horarios",
        json={
            "coach_id": coach_id,
            "dia_semana": 0,
            "categoria": "Sub-15",
            "hora_inicio": "16:00",
            "hora_fin": "18:00",
        },
        headers=auth_headers,
    )
    assert horario.status_code == 201

    fecha_lunes = date(2030, 4, 8)
    sesion = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-15",
            "fecha_hora": "2030-04-08T16:00:00",
            "duracion_minutos": 75,
            "coach_id": coach_id,
        },
        headers=auth_headers,
    )
    assert sesion.status_code == 201
    sesion_sin_coach = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-15",
            "fecha_hora": "2030-04-08T19:00:00",
            "duracion_minutos": 120,
        },
        headers=auth_headers,
    )
    assert sesion_sin_coach.status_code == 201
    registro = client.post(
        "/horas-coach/trabajos",
        json={
            "sesion_id": sesion.json()["id"],
            "fecha": fecha_lunes.isoformat(),
            "categoria": "Sub-15",
            "hora_inicio": "16:00",
            "hora_fin": "17:15",
        },
        headers=coach_headers,
    )
    assert registro.status_code == 201
    assert registro.json()["horas"] == 1.25
    assert registro.json()["registrado_por"] == username_coach

    resumen = client.get(
        "/horas-coach/resumen?desde=2030-04-08&hasta=2030-04-08",
        headers=auth_headers,
    )
    assert resumen.status_code == 200
    assert resumen.json()["horas_programadas"] == 1.25
    assert resumen.json()["horas_trabajadas"] == 1.25
    assert resumen.json()["diferencia"] == 0

    otra_sesion = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-15",
            "fecha_hora": "2030-04-08T17:30:00",
            "duracion_minutos": 30,
            "coach_id": coach_id,
        },
        headers=auth_headers,
    )
    registro_admin = client.post(
        "/horas-coach/trabajos",
        json={
            "sesion_id": otra_sesion.json()["id"],
            "coach_id": coach_id,
            "fecha": fecha_lunes.isoformat(),
            "categoria": "Sub-15",
            "hora_inicio": "17:30",
            "hora_fin": "18:00",
            "observacion": "Completado por administración",
        },
        headers=auth_headers,
    )
    assert registro_admin.status_code == 201
    assert registro_admin.json()["registrado_por"] == "test-admin"


def test_admin_asigna_varios_dias_y_categorias_en_una_sola_operacion(
    client, auth_headers, db_session
):
    coach, _ = _crear_coach(db_session, "coach-horario-multiple")
    coach_id = coach.id
    datos = {
        "coach_id": coach_id,
        "dias_semana": [0, 2],
        "categorias": ["Sub-11", "Sub-13"],
        "hora_inicio": "15:00",
        "hora_fin": "17:00",
    }

    respuesta = client.post(
        "/horas-coach/horarios/masivos",
        json=datos,
        headers=auth_headers,
    )
    assert respuesta.status_code == 201
    combinaciones = {
        (item["dia_semana"], item["categoria"])
        for item in respuesta.json()
    }
    assert combinaciones == {
        (0, "Sub-11"),
        (0, "Sub-13"),
        (2, "Sub-11"),
        (2, "Sub-13"),
    }

    duplicado_parcial = client.post(
        "/horas-coach/horarios/masivos",
        json={
            **datos,
            "dias_semana": [0, 3],
            "categorias": ["Sub-13", "Sub-17"],
        },
        headers=auth_headers,
    )
    assert duplicado_parcial.status_code == 409
    assert len(client.get("/horas-coach/horarios", headers=auth_headers).json()) == 4


def test_coach_no_puede_asignar_horarios_ni_reportar_horas_de_otro(
    client, db_session
):
    coach, coach_headers = _crear_coach(db_session, "coach-propio")
    coach_id = coach.id
    otro_coach, _ = _crear_coach(db_session, "coach-ajeno")
    otro_coach_id = otro_coach.id

    horario = client.post(
        "/horas-coach/horarios",
        json={
            "coach_id": coach_id,
            "dia_semana": 1,
            "categoria": "Sub-13",
            "hora_inicio": "15:00",
            "hora_fin": "17:00",
        },
        headers=coach_headers,
    )
    assert horario.status_code == 403
    sesion = models.SesionClaseModel(
        categoria="Sub-13",
        fecha_hora=datetime(2030, 4, 9, 15, 0),
        duracion_minutos=120,
        coach_id=otro_coach_id,
    )
    db_session.add(sesion)
    db_session.commit()

    registro = client.post(
        "/horas-coach/trabajos",
        json={
            "sesion_id": sesion.id,
            "coach_id": otro_coach_id,
            "fecha": "2030-04-09",
            "categoria": "Sub-13",
            "hora_inicio": "15:00",
            "hora_fin": "17:00",
        },
        headers=coach_headers,
    )
    assert registro.status_code == 403


def test_horas_registradas_deben_coincidir_con_inicio_y_duracion_programados(
    client, auth_headers, db_session
):
    coach, coach_headers = _crear_coach(db_session, "coach-horario-exacto")
    sesion = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-15",
            "fecha_hora": "2030-04-08T16:00:00",
            "duracion_minutos": 60,
            "coach_id": coach.id,
        },
        headers=auth_headers,
    )
    assert sesion.status_code == 201
    datos = {
        "sesion_id": sesion.json()["id"],
        "fecha": "2030-04-08",
        "categoria": "Sub-15",
        "hora_inicio": "16:00",
        "hora_fin": "17:00",
    }

    inicio_distinto = client.post(
        "/horas-coach/trabajos",
        json={**datos, "hora_inicio": "16:15", "hora_fin": "17:15"},
        headers=coach_headers,
    )
    fin_distinto = client.post(
        "/horas-coach/trabajos",
        json={**datos, "hora_fin": "16:45"},
        headers=coach_headers,
    )
    assert inicio_distinto.status_code == 422
    assert fin_distinto.status_code == 422

    registro = client.post("/horas-coach/trabajos", json=datos, headers=coach_headers)
    assert registro.status_code == 201
    assert registro.json()["horas"] == 1


def test_registro_de_horas_debe_coincidir_con_sesion_y_no_duplicarse(
    client, auth_headers, db_session
):
    coach, coach_headers = _crear_coach(db_session, "coach-sesion-unica")
    coach_id = coach.id
    sesion = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-15",
            "fecha_hora": "2030-04-08T16:00:00",
            "duracion_minutos": 60,
            "coach_id": coach_id,
        },
        headers=auth_headers,
    )
    assert sesion.status_code == 201
    datos = {
        "sesion_id": sesion.json()["id"],
        "fecha": "2030-04-08",
        "categoria": "Sub-15",
        "hora_inicio": "16:00",
        "hora_fin": "17:00",
    }

    fecha_inconsistente = client.post(
        "/horas-coach/trabajos",
        json={**datos, "fecha": "2030-04-09"},
        headers=coach_headers,
    )
    assert fecha_inconsistente.status_code == 422
    categoria_inconsistente = client.post(
        "/horas-coach/trabajos",
        json={**datos, "categoria": "Sub-17"},
        headers=coach_headers,
    )
    assert categoria_inconsistente.status_code == 422

    registro = client.post(
        "/horas-coach/trabajos", json=datos, headers=coach_headers
    )
    assert registro.status_code == 201
    duplicado = client.post(
        "/horas-coach/trabajos", json=datos, headers=coach_headers
    )
    assert duplicado.status_code == 409


def test_no_permite_intervalo_horario_invalido(client, auth_headers, db_session):
    coach, _ = _crear_coach(db_session, "coach-horas-invalidas")
    coach_id = coach.id
    respuesta = client.post(
        "/horas-coach/horarios",
        json={
            "coach_id": coach_id,
            "dia_semana": 2,
            "categoria": "Sub-11",
            "hora_inicio": "18:00",
            "hora_fin": "17:00",
        },
        headers=auth_headers,
    )
    assert respuesta.status_code == 422


def test_resumen_calcula_valor_pagado_por_valor_hora(
    client, auth_headers, db_session
):
    coach, coach_headers = _crear_coach(db_session, "coach-valor-hora")
    actualizacion = client.put(
        f"/usuarios/{coach.id}",
        json={
            "username": coach.username,
            "email": coach.email,
            "rol": "entrenador",
            "activo": True,
            "alumno_ids": [],
            "valor_hora": 30000,
        },
        headers=auth_headers,
    )
    assert actualizacion.status_code == 200
    assert actualizacion.json()["valor_hora"] == 30000

    sesion = client.post(
        "/sesiones/",
        json={
            "categoria": "Sub-15",
            "fecha_hora": "2030-04-08T16:00:00",
            "duracion_minutos": 120,
            "coach_id": coach.id,
        },
        headers=auth_headers,
    )
    assert sesion.status_code == 201
    assert client.post(
        "/horas-coach/trabajos",
        json={
            "sesion_id": sesion.json()["id"],
            "fecha": "2030-04-08",
            "categoria": "Sub-15",
            "hora_inicio": "16:00",
            "hora_fin": "18:00",
        },
        headers=coach_headers,
    ).status_code == 201

    resumen = client.get(
        "/horas-coach/resumen?desde=2030-04-08&hasta=2030-04-08",
        headers=auth_headers,
    )
    assert resumen.status_code == 200
    assert resumen.json()["horas_trabajadas"] == 2
    assert resumen.json()["valor_pagado"] == 60000
    assert resumen.json()["detalle"][0]["valor_hora"] == 30000


def test_categorias_simultaneas_cuentan_una_vez_en_horas_y_pago(
    client, auth_headers, db_session
):
    coach, coach_headers = _crear_coach(db_session, "coach-categorias-simultaneas")
    actualizacion = client.put(
        f"/usuarios/{coach.id}",
        json={
            "username": coach.username,
            "email": coach.email,
            "rol": "entrenador",
            "activo": True,
            "alumno_ids": [],
            "valor_hora": 30000,
        },
        headers=auth_headers,
    )
    assert actualizacion.status_code == 200

    categorias = ["Sub-11", "Sub-13", "Sub-15", "Sub-17"]
    sesiones = []
    for categoria in categorias:
        respuesta = client.post(
            "/sesiones/",
            json={
                "categoria": categoria,
                "fecha_hora": "2030-04-08T16:00:00",
                "duracion_minutos": 120,
                "coach_id": coach.id,
            },
            headers=auth_headers,
        )
        assert respuesta.status_code == 201
        sesiones.append(respuesta.json())

    for sesion in sesiones:
        registro = client.post(
            "/horas-coach/trabajos",
            json={
                "sesion_id": sesion["id"],
                "fecha": "2030-04-08",
                "categoria": sesion["categoria"],
                "hora_inicio": "16:00",
                "hora_fin": "18:00",
            },
            headers=coach_headers,
        )
        assert registro.status_code == 201

    resumen = client.get(
        "/horas-coach/resumen?desde=2030-04-08&hasta=2030-04-08",
        headers=auth_headers,
    )

    assert resumen.status_code == 200
    assert resumen.json()["horas_programadas"] == 2
    assert resumen.json()["horas_trabajadas"] == 2
    assert resumen.json()["valor_pagado"] == 60000
    assert len(resumen.json()["detalle"]) == 1
    detalle = resumen.json()["detalle"][0]
    assert detalle["categoria"] == ", ".join(categorias)
    assert detalle["sesiones_programadas"] == 1
    assert detalle["registros"] == 4
    assert detalle["valor_pagado"] == 60000
