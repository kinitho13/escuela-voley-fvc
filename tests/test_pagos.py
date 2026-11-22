from datetime import date, timedelta


def test_pago_actualiza_estado_y_rechaza_pagos_excesivos(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "55556666",
            "nombre_completo": "Alumno pago",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan cobrado", "precio": 50000, "duracion_dias": 30},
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

    pago_parcial = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 20000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Efectivo",
        },
        headers=auth_headers,
    )
    assert pago_parcial.status_code == 201
    estado_abono = client.get("/suscripciones/", headers=auth_headers).json()[0]
    assert estado_abono["estado_pago"] == "Abono"
    assert estado_abono["saldo_pendiente"] == "30000.00"

    pago_final = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 30000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Efectivo",
        },
        headers=auth_headers,
    )
    assert pago_final.status_code == 201
    estado_pagado = client.get("/suscripciones/", headers=auth_headers).json()[0]
    assert estado_pagado["estado_pago"] == "Pagada"
    assert estado_pagado["saldo_pendiente"] == "0.00"

    exceso = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 1,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Efectivo",
        },
        headers=auth_headers,
    )
    assert exceso.status_code == 409


def test_pago_masivo_cobra_saldos_completos_y_omite_pagos_no_aplicables(client, auth_headers):
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan masivo", "precio": 50000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()
    plan_cortesia = client.post(
        "/planes/",
        json={"nombre": "Plan cortesía", "precio": 0, "duracion_dias": 30},
        headers=auth_headers,
    ).json()

    def crear_suscripcion(documento, nombre, plan_id):
        alumno = client.post(
            "/alumnos/",
            json={"documento": documento, "nombre_completo": nombre, "categoria": "Juvenil"},
            headers=auth_headers,
        ).json()
        return client.post(
            "/suscripciones/",
            json={
                "alumno_id": alumno["id"],
                "plan_id": plan_id,
                "fecha_inicio": date.today().isoformat(),
                "fecha_fin": (date.today() + timedelta(days=30)).isoformat(),
            },
            headers=auth_headers,
        ).json()

    parcial = crear_suscripcion("55556670", "Pago parcial", plan["id"])
    pendiente = crear_suscripcion("55556671", "Pago completo", plan["id"])
    pagada = crear_suscripcion("55556672", "Ya pagado", plan["id"])
    cortesia = crear_suscripcion("55556673", "Cortesía", plan_cortesia["id"])

    for suscripcion, monto in ((parcial, 15000), (pagada, 50000)):
        assert client.post(
            "/pagos/",
            json={
                "suscripcion_id": suscripcion["id"],
                "monto": monto,
                "fecha_pago": date.today().isoformat(),
                "metodo_pago": "Efectivo",
            },
            headers=auth_headers,
        ).status_code == 201

    response = client.post(
        "/pagos/masivo",
        json={
            "suscripcion_ids": [parcial["id"], pendiente["id"], pagada["id"], cortesia["id"]],
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Transferencia",
            "referencia": "JORNADA-1",
        },
        headers=auth_headers,
    )

    assert response.status_code == 201
    data = response.json()
    assert data["registrados"] == 2
    assert data["omitidos"] == 2
    importes = {item["suscripcion_id"]: item["monto"] for item in data["resultados"] if item["estado"] == "registrado"}
    assert importes == {parcial["id"]: "35000.00", pendiente["id"]: "50000.00"}

    pagos = client.get("/pagos/", headers=auth_headers).json()
    pagos_masivos = [pago for pago in pagos if pago["referencia"] == "JORNADA-1"]
    assert len(pagos_masivos) == 2
    assert all(pago["metodo_pago"] == "Transferencia" for pago in pagos_masivos)

    duplicados = client.post(
        "/pagos/masivo",
        json={
            "suscripcion_ids": [pendiente["id"], pendiente["id"]],
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Efectivo",
        },
        headers=auth_headers,
    )
    assert duplicados.status_code == 422
