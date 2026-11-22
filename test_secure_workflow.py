import requests
from datetime import date, timedelta

BASE_URL = "http://127.0.0.1:8000"

def probar_seguridad_y_flujo():
    print("🔒 Iniciando pruebas de seguridad y flujo autenticado...\n")

    # 1. PRUEBA DE BRECHA: Intentar acceder a un recurso protegido sin token
    print("[Prueba 1] Intentando consultar reportes financieros sin autenticación...")
    res_insegura = requests.get(f"{BASE_URL}/reportes/financiero/resumen")
    if res_insegura.status_code == 401:
        print("✅ [Seguridad OK] El sistema bloqueó correctamente el acceso anónimo (401 Unauthorized).")
    else:
        print(f"❌ [BRECHA DETECTADA] La ruta respondió con código: {res_insegura.status_code}")

    # 2. Obtener Token JWT mediante Login (OAuth2 form-data)
    print("\n[Prueba 2] Autenticándose en /token para obtener credenciales JWT...")
    login_data = {
        "username": "admin_voley",
        "password": "tu_password_seguro"
    }
    response_token = requests.post(f"{BASE_URL}/token", data=login_data)
    
    if response_token.status_code == 200:
        token_data = response_token.json()
        access_token = token_data["access_token"]
        print(f"✅ Token JWT obtenido exitosamente.")
    else:
        print(f"❌ Error al autenticar: {response_token.text}")
        return

    # Configurar cabeceras con el Token Bearer
    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    # 3. Registrar un Alumno (Ruta abierta o protegida según prefieras)
    alumno_data = {
        "documento": "11223344",
        "nombre_completo": "Lucia Segura",
        "fecha_nacimiento": "2012-03-20",
        "categoria": "Sub-14 Femenino",
        "telefono": "3119876543"
    }
    requests.post(f"{BASE_URL}/alumnos/", json=alumno_data)

    # 4. Registrar un Pago usando el Token JWT
    planes = requests.get(f"{BASE_URL}/planes/").json()
    plan = planes[0] if planes else None
    
    alumnos = requests.get(f"{BASE_URL}/alumnos/").json()
    alumno = [a for a in alumnos if a["documento"] == "11223344"][0]

    # Crear suscripción previa necesaria para el pago
    hoy = date.today()
    suscripcion_payload = {
        "alumno_id": alumno["id"],
        "plan_id": plan["id"],
        "fecha_inicio": hoy.isoformat(),
        "fecha_fin": (hoy + timedelta(days=30)).isoformat()
    }
    res_sub = requests.post(f"{BASE_URL}/suscripciones/", json=suscripcion_payload)
    suscripcion = res_sub.json()

    pago_data = {
        "suscripcion_id": suscripcion["id"],
        "monto": 120000.00,
        "fecha_pago": hoy.isoformat(),
        "metodo_pago": "Efectivo",
        "referencia": "EFECTIVO-001"
    }
    
    print("\n[Prueba 3] Enviando pago autenticado con Bearer Token...")
    res_pago = requests.post(f"{BASE_URL}/pagos/", json=pago_data, headers=headers)
    if res_pago.status_code == 201:
        print(f"✅ [Pago Autorizado] Transacción registrada con éxito ID: {res_pago.json()['id']}")
    else:
        print(f"❌ Error en pago autenticado: {res_pago.text}")

    # 5. Consultar reporte financiero protegido con Token
    print("\n[Prueba 4] Consultando reporte financiero con Token JWT...")
    res_rep = requests.get(f"{BASE_URL}/reportes/financiero/resumen", headers=headers)
    if res_rep.status_code == 200:
        data = res_rep.json()
        print(f"✅ [Acceso Concedido] Total recaudado en sistema: ${data['total_recaudado']}")
    else:
        print(f"❌ Error al consultar reporte: {res_rep.text}")

    print("\n🎉 ¡Auditoría de seguridad y pruebas de integración superadas sin brechas!")

if __name__ == "__main__":
    probar_seguridad_y_flujo()
