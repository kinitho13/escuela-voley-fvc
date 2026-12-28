import os
import requests

from fastapi import APIRouter, Depends
from routers.auth import exigir_rol

router = APIRouter()

@router.get("/diagnostico/brevo")
def diagnostico_brevo(usuario=Depends(exigir_rol("administrador"))):
    clave = os.getenv("BREVO_API_KEY", "").strip()

    if not clave:
        return {
            "estado": "error",
            "detalle": "BREVO_API_KEY no configurada"
        }

    try:
        respuesta = requests.get(
            "https://api.brevo.com/v3/account",
            headers={
                "api-key": clave,
                "accept": "application/json"
            },
            timeout=15
        )

        return {
            "estado": "correcto" if respuesta.status_code == 200 else "error",
            "codigo_http": respuesta.status_code
        }

    except requests.RequestException:
        return {
            "estado": "error",
            "detalle": "Fallo de conexión con Brevo"
        }
