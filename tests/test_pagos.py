import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import create_engine, inspect, text

from main import actualizar_esquema_transacciones_wompi
from routers import pagos as pagos_router
import models


def test_pago_aprobado_notifica_a_usuario_y_administrador(monkeypatch):
    envios = []
    monkeypatch.setenv("PAYMENT_ALERT_EMAIL", "fvcvoley@gmail.com")
    monkeypatch.setattr(
        pagos_router,
        "enviar_correo",
        lambda destinatario, asunto, cuerpo: envios.append(destinatario),
    )
    usuario = SimpleNamespace(email="acudiente@example.com")
    pago = SimpleNamespace(
        id=1,
        monto=Decimal("25000.00"),
        metodo_pago="Wompi",
        referencia="WOMPI-REF-1",
    )

    assert pagos_router._notificar_pago_aprobado(usuario, pago) is True
    assert envios == ["acudiente@example.com", "fvcvoley@gmail.com"]


def test_migracion_agrega_vence_en_a_transacciones_wompi_existentes():
    engine = create_engine("sqlite://")
    with engine.begin() as conexion:
        conexion.execute(text("""
            CREATE TABLE transacciones_wompi (
                id INTEGER PRIMARY KEY,
                creado_en DATETIME NOT NULL
            )
        """))
        conexion.execute(text(
            "INSERT INTO transacciones_wompi (id, creado_en) VALUES (1, '2026-12-01 10:00:00')"
        ))

    actualizar_esquema_transacciones_wompi(engine)

    columnas = {columna["name"] for columna in inspect(engine).get_columns("transacciones_wompi")}
    with engine.connect() as conexion:
        vence_en = conexion.execute(text(
            "SELECT vence_en FROM transacciones_wompi WHERE id = 1"
        )).scalar_one()
    assert "vence_en" in columnas
    assert vence_en == "2026-12-01 10:30:00"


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
            "metodo_pago": "NEQUI",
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
            "metodo_pago": "NEQUI",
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
            "metodo_pago": "NEQUI",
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
                "metodo_pago": "NEQUI",
            },
            headers=auth_headers,
        ).status_code == 201

    response = client.post(
        "/pagos/masivo",
        json={
            "suscripcion_ids": [parcial["id"], pendiente["id"], pagada["id"], cortesia["id"]],
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "DAVIPLATA",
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
    assert all(pago["metodo_pago"] == "DAVIPLATA" for pago in pagos_masivos)

    duplicados = client.post(
        "/pagos/masivo",
        json={
            "suscripcion_ids": [pendiente["id"], pendiente["id"]],
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "NEQUI",
        },
        headers=auth_headers,
    )
    assert duplicados.status_code == 422


def _crear_membresia(client, auth_headers, documento, nombre):
    alumno = client.post(
        "/alumnos/",
        json={"documento": documento, "nombre_completo": nombre, "categoria": "Juvenil"},
        headers=auth_headers,
    ).json()
    plan = client.post(
        "/planes/",
        json={"nombre": "Plan transferencia", "precio": 50000, "duracion_dias": 30},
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
    return alumno, suscripcion


def _crear_acceso_alumno(client, auth_headers, alumno, username):
    response = client.post(
        "/usuarios/",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "secure-pass",
            "rol": "alumno",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    login = client.post("/token", data={"username": username, "password": "secure-pass"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _habilitar_transferencias(client, auth_headers):
    return client.put(
        "/pagos/configuracion",
        json={
            "banco": "Banco de prueba",
            "tipo_cuenta": "Ahorros",
            "numero_cuenta": "000123456",
            "titular": "Escuela de prueba",
            "documento_titular": "123",
            "instrucciones": "Incluye el nombre del alumno.",
            "activo": True,
        },
        headers=auth_headers,
    )


def test_pago_extemporaneo_exige_saldo_completo_con_recargo(client, auth_headers):
    alumno, suscripcion = _crear_membresia(
        client, auth_headers, "55557770", "Alumno pago extemporáneo"
    )
    alumno_headers = _crear_acceso_alumno(
        client, auth_headers, alumno, "alumno-pago-extemporaneo"
    )
    fecha_fin = date.today() - timedelta(days=1)
    actualizado = client.put(
        f"/suscripciones/{suscripcion['id']}",
        json={
            "alumno_id": alumno["id"],
            "plan_id": suscripcion["plan_id"],
            "fecha_inicio": (fecha_fin - timedelta(days=30)).isoformat(),
            "fecha_fin": fecha_fin.isoformat(),
        },
        headers=auth_headers,
    )
    assert actualizado.status_code == 200
    obligacion = client.get(
        "/portal/mis-obligaciones", headers=alumno_headers
    ).json()[0]
    assert obligacion["recargo_extemporaneo"] == "10000.00"
    assert obligacion["saldo_pendiente"] == "60000.00"

    anterior = client.post(
        "/portal/solicitudes-pago",
        data={
            "suscripcion_id": suscripcion["id"],
            "monto": "50000",
            "medio_pago": "NEQUI",
        },
        files={"comprobante": ("comprobante.pdf", b"%PDF-1.7 soporte", "application/pdf")},
        headers=alumno_headers,
    )
    assert anterior.status_code == 409

    completo = client.post(
        "/portal/solicitudes-pago",
        data={
            "suscripcion_id": suscripcion["id"],
            "monto": "60000",
            "medio_pago": "DAVIPLATA",
        },
        files={"comprobante": ("comprobante.pdf", b"%PDF-1.7 soporte", "application/pdf")},
        headers=alumno_headers,
    )
    assert completo.status_code == 201


def test_solicitud_de_transferencia_solo_registra_pago_al_aprobar(
    client, auth_headers, monkeypatch
):
    envios = []
    monkeypatch.setenv("PAYMENT_ALERT_EMAIL", "fvcvoley@gmail.com")
    monkeypatch.setattr(
        pagos_router,
        "enviar_correo",
        lambda destinatario, asunto, cuerpo: envios.append(destinatario),
    )
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557771", "Alumno transferencia")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-transferencia")
    acceso_acudiente = client.post(
        "/usuarios/",
        json={
            "username": "acudiente-transferencia",
            "email": "acudiente-transferencia@example.com",
            "password": "secure-pass",
            "rol": "acudiente",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert acceso_acudiente.status_code == 201
    login_acudiente = client.post(
        "/token",
        data={"username": "acudiente-transferencia", "password": "secure-pass"},
    )
    acudiente_headers = {
        "Authorization": f"Bearer {login_acudiente.json()['access_token']}"
    }
    assert _habilitar_transferencias(client, auth_headers).status_code == 200

    config = client.get("/portal/configuracion-pago", headers=alumno_headers)
    assert config.status_code == 200
    assert config.json()["numero_cuenta"] == "000123456"
    obligaciones = client.get("/portal/mis-obligaciones", headers=alumno_headers)
    assert obligaciones.status_code == 200
    assert obligaciones.json()[0]["suscripcion_id"] == suscripcion["id"]

    solicitud = client.post(
        "/portal/solicitudes-pago",
        data={
            "suscripcion_id": suscripcion["id"],
            "monto": "25000",
            "medio_pago": "NEQUI",
            "referencia": "TRF-001",
        },
        files={"comprobante": ("comprobante.pdf", b"%PDF-1.7 comprobante", "application/pdf")},
        headers=alumno_headers,
    )
    assert solicitud.status_code == 201
    assert client.get("/pagos/", headers=auth_headers).json() == []
    assert client.get("/pagos/solicitudes", headers=auth_headers).json()[0]["estado"] == "Pendiente"
    comprobante = client.get(
        f"/pagos/solicitudes/{solicitud.json()['id']}/comprobante",
        headers=auth_headers,
    )
    assert comprobante.status_code == 200
    assert comprobante.content.startswith(b"%PDF-")

    aprobado = client.post(
        f"/pagos/solicitudes/{solicitud.json()['id']}/aprobar",
        headers=auth_headers,
    )
    assert aprobado.status_code == 200
    assert aprobado.json()["estado"] == "Aprobada"
    assert aprobado.json()["correo_notificado"] is True
    assert sorted(envios) == ["alumno-transferencia@example.com", "fvcvoley@gmail.com"]
    pagos = client.get("/pagos/", headers=auth_headers).json()
    assert len(pagos) == 1
    assert pagos[0]["monto"] == "25000.00"
    assert client.post(
        f"/pagos/solicitudes/{solicitud.json()['id']}/aprobar",
        headers=auth_headers,
    ).status_code == 409
    historial = client.get("/portal/mis-solicitudes-pago", headers=alumno_headers)
    assert historial.status_code == 200
    assert historial.json()[0]["alumno_id"] == alumno["id"]
    assert historial.json()[0]["estado"] == "Aprobada"
    assert historial.json()[0]["plan"] == "Plan transferencia"
    assert historial.json()[0]["revisado_en"]
    historial_acudiente = client.get(
        "/portal/mis-solicitudes-pago", headers=acudiente_headers
    )
    assert historial_acudiente.status_code == 200
    assert historial_acudiente.json()[0]["estado"] == "Aprobada"
    assert historial_acudiente.json()[0]["revisado_en"] == historial.json()[0]["revisado_en"]

    ingreso = next(
        item for item in client.get(
            "/finanzas/movimientos", headers=auth_headers
        ).json()
        if item["pago_id"] == pagos[0]["id"]
    )
    eliminado = client.delete(
        f"/finanzas/movimientos/{ingreso['id']}",
        headers=auth_headers,
    )
    assert eliminado.status_code == 204
    assert client.get("/pagos/", headers=auth_headers).json() == []
    assert client.get("/pagos/solicitudes", headers=auth_headers).json()[0]["estado"] == "Pendiente"
    assert client.get(
        "/portal/mis-solicitudes-pago", headers=alumno_headers
    ).json()[0]["estado"] == "Pendiente"


def test_solicitud_no_vinculada_y_comprobante_invalido_no_se_aceptan(client, auth_headers):
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557772", "Alumno vinculado")
    otro_alumno, otra_suscripcion = _crear_membresia(client, auth_headers, "55557773", "Alumno no vinculado")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-vinculado")
    assert _habilitar_transferencias(client, auth_headers).status_code == 200

    archivos_invalidos = client.post(
        "/portal/solicitudes-pago",
        data={"suscripcion_id": suscripcion["id"], "monto": "1000", "medio_pago": "NEQUI"},
        files={"comprobante": ("comprobante.txt", b"no es un comprobante", "text/plain")},
        headers=alumno_headers,
    )
    assert archivos_invalidos.status_code == 400
    archivo_grande = client.post(
        "/portal/solicitudes-pago",
        data={"suscripcion_id": suscripcion["id"], "monto": "1000", "medio_pago": "NEQUI"},
        files={"comprobante": ("comprobante.pdf", b"%PDF-" + b"x" * (5 * 1024 * 1024), "application/pdf")},
        headers=alumno_headers,
    )
    assert archivo_grande.status_code == 413
    no_vinculada = client.post(
        "/portal/solicitudes-pago",
        data={"suscripcion_id": otra_suscripcion["id"], "monto": "1000", "medio_pago": "NEQUI"},
        files={"comprobante": ("comprobante.pdf", b"%PDF-1.7 comprobante", "application/pdf")},
        headers=alumno_headers,
    )
    assert no_vinculada.status_code == 404
    assert otro_alumno["id"] != alumno["id"]
    guardian = client.post(
        "/usuarios/",
        json={
            "username": "acudiente-transferencia",
            "email": "acudiente-transferencia@example.com",
            "password": "secure-pass",
            "rol": "acudiente",
            "alumno_ids": [otro_alumno["id"]],
        },
        headers=auth_headers,
    )
    assert guardian.status_code == 201
    login = client.post(
        "/token",
        data={"username": "acudiente-transferencia", "password": "secure-pass"},
    )
    guardian_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    solicitud_acudiente = client.post(
        "/portal/solicitudes-pago",
        data={"suscripcion_id": otra_suscripcion["id"], "monto": "1000", "medio_pago": "NEQUI"},
        files={"comprobante": ("comprobante.jpg", b"\xff\xd8\xffprueba", "image/jpeg")},
        headers=guardian_headers,
    )
    assert solicitud_acudiente.status_code == 201
    solicitud_id = solicitud_acudiente.json()["id"]
    comprobante_acudiente = client.get(
        f"/portal/mis-solicitudes-pago/{solicitud_id}/comprobante",
        headers=guardian_headers,
    )
    assert comprobante_acudiente.status_code == 200
    assert comprobante_acudiente.content.startswith(b"\xff\xd8\xff")
    assert client.get(
        f"/portal/mis-solicitudes-pago/{solicitud_id}/comprobante",
        headers=alumno_headers,
    ).status_code == 404
    assert client.get("/pagos/", headers=auth_headers).json() == []


def test_rechazar_solicitud_no_registra_pago_y_expone_motivo_al_alumno(client, auth_headers):
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557774", "Alumno rechazo")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-rechazo")
    assert _habilitar_transferencias(client, auth_headers).status_code == 200
    solicitud = client.post(
        "/portal/solicitudes-pago",
        data={"suscripcion_id": suscripcion["id"], "monto": "10000", "medio_pago": "NEQUI"},
        files={"comprobante": ("comprobante.png", b"\x89PNG\r\n\x1a\nprueba", "image/png")},
        headers=alumno_headers,
    )
    assert solicitud.status_code == 201

    rechazado = client.post(
        f"/pagos/solicitudes/{solicitud.json()['id']}/rechazar",
        json={"observacion": "No se puede leer el comprobante."},
        headers=auth_headers,
    )
    assert rechazado.status_code == 200
    assert client.get("/pagos/", headers=auth_headers).json() == []
    historial = client.get("/portal/mis-solicitudes-pago", headers=alumno_headers).json()
    assert historial[0]["estado"] == "Rechazada"
    assert historial[0]["observacion_admin"] == "No se puede leer el comprobante."


def test_solicitud_nequi_no_depende_de_configuracion_legacy(client, auth_headers):
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557775", "Alumno NEQUI")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-nequi")
    solicitud = client.post(
        "/portal/solicitudes-pago",
        data={"suscripcion_id": suscripcion["id"], "monto": "1000", "medio_pago": "NEQUI"},
        files={"comprobante": ("comprobante.pdf", b"%PDF-1.7 comprobante", "application/pdf")},
        headers=alumno_headers,
    )
    assert solicitud.status_code == 201
    assert client.get("/pagos/solicitudes", headers=auth_headers).json()[0]["medio_pago"] == "NEQUI"


def test_aprobacion_revalida_el_saldo_antes_de_registrar_pago(client, auth_headers):
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557776", "Alumno saldo actualizado")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-saldo-actualizado")
    assert _habilitar_transferencias(client, auth_headers).status_code == 200
    solicitud = client.post(
        "/portal/solicitudes-pago",
        data={"suscripcion_id": suscripcion["id"], "monto": "40000", "medio_pago": "NEQUI"},
        files={"comprobante": ("comprobante.pdf", b"%PDF-1.7 comprobante", "application/pdf")},
        headers=alumno_headers,
    )
    assert solicitud.status_code == 201
    pago_externo = client.post(
        "/pagos/",
        json={
            "suscripcion_id": suscripcion["id"],
            "monto": 20000,
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "NEQUI",
        },
        headers=auth_headers,
    )
    assert pago_externo.status_code == 201

    aprobado = client.post(
        f"/pagos/solicitudes/{solicitud.json()['id']}/aprobar",
        headers=auth_headers,
    )
    assert aprobado.status_code == 409
    assert len(client.get("/pagos/", headers=auth_headers).json()) == 1
    solicitud_pendiente = client.get("/pagos/solicitudes", headers=auth_headers).json()
    assert solicitud_pendiente[0]["estado"] == "Pendiente"


def _configurar_wompi(monkeypatch):
    monkeypatch.setenv("WOMPI_PUBLIC_KEY", "pub_test_prueba")
    monkeypatch.setenv("WOMPI_INTEGRITY_SECRET", "integridad-de-prueba")
    monkeypatch.setenv("WOMPI_EVENTS_SECRET", "eventos-de-prueba")


def _evento_wompi(referencia, monto_centavos, estado="APPROVED"):
    datos = {
        "transaction": {
            "id": "wompi-transaction-test",
            "reference": referencia,
            "status": estado,
            "amount_in_cents": monto_centavos,
            "currency": "COP",
        }
    }
    timestamp = 1234567890
    propiedades = ["transaction.id", "transaction.status", "transaction.amount_in_cents"]
    cadena = "".join(
        str(datos["transaction"][propiedad.removeprefix("transaction.")])
        for propiedad in propiedades
    ) + str(timestamp) + "eventos-de-prueba"
    checksum = hashlib.sha256(cadena.encode()).hexdigest()
    return {
        "event": "transaction.updated",
        "data": datos,
        "environment": "test",
        "signature": {"properties": propiedades, "checksum": checksum},
        "timestamp": timestamp,
    }


def _crear_transaccion_wompi_heredada(db_session, username, suscripcion_id):
    usuario = db_session.query(models.UsuarioModel).filter_by(username=username).one()
    transaccion = models.TransaccionWompiModel(
        usuario_id=usuario.id,
        suscripcion_id=suscripcion_id,
        referencia=f"FVC-LEGACY-{username}",
        monto=Decimal("50000.00"),
        vence_en=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    db_session.add(transaccion)
    db_session.commit()
    return {
        "reference": transaccion.referencia,
        "amount_in_cents": int(transaccion.monto * 100),
    }


def test_wompi_confirma_pago_por_webhook_firmado_y_usuario_ve_recibo(
    client, auth_headers, db_session, monkeypatch
):
    _configurar_wompi(monkeypatch)
    envios = []
    monkeypatch.setenv("PAYMENT_ALERT_EMAIL", "fvcvoley@gmail.com")
    monkeypatch.setattr(
        pagos_router,
        "enviar_correo",
        lambda destinatario, asunto, cuerpo: envios.append(destinatario),
    )
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557777", "Alumno Wompi")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-wompi")

    transaccion = _crear_transaccion_wompi_heredada(
        db_session, "alumno-wompi", suscripcion["id"]
    )
    checkout = client.post(
        "/portal/wompi/checkout",
        json={"suscripcion_id": suscripcion["id"]},
        headers=alumno_headers,
    )
    assert checkout.status_code == 410
    checkout_repetido = client.post(
        "/portal/wompi/checkout",
        json={"suscripcion_id": suscripcion["id"]},
        headers=alumno_headers,
    )
    assert checkout_repetido.status_code == 410

    evento = _evento_wompi(transaccion["reference"], transaccion["amount_in_cents"])
    aprobacion = client.post(
        "/webhooks/wompi",
        json=evento,
        headers={"X-Event-Checksum": evento["signature"]["checksum"]},
    )
    assert aprobacion.status_code == 200
    assert aprobacion.json()["pago_id"]
    assert aprobacion.json()["correo_notificado"] is True
    assert sorted(envios) == ["alumno-wompi@example.com", "fvcvoley@gmail.com"]
    assert client.get("/webhooks/wompi", headers=auth_headers).status_code == 405

    pagos_usuario = client.get("/portal/mis-pagos", headers=alumno_headers)
    assert pagos_usuario.status_code == 200
    assert pagos_usuario.json()[0]["alumno_id"] == alumno["id"]
    assert pagos_usuario.json()[0]["metodo_pago"] == "Wompi"
    recibo = client.get(
        f"/portal/mis-pagos/{pagos_usuario.json()[0]['id']}/recibo",
        headers=alumno_headers,
    )
    assert recibo.status_code == 200
    assert "Comprobante de pago" in recibo.text
    assert client.get(
        f"/portal/mis-pagos/{pagos_usuario.json()[0]['id']}/recibo",
        headers=auth_headers,
    ).status_code == 403
    cuenta_acudiente = client.post(
        "/usuarios/",
        json={
            "username": "acudiente-recibo-wompi",
            "email": "acudiente-recibo-wompi@example.com",
            "password": "secure-pass",
            "rol": "acudiente",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert cuenta_acudiente.status_code == 201
    acceso_acudiente = client.post(
        "/token",
        data={"username": "acudiente-recibo-wompi", "password": "secure-pass"},
    )
    acudiente_headers = {"Authorization": f"Bearer {acceso_acudiente.json()['access_token']}"}
    historial_acudiente = client.get("/portal/mis-pagos", headers=acudiente_headers)
    assert historial_acudiente.status_code == 200
    assert historial_acudiente.json()[0]["id"] == pagos_usuario.json()[0]["id"]
    assert client.get(
        f"/portal/mis-pagos/{pagos_usuario.json()[0]['id']}/recibo",
        headers=acudiente_headers,
    ).status_code == 200

    transacciones = client.get("/portal/mis-transacciones-wompi", headers=alumno_headers)
    assert transacciones.status_code == 200
    assert transacciones.json()[0]["estado"] == "APPROVED"
    assert transacciones.json()[0]["pago_id"] == pagos_usuario.json()[0]["id"]
    assert len(client.get("/pagos/", headers=auth_headers).json()) == 1


def test_webhook_wompi_rechaza_firma_invalida_y_no_registra_pago(
    client, auth_headers, db_session, monkeypatch
):
    _configurar_wompi(monkeypatch)
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557778", "Alumno webhook inválido")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-webhook-invalido")
    transaccion = _crear_transaccion_wompi_heredada(
        db_session, "alumno-webhook-invalido", suscripcion["id"]
    )
    evento = _evento_wompi(transaccion["reference"], transaccion["amount_in_cents"])
    respuesta = client.post(
        "/webhooks/wompi",
        json=evento,
        headers={"X-Event-Checksum": "checksum-falso"},
    )
    assert respuesta.status_code == 401
    assert client.get("/pagos/", headers=auth_headers).json() == []
    assert client.get(
        "/portal/mis-transacciones-wompi",
        headers=alumno_headers,
    ).json()[0]["estado"] == "PENDIENTE"


def test_checkout_wompi_no_expone_saldo_ni_ficha_ajena(client, auth_headers, monkeypatch):
    _configurar_wompi(monkeypatch)
    alumno, _ = _crear_membresia(client, auth_headers, "55557779", "Alumno sin vínculo")
    otro, otra_suscripcion = _crear_membresia(client, auth_headers, "55557780", "Alumno con vínculo")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-sin-vinculo")
    rechazado = client.post(
        "/portal/wompi/checkout",
        json={"suscripcion_id": otra_suscripcion["id"]},
        headers=alumno_headers,
    )
    assert rechazado.status_code == 410
    assert otro["id"] != alumno["id"]
    assert client.get(
        "/portal/mis-transacciones-wompi",
        headers=alumno_headers,
    ).json() == []


def test_pago_wompi_no_se_habilita_sin_llaves_de_comercio(client, auth_headers, monkeypatch):
    for variable in ("WOMPI_PUBLIC_KEY", "WOMPI_INTEGRITY_SECRET", "WOMPI_EVENTS_SECRET"):
        monkeypatch.delenv(variable, raising=False)
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557781", "Alumno sin Wompi")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-sin-wompi")

    configuracion = client.get("/portal/configuracion-pago", headers=alumno_headers)
    assert configuracion.status_code == 200
    assert configuracion.json()["wompi_activo"] is False
    checkout = client.post(
        "/portal/wompi/checkout",
        json={"suscripcion_id": suscripcion["id"]},
        headers=alumno_headers,
    )
    assert checkout.status_code == 410


def test_solicitud_pago_solo_acepta_nequi_o_daviplata(client, auth_headers):
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557783", "Alumno VPOS")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-vpos")
    config = client.get("/portal/configuracion-pago", headers=alumno_headers)
    assert config.status_code == 200
    assert config.json()["numero_pago"] == "3143449998"
    assert config.json()["medios_electronicos"] == ["NEQUI", "DAVIPLATA"]

    wompi_rechazado = client.post(
        "/portal/solicitudes-pago",
        data={
            "suscripcion_id": suscripcion["id"],
            "monto": "25000",
            "medio_pago": "Wompi",
            "referencia": "VPOS-TRANSACCION-1",
        },
        files={"comprobante": ("comprobante.pdf", b"%PDF-1.7 VPOS", "application/pdf")},
        headers=alumno_headers,
    )
    assert wompi_rechazado.status_code == 422
    solicitud = client.post(
        "/portal/solicitudes-pago",
        data={
            "suscripcion_id": suscripcion["id"],
            "monto": "25000",
            "medio_pago": "NEQUI",
            "referencia": "NEQUI-TRANSACCION-1",
        },
        files={"comprobante": ("comprobante.pdf", b"%PDF-1.7 VPOS", "application/pdf")},
        headers=alumno_headers,
    )
    assert solicitud.status_code == 201
    assert client.get("/pagos/", headers=auth_headers).json() == []
    solicitudes_admin = client.get("/pagos/solicitudes", headers=auth_headers)
    assert solicitudes_admin.status_code == 200
    assert solicitudes_admin.json()[0]["medio_pago"] == "NEQUI"

    aprobada = client.post(
        f"/pagos/solicitudes/{solicitud.json()['id']}/aprobar",
        headers=auth_headers,
    )
    assert aprobada.status_code == 200
    pago = client.get("/pagos/", headers=auth_headers).json()[0]
    assert pago["monto"] == "25000.00"
    assert pago["metodo_pago"] == "NEQUI"

    historial = client.get("/portal/mis-pagos", headers=alumno_headers)
    assert historial.status_code == 200
    assert historial.json()[0]["metodo_pago"] == "NEQUI"


def test_configuracion_no_acepta_enlaces_ajenos_a_wompi(client, auth_headers):
    respuesta = client.put(
        "/pagos/configuracion",
        json={
            "banco": "Banco de prueba",
            "tipo_cuenta": "Ahorros",
            "numero_cuenta": "000123456",
            "titular": "Escuela de prueba",
            "activo": False,
            "enlace_wompi": "https://sitio-falso.example/pagar",
        },
        headers=auth_headers,
    )
    assert respuesta.status_code == 422


def test_webhook_firmado_con_monto_incorrecto_no_crea_pago(
    client, auth_headers, db_session, monkeypatch
):
    _configurar_wompi(monkeypatch)
    alumno, suscripcion = _crear_membresia(client, auth_headers, "55557782", "Alumno monto inconsistente")
    alumno_headers = _crear_acceso_alumno(client, auth_headers, alumno, "alumno-monto-inconsistente")
    transaccion = _crear_transaccion_wompi_heredada(
        db_session, "alumno-monto-inconsistente", suscripcion["id"]
    )
    evento = _evento_wompi(transaccion["reference"], transaccion["amount_in_cents"] - 100)
    respuesta = client.post(
        "/webhooks/wompi",
        json=evento,
        headers={"X-Event-Checksum": evento["signature"]["checksum"]},
    )
    assert respuesta.status_code == 200
    assert client.get("/pagos/", headers=auth_headers).json() == []
    transacciones = client.get(
        "/portal/mis-transacciones-wompi",
        headers=alumno_headers,
    ).json()
    assert transacciones[0]["estado"] == "REVISION_REQUERIDA"


def test_numero_receptor_es_editable_y_visible_para_deportistas(client, auth_headers):
    alumno, _ = _crear_membresia(client, auth_headers, "55557784", "Alumno número receptor")
    alumno_headers = _crear_acceso_alumno(
        client, auth_headers, alumno, "alumno-numero-receptor"
    )
    actualizado = client.put(
        "/pagos/configuracion/numero",
        json={"numero_pago": "3001234567"},
        headers=auth_headers,
    )
    assert actualizado.status_code == 200
    assert actualizado.json()["numero_pago"] == "3001234567"
    assert client.get(
        "/portal/configuracion-pago",
        headers=alumno_headers,
    ).json()["numero_pago"] == "3001234567"

    invalido = client.put(
        "/pagos/configuracion/numero",
        json={"numero_pago": "12345"},
        headers=auth_headers,
    )
    assert invalido.status_code == 422
