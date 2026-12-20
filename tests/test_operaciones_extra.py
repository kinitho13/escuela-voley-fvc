import json
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

import models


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
            "metodo_pago": "NEQUI",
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
            "metodo_pago": "DAVIPLATA",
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
            "metodo_pago": "NEQUI",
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
    assert workbook.sheetnames == ["Deportistas", "Membresías", "Pagos", "Ingresos y gastos"]
    assert next(workbook["Deportistas"].values)[0:3] == ("ID", "Documento", "Nombre completo")
    workbook.close()

    respaldo = client.get("/respaldos/descargar", headers=auth_headers)
    assert respaldo.status_code == 200
    datos = json.loads(respaldo.content)
    assert "alumnos" in datos["tablas"]
    assert "asistencias" in datos["tablas"]
    assert datos["tablas"]["usuarios"][0]["username"] == "test-admin"
    assert "hashed_password" not in datos["tablas"]["usuarios"][0]


def test_exporta_reporte_individual_sin_incluir_otros_deportistas(client, auth_headers):
    objetivo = crear_alumno(client, auth_headers, "92000001", "Reporte individual")
    otro = crear_alumno(client, auth_headers, "92000002", "Deportista ajeno")
    plan = crear_plan(client, auth_headers)
    membresia_objetivo = crear_suscripcion(client, auth_headers, objetivo, plan)
    membresia_otra = crear_suscripcion(client, auth_headers, otro, plan)
    for membresia in (membresia_objetivo, membresia_otra):
        response = client.post(
            "/pagos/",
            json={
                "suscripcion_id": membresia["id"],
                "monto": 50000,
                "fecha_pago": date.today().isoformat(),
                "metodo_pago": "NEQUI",
            },
            headers=auth_headers,
        )
        assert response.status_code == 201

    reporte = client.get(
        f"/reportes/exportar-excel?alumno_id={objetivo['id']}",
        headers=auth_headers,
    )
    assert reporte.status_code == 200
    workbook = load_workbook(BytesIO(reporte.content), read_only=True)
    deportistas = list(workbook["Deportistas"].values)
    membresias = list(workbook["Membresías"].values)
    pagos = list(workbook["Pagos"].values)
    assert [fila[2] for fila in deportistas[1:]] == ["Reporte individual"]
    assert [fila[1] for fila in membresias[1:]] == ["Reporte individual"]
    assert [fila[2] for fila in pagos[1:]] == ["Reporte individual"]
    workbook.close()
    assert client.get(
        "/reportes/exportar-excel?alumno_id=999999",
        headers=auth_headers,
    ).status_code == 404


def test_compra_de_kit_y_movimientos_financieros_clasificados(
    client, auth_headers, db_session
):
    alumno = crear_alumno(client, auth_headers, "92000003", "Compra de kit")
    db_session.add(models.KitProductoModel(
        tipo="Mas",
        nombre="Kit deportivo masculino",
        contenido="Camiseta, pantaloneta y medias",
        precio=Decimal("25000.00"),
        activo=True,
    ))
    db_session.commit()
    usuario = client.post(
        "/usuarios/",
        json={
            "username": "alumno-kit",
            "email": "alumno-kit@example.com",
            "password": "secure-pass",
            "rol": "alumno",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert usuario.status_code == 201
    login = client.post(
        "/token",
        data={"username": "alumno-kit", "password": "secure-pass"},
    )
    alumno_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    catalogo_kits = client.get("/kits/", headers=alumno_headers)
    assert catalogo_kits.status_code == 200
    producto_catalogo = next(item for item in catalogo_kits.json() if item["tipo"] == "Mas")
    assert producto_catalogo["contenido"] == "Camiseta, pantaloneta y medias"
    actualizacion_kit = client.put(
        "/kits/Mas/precio",
        json={
            "nombre": "Kit deportivo masculino",
            "contenido": "Camiseta, pantaloneta, medias y buzo",
            "precio": 25000,
            "activo": True,
        },
        headers=auth_headers,
    )
    assert actualizacion_kit.status_code == 200
    assert actualizacion_kit.json()["contenido"] == "Camiseta, pantaloneta, medias y buzo"

    solicitud = client.post(
        "/kits/solicitudes",
        data={
            "alumno_id": str(alumno["id"]),
            "tipo": "Mas",
            "talla": "M",
            "medio_pago": "DAVIPLATA",
        },
        files={"comprobante": ("kit.pdf", b"%PDF-1.7 soporte", "application/pdf")},
        headers=alumno_headers,
    )
    assert solicitud.status_code == 201
    solicitudes_admin = client.get("/kits/solicitudes", headers=auth_headers)
    assert solicitudes_admin.status_code == 200
    assert solicitudes_admin.json()[0]["tipo_kit"] == "Kit deportivo masculino"
    aprobada = client.post(
        f"/kits/solicitudes/{solicitud.json()['id']}/aprobar",
        headers=auth_headers,
    )
    assert aprobada.status_code == 200
    acudiente = client.post(
        "/usuarios/",
        json={
            "username": "acudiente-kit",
            "email": "acudiente-kit@example.com",
            "password": "secure-pass",
            "rol": "acudiente",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert acudiente.status_code == 201
    login_acudiente = client.post(
        "/token",
        data={"username": "acudiente-kit", "password": "secure-pass"},
    )
    acudiente_headers = {
        "Authorization": f"Bearer {login_acudiente.json()['access_token']}"
    }
    compras_acudiente = client.get("/kits/mis-solicitudes", headers=acudiente_headers)
    assert compras_acudiente.status_code == 200
    assert compras_acudiente.json()[0]["estado"] == "Aprobada"

    gasto = client.post(
        "/finanzas/movimientos",
        json={
            "tipo": "Gasto",
            "categoria": "Gastos de administración y ventas",
            "concepto": "Arriendo",
            "monto": 10000,
            "fecha": date.today().isoformat(),
        },
        headers=auth_headers,
    )
    assert gasto.status_code == 201
    resumen = client.get("/finanzas/resumen", headers=auth_headers)
    assert resumen.status_code == 200
    assert resumen.json()["ingresos"] == 25000
    assert resumen.json()["gastos"] == 10000
    assert resumen.json()["resultado_neto"] == 15000
