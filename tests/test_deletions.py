from datetime import date, timedelta


def test_delete_pago_and_protect_plan_with_subscriptions(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "22223333",
            "nombre_completo": "Alumno de pago",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Mensual", "precio": 50000, "duracion_dias": 30},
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

    pago_id = pago.json()["id"]
    assert client.delete(f"/pagos/{pago_id}").status_code == 401
    assert client.delete(f"/pagos/{pago_id}", headers=auth_headers).status_code == 204
    assert client.delete(f"/planes/{plan['id']}", headers=auth_headers).status_code == 409


def test_delete_plan_without_subscriptions(client, auth_headers):
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan sin alumnos", "precio": 30000, "duracion_dias": 30},
        headers=auth_headers,
    ).json()

    assert client.delete(f"/planes/{plan['id']}", headers=auth_headers).status_code == 204
