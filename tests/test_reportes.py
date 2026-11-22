def test_reporte_financiero(client):
    response = client.get("/reportes/financiero")
    # Si requiere autenticación devolverá 401, si pasa devolverá 200
    assert response.status_code in [200, 401]

def test_reporte_suscripciones(client):
    response = client.get("/reportes/suscripciones-estado")
    assert response.status_code in [200, 401]

def test_reporte_asistencias(client):
    response = client.get("/reportes/asistencias-resumen")
    assert response.status_code in [200, 401]
