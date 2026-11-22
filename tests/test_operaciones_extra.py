import json
from datetime import date, timedelta
from io import BytesIO

from openpyxl import load_workbook


def crear_alumno(client, headers, documento, nombre):
    return client.post(
        "/alumnos/",
        json={"documento": documento, "nombre_completo": nombre, "categoria": "Juvenil"},
        headers=headers,
    ).json()


def crear_plan(client, headers, precio=50000):
    return client.post(
        "/planes/",
        json={"nombre": "Plan mensual", "precio": precio, "duracion_dias": 30},
        headers=headers,
    ).json()


def crear_suscripcion(client, headers, alumno, plan, dias_fin=30):
    return client.post(
        "/suscripciones/",
        json={
            "alumno_id": alumno["id"],
            "plan_id": plan["id"],
            "fecha_inicio": date.today().isoformat(),
            "fecha_fin": (date.today() + timedelta(days=dias_fin)).isoformat(),
        },
        headers=headers,
    ).json()


def test_alertas_muestran_deuda_y_vencimiento_en_tres_dias(client, auth_headers):
    plan = crear_plan(client, auth_headers)
    por_vencer = crear_alumno(client, auth_headers, "12000001", "Por vencer")
    suscripcion_alerta = crear_suscripcion(client, auth_headers, por_vencer, plan, dias_fin=2)

    al_dia = crear_alumno(client, auth_headers, "12000002", "Al día")
    suscripcion_al_dia = crear_suscripcion(client, auth_headers, al_dia, plan, dias_fin=4)
    pago = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion_al_dia["id"],
            "monto": 50000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Efectivo",
        },
        headers=auth_headers,
    )
    assert pago.status_code == 201

    response = client.get("/suscripciones/alertas?dias=3", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert data["dias_aviso"] == 3
    assert data["total"] == 1
    assert data["alertas"][0]["suscripcion_id"] == suscripcion_alerta["id"]
    assert set(data["alertas"][0]["motivos"]) == {"Pendiente de pago", "Próximo vencimiento"}


def test_historial_estudiante_incluye_membresias_y_pagos(client, auth_headers):
    alumno = crear_alumno(client, auth_headers, "12000003", "Historial vóley")
    plan = crear_plan(client, auth_headers)
    suscripcion = crear_suscripcion(client, auth_headers, alumno, plan)
    client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 20000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Transferencia",
            "referencia": "REF-1",
        },
        headers=auth_headers,
    )

    response = client.get(f"/alumnos/{alumno['id']}/historial", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert data["alumno"]["nombre_completo"] == "Historial vóley"
    assert data["membresias"][0]["estado_pago"] == "Abono"
    assert data["pagos"][0]["referencia"] == "REF-1"
    assert data["pagos"][0]["monto"] == "20000.00"


def test_recibo_pago_es_imprimible_y_escapa_datos(client, auth_headers):
    alumno = crear_alumno(client, auth_headers, "12000004", "Vóley <Seguro>")
    plan = crear_plan(client, auth_headers)
    suscripcion = crear_suscripcion(client, auth_headers, alumno, plan)
    pago = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 50000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "Efectivo",
        },
        headers=auth_headers,
    ).json()

    response = client.get(f"/pagos/{pago['id']}/recibo", headers=auth_headers)

    assert response.status_code == 200
    assert "Vóley &lt;Seguro&gt;" in response.text
    assert "window.print()" in response.text
    assert "$50.000,00 COP" in response.text


def test_exporta_reporte_excel_y_respaldo_sin_hashes(client, auth_headers):
    crear_alumno(client, auth_headers, "12000005", "Exportación")
    reporte = client.get("/reportes/exportar-excel", headers=auth_headers)

    assert reporte.status_code == 200
    workbook = load_workbook(BytesIO(reporte.content), read_only=True)
    assert workbook.sheetnames == ["Estudiantes", "Membresías", "Pagos"]
    assert next(workbook["Estudiantes"].values)[0:3] == ("ID", "Documento", "Nombre completo")
    workbook.close()

    respaldo = client.get("/respaldos/descargar", headers=auth_headers)
    assert respaldo.status_code == 200
    datos = json.loads(respaldo.content)
    assert "alumnos" in datos["tablas"]
    assert "asistencias" in datos["tablas"]
    assert datos["tablas"]["usuarios"][0]["username"] == "test-admin"
    assert "hashed_password" not in datos["tablas"]["usuarios"][0]
