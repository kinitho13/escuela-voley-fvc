import requests
from datetime import date, timedelta

BASE_URL = "http://127.0.0.1:8000"

def probar_flujo_completo():
    print("🚀 Iniciando prueba de integración del sistema de Vóley...\n")

    # 1. Registrar un Alumno
    alumno_data = {
        "documento": "99887766",
        "nombre_completo": "Carlos Test Alumno",
        "fecha_nacimiento": "2010-05-14",
        "categoria": "Sub-16 Masculino",
        "telefono": "3101234567",
        "nombre_acudiente": "Martha Test",
        "telefono_acudiente": "3209876543"
    }
    response = requests.post(f"{BASE_URL}/alumnos/", json=alumno_data)
    if response.status_code == 201:
        alumno = response.json()
        print(f"✅ [1/5] Alumno creado con éxito. ID: {alumno['id']}")
    else:
        print(f"⚠️ [1/5] Alumno ya existía o error: {response.json()}")
        alumnos = requests.get(f"{BASE_URL}/alumnos/").json()
        alumno = [a for a in alumnos if a["documento"] == "99887766"][0]

    # 2. Crear un Plan de Entrenamiento
    plan_data = {
        "nombre": "Plan Trimestral Elite",
        "precio": 150000.00,
        "duracion_dias": 90,
        "descripcion": "Acceso completo a entrenamientos de martes y jueves"
    }
    response = requests.post(f"{BASE_URL}/planes/", json=plan_data)
    if response.status_code == 201:
        plan = response.json()
        print(f"✅ [2/5] Plan creado con éxito. ID: {plan['id']}")
    else:
        planes = requests.get(f"{BASE_URL}/planes/").json()
        plan = planes[-1]
        print(f"ℹ️ [2/5] Usando plan existente ID: {plan['id']}")

    # 3. Crear una Suscripción
    hoy = date.today()
    fin = hoy + timedelta(days=plan["duracion_dias"])
    suscripcion_data = {
        "alumno_id": alumno["id"],
        "plan_id": plan["id"],
        "fecha_inicio": hoy.isoformat(),
        "fecha_fin": fin.isoformat()
    }
    response = requests.post(f"{BASE_URL}/suscripciones/", json=suscripcion_data)
    if response.status_code == 201:
        suscripcion = response.json()
        print(f"✅ [3/5] Suscripción creada con éxito. ID: {suscripcion['id']}")
    else:
        suscripciones = requests.get(f"{BASE_URL}/suscripciones/").json()
        suscripcion = suscripciones[-1]
        print(f"ℹ️ [3/5] Usando suscripción existente ID: {suscripcion['id']}")

    # 4. Registrar un Pago
    pago_data = {
        "suscripcion_id": suscripcion["id"],
        "monto": float(plan["precio"]),
        "fecha_pago": hoy.isoformat(),
        "metodo_pago": "Transferencia Bancaria",
        "referencia": "TRX-987654321"
    }
    response = requests.post(f"{BASE_URL}/pagos/", json=pago_data)
    if response.status_code == 201:
        pago = response.json()
        print(f"✅ [4/5] Pago registrado con éxito. ID: {pago['id']} - Monto: ${pago['monto']}")
    else:
        print(f"❌ [4/5] Error al registrar pago: {response.text}")

    # 5. Registrar Asistencia
    asistencia_data = {
        "alumno_id": alumno["id"],
        "fecha": hoy.isoformat(),
        "presente": True,
        "observaciones": "Llegó puntual y con equipamiento completo."
    }
    response = requests.post(f"{BASE_URL}/asistencias/", json=asistencia_data)
    if response.status_code == 201:
        asistencia = response.json()
        print(f"✅ [5/5] Asistencia registrada con éxito para el alumno ID: {asistencia['alumno_id']}")
    else:
        print(f"❌ [5/5] Error al registrar asistencia: {response.text}")

    # 6. Consultar Reportes Financieros y de Asistencia
    print("\n📊 Consultando resúmenes y reportes del sistema...")
    resumen_financiero = requests.get(f"{BASE_URL}/reportes/financiero/resumen").json()
    print(f"   💰 Total Recaudado en el Sistema: ${resumen_financiero['total_recaudado']}")
    
    stats_asistencia = requests.get(f"{BASE_URL}/reportes/asistencias/stats").json()
    print(f"   🏐 Total Asistencias Presentes: {stats_asistencia['total_asistencias_presente']} / {stats_asistencia['total_control_asistencias']}")

    print("\n🎉 ¡Prueba de integración completada exitosamente!")

if __name__ == "__main__":
    probar_flujo_completo()
