from datetime import date


def test_resumen_y_actualizacion_de_asistencias(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "33334444",
            "nombre_completo": "Alumno asistencia",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    payload = {
        "alumno_id": alumno["id"],
        "fecha": date.today().isoformat(),
        "presente": True,
    }

    primera = client.post("/asistencias/", json=payload, headers=auth_headers)
    segunda = client.post("/asistencias/", json=payload, headers=auth_headers)

    assert primera.status_code == 201
    assert segunda.status_code == 201
    assert primera.json()["id"] == segunda.json()["id"]
    resumen = client.get("/asistencias/resumen", headers=auth_headers)
    assert resumen.json() == [{"alumno_id": alumno["id"], "total_asistencias": 1}]

    payload["presente"] = False
    actualizada = client.put(
        f"/asistencias/{primera.json()['id']}",
        json=payload,
        headers=auth_headers,
    )
    assert actualizada.status_code == 200
    assert client.get("/asistencias/resumen", headers=auth_headers).json() == []


def test_asistencia_se_asocia_a_sesion_y_valida_categoria_y_fecha(client, auth_headers):
    alumno = client.post(
        "/alumnos/",
        json={
            "documento": "33334445",
            "nombre_completo": "Alumno con sesión",
            "categoria": "Juvenil",
        },
        headers=auth_headers,
    ).json()
    sesion = client.post(
        "/sesiones/",
        json={"categoria": "Juvenil", "fecha_hora": "2030-07-12T16:30:00"},
        headers=auth_headers,
    ).json()
    payload = {
        "alumno_id": alumno["id"],
        "sesion_id": sesion["id"],
        "fecha": "2030-07-12",
        "presente": False,
    }

    asistencia = client.post("/asistencias/", json=payload, headers=auth_headers)
    assert asistencia.status_code == 201
    assert asistencia.json()["sesion_id"] == sesion["id"]
    assert asistencia.json()["presente"] is False

    fecha_incorrecta = {**payload, "fecha": "2030-07-13"}
    assert client.post("/asistencias/", json=fecha_incorrecta, headers=auth_headers).status_code == 422

    categoria_incorrecta = client.post(
        "/alumnos/",
        json={
            "documento": "33334446",
            "nombre_completo": "Otra categoría",
            "categoria": "Infantil",
        },
        headers=auth_headers,
    ).json()
    payload_incorrecto = {**payload, "alumno_id": categoria_incorrecta["id"], "presente": True}
    assert client.post("/asistencias/", json=payload_incorrecto, headers=auth_headers).status_code == 422
