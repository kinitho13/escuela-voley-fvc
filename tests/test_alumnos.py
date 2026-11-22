def test_crear_alumno(client, auth_headers):
    response = client.post(
        "/alumnos/",
        json={
            "documento": "87654321",
            "nombre_completo": "Ana Gómez",
            "telefono": "3109876543",
            "categoria": "Mayores"
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["documento"] == "87654321"
    assert data["nombre_completo"] == "Ana Gómez"
    assert "id" in data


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
