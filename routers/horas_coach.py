from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import exigir_roles, get_current_user
import models


router = APIRouter(
    prefix="/horas-coach",
    tags=["Control de horas de coaches"],
    dependencies=[Depends(exigir_roles("administrador", "entrenador"))],
)

DIA_SEMANA = {
    0: "Lunes",
    1: "Martes",
    2: "Miércoles",
    3: "Jueves",
    4: "Viernes",
    5: "Sábado",
    6: "Domingo",
}


class HorarioCoachCreate(BaseModel):
    coach_id: int
    dia_semana: int = Field(..., ge=0, le=6)
    categoria: str = Field(..., min_length=1, max_length=50)
    hora_inicio: time
    hora_fin: time

    @field_validator("categoria")
    @classmethod
    def normalizar_categoria(cls, value):
        return value.strip()

    @model_validator(mode="after")
    def validar_horas(self):
        if self.hora_fin <= self.hora_inicio:
            raise ValueError("La hora final debe ser posterior a la hora de inicio.")
        return self


class HorariosCoachMasivosCreate(BaseModel):
    coach_id: int
    dias_semana: list[int] = Field(..., min_length=1, max_length=7)
    categorias: list[str] = Field(..., min_length=1, max_length=20)
    hora_inicio: time
    hora_fin: time

    @field_validator("dias_semana")
    @classmethod
    def normalizar_dias(cls, value):
        if any(dia not in range(7) for dia in value):
            raise ValueError("Los días deben estar entre lunes y domingo.")
        return sorted(set(value))

    @field_validator("categorias")
    @classmethod
    def normalizar_categorias(cls, value):
        categorias = list(dict.fromkeys(categoria.strip() for categoria in value))
        if any(not categoria for categoria in categorias):
            raise ValueError("Las categorías no pueden estar vacías.")
        return categorias

    @model_validator(mode="after")
    def validar_horas(self):
        if self.hora_fin <= self.hora_inicio:
            raise ValueError("La hora final debe ser posterior a la hora de inicio.")
        return self


class HoraTrabajadaCreate(BaseModel):
    sesion_id: Optional[int] = None
    coach_id: Optional[int] = None
    fecha: date
    categoria: str = Field(..., min_length=1, max_length=50)
    hora_inicio: time
    hora_fin: time
    observacion: Optional[str] = Field(None, max_length=255)

    @field_validator("categoria")
    @classmethod
    def normalizar_categoria(cls, value):
        return value.strip()

    @field_validator("observacion")
    @classmethod
    def normalizar_observacion(cls, value):
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validar_horas(self):
        if self.hora_fin <= self.hora_inicio:
            raise ValueError("La hora final debe ser posterior a la hora de inicio.")
        return self


class HorarioCoachResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    coach_id: int
    coach: str
    dia_semana: int
    categoria: str
    hora_inicio: time
    hora_fin: time


class HoraTrabajadaResponse(BaseModel):
    id: int
    sesion_id: Optional[int]
    coach_id: int
    coach: str
    fecha: date
    categoria: str
    hora_inicio: time
    hora_fin: time
    horas: float
    observacion: Optional[str]
    registrado_por: str


def _es_administrador(usuario: models.UsuarioModel) -> bool:
    return usuario.rol == "administrador"


def _coach_activo(db: Session, coach_id: int) -> models.UsuarioModel:
    coach = db.get(models.UsuarioModel, coach_id)
    if not coach or coach.rol != "entrenador" or not coach.activo:
        raise HTTPException(status_code=404, detail="No se encontró un coach activo.")
    return coach


def _horario_response(db: Session, horario: models.HorarioCoachModel) -> dict:
    coach = db.get(models.UsuarioModel, horario.coach_id)
    return {
        "id": horario.id,
        "coach_id": horario.coach_id,
        "coach": coach.username if coach else "Coach no disponible",
        "dia_semana": horario.dia_semana,
        "categoria": horario.categoria,
        "hora_inicio": horario.hora_inicio,
        "hora_fin": horario.hora_fin,
    }


def _horas_response(db: Session, registro: models.HoraTrabajadaCoachModel) -> dict:
    coach = db.get(models.UsuarioModel, registro.coach_id)
    registrado_por = db.get(models.UsuarioModel, registro.registrado_por)
    minutos = (
        datetime.combine(registro.fecha, registro.hora_fin)
        - datetime.combine(registro.fecha, registro.hora_inicio)
    ).total_seconds() / 3600
    return {
        "id": registro.id,
        "sesion_id": registro.sesion_id,
        "coach_id": registro.coach_id,
        "coach": coach.username if coach else "Coach no disponible",
        "fecha": registro.fecha,
        "categoria": registro.categoria,
        "hora_inicio": registro.hora_inicio,
        "hora_fin": registro.hora_fin,
        "horas": round(minutos, 2),
        "observacion": registro.observacion,
        "registrado_por": registrado_por.username if registrado_por else "Usuario no disponible",
    }


def _sesion_para_registro(
    db: Session,
    sesion_id: Optional[int],
    fecha: date,
    categoria: str,
    hora_inicio: time,
    hora_fin: time,
) -> Optional[models.SesionClaseModel]:
    if sesion_id is None:
        return None
    sesion = db.get(models.SesionClaseModel, sesion_id)
    if not sesion:
        raise HTTPException(status_code=404, detail="La sesión no existe.")
    if sesion.fecha_hora.date() != fecha or sesion.categoria != categoria:
        raise HTTPException(
            status_code=422,
            detail="La fecha y categoría deben coincidir con la sesión seleccionada.",
        )
    inicio_registrado = datetime.combine(fecha, hora_inicio)
    fin_registrado = datetime.combine(fecha, hora_fin)
    fin_programado = sesion.fecha_hora + timedelta(minutes=sesion.duracion_minutos)
    if inicio_registrado != sesion.fecha_hora or fin_registrado != fin_programado:
        raise HTTPException(
            status_code=422,
            detail="Las horas registradas deben coincidir con el horario y duración de la sesión.",
        )
    return sesion


def _validar_sesion_sin_registro(
    db: Session,
    sesion_id: Optional[int],
    registro_id: Optional[int] = None,
) -> None:
    if sesion_id is None:
        return
    consulta = db.query(models.HoraTrabajadaCoachModel.id).filter(
        models.HoraTrabajadaCoachModel.sesion_id == sesion_id,
    )
    if registro_id is not None:
        consulta = consulta.filter(models.HoraTrabajadaCoachModel.id != registro_id)
    if consulta.first():
        raise HTTPException(
            status_code=409,
            detail="Ya existe un registro de horas para esta sesión.",
        )


def _horas_sin_solapamiento(intervalos: list[tuple[datetime, datetime]]) -> float:
    if not intervalos:
        return 0.0
    ordenados = sorted(intervalos)
    inicio_actual, fin_actual = ordenados[0]
    segundos = 0.0
    for inicio, fin in ordenados[1:]:
        if inicio <= fin_actual:
            fin_actual = max(fin_actual, fin)
            continue
        segundos += (fin_actual - inicio_actual).total_seconds()
        inicio_actual, fin_actual = inicio, fin
    segundos += (fin_actual - inicio_actual).total_seconds()
    return segundos / 3600


@router.get("/horarios", response_model=list[HorarioCoachResponse])
def listar_horarios(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    consulta = db.query(models.HorarioCoachModel)
    if not _es_administrador(current_user):
        consulta = consulta.filter(models.HorarioCoachModel.coach_id == current_user.id)
    return [
        _horario_response(db, horario)
        for horario in consulta.order_by(
            models.HorarioCoachModel.dia_semana,
            models.HorarioCoachModel.hora_inicio,
        ).all()
    ]


@router.post(
    "/horarios",
    response_model=HorarioCoachResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador"))],
)
def crear_horario(
    datos: HorarioCoachCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    _coach_activo(db, datos.coach_id)
    horario = models.HorarioCoachModel(
        **datos.model_dump(),
        creado_por=current_user.id,
    )
    db.add(horario)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Ese horario ya está asignado a este coach.",
        ) from error
    db.refresh(horario)
    return _horario_response(db, horario)


@router.post(
    "/horarios/masivos",
    response_model=list[HorarioCoachResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador"))],
)
def crear_horarios_masivos(
    datos: HorariosCoachMasivosCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    _coach_activo(db, datos.coach_id)
    horarios = [
        models.HorarioCoachModel(
            coach_id=datos.coach_id,
            dia_semana=dia,
            categoria=categoria,
            hora_inicio=datos.hora_inicio,
            hora_fin=datos.hora_fin,
            creado_por=current_user.id,
        )
        for dia in datos.dias_semana
        for categoria in datos.categorias
    ]
    db.add_all(horarios)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Una o más combinaciones de día y categoría ya están asignadas. No se guardó ningún horario.",
        ) from error
    for horario in horarios:
        db.refresh(horario)
    return [_horario_response(db, horario) for horario in horarios]


@router.put(
    "/horarios/{horario_id}",
    response_model=HorarioCoachResponse,
    dependencies=[Depends(exigir_roles("administrador"))],
)
def actualizar_horario(
    horario_id: int,
    datos: HorarioCoachCreate,
    db: Session = Depends(get_db),
):
    horario = db.get(models.HorarioCoachModel, horario_id)
    if not horario:
        raise HTTPException(status_code=404, detail="El horario no existe.")
    _coach_activo(db, datos.coach_id)
    for campo, valor in datos.model_dump().items():
        setattr(horario, campo, valor)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Ese horario ya está asignado a este coach.",
        ) from error
    db.refresh(horario)
    return _horario_response(db, horario)


@router.delete(
    "/horarios/{horario_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_roles("administrador"))],
)
def eliminar_horario(horario_id: int, db: Session = Depends(get_db)):
    horario = db.get(models.HorarioCoachModel, horario_id)
    if not horario:
        raise HTTPException(status_code=404, detail="El horario no existe.")
    db.delete(horario)
    db.commit()


@router.get("/trabajos", response_model=list[HoraTrabajadaResponse])
def listar_horas_trabajadas(
    desde: date = Query(...),
    hasta: date = Query(...),
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    _validar_rango(desde, hasta)
    consulta = db.query(models.HoraTrabajadaCoachModel).filter(
        models.HoraTrabajadaCoachModel.fecha.between(desde, hasta)
    )
    if not _es_administrador(current_user):
        consulta = consulta.filter(models.HoraTrabajadaCoachModel.coach_id == current_user.id)
    registros = consulta.order_by(
        models.HoraTrabajadaCoachModel.fecha.desc(),
        models.HoraTrabajadaCoachModel.hora_inicio,
    ).all()
    return [_horas_response(db, registro) for registro in registros]


@router.post(
    "/trabajos",
    response_model=HoraTrabajadaResponse,
    status_code=status.HTTP_201_CREATED,
)
def registrar_horas_trabajadas(
    datos: HoraTrabajadaCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if datos.sesion_id is None:
        raise HTTPException(
            status_code=422,
            detail="Selecciona una sesión programada para registrar las horas trabajadas.",
        )
    sesion = _sesion_para_registro(
        db, datos.sesion_id, datos.fecha, datos.categoria, datos.hora_inicio, datos.hora_fin
    )
    if _es_administrador(current_user):
        if sesion:
            coach_id = sesion.coach_id
            if coach_id is None:
                raise HTTPException(status_code=422, detail="Asigna un coach a la sesión antes de registrar sus horas.")
            if datos.coach_id is not None and datos.coach_id != coach_id:
                raise HTTPException(status_code=422, detail="El coach del registro debe coincidir con el coach de la sesión.")
        elif datos.coach_id is None:
            raise HTTPException(status_code=422, detail="Selecciona el coach al que corresponde el registro.")
        else:
            coach_id = datos.coach_id
    else:
        if sesion and sesion.coach_id != current_user.id:
            raise HTTPException(status_code=403, detail="Solo puedes registrar horas de tus propias sesiones.")
        if datos.coach_id is not None and datos.coach_id != current_user.id:
            raise HTTPException(status_code=403, detail="Solo puedes registrar tus propias horas.")
        coach_id = current_user.id
    _validar_sesion_sin_registro(db, datos.sesion_id)
    _coach_activo(db, coach_id)
    registro = models.HoraTrabajadaCoachModel(
        sesion_id=datos.sesion_id,
        coach_id=coach_id,
        fecha=datos.fecha,
        categoria=datos.categoria,
        hora_inicio=datos.hora_inicio,
        hora_fin=datos.hora_fin,
        observacion=datos.observacion,
        registrado_por=current_user.id,
    )
    db.add(registro)
    db.commit()
    db.refresh(registro)
    return _horas_response(db, registro)


@router.put("/trabajos/{registro_id}", response_model=HoraTrabajadaResponse)
def actualizar_horas_trabajadas(
    registro_id: int,
    datos: HoraTrabajadaCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    registro = db.get(models.HoraTrabajadaCoachModel, registro_id)
    if not registro:
        raise HTTPException(status_code=404, detail="El registro de horas no existe.")
    sesion = _sesion_para_registro(
        db, datos.sesion_id, datos.fecha, datos.categoria, datos.hora_inicio, datos.hora_fin
    )
    if _es_administrador(current_user):
        if sesion:
            coach_id = sesion.coach_id
            if coach_id is None:
                raise HTTPException(status_code=422, detail="Asigna un coach a la sesión antes de registrar sus horas.")
            if datos.coach_id is not None and datos.coach_id != coach_id:
                raise HTTPException(status_code=422, detail="El coach del registro debe coincidir con el coach de la sesión.")
        elif datos.coach_id is None:
            raise HTTPException(status_code=422, detail="Selecciona el coach al que corresponde el registro.")
        else:
            coach_id = datos.coach_id
    else:
        if registro.coach_id != current_user.id:
            raise HTTPException(status_code=403, detail="Solo puedes modificar tus propios registros.")
        if datos.coach_id is not None and datos.coach_id != current_user.id:
            raise HTTPException(status_code=403, detail="Solo puedes registrar tus propias horas.")
        coach_id = current_user.id
    _validar_sesion_sin_registro(db, datos.sesion_id, registro_id)
    _coach_activo(db, coach_id)
    registro.coach_id = coach_id
    registro.sesion_id = datos.sesion_id
    registro.fecha = datos.fecha
    registro.categoria = datos.categoria
    registro.hora_inicio = datos.hora_inicio
    registro.hora_fin = datos.hora_fin
    registro.observacion = datos.observacion
    db.commit()
    db.refresh(registro)
    return _horas_response(db, registro)


@router.get("/resumen")
def resumen_horas(
    desde: date = Query(...),
    hasta: date = Query(...),
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    _validar_rango(desde, hasta)
    coaches_consulta = db.query(models.UsuarioModel).filter(
        models.UsuarioModel.rol == "entrenador",
    )
    if not _es_administrador(current_user):
        coaches_consulta = coaches_consulta.filter(models.UsuarioModel.id == current_user.id)
    coaches = coaches_consulta.order_by(models.UsuarioModel.username).all()

    inicio = datetime.combine(desde, time.min)
    fin = datetime.combine(hasta + timedelta(days=1), time.min)
    sesiones = db.query(models.SesionClaseModel).filter(
        models.SesionClaseModel.coach_id.in_([coach.id for coach in coaches] or [-1]),
        models.SesionClaseModel.fecha_hora >= inicio,
        models.SesionClaseModel.fecha_hora < fin,
    ).all()
    registros = db.query(models.HoraTrabajadaCoachModel).filter(
        models.HoraTrabajadaCoachModel.coach_id.in_([coach.id for coach in coaches] or [-1]),
        models.HoraTrabajadaCoachModel.fecha.between(desde, hasta),
    ).all()

    agrupados = {}
    for sesion in sesiones:
        grupo = agrupados.setdefault(sesion.coach_id, {
            "categorias": set(),
            "intervalos_programados": [],
            "intervalos_trabajados": [],
            "sesiones_programadas": set(),
            "registros": 0,
        })
        inicio_sesion = sesion.fecha_hora
        fin_sesion = inicio_sesion + timedelta(minutes=sesion.duracion_minutos)
        grupo["categorias"].add(sesion.categoria)
        grupo["intervalos_programados"].append((inicio_sesion, fin_sesion))
        grupo["sesiones_programadas"].add((inicio_sesion, fin_sesion))

    for registro in registros:
        grupo = agrupados.setdefault(registro.coach_id, {
            "categorias": set(),
            "intervalos_programados": [],
            "intervalos_trabajados": [],
            "sesiones_programadas": set(),
            "registros": 0,
        })
        grupo["categorias"].add(registro.categoria)
        grupo["intervalos_trabajados"].append((
            datetime.combine(registro.fecha, registro.hora_inicio),
            datetime.combine(registro.fecha, registro.hora_fin),
        ))
        grupo["registros"] += 1

    coaches_por_id = {coach.id: coach for coach in coaches}
    detalle = []
    for coach_id, valores in sorted(agrupados.items()):
        coach = coaches_por_id[coach_id]
        valor_hora = float(coach.valor_hora or 0)
        horas_programadas = _horas_sin_solapamiento(valores["intervalos_programados"])
        horas_trabajadas = _horas_sin_solapamiento(valores["intervalos_trabajados"])
        detalle.append({
            "coach_id": coach_id,
            "coach": coach.username,
            "categoria": ", ".join(sorted(valores["categorias"])),
            "horas_programadas": round(horas_programadas, 2),
            "horas_trabajadas": horas_trabajadas,
            "diferencia": round(horas_trabajadas - horas_programadas, 2),
            "registros": valores["registros"],
            "sesiones_programadas": len(valores["sesiones_programadas"]),
            "valor_hora": round(valor_hora, 2),
            "valor_pagado": round(horas_trabajadas * valor_hora, 2),
        })
    return {
        "desde": desde,
        "hasta": hasta,
        "horas_programadas": round(sum(item["horas_programadas"] for item in detalle), 2),
        "horas_trabajadas": round(sum(item["horas_trabajadas"] for item in detalle), 2),
        "diferencia": round(sum(item["diferencia"] for item in detalle), 2),
        "valor_pagado": round(sum(item["valor_pagado"] for item in detalle), 2),
        "detalle": detalle,
    }


def _validar_rango(desde: date, hasta: date):
    if hasta < desde:
        raise HTTPException(status_code=422, detail="La fecha final debe ser igual o posterior a la inicial.")
    if (hasta - desde).days > 90:
        raise HTTPException(status_code=422, detail="El rango de consulta no puede superar 90 días.")
