from datetime import date, time, timedelta

from routers import auth as auth_router
from routers import alumnos as alumnos_router
from routers import inscripciones


def test_inscripcion_publica_crea_deportista_cuenta_y_envia_acceso(client, monkeypatch):
    monkeypatch.setattr(inscripciones, "validar_configuracion_smtp", lambda: 587)
    enviados = []
    monkeypatch.setattr(
        "account_provisioning.enviar_correo",
        lambda destinatario, asunto, cuerpo: enviados.append(
            (destinatario, asunto, cuerpo)
        ),
    )

    respuesta = client.post(
        "/inscripciones/publica",
        json={
            "nombre_completo": "Laura Gómez",
            "documento": "1098765432",
            "email": "Laura@Example.com",
            "email_acudiente": "acudiente@example.com",
            "nombre_acudiente": "Ana Gómez",
            "fecha_nacimiento": "2012-05-10",
            "sexo": "Fem",
            "telefono": "3001234567",
        },
    )

    assert respuesta.status_code == 201
    datos = respuesta.json()
    assert datos["correo_enviado"] is True
    assert datos["correo_acudiente_enviado"] is True
    assert datos["usuario"] == "laura.gomez"
    assert len(enviados) == 2
    assert enviados[0][0] == "laura@example.com"
    assert "Clave temporal:" in enviados[0][2]

    password_line = next(
        line for line in enviados[0][2].splitlines()
        if line.startswith("Clave temporal:")
    )
    password = password_line.split(":", 1)[1].strip()
    login = client.post(
        "/token",
        data={"username": datos["usuario"], "password": password},
    )
    assert login.status_code == 401
    assert client.post(
        "/auth/password-reset/confirm",
        json={
            "email": "laura@example.com",
            "temporary_password": password,
            "new_password": "clave-permanente",
        },
    ).status_code == 200
    assert client.post(
        "/token",
        data={"username": datos["usuario"], "password": "clave-permanente"},
    ).status_code == 200

    duplicado = client.post(
        "/inscripciones/publica",
        json={
            "nombre_completo": "Laura Gómez",
            "documento": "1098765432",
            "email": "otra@example.com",
            "email_acudiente": "otro-acudiente@example.com",
        },
    )
    assert duplicado.status_code == 409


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
            "metodo_pago": "NEQUI",
        },
        headers=colaborador_headers,
    ).status_code == 403
    assert client.post(
        "/pagos/masivo",
        json={
            "suscripcion_ids": [suscripcion.json()["id"]],
            "fecha_pago": date.today().isoformat(),
            "metodo_pago": "NEQUI",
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


def test_alumno_acudiente_y_coach_tienen_accesos_separados(client, auth_headers):
    alumnos = []
    for index in range(2):
        response = client.post(
            "/alumnos/",
            json={
                "documento": f"991100{index}",
                "nombre_completo": f"Deportista {index}",
                "categoria": "Juvenil",
            },
            headers=auth_headers,
        )
        assert response.status_code == 201
        alumnos.append(response.json())

    def crear_acceso(username, rol, alumno_ids=None):
        return client.post(
            "/usuarios/",
            json={
                "username": username,
                "email": f"{username}@example.com",
                "password": "secure-pass",
                "rol": rol,
                "alumno_ids": alumno_ids or [],
            },
            headers=auth_headers,
        )

    acceso_alumno = crear_acceso("deportista", "alumno", [alumnos[0]["id"]])
    acceso_acudiente = crear_acceso("familia", "acudiente", [a["id"] for a in alumnos])
    acceso_coach = crear_acceso("coach", "entrenador")
    assert acceso_alumno.status_code == acceso_acudiente.status_code == acceso_coach.status_code == 201
    assert acceso_alumno.json()["alumno_ids"] == [alumnos[0]["id"]]
    assert acceso_acudiente.json()["alumno_ids"] == [a["id"] for a in alumnos]
    assert "hashed_password" not in acceso_alumno.json()
    horario_coach = client.post(
        "/horas-coach/horarios",
        json={
            "coach_id": acceso_coach.json()["id"],
            "dia_semana": 0,
            "categoria": "Juvenil",
            "hora_inicio": "16:00:00",
            "hora_fin": "17:00:00",
        },
        headers=auth_headers,
    )
    assert horario_coach.status_code == 201

    for alumno in alumnos:
        assert client.post(
            "/asistencias/",
            json={
                "alumno_id": alumno["id"],
                "fecha": date.today().isoformat(),
                "presente": True,
            },
            headers=auth_headers,
        ).status_code == 201
        assert client.post(
            "/evaluaciones/",
            json={
                "alumno_id": alumno["id"],
                "fecha": date.today().isoformat(),
                "recepcion": 70,
                "voleo": 70,
                "saque": 70,
                "remate": 70,
                "bloqueo": 70,
                "fisico": 70,
            },
            headers=auth_headers,
        ).status_code == 201

    def iniciar_sesion(username):
        login = client.post("/token", data={"username": username, "password": "secure-pass"})
        assert login.status_code == 200
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    alumno_headers = iniciar_sesion("deportista")
    acudiente_headers = iniciar_sesion("familia")
    coach_headers = iniciar_sesion("coach")

    assert [a["id"] for a in client.get("/alumnos/", headers=alumno_headers).json()] == [alumnos[0]["id"]]
    assert [a["id"] for a in client.get("/alumnos/", headers=acudiente_headers).json()] == [
        a["id"] for a in alumnos
    ]
    assert len(client.get("/asistencias/", headers=alumno_headers).json()) == 1
    assert {
        e["alumno_id"] for e in client.get("/evaluaciones/", headers=alumno_headers).json()
    } == {alumnos[0]["id"]}
    assert {e["alumno_id"] for e in client.get("/evaluaciones/", headers=acudiente_headers).json()} == {
        a["id"] for a in alumnos
    }

    assert client.get("/pagos/", headers=alumno_headers).status_code == 403
    assert client.get("/suscripciones/", headers=acudiente_headers).status_code == 403
    assert client.get("/reportes/financiero", headers=alumno_headers).status_code == 403
    assert client.get("/usuarios/", headers=alumno_headers).status_code == 403
    assert client.get("/usuarios/", headers=coach_headers).status_code == 403
    assert client.get(f"/alumnos/{alumnos[1]['id']}/historial", headers=alumno_headers).status_code == 403
    assert client.post(
        "/asistencias/",
        json={
            "alumno_id": alumnos[0]["id"],
            "fecha": date.today().isoformat(),
            "presente": False,
        },
        headers=alumno_headers,
    ).status_code == 403

    assert len(client.get("/alumnos/", headers=coach_headers).json()) == 2
    assert client.get("/pagos/", headers=coach_headers).status_code == 403
    assert client.get("/planes/", headers=coach_headers).status_code == 403
    assert client.post(
        "/evaluaciones/",
        json={
            "alumno_id": alumnos[0]["id"],
            "fecha": date.today().isoformat(),
            "recepcion": 80,
            "voleo": 80,
            "saque": 80,
            "remate": 80,
            "bloqueo": 80,
            "fisico": 80,
        },
        headers=coach_headers,
    ).status_code == 201


def test_medicion_antropometrica_calcula_imc(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "9911-antropometrica",
            "nombre_completo": "Deportista antropometría",
            "categoria": "Sub-17",
        },
        headers=auth_headers,
    )
    assert alumno.status_code == 201

    medida = client.post(
        "/evaluaciones/antropometricas",
        json={
            "alumno_id": alumno.json()["id"],
            "fecha": "2030-04-08",
            "estatura_cm": 180,
            "peso_kg": 72,
            "masa_grasa_pct": 18.5,
            "observaciones": "Primera medición",
        },
        headers=auth_headers,
    )
    assert medida.status_code == 201
    assert medida.json()["imc"] == 22.22

    listado = client.get("/evaluaciones/antropometricas", headers=auth_headers)
    assert listado.status_code == 200
    assert len(listado.json()) == 1


def test_crear_acceso_de_acudiente_con_deportista_nuevo_y_varios_vinculos(client, auth_headers):
    existente = client.post(
        "/alumnos/",
        json={
            "documento": "99119901",
            "nombre_completo": "Deportista existente",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    )
    assert existente.status_code == 201

    acceso_sin_ficha_previa = client.post(
        "/usuarios/",
        json={
            "username": "acudiente-primero",
            "email": "acudiente-primero@example.com",
            "password": "secure-pass",
            "rol": "acudiente",
            "alumno_ids": [],
            "nuevo_deportista": {
                "documento": "99119902",
                "nombre_completo": "Deportista recién creado",
                "categoria": "Sub-15",
            },
        },
        headers=auth_headers,
    )
    assert acceso_sin_ficha_previa.status_code == 201
    assert len(acceso_sin_ficha_previa.json()["alumno_ids"]) == 1

    usuario_duplicado_con_mayusculas = client.post(
        "/usuarios/",
        json={
            "username": "ACUDIENTE-PRIMERO",
            "email": "otro-acudiente@example.com",
            "password": "secure-pass",
            "rol": "colaborador",
        },
        headers=auth_headers,
    )
    assert usuario_duplicado_con_mayusculas.status_code == 409

    acceso_con_varios = client.post(
        "/usuarios/",
        json={
            "username": "acudiente-varios",
            "email": "acudiente-varios@example.com",
            "password": "secure-pass",
            "rol": "acudiente",
            "alumno_ids": [existente.json()["id"]],
            "nuevo_deportista": {
                "documento": "99119903",
                "nombre_completo": "Segundo deportista nuevo",
                "categoria": "Sub-17",
            },
        },
        headers=auth_headers,
    )

    assert acceso_con_varios.status_code == 201
    assert len(acceso_con_varios.json()["alumno_ids"]) == 2
    deportistas = client.get("/alumnos/", headers=auth_headers).json()
    assert {item["documento"] for item in deportistas} == {"99119901", "99119902", "99119903"}

    duplicado = client.post(
        "/usuarios/",
        json={
            "username": "otro-acudiente",
            "email": "otro-acudiente@example.com",
            "password": "secure-pass",
            "rol": "acudiente",
            "nuevo_deportista": {
                "documento": "99119903",
                "nombre_completo": "Documento duplicado",
                "categoria": "Sub-15",
            },
        },
        headers=auth_headers,
    )
    assert duplicado.status_code == 409


def test_cuentas_de_alumno_requieren_una_ficha_unica(client, auth_headers):
    alumno = crear_alumno(client, auth_headers)
    datos = {
        "username": "acceso-alumno",
        "email": "acceso-alumno@example.com",
        "password": "secure-pass",
        "rol": "alumno",
    }
    assert client.post("/usuarios/", json=datos, headers=auth_headers).status_code == 422

    datos["alumno_ids"] = [alumno["id"]]
    assert client.post("/usuarios/", json=datos, headers=auth_headers).status_code == 201
    datos["username"] = "segunda-cuenta"
    datos["email"] = "segunda-cuenta@example.com"
    assert client.post("/usuarios/", json=datos, headers=auth_headers).status_code == 409


def test_acceso_a_ficha_incompleta_se_activa_al_completar_documento(
    client, auth_headers, monkeypatch
):
    alumno = client.post(
        "/alumnos/",
        json={"nombre_completo": "Deportista pendiente"},
        headers=auth_headers,
    ).json()
    acceso = client.post(
        "/usuarios/",
        json={
            "username": "acceso-pendiente",
            "email": "acceso-pendiente@example.com",
            "password": "secure-pass",
            "rol": "alumno",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert acceso.status_code == 201
    assert acceso.json()["activo"] is False

    activar_antes = client.put(
        f"/usuarios/{acceso.json()['id']}",
        json={
            "username": "acceso-pendiente",
            "email": "acceso-pendiente@example.com",
            "password": None,
            "rol": "alumno",
            "activo": True,
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert activar_antes.status_code == 409

    claves_enviadas = []
    monkeypatch.setattr(
        alumnos_router,
        "emitir_clave_temporal_restauracion",
        lambda db, usuario: claves_enviadas.append(usuario.email) or True,
    )
    completar = client.put(
        f"/alumnos/{alumno['id']}",
        json={
            "documento": "99119999",
            "nombre_completo": "Deportista pendiente",
        },
        headers=auth_headers,
    )
    assert completar.status_code == 200
    actualizado = client.get("/usuarios/", headers=auth_headers).json()
    cuenta = next(item for item in actualizado if item["id"] == acceso.json()["id"])
    assert cuenta["activo"] is True
    assert claves_enviadas == ["acceso-pendiente@example.com"]


def test_ficha_vinculada_no_se_elimina_hasta_quitar_su_cuenta(client, auth_headers):
    alumno = crear_alumno(client, auth_headers)
    acceso = client.post(
        "/usuarios/",
        json={
            "username": "acceso-vinculado",
            "email": "acceso-vinculado@example.com",
            "password": "secure-pass",
            "rol": "alumno",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert acceso.status_code == 201
    assert client.delete(f"/alumnos/{alumno['id']}", headers=auth_headers).status_code == 409
    assert client.delete(f"/usuarios/{acceso.json()['id']}", headers=auth_headers).status_code == 204
    assert client.delete(f"/alumnos/{alumno['id']}", headers=auth_headers).status_code == 204


def test_admin_actualiza_contrasena_y_conserva_vinculo_del_alumno(client, auth_headers):
    alumno = crear_alumno(client, auth_headers)
    acceso = client.post(
        "/usuarios/",
        json={
            "username": "alumno-password",
            "email": "alumno-password@example.com",
            "password": "old-password",
            "rol": "alumno",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert acceso.status_code == 201

    actualizado = client.put(
        f"/usuarios/{acceso.json()['id']}",
        json={
            "username": "alumno-password",
            "email": "alumno-password@example.com",
            "rol": "alumno",
            "activo": True,
            "password": "new-password",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert actualizado.status_code == 200
    assert actualizado.json()["alumno_ids"] == [alumno["id"]]
    assert "hashed_password" not in actualizado.json()
    assert client.post(
        "/token",
        data={"username": "alumno-password", "password": "old-password"},
    ).status_code == 401
    assert client.post(
        "/token",
        data={"username": "alumno-password", "password": "new-password"},
    ).status_code == 200
    assert client.patch(
        f"/alumnos/{alumno['id']}/estado",
        json={"activo": False},
        headers=auth_headers,
    ).status_code == 200
    actualizado_con_ficha_inactiva = client.put(
        f"/usuarios/{acceso.json()['id']}",
        json={
            "username": "alumno-password",
            "email": "alumno-password@example.com",
            "rol": "alumno",
            "activo": True,
            "password": "another-password",
            "alumno_ids": [alumno["id"]],
        },
        headers=auth_headers,
    )
    assert actualizado_con_ficha_inactiva.status_code == 200
    nuevo_login = client.post(
        "/token",
        data={"username": "alumno-password", "password": "another-password"},
    )
    assert nuevo_login.status_code == 200
    nuevo_headers = {"Authorization": f"Bearer {nuevo_login.json()['access_token']}"}
    assert client.get("/alumnos/", headers=nuevo_headers).json() == []


def test_admin_envia_clave_temporal_de_restauracion_por_correo(
    client, auth_headers, monkeypatch
):
    enviados = []
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "mailer@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")
    monkeypatch.setattr(
        auth_router,
        "enviar_correo",
        lambda destinatario, asunto, cuerpo: enviados.append(
            (destinatario, asunto, cuerpo)
        ),
    )
    acceso = client.post(
        "/usuarios/",
        json={
            "username": "usuario-recuperar",
            "email": "usuario-recuperar@example.com",
            "password": "old-password",
            "rol": "colaborador",
        },
        headers=auth_headers,
    )
    assert acceso.status_code == 201

    url = f"/usuarios/{acceso.json()['id']}/restablecer-contrasena"
    solicitud = client.post(url, headers=auth_headers)

    assert solicitud.status_code == 202
    assert solicitud.json()["mensaje"] == "Se envió una contraseña temporal al correo registrado."
    assert enviados[0][0] == "usuario-recuperar@example.com"
    lineas_correo = enviados[0][2].splitlines()
    indice_temporal = lineas_correo.index("Tu contraseña temporal es:")
    clave_temporal = lineas_correo[indice_temporal + 1]
    assert clave_temporal not in solicitud.text
    assert client.post(url, headers=auth_headers).status_code == 429
    assert len(enviados) == 1
    assert client.post(
        "/token",
        data={"username": "usuario-recuperar", "password": clave_temporal},
    ).status_code == 401

    confirmacion = client.post(
        "/auth/password-reset/confirm",
        json={
            "email": "usuario-recuperar@example.com",
            "temporary_password": clave_temporal,
            "new_password": "new-password",
        },
    )

    assert confirmacion.status_code == 200
    assert client.post(
        "/token",
        data={"username": "usuario-recuperar", "password": "new-password"},
    ).status_code == 200


def test_admin_no_envia_clave_temporal_a_acceso_inactivo(client, auth_headers):
    acceso = client.post(
        "/usuarios/",
        json={
            "username": "usuario-inactivo",
            "email": "usuario-inactivo@example.com",
            "password": "old-password",
            "rol": "colaborador",
        },
        headers=auth_headers,
    )
    assert acceso.status_code == 201
    actualizado = client.put(
        f"/usuarios/{acceso.json()['id']}",
        json={
            "username": "usuario-inactivo",
            "email": "usuario-inactivo@example.com",
            "password": "old-password",
            "rol": "colaborador",
            "activo": False,
        },
        headers=auth_headers,
    )
    assert actualizado.status_code == 200

    solicitud = client.post(
        f"/usuarios/{acceso.json()['id']}/restablecer-contrasena",
        headers=auth_headers,
    )

    assert solicitud.status_code == 409


def test_solo_administrador_puede_solicitar_restauracion_de_acceso(
    client, auth_headers
):
    acceso = client.post(
        "/usuarios/",
        json={
            "username": "colaborador-restablecer",
            "email": "colaborador-restablecer@example.com",
            "password": "old-password",
            "rol": "colaborador",
        },
        headers=auth_headers,
    )
    assert acceso.status_code == 201
    login = client.post(
        "/token",
        data={
            "username": "colaborador-restablecer",
            "password": "old-password",
        },
    )
    assert login.status_code == 200
    headers_colaborador = {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }

    solicitud = client.post(
        f"/usuarios/{acceso.json()['id']}/restablecer-contrasena",
        headers=headers_colaborador,
    )

    assert solicitud.status_code == 403


def test_admin_edita_datos_rol_estado_y_vinculos_del_acceso(client, auth_headers):
    alumnos = [
        crear_alumno(client, auth_headers),
        client.post(
            "/alumnos/",
            json={
                "documento": "99001123",
                "nombre_completo": "Deportista adicional",
                "categoria": "Juvenil",
            },
            headers=auth_headers,
        ).json(),
    ]
    acceso = client.post(
        "/usuarios/",
        json={
            "username": "coach-editable",
            "email": "coach-editable@example.com",
            "password": "secure-pass",
            "rol": "entrenador",
        },
        headers=auth_headers,
    )
    assert acceso.status_code == 201

    actualizado = client.put(
        f"/usuarios/{acceso.json()['id']}",
        json={
            "username": "acudiente-editado",
            "email": "acudiente-editado@example.com",
            "password": None,
            "rol": "acudiente",
            "activo": False,
            "alumno_ids": [alumno["id"] for alumno in alumnos],
        },
        headers=auth_headers,
    )
    assert actualizado.status_code == 200
    assert actualizado.json()["username"] == "acudiente-editado"
    assert actualizado.json()["email"] == "acudiente-editado@example.com"
    assert actualizado.json()["rol"] == "acudiente"
    assert actualizado.json()["activo"] is False
    assert actualizado.json()["alumno_ids"] == [alumno["id"] for alumno in alumnos]
    assert client.post(
        "/token",
        data={"username": "acudiente-editado", "password": "secure-pass"},
    ).status_code == 401


def test_admin_carga_y_consulta_documentos_de_coach(client, auth_headers):
    coach = client.post(
        "/usuarios/",
        json={
            "username": "coach-documentos",
            "email": "coach-documentos@example.com",
            "password": "secure-pass",
            "rol": "entrenador",
        },
        headers=auth_headers,
    )
    assert coach.status_code == 201
    assert coach.json()["documentos_entrenador"] == []
    files = {
        "foto": ("foto.jpg", b"\xff\xd8\xfffoto", "image/jpeg"),
        "certificacion_laboral": ("certificacion.pdf", b"%PDF-1.7 certificacion", "application/pdf"),
        "tarjeta_entrenador": ("tarjeta.pdf", b"%PDF-1.7 tarjeta", "application/pdf"),
        "documento_identidad": ("documento.pdf", b"%PDF-1.7 documento", "application/pdf"),
    }
    carga = client.post(
        f"/usuarios/{coach.json()['id']}/documentos-entrenador",
        files=files,
        headers=auth_headers,
    )
    assert carga.status_code == 200
    assert set(carga.json()["documentos_entrenador"]) == set(files)
    descarga = client.get(
        f"/usuarios/{coach.json()['id']}/documentos-entrenador/foto",
        headers=auth_headers,
    )
    assert descarga.status_code == 200
    assert descarga.content == b"\xff\xd8\xfffoto"
