from datetime import date, timedelta


def crear_alumno(client, headers):
    return client.post(
        "/alumnos/",
        json={"documento": "99001122", "nombre_completo": "Deportista", "categoria": "Juvenil"},
        headers=headers,
    ).json()


def test_colaborador_gestiona_estudiantes_y_membresias_pero_no_pagos_ni_cuentas(client, auth_headers):
    usuario = client.post(
        "/usuarios/",
        json={
            "username": "colaborador",
            "email": "colaborador@example.com",
            "password": "colaborador-pass",
            "rol": "colaborador",
        },
        headers=auth_headers,
    )
    assert usuario.status_code == 201
    login = client.post(
        "/token",
        data={"username": "colaborador", "password": "colaborador-pass"},
    )
    colaborador_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    alumno = crear_alumno(client, colaborador_headers)
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan protegido", "precio": 50000, "duracion_dias": 30},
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
        headers=colaborador_headers,
    )

    assert suscripcion.status_code == 201
    assert client.get("/pagos/", headers=colaborador_headers).status_code == 200
    assert client.get("/usuarios/", headers=colaborador_headers).status_code == 403
    assert client.get("/respaldos/descargar", headers=colaborador_headers).status_code == 403
    assert client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion.json()["id"],
            "monto": 50000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Efectivo",
        },
        headers=colaborador_headers,
    ).status_code == 403
    assert client.post(
        "/pagos/masivo",
        json={
            "suscripcion_ids": [suscripcion.json()["id"]],
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Efectivo",
        },
        headers=colaborador_headers,
    ).status_code == 403
    assert client.post(
        "/planes/",
        json={"nombre": "No permitido", "precio": 1, "duracion_dias": 1},
        headers=colaborador_headers,
    ).status_code == 403


def test_no_se_puede_desactivar_al_ultimo_administrador(client, auth_headers):
    actual = client.get("/auth/me", headers=auth_headers).json()
    response = client.put(
        f"/usuarios/{actual['id']}",
        json={
            "username": actual["username"],
            "email": actual["email"],
            "rol": "colaborador",
            "activo": True,
        },
        headers=auth_headers,
    )
    assert response.status_code == 409
    assert client.get("/auth/me", headers=auth_headers).status_code == 200


def test_usuario_inactivo_no_puede_iniciar_sesion(client, auth_headers):
    usuario = client.post(
        "/usuarios/",
        json={
            "username": "desactivado",
            "email": "desactivado@example.com",
            "password": "colaborador-pass",
            "rol": "colaborador",
        },
        headers=auth_headers,
    ).json()
    actualizado = client.put(
        f"/usuarios/{usuario['id']}",
        json={
            "username": usuario["username"],
            "email": usuario["email"],
            "rol": usuario["rol"],
            "activo": False,
        },
        headers=auth_headers,
    )
    login = client.post(
        "/token",
        data={"username": "desactivado", "password": "colaborador-pass"},
    )
    assert actualizado.status_code == 200
    assert login.status_code == 401
