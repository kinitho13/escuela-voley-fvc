from datetime import date, timedelta

import models
from routers import auth as auth_router


def test_deportista_puede_tener_varios_planes_y_quitar_una_asignacion(
    client, auth_headers
):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "44445561",
            "nombre_completo": "Alumno con varios planes",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    planes = [
        client.post(
            "/planes/",
            json={"nombre": f"Plan múltiple {indice}", "precio": 50000, "duracion_dias": 30},
            headers=auth_headers,
        ).json()
        for indice in (1, 2)
    ]
    asignaciones = [
        client.post(
            "/suscripciones/",
            json={
                "alumno_id": alumno["id"],
                "plan_id": plan["id"],
                "fecha_inicio": date.today().isoformat(),
                "fecha_fin": (date.today() + timedelta(days=30)).isoformat(),
            },
            headers=auth_headers,
        )
        for plan in planes
    ]

    assert all(asignacion.status_code == 201 for asignacion in asignaciones)
    assert len([
        suscripcion
        for suscripcion in client.get("/suscripciones/", headers=auth_headers).json()
        if suscripcion["alumno_id"] == alumno["id"]
    ]) == 2

    eliminada = client.delete(
        f"/suscripciones/{asignaciones[0].json()['id']}",
        headers=auth_headers,
    )

    assert eliminada.status_code == 204
    restantes = [
        suscripcion
        for suscripcion in client.get("/suscripciones/", headers=auth_headers).json()
        if suscripcion["alumno_id"] == alumno["id"]
    ]
    assert [suscripcion["id"] for suscripcion in restantes] == [
        asignaciones[1].json()["id"]
    ]


def test_no_se_puede_quitar_asignacion_con_pagos_registrados(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "44445562",
            "nombre_completo": "Alumno con pago",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan con historial", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    suscripcion = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": date.today().isoformat(),
            "fecha_fin": (date.today() + timedelta(days=30)).isoformat(),
        },
        headers=auth_headers,
    ).json()
    pago = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 50000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "NEQUI",
        },
        headers=auth_headers,
    )
    assert pago.status_code == 201

    eliminada = client.delete(
        f"/suscripciones/{suscripcion['id']}",
        headers=auth_headers,
    )

    assert eliminada.status_code == 409
    assert client.get("/suscripciones/", headers=auth_headers).json()[0]["id"] == suscripcion["id"]
    assert client.get("/pagos/", headers=auth_headers).json()[0]["suscripcion_id"] == suscripcion["id"]


def test_estado_de_vigencia_y_edicion_de_membresia(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "44445555",
            "nombre_completo": "Alumno membresía",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan mensual", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    fecha_fin_vencida = (date.today() - timedelta(days=1)).isoformat()
    suscripcion = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": (date.today() - timedelta(days=31)).isoformat(),
            "fecha_fin": fecha_fin_vencida,
        },
        headers=auth_headers,
    ).json()
    assert suscripcion["estado"] == "Vencida"
    assert suscripcion["estado_pago"] == "Pendiente de pago"
    assert suscripcion["saldo_pendiente"] == "60000.00"

    listado = client.get("/suscripciones/", headers=auth_headers)
    assert listado.status_code == 200
    assert listado.json()[0]["estado"] == "Vencida"

    response = client.put(
        f"/suscripciones/{suscripcion['id']}",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": date.today().isoformat(),
            "fecha_fin": (date.today() + timedelta(days=30)).isoformat(),
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["estado"] == "Activa"


def test_corregir_plan_asignado_conserva_abonos_del_periodo_y_el_historial(
    client, auth_headers
):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "44445563",
            "nombre_completo": "Alumno cambio de plan",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan_incorrecto = client.post(
        "/planes/",
        json={"nombre": "Plan incorrecto", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    plan_correcto = client.post(
        "/planes/",
        json={"nombre": "Plan correcto", "precio": 70000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    fecha_inicio = date.today()
    fecha_fin = fecha_inicio + timedelta(days=30)
    suscripcion = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan_incorrecto["id"],
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_fin.isoformat(),
        },
        headers=auth_headers,
    ).json()
    pago = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 20000,
            "fecha_pago": fecha_inicio.isoformat(),
            "metodo_pago": "NEQUI",
        },
        headers=auth_headers,
    )
    assert pago.status_code == 201

    corregida = client.put(
        f"/suscripciones/{suscripcion['id']}",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan_correcto["id"],
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_fin.isoformat(),
        },
        headers=auth_headers,
    )

    assert corregida.status_code == 200
    assert corregida.json()["plan_id"] == plan_correcto["id"]
    assert corregida.json()["saldo_pendiente"] == "50000.00"
    assert client.get("/pagos/", headers=auth_headers).json()[0]["plan_id"] == plan_incorrecto["id"]


def test_suscripcion_valida_corte_de_pago_1_o_15(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "44445558",
            "nombre_completo": "Alumno corte",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan corte", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    fecha_inicio = date.today()
    fecha_corte = date(fecha_inicio.year, fecha_inicio.month, 1)
    if fecha_corte <= fecha_inicio:
        if fecha_inicio.month == 12:
            fecha_corte = date(fecha_inicio.year + 1, 1, 1)
        else:
            fecha_corte = date(fecha_inicio.year, fecha_inicio.month + 1, 1)

    corte_valido = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_corte.isoformat(),
            "corte_dia": 1,
        },
        headers=auth_headers,
    )
    assert corte_valido.status_code == 201
    assert corte_valido.json()["corte_dia"] == 1

    fecha_corte_15 = date(fecha_inicio.year, fecha_inicio.month, 15)
    if fecha_corte_15 <= fecha_inicio:
        if fecha_inicio.month == 12:
            fecha_corte_15 = date(fecha_inicio.year + 1, 1, 15)
        else:
            fecha_corte_15 = date(fecha_inicio.year, fecha_inicio.month + 1, 15)
    corte_15_valido = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_corte_15.isoformat(),
            "corte_dia": 15,
        },
        headers=auth_headers,
    )
    assert corte_15_valido.status_code == 201
    assert corte_15_valido.json()["corte_dia"] == 15

    corte_invalido = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_corte.isoformat(),
            "corte_dia": 15,
        },
        headers=auth_headers,
    )
    assert corte_invalido.status_code == 422


def test_editar_corte_y_vencimiento_conserva_pagos_del_periodo(
    client, auth_headers
):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "44445559",
            "nombre_completo": "Alumno edición de corte",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan editable", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    inicio = date.today()

    def siguiente_corte(dia):
        candidato = date(inicio.year, inicio.month, dia)
        if candidato < inicio:
            if inicio.month == 12:
                candidato = date(inicio.year + 1, 1, dia)
            else:
                candidato = date(inicio.year, inicio.month + 1, dia)
        return candidato

    corte_inicial = 1
    fin_inicial = siguiente_corte(corte_inicial)
    suscripcion = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": inicio.isoformat(),
            "fecha_fin": fin_inicial.isoformat(),
            "corte_dia": corte_inicial,
        },
        headers=auth_headers,
    ).json()
    pago = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 50000,
            "fecha_pago": inicio.isoformat(),
            "metodo_pago": "NEQUI",
        },
        headers=auth_headers,
    )
    assert pago.status_code == 201

    nuevo_corte = 15 if corte_inicial == 1 else 1
    nuevo_fin = siguiente_corte(nuevo_corte)
    actualizado = client.put(
        f"/suscripciones/{suscripcion['id']}",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": inicio.isoformat(),
            "fecha_fin": nuevo_fin.isoformat(),
            "corte_dia": nuevo_corte,
        },
        headers=auth_headers,
    )
    assert actualizado.status_code == 200
    assert actualizado.json()["corte_dia"] == nuevo_corte
    assert actualizado.json()["fecha_fin"] == nuevo_fin.isoformat()
    assert actualizado.json()["estado_pago"] == "Pagada"
    assert actualizado.json()["saldo_pendiente"] == "0.00"


def test_renovar_membresia_extiende_periodo_y_reinicia_saldo(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "44445556",
            "nombre_completo": "Alumno renovación",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan renovable", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    suscripcion = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": (date.today() - timedelta(days=31)).isoformat(),
            "fecha_fin": (date.today() - timedelta(days=1)).isoformat(),
        },
        headers=auth_headers,
    ).json()

    renovada = client.post(
        f"/suscripciones/{suscripcion['id']}/renovar",
        headers=auth_headers,
    )

    assert renovada.status_code == 200
    assert renovada.json()["id"] == suscripcion["id"]
    assert renovada.json()["fecha_inicio"] == date.today().isoformat()
    assert renovada.json()["estado"] == "Activa"
    assert renovada.json()["estado_pago"] == "Pendiente de pago"


def test_editar_plan_conserva_precio_acordado_y_aplica_nuevo_precio_al_renovar(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "44445557",
            "nombre_completo": "Deportista con precio acordado",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan inicial", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    suscripcion_actual = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": date.today().isoformat(),
            "fecha_fin": (date.today() + timedelta(days=30)).isoformat(),
        },
        headers=auth_headers,
    ).json()
    suscripcion_vencida = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": (date.today() - timedelta(days=31)).isoformat(),
            "fecha_fin": (date.today() - timedelta(days=1)).isoformat(),
        },
        headers=auth_headers,
    ).json()

    actualizado = client.put(
        f"/planes/{plan['id']}",
        json={
            "nombre": "Plan actualizado",
            "descripcion": "Nueva descripción",
            "precio": 75000,
            "duracion_dias": 45,
        },
        headers=auth_headers,
    )
    assert actualizado.status_code == 200
    assert actualizado.json()["precio"] == "75000.00"
    assert actualizado.json()["duracion_dias"] == 45

    membresias = {
        item["id"]: item for item in client.get("/suscripciones/", headers=auth_headers).json()
    }
    assert membresias[suscripcion_actual["id"]]["saldo_pendiente"] == "50000.00"
    assert membresias[suscripcion_actual["id"]]["precio_acordado"] == "50000.00"
    assert membresias[suscripcion_actual["id"]]["fecha_fin"] == (
        date.today() + timedelta(days=30)
    ).isoformat()
    pago_superior_al_precio_acordado = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion_actual["id"],
            "monto": 60000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "DAVIPLATA",
        },
        headers=auth_headers,
    )
    assert pago_superior_al_precio_acordado.status_code == 400

    renovada = client.post(
        f"/suscripciones/{suscripcion_vencida['id']}/renovar",
        headers=auth_headers,
    )
    assert renovada.status_code == 200
    assert renovada.json()["saldo_pendiente"] == "60000.00"
    assert renovada.json()["fecha_fin"] == (date.today() + timedelta(days=30)).isoformat()

    nueva_membresia = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": (date.today() - timedelta(days=46)).isoformat(),
            "fecha_fin": (date.today() - timedelta(days=1)).isoformat(),
        },
        headers=auth_headers,
    ).json()
    nueva_renovacion = client.post(
        f"/suscripciones/{nueva_membresia['id']}/renovar",
        headers=auth_headers,
    )
    assert nueva_renovacion.status_code == 200
    assert nueva_renovacion.json()["saldo_pendiente"] == "85000.00"
    assert nueva_renovacion.json()["fecha_fin"] == (
        date.today() + timedelta(days=45)
    ).isoformat()


def test_acudiente_solo_ve_saldos_pendientes_de_sus_alumnos(client, auth_headers):
    alumnos = []
    for documento, nombre in (
        ("55550001", "Hijo uno"),
        ("55550002", "Hija dos"),
        ("55550003", "Alumno ajeno"),
    ):
        response = client.post(
            "/alumnos/",
            json={
                "documento": documento,
                "nombre_completo": nombre,
                "categoria": "Juvenil",
            },
            headers=auth_headers,
        )
        assert response.status_code == 201
        alumnos.append(response.json())

    plan = client.post(
        "/planes/",
        json={"nombre": "Plan familiar", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    suscripciones = []
    for alumno in alumnos:
        response = client.post(
            "/suscripciones/",
            json={
                "alumno_id": alumno["id"],
                "plan_id": plan["id"],
                "fecha_inicio": date.today().isoformat(),
                "fecha_fin": (date.today() + timedelta(days=30)).isoformat(),
            },
            headers=auth_headers,
        )
        assert response.status_code == 201
        suscripciones.append(response.json())

    pago = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripciones[0]["id"],
            "monto": 20000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "DAVIPLATA",
        },
        headers=auth_headers,
    )
    assert pago.status_code == 201

    guardian = client.post(
        "/usuarios/",
        json={
            "username": "acudiente-deuda",
            "email": "acudiente-deuda@example.com",
            "password": "secure-pass",
            "rol": "acudiente",
            "alumno_ids": [alumnos[0]["id"], alumnos[1]["id"]],
        },
        headers=auth_headers,
    )
    assert guardian.status_code == 201
    login = client.post(
        "/token",
        data={"username": "acudiente-deuda", "password": "secure-pass"},
    )
    guardian_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    obligaciones = client.get("/portal/mis-obligaciones", headers=guardian_headers)
    assert obligaciones.status_code == 200
    assert {item["alumno_id"] for item in obligaciones.json()} == {
        alumnos[0]["id"],
        alumnos[1]["id"],
    }
    saldos = {item["alumno_id"]: item["saldo_pendiente"] for item in obligaciones.json()}
    assert saldos[alumnos[0]["id"]] == "30000.00"
    assert saldos[alumnos[1]["id"]] == "50000.00"
    assert alumnos[2]["id"] not in saldos


def test_alumno_solo_ve_sus_obligaciones(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "55550004",
            "nombre_completo": "Alumno portal",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    alumno_ajeno = client.post(
        "/alumnos/",
        json={
            "documento": "55550005",
            "nombre_completo": "Alumno ajeno",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan portal alumno", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    for ficha in (alumno, alumno_ajeno):
        response = client.post(
            "/suscripciones/",
            json={
                "alumno_id": ficha["id"],
                "plan_id": plan["id"],
                "fecha_inicio": date.today().isoformat(),
                "fecha_fin": (date.today() + timedelta(days=30)).isoformat(),
            },
            headers=auth_headers,
        )
        assert response.status_code == 201
    cuenta = client.post(
        "/usuarios/",
        json={
            "username": "alumno-deuda",
            "email": "alumno-deuda@example.com",
            "password": "secure-pass",
            "rol": "alumno",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert cuenta.status_code == 201
    login = client.post(
        "/token",
        data={"username": "alumno-deuda", "password": "secure-pass"},
    )
    alumno_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    obligaciones = client.get("/portal/mis-obligaciones", headers=alumno_headers)
    assert obligaciones.status_code == 200
    assert [item["alumno_id"] for item in obligaciones.json()] == [alumno["id"]]


def test_suspension_por_mora_y_reactivacion_tras_pago(
    client, auth_headers, db_session
):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "55550007",
            "nombre_completo": "Deportista en mora",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan en mora", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    suscripcion = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": (date.today() - timedelta(days=45)).isoformat(),
            "fecha_fin": (date.today() + timedelta(days=1)).isoformat(),
        },
        headers=auth_headers,
    ).json()
    usuario = models.UsuarioModel(
        username="deportista-mora",
        email="deportista-mora@example.com",
        hashed_password=auth_router.obtener_password_hash("clave-de-prueba"),
        rol="alumno",
        activo=True,
    )
    db_session.add(usuario)
    db_session.flush()
    db_session.add(models.UsuarioAlumnoModel(
        usuario_id=usuario.id,
        alumno_id=alumno["id"],
    ))
    db_session.commit()
    login_inicial = client.post(
        "/token",
        data={"username": usuario.username, "password": "clave-de-prueba"},
    )
    assert login_inicial.status_code == 200
    headers_deportista = {
        "Authorization": f"Bearer {login_inicial.json()['access_token']}"
    }

    db_session.query(models.SuscripcionModel).filter_by(
        id=suscripcion["id"]
    ).update({"fecha_fin": date.today() - timedelta(days=15)})
    db_session.commit()
    consulta = client.get("/auth/me", headers=headers_deportista)
    assert consulta.status_code == 401
    db_session.expire_all()
    usuario = db_session.query(models.UsuarioModel).filter_by(
        username="deportista-mora"
    ).one()
    assert usuario.activo is False
    assert usuario.desactivado_por_mora is True

    pago = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 60000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "NEQUI",
        },
        headers=auth_headers,
    )
    assert pago.status_code == 201
    login_reactivado = client.post(
        "/token",
        data={"username": "deportista-mora", "password": "clave-de-prueba"},
    )
    assert login_reactivado.status_code == 200
    db_session.expire_all()
    usuario = db_session.query(models.UsuarioModel).filter_by(
        username="deportista-mora"
    ).one()
    assert usuario.activo is True
    assert usuario.desactivado_por_mora is False
    assert client.get("/auth/me", headers=headers_deportista).status_code == 401


def test_plan_se_puede_desactivar_y_activar_y_no_asignar_inactivo(
    client, auth_headers
):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "55550006",
            "nombre_completo": "Deportista plan activo",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan alterno", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()

    desactivado = client.patch(
        f"/planes/{plan['id']}/estado",
        json={"activo": False},
        headers=auth_headers,
    )
    assert desactivado.status_code == 200
    assert desactivado.json()["activo"] is False

    nueva_membresia = client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": date.today().isoformat(),
            "fecha_fin": (date.today() + timedelta(days=30)).isoformat(),
        },
        headers=auth_headers,
    )
    assert nueva_membresia.status_code == 409

    activado = client.patch(
        f"/planes/{plan['id']}/estado",
        json={"activo": True},
        headers=auth_headers,
    )
    assert activado.status_code == 200
    assert activado.json()["activo"] is True
