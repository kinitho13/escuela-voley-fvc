import json
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import exigir_rol
import models

router = APIRouter(
    prefix="/respaldos",
    tags=["Respaldos"],
    dependencies=[Depends(exigir_rol("administrador"))],
)

TABLAS_RESPALDO = (
    models.UsuarioModel,
    models.AlumnoModel,
    models.RestriccionAccesoDeportistaModel,
    models.PlanModel,
    models.SuscripcionModel,
    models.PagoModel,
    models.ConfiguracionPagoModel,
    models.SolicitudPagoModel,
    models.TransaccionWompiModel,
    models.AsistenciaModel,
    models.UsuarioAlumnoModel,
)


def _serializar_registro(registro, excluir=()):
    salida = {}
    for columna in registro.__table__.columns:
        if columna.name in excluir:
            continue
        valor = getattr(registro, columna.name)
        if isinstance(valor, (date, datetime)):
            valor = valor.isoformat()
        elif isinstance(valor, Decimal):
            valor = str(valor)
        salida[columna.name] = valor
    return salida


@router.get("/descargar")
def descargar_respaldo(db: Session = Depends(get_db)):
    datos = {
        "generado": datetime.now().astimezone().isoformat(),
        "formato": "Respaldo JSON de datos operativos; no incluye hashes de contraseñas ni archivos de comprobantes.",
        "tablas": {
            tabla.__tablename__: [
                _serializar_registro(
                    registro,
                    excluir=(
                        ("hashed_password",)
                        if tabla is models.UsuarioModel
                        else ("comprobante",)
                        if tabla is models.SolicitudPagoModel
                        else ()
                    ),
                )
                for registro in db.query(tabla).order_by(tabla.id).all()
            ]
            for tabla in TABLAS_RESPALDO
        },
    }
    contenido = BytesIO(json.dumps(datos, ensure_ascii=False, indent=2).encode("utf-8"))
    filename = f"respaldo_voley_{date.today().isoformat()}.json"
    return StreamingResponse(
        contenido,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
