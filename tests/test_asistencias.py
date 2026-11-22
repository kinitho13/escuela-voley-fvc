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
