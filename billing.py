from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

import models


RECARGO_EXTEMPORANEO = Decimal("10000.00")


def calcular_saldo_suscripcion(db: Session, suscripcion, plan, hoy: date | None = None) -> dict:
    hoy = hoy or date.today()
    precio = Decimal(str(
        suscripcion.precio_acordado
        if suscripcion.precio_acordado is not None
        else plan.precio or 0
    ))
    total_pagado = Decimal(str(db.query(
        func.coalesce(func.sum(models.PagoModel.monto), 0)
    ).filter(
        models.PagoModel.suscripcion_id == suscripcion.id,
        models.PagoModel.plan_id == suscripcion.plan_id,
        models.PagoModel.periodo_inicio == suscripcion.fecha_inicio,
        models.PagoModel.periodo_fin == suscripcion.fecha_fin,
    ).scalar() or 0))

    recargo = Decimal(str(getattr(suscripcion, "recargo_extemporaneo", 0) or 0))
    if precio > 0 and suscripcion.fecha_fin < hoy and total_pagado < precio:
        recargo = max(recargo, RECARGO_EXTEMPORANEO)

    total_debido = precio + recargo
    return {
        "precio": precio,
        "total_pagado": total_pagado,
        "recargo_extemporaneo": recargo,
        "total_debido": total_debido,
        "saldo_pendiente": max(total_debido - total_pagado, Decimal("0")),
    }
