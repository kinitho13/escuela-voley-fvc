from io import BytesIO

from openpyxl import Workbook, load_workbook
from routers import alumnos as alumnos_router
from email_service import EmailDeliveryError


def crear_excel(filas, incluir_correos=True):
    workbook = Workbook()
    worksheet = workbook.active
    encabezados = [
        "Documento",
        "Nombre completo",
        "Categoría",
        "Fecha nacimiento",
        "Teléfono",
        "Nombre acudiente",
        "Teléfono acudiente",
    ]
    if incluir_correos:
        encabezados.extend(["Correo deportista", "Correo acudiente"])
    worksheet.append(encabezados)
    for fila in filas:
        worksheet.append(fila if incluir_correos else fila[:7])
    archivo = BytesIO()
    workbook.save(archivo)
    archivo.seek(0)
    return archivo


def test_importa_excel_crea_accesos_y_reporta_filas_duplicadas_o_invalidas(
    client, auth_headers, monkeypatch
):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "noeudprojet@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")
    enviados = []
    monkeypatch.setattr(
        alumnos_router,
        "enviar_correo_acceso_temporal",
        lambda usuario, nombre, clave: enviados.append(
            (usuario.email, usuario.username, clave)
        ),
    )
    monkeypatch.setattr(
        alumnos_router,
        "enviar_aviso_acceso_existente",
        lambda usuario, nombre: enviados.append((usuario.email, usuario.username, None)),
    )
    existente = client.post(
        "/alumnos/",
        json={"documento": "100", "nombre_completo": "Ya registrado", "categoria": "Juvenil"},
        headers=auth_headers,
    )
    assert existente.status_code == 201

    archivo = crear_excel([
        ["100", "Documento existente", "Juvenil", None, None, None, None, "existente@example.com", "guardian100@example.com"],
        ["200", "María Vóley", "Juvenil", "12/05/2011", "3001234567", "Ana Vóley", "3007654321", "maria@example.com", "ana@example.com"],
        ["200", "Documento repetido en archivo", "Mayores", None, None, None, None, "duplicado@example.com", "guardian-duplicado@example.com"],
        ["300", None, "Infantil", None, None, None, None, "sin-nombre@example.com", "guardian300@example.com"],
        ["400", "Fecha inválida", "Infantil", 0, None, None, None, "fecha@example.com", "guardian400@example.com"],
    ])
    response = client.post(
        "/alumnos/importar-excel",
        files={"archivo": ("estudiantes.xlsx", archivo, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["importados"] == 1
    assert response.json()["con_error"] == 2
    assert response.json()["omitidos_duplicados"] == 2
    assert {item["fila"] for item in response.json()["omitidos"]} == {2, 4}
    assert response.json()["cuentas_deportistas_creadas"] == 1
    assert response.json()["cuentas_acudientes_nuevas"] == 1
    assert response.json()["correos_enviados"] == 2
    assert [email for email, _, _ in enviados] == ["maria@example.com", "ana@example.com"]
    alumnos = client.get("/alumnos/", headers=auth_headers).json()
    assert [alumno["documento"] for alumno in alumnos] == ["100", "200"]
    assert next(alumno for alumno in alumnos if alumno["documento"] == "200")["fecha_nacimiento"] == "2011-05-12"
    usuarios = client.get("/usuarios/", headers=auth_headers).json()
    usuario_deportista = next(item for item in usuarios if item["email"] == "maria@example.com")
    usuario_acudiente = next(item for item in usuarios if item["email"] == "ana@example.com")
    assert usuario_deportista["rol"] == "alumno"
    assert usuario_acudiente["rol"] == "acudiente"
    assert usuario_deportista["alumno_ids"] == usuario_acudiente["alumno_ids"]

    correo = next(item for item in enviados if item[0] == "maria@example.com")
    assert client.post(
        "/token",
        data={"username": correo[1], "password": correo[2]},
    ).status_code == 401
    restablecimiento = client.post(
        "/auth/password-reset/confirm",
        json={
            "email": correo[0],
            "temporary_password": correo[2],
            "new_password": "clave-permanente",
        },
    )
    assert restablecimiento.status_code == 200


def test_descarga_plantilla_excel(client, auth_headers):
    response = client.get("/alumnos/plantilla-excel", headers=auth_headers)

    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content), read_only=True)
    encabezados = next(workbook.active.values)
    assert encabezados[0:4] == (
        "Documento",
        "Nombre completo",
        "Sexo",
        "Fecha nacimiento",
    )
    assert encabezados[-2:] == ("Correo deportista", "Correo acudiente")
    workbook.close()


def test_importa_hermanos_con_una_sola_cuenta_de_acudiente(
    client, auth_headers, monkeypatch
):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "noeudprojet@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")
    enviados = []
    monkeypatch.setattr(
        alumnos_router,
        "enviar_correo_acceso_temporal",
        lambda usuario, nombre, clave: enviados.append(usuario.email),
    )
    archivo = crear_excel([
        ["501", "Deportista Uno", "Infantil", None, None, "Acudiente", "3001234567", "uno@example.com", "familia@example.com"],
        ["502", "Deportista Dos", "Infantil", None, None, "Acudiente", "3001234567", "dos@example.com", "FAMILIA@example.com"],
    ])

    respuesta = client.post(
        "/alumnos/importar-excel",
        files={
            "archivo": (
                "hermanos.xlsx",
                archivo,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["importados"] == 2
    assert respuesta.json()["cuentas_acudientes_nuevas"] == 1
    assert respuesta.json()["correos_enviados"] == 3
    assert enviados == ["uno@example.com", "familia@example.com", "dos@example.com"]
    usuarios = client.get("/usuarios/", headers=auth_headers).json()
    acudiente = next(item for item in usuarios if item["email"] == "familia@example.com")
    assert len(acudiente["alumno_ids"]) == 2


def test_importa_fichas_sin_columnas_de_correo_sin_crear_accesos(
    client, auth_headers, monkeypatch
):
    def no_debe_validar_smtp():
        raise AssertionError("No se requiere correo si no se crean accesos.")

    monkeypatch.setattr(alumnos_router, "validar_configuracion_smtp", no_debe_validar_smtp)
    monkeypatch.setattr(
        alumnos_router,
        "enviar_correo_acceso_temporal",
        lambda *args: (_ for _ in ()).throw(AssertionError("No debe enviar correos.")),
    )
    archivo = crear_excel([
        ["801", "Deportista sin correo", "Infantil", None, None, "Acudiente sin correo", None],
    ], incluir_correos=False)

    respuesta = client.post(
        "/alumnos/importar-excel",
        files={
            "archivo": (
                "sin-correos.xlsx",
                archivo,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["importados"] == 1
    assert respuesta.json()["con_error"] == 0
    assert respuesta.json()["cuentas_deportistas_creadas"] == 0
    assert respuesta.json()["cuentas_acudientes_nuevas"] == 0
    assert respuesta.json()["fichas_sin_correo_deportista"] == 1
    assert respuesta.json()["fichas_sin_correo_acudiente"] == 1
    assert client.get("/alumnos/", headers=auth_headers).json()[0]["documento"] == "801"
    usuarios = client.get("/usuarios/", headers=auth_headers).json()
    assert [item["email"] for item in usuarios if item["rol"] != "administrador"] == []


def test_importa_ficha_y_crea_acceso_solo_para_quien_tiene_correo(
    client, auth_headers, monkeypatch
):
    monkeypatch.setattr(alumnos_router, "validar_configuracion_smtp", lambda: None)
    enviados = []
    monkeypatch.setattr(
        alumnos_router,
        "enviar_correo_acceso_temporal",
        lambda usuario, nombre, clave: enviados.append(usuario.email),
    )
    archivo = crear_excel([
        ["811", "Sin correo propio", "Infantil", None, None, "Acudiente", None, None, "familia811@example.com"],
        ["812", "Sin correo del acudiente", "Infantil", None, None, "Acudiente", None, "deportista812@example.com", None],
    ])

    respuesta = client.post(
        "/alumnos/importar-excel",
        files={
            "archivo": (
                "correos-parciales.xlsx",
                archivo,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["importados"] == 2
    assert datos["cuentas_deportistas_creadas"] == 1
    assert datos["cuentas_acudientes_nuevas"] == 1
    assert datos["fichas_sin_correo_deportista"] == 1
    assert datos["fichas_sin_correo_acudiente"] == 1
    assert set(enviados) == {"familia811@example.com", "deportista812@example.com"}
    usuarios = client.get("/usuarios/", headers=auth_headers).json()
    assert {
        item["email"] for item in usuarios if item["rol"] != "administrador"
    } == set(enviados)
    alumno = next(item for item in client.get("/alumnos/", headers=auth_headers).json()
                  if item["documento"] == "812")
    usuario_deportista = next(item for item in usuarios if item["email"] == "deportista812@example.com")
    assert usuario_deportista["alumno_ids"] == [alumno["id"]]


def test_si_deportista_y_acudiente_comparten_correo_crea_solo_acceso_deportista(
    client, auth_headers, monkeypatch
):
    monkeypatch.setattr(alumnos_router, "validar_configuracion_smtp", lambda: None)
    enviados = []
    monkeypatch.setattr(
        alumnos_router,
        "enviar_correo_acceso_temporal",
        lambda usuario, nombre, clave: enviados.append(usuario.email),
    )
    monkeypatch.setattr(
        alumnos_router,
        "enviar_aviso_acceso_existente",
        lambda *args: (_ for _ in ()).throw(AssertionError("No debe crear acceso de acudiente.")),
    )
    archivo = crear_excel([
        ["821", "Deportista adulto", "Mayores", None, "3001234567", "Deportista adulto", "3001234567",
         "Adulto@example.com", "adulto@example.com"],
    ])

    respuesta = client.post(
        "/alumnos/importar-excel",
        files={
            "archivo": (
                "adulto.xlsx",
                archivo,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["importados"] == 1
    assert datos["con_error"] == 0
    assert datos["cuentas_deportistas_creadas"] == 1
    assert datos["cuentas_acudientes_nuevas"] == 0
    assert datos["fichas_sin_acceso_acudiente_por_correo_compartido"] == 1
    assert datos["correos_enviados"] == 1
    assert enviados == ["adulto@example.com"]
    usuarios = client.get("/usuarios/", headers=auth_headers).json()
    accesos = [item for item in usuarios if item["rol"] != "administrador"]
    assert len(accesos) == 1
    assert accesos[0]["rol"] == "alumno"
    assert len(accesos[0]["alumno_ids"]) == 1


def test_importa_ficha_restringida_sin_crear_accesos_ni_enviar_correos(
    client, auth_headers, monkeypatch
):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "noeudprojet@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")
    enviados = []
    monkeypatch.setattr(
        alumnos_router,
        "enviar_correo_acceso_temporal",
        lambda *args: enviados.append(args),
    )
    restriccion = client.post(
        "/alumnos/restricciones-acceso",
        json={"documento": "70123456"},
        headers=auth_headers,
    )
    assert restriccion.status_code == 201

    archivo = crear_excel([
        ["70.123.456", "Deportista restringido", "Infantil", None, None, "Acudiente", None, "deportista701@example.com", "acudiente701@example.com"],
    ])
    respuesta = client.post(
        "/alumnos/importar-excel",
        files={
            "archivo": (
                "restringido.xlsx",
                archivo,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["importados"] == 1
    assert respuesta.json()["cuentas_deportistas_creadas"] == 0
    assert respuesta.json()["cuentas_acudientes_nuevas"] == 0
    assert respuesta.json()["accesos_restringidos"] == 1
    assert respuesta.json()["correos_enviados"] == 0
    assert enviados == []
    assert client.get("/alumnos/", headers=auth_headers).json()[0]["documento"] == "70.123.456"
    usuarios = client.get("/usuarios/", headers=auth_headers).json()
    assert not any(
        item["email"] in {"deportista701@example.com", "acudiente701@example.com"}
        for item in usuarios
    )


def test_importacion_reporta_fallos_de_correo_sin_borrar_cuentas(
    client, auth_headers, monkeypatch
):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "noeudprojet@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")

    def fallar_envio(*args):
        raise EmailDeliveryError("No se pudo entregar el correo por SMTP.")

    monkeypatch.setattr(alumnos_router, "enviar_correo_acceso_temporal", fallar_envio)
    archivo = crear_excel([
        ["601", "Deportista", "Infantil", None, None, "Acudiente", None, "deportista601@example.com", "acudiente601@example.com"],
    ])

    respuesta = client.post(
        "/alumnos/importar-excel",
        files={
            "archivo": (
                "fallo-correo.xlsx",
                archivo,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["importados"] == 1
    assert respuesta.json()["correos_enviados"] == 0
    assert len(respuesta.json()["correos_con_error"]) == 2
    usuarios = client.get("/usuarios/", headers=auth_headers).json()
    assert {item["email"] for item in usuarios} >= {
        "deportista601@example.com",
        "acudiente601@example.com",
    }
