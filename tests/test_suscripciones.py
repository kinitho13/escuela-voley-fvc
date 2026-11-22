from datetime import date, timedelta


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
    assert suscripcion["saldo_pendiente"] == "50000.00"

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
