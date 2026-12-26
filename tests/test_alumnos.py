from routers import alumnos as alumnos_router
import models


def test_crear_alumno(client, auth_headers):
    response = client.post(
        "/alumnos/",
        json={
            "documento": "87654321",
            "nombre_completo": "Ana Gómez",
            "telefono": "3109876543",
            "sexo": "Femenino",
            "fecha_nacimiento": "2014-05-12",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["documento"] == "87654321"
    assert data["nombre_completo"] == "Ana Gómez"
    assert data["sexo"] == "Femenino"
    assert data["categoria"] == "Infantil - Femenino"
    assert "id" in data


def test_crea_deportistas_con_documento_pendiente_y_permite_completarlo(
    client, auth_headers
):
    respuesta = client.post(
        "/alumnos/",
        json={"documento": "", "nombre_completo": "Deportista sin documento"},
        headers=auth_headers,
    )

    assert respuesta.status_code == 201
    alumno = respuesta.json()
    assert alumno["documento"] is None
    assert alumno["categoria"] == "Sin categoría"

    otro = client.post(
        "/alumnos/",
        json={"nombre_completo": "Otro deportista sin documento"},
        headers=auth_headers,
    )
    assert otro.status_code == 201
    assert otro.json()["documento"] is None

    completar = client.put(
        f"/alumnos/{alumno['id']}",
        json={"documento": "98765432", "nombre_completo": "Deportista sin documento"},
        headers=auth_headers,
    )
    assert completar.status_code == 200
    assert completar.json()["documento"] == "98765432"

    quitar = client.put(
        f"/alumnos/{alumno['id']}",
        json={"documento": "", "nombre_completo": "Deportista sin documento"},
        headers=auth_headers,
    )
    assert quitar.status_code == 400
    listado = client.get("/alumnos/", headers=auth_headers).json()
    assert next(item for item in listado if item["id"] == alumno["id"])["documento"] == "98765432"


def test_rechaza_nombre_de_deportista_vacio(client, auth_headers):
    respuesta = client.post(
        "/alumnos/",
        json={"documento": "", "nombre_completo": "   "},
        headers=auth_headers,
    )

    assert respuesta.status_code == 422


def test_eliminar_alumno(client, auth_headers):
    create_response = client.post(
        "/alumnos/",
        json={
            "documento": "12345678",
            "nombre_completo": "Luis Prueba",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    )
    alumno_id = create_response.json()["id"]

    delete_response = client.delete(f"/alumnos/{alumno_id}", headers=auth_headers)

    assert delete_response.status_code == 204
    assert client.get("/alumnos/", headers=auth_headers).json() == []


def test_no_elimina_deportista_con_evaluaciones(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={"documento": "12345679", "nombre_completo": "Deportista evaluado"},
        headers=auth_headers,
    ).json()
    evaluacion = client.post(
        "/evaluaciones/",
        json={
            "alumno_id": alumno["id"],
            "fecha": "2026-12-22",
            "recepcion": 70,
            "voleo": 70,
            "saque": 70,
            "remate": 70,
            "bloqueo": 70,
            "fisico": 70,
        },
        headers=auth_headers,
    )
    assert evaluacion.status_code == 201

    respuesta = client.delete(f"/alumnos/{alumno['id']}", headers=auth_headers)

    assert respuesta.status_code == 409
    assert "evaluaciones" in respuesta.json()["detail"]
    assert client.get(f"/alumnos/{alumno['id']}/historial", headers=auth_headers).status_code == 200


def test_no_elimina_deportista_con_solicitud_de_kit(
    client, auth_headers, db_session
):
    alumno = client.post(
        "/alumnos/",
        json={"documento": "12345680", "nombre_completo": "Deportista con kit"},
        headers=auth_headers,
    ).json()
    usuario = db_session.query(models.UsuarioModel).filter_by(
        username="test-admin"
    ).one()
    producto = models.KitProductoModel(
        tipo="Mas",
        nombre="Kit masculino",
        precio=100000,
        activo=True,
    )
    db_session.add(producto)
    db_session.flush()
    solicitud = models.SolicitudKitModel(
        usuario_id=usuario.id,
        alumno_id=alumno["id"],
        producto_id=producto.id,
        monto=100000,
        talla="M",
        medio_pago="NEQUI",
        nombre_archivo="soporte.png",
        tipo_archivo="image/png",
        comprobante=b"png",
    )
    db_session.add(solicitud)
    db_session.commit()

    respuesta = client.delete(f"/alumnos/{alumno['id']}", headers=auth_headers)

    assert respuesta.status_code == 409
    assert "solicitudes de kits" in respuesta.json()["detail"]
    assert client.get(f"/alumnos/{alumno['id']}/historial", headers=auth_headers).status_code == 200


def test_subir_y_eliminar_avatar_alumno(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "12345682",
            "nombre_completo": "Avatar Prueba",
            "sexo": "Masculino",
            "fecha_nacimiento": "2012-04-10",
        },
        headers=auth_headers,
    ).json()

    png = b"\x89PNG\r\n\x1a\n" + b"contenido-simulado"
    subida = client.post(
        f"/alumnos/{alumno['id']}/avatar",
        files={"archivo": ("avatar.png", png, "image/png")},
        headers=auth_headers,
    )
    assert subida.status_code == 200
    avatar_url = subida.json()["avatar_url"]
    assert avatar_url == f"/alumnos/{alumno['id']}/avatar"
    assert client.get(avatar_url).status_code == 401
    avatar = client.get(avatar_url, headers=auth_headers)
    assert avatar.status_code == 200
    assert avatar.content == png
    assert avatar.headers["cache-control"] == "private, no-store"
    assert client.get(
        f"/static/avatars/{alumno['id']}-foto.png"
    ).status_code == 404

    eliminada = client.delete(
        f"/alumnos/{alumno['id']}/avatar",
        headers=auth_headers,
    )
    assert eliminada.status_code == 200
    assert eliminada.json()["avatar_url"] is None
    assert client.get(avatar_url, headers=auth_headers).status_code == 404


def test_avatar_se_guarda_en_supabase_cuando_se_configura(client, auth_headers, monkeypatch):
    alumno = client.post(
        "/alumnos/",
        json={"documento": "12345689", "nombre_completo": "Avatar Supabase"},
        headers=auth_headers,
    ).json()
    url_publica = "https://proyecto.supabase.co/storage/v1/object/public/avatars/avatar.png"
    monkeypatch.setenv("AVATAR_STORAGE_BACKEND", "supabase")
    monkeypatch.setattr(
        alumnos_router,
        "subir_avatar_supabase",
        lambda ruta, contenido, tipo: url_publica,
    )

    png = b"\x89PNG\r\n\x1a\ncontenido-simulado"
    respuesta = client.post(
        f"/alumnos/{alumno['id']}/avatar",
        files={"archivo": ("avatar.png", png, "image/png")},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["avatar_url"] == f"/alumnos/{alumno['id']}/avatar"


def test_rechaza_avatar_no_imagen(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={"documento": "12345683", "nombre_completo": "Avatar Inválido"},
        headers=auth_headers,
    ).json()
    respuesta = client.post(
        f"/alumnos/{alumno['id']}/avatar",
        files={"archivo": ("avatar.txt", b"texto plano", "text/plain")},
        headers=auth_headers,
    )
    assert respuesta.status_code == 415


def test_admin_carga_consulta_y_elimina_documentos_de_alumno(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={"documento": "12345684", "nombre_completo": "Documentos Prueba"},
        headers=auth_headers,
    ).json()
    archivo = ("%PDF-1.7 certificado", "certificado.pdf", "application/pdf")
    subida = client.post(
        f"/alumnos/{alumno['id']}/documentos",
        data={"tipo": "Certificado médico"},
        files={"archivo": (archivo[1], archivo[0].encode(), archivo[2])},
        headers=auth_headers,
    )

    assert subida.status_code == 201
    documento = subida.json()
    assert documento["tipo"] == "Certificado médico"
    assert documento["nombre_archivo"] == "certificado.pdf"

    reemplazo = client.post(
        f"/alumnos/{alumno['id']}/documentos",
        data={"tipo": "Certificado médico"},
        files={"archivo": ("certificado-actualizado.pdf", b"%PDF-1.7 actualizado", "application/pdf")},
        headers=auth_headers,
    )
    assert reemplazo.status_code == 201
    assert reemplazo.json()["id"] == documento["id"]
    assert reemplazo.json()["nombre_archivo"] == "certificado-actualizado.pdf"

    listado = client.get(f"/alumnos/{alumno['id']}/documentos", headers=auth_headers)
    assert [item["id"] for item in listado.json()] == [documento["id"]]
    descargado = client.get(
        f"/alumnos/{alumno['id']}/documentos/{documento['id']}",
        headers=auth_headers,
    )
    assert descargado.status_code == 200
    assert descargado.content == b"%PDF-1.7 actualizado"

    eliminado = client.delete(
        f"/alumnos/{alumno['id']}/documentos/{documento['id']}",
        headers=auth_headers,
    )
    assert eliminado.status_code == 204
    assert client.get(f"/alumnos/{alumno['id']}/documentos", headers=auth_headers).json() == []


def test_rechaza_documento_de_alumno_que_no_es_pdf_o_imagen(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={"documento": "12345685", "nombre_completo": "Documento Inválido"},
        headers=auth_headers,
    ).json()
    respuesta = client.post(
        f"/alumnos/{alumno['id']}/documentos",
        data={"tipo": "Documento de identidad"},
        files={"archivo": ("archivo.txt", b"texto plano", "text/plain")},
        headers=auth_headers,
    )
    assert respuesta.status_code == 415


def test_rechaza_tipo_de_documento_de_alumno_no_seleccionable(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={"documento": "12345686", "nombre_completo": "Tipo Inválido"},
        headers=auth_headers,
    ).json()
    respuesta = client.post(
        f"/alumnos/{alumno['id']}/documentos",
        data={"tipo": "Documento inventado"},
        files={"archivo": ("documento.pdf", b"%PDF-1.7 documento", "application/pdf")},
        headers=auth_headers,
    )
    assert respuesta.status_code == 422


def test_editar_alumno(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "12345680",
            "nombre_completo": "Nombre anterior",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()

    response = client.put(
        f"/alumnos/{alumno['id']}",
        json={
            "documento": "12345680",
            "nombre_completo": "Nombre actualizado",
            "categoria": "Mayores",
            "telefono": "3001234567",
        },
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["nombre_completo"] == "Nombre actualizado"
    assert response.json()["categoria"] == "Mayores"


def test_cambiar_estado_alumno(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "12345681",
            "nombre_completo": "Estudiante de prueba",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    assert alumno["activo"] is True

    desactivar = client.patch(
        f"/alumnos/{alumno['id']}/estado",
        json={"activo": False},
        headers=auth_headers,
    )
    assert desactivar.status_code == 200
    assert desactivar.json()["activo"] is False
    assert client.get("/alumnos/", headers=auth_headers).json()[0]["activo"] is False

    activar = client.patch(
        f"/alumnos/{alumno['id']}/estado",
        json={"activo": True},
        headers=auth_headers,
    )
    assert activar.status_code == 200
    assert activar.json()["activo"] is True


def test_no_eliminar_alumno_con_asistencias(client, auth_headers):
    alumno_response = client.post(
        "/alumnos/",
        json={
            "documento": "12345679",
            "nombre_completo": "Ana Prueba",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    )
    alumno_id = alumno_response.json()["id"]
    asistencia_response = client.post(
        "/asistencias/",
        json={
            "alumno_id": alumno_id,
            "fecha": "2026-11-17",
            "presente": True,
        },
        headers=auth_headers,
    )
    assert asistencia_response.status_code == 201
    assert client.delete(f"/alumnos/{alumno_id}", headers=auth_headers).status_code == 409
