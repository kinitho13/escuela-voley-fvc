from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from unicodedata import combining, normalize
from zipfile import BadZipFile
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.utils.datetime import from_excel
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import get_current_user
from routers.suscripciones import actualizar_estados_vencidos, respuestas_suscripciones
import models

router = APIRouter(
    prefix="/alumnos",
    tags=["Alumnos"],
    dependencies=[Depends(get_current_user)],
)

MAX_EXCEL_SIZE = 5 * 1024 * 1024
MAX_EXCEL_ROWS = 2000


class AlumnoCreate(BaseModel):
    documento: str = Field(..., max_length=20)
    nombre_completo: str = Field(..., max_length=120)
    fecha_nacimiento: Optional[date] = None
    categoria: str = Field(..., max_length=50)
    telefono: Optional[str] = Field(None, max_length=20)
    nombre_acudiente: Optional[str] = Field(None, max_length=120)
    telefono_acudiente: Optional[str] = Field(None, max_length=20)


class AlumnoEstadoUpdate(BaseModel):
    activo: bool


class AlumnoResponse(AlumnoCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fecha_ingreso: Optional[date]
    activo: bool


def _normalizar_encabezado(value):
    text = normalize("NFKD", str(value or "").strip().lower())
    text = "".join(char for char in text if not combining(char))
    return "_".join(text.replace("-", " ").split())


def _valor_fecha(value, epoch):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        converted = from_excel(value, epoch)
        if isinstance(converted, datetime):
            return converted.date()
        if isinstance(converted, date):
            return converted
        raise ValueError("fecha_nacimiento debe ser una fecha válida")
    text = str(value).strip()
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, formato).date()
        except ValueError:
            continue
    raise ValueError("fecha_nacimiento debe usar dd/mm/aaaa o aaaa-mm-dd")


def _valor_texto(value):
    if value is None:
        return None
    return str(value).strip() or None


@router.get("/plantilla-excel", include_in_schema=False)
def descargar_plantilla_excel():
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Estudiantes"
    worksheet.append([
        "Documento",
        "Nombre completo",
        "Categoría",
        "Fecha nacimiento",
        "Teléfono",
        "Nombre acudiente",
        "Teléfono acudiente",
    ])
    worksheet.append(["12345678", "Nombre del estudiante", "Juvenil", "01/01/2010", "", "", ""])
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="plantilla_estudiantes.xlsx"'},
    )


@router.post("/importar-excel")
async def importar_alumnos_excel(
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if not archivo.filename or Path(archivo.filename).suffix.lower() != ".xlsx":
        raise HTTPException(status_code=400, detail="El archivo debe ser un Excel .xlsx.")

    contents = await archivo.read(MAX_EXCEL_SIZE + 1)
    await archivo.close()
    if len(contents) > MAX_EXCEL_SIZE:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 5 MB.")
    if not contents:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")

    try:
        workbook = load_workbook(BytesIO(contents), read_only=True, data_only=True)
    except (InvalidFileException, BadZipFile, OSError, ValueError) as error:
        raise HTTPException(
            status_code=400,
            detail="No se pudo leer el Excel. Verifica que sea un archivo .xlsx válido.",
        ) from error

    try:
        worksheet = workbook.active
        if worksheet.max_row > MAX_EXCEL_ROWS + 1:
            raise HTTPException(status_code=400, detail=f"El Excel puede contener máximo {MAX_EXCEL_ROWS} estudiantes.")
        if worksheet.max_column > 20:
            raise HTTPException(status_code=400, detail="El Excel contiene demasiadas columnas.")

        aliases = {
            "nombre": "nombre_completo",
            "fecha_de_nacimiento": "fecha_nacimiento",
            "telefono_del_acudiente": "telefono_acudiente",
            "acudiente": "nombre_acudiente",
        }
        headers = {}
        for index, cell in enumerate(worksheet[1], start=1):
            normalized = _normalizar_encabezado(cell.value)
            name = aliases.get(normalized, normalized)
            if name:
                headers[name] = index

        required = {"documento", "nombre_completo", "categoria"}
        missing = sorted(required - headers.keys())
        if missing:
            raise HTTPException(status_code=400, detail="Faltan columnas obligatorias: " + ", ".join(missing))

        existing_documents = {
            documento for (documento,) in db.query(models.AlumnoModel.documento).all()
        }
        seen_documents = set()
        nuevos = []
        errores = []
        filas_procesadas = 0

        for row_number, row in enumerate(worksheet.iter_rows(min_row=2, values_only=True), start=2):
            if not any(value not in (None, "") for value in row):
                continue
            filas_procesadas += 1
            record = {
                name: row[index - 1] if index <= len(row) else None
                for name, index in headers.items()
                if name in AlumnoCreate.model_fields
            }
            documento = _valor_texto(record.get("documento"))
            if documento in existing_documents or documento in seen_documents:
                errores.append({"fila": row_number, "error": f"Documento repetido: {documento or 'vacío'}"})
                continue
            try:
                record["documento"] = documento
                record["nombre_completo"] = _valor_texto(record.get("nombre_completo"))
                record["categoria"] = _valor_texto(record.get("categoria"))
                record["fecha_nacimiento"] = _valor_fecha(record.get("fecha_nacimiento"), workbook.epoch)
                for field in ("telefono", "nombre_acudiente", "telefono_acudiente"):
                    record[field] = _valor_texto(record.get(field))
                alumno = AlumnoCreate(**record)
            except (ValidationError, ValueError, TypeError) as error:
                detail = error.errors() if isinstance(error, ValidationError) else str(error)
                errores.append({"fila": row_number, "error": str(detail)})
                continue
            seen_documents.add(alumno.documento)
            nuevos.append(models.AlumnoModel(**alumno.model_dump()))

        if not filas_procesadas:
            raise HTTPException(status_code=400, detail="El Excel no contiene estudiantes para importar.")
        db.add_all(nuevos)
        db.commit()
        return {"importados": len(nuevos), "con_error": len(errores), "errores": errores}
    finally:
        workbook.close()


@router.post("/", response_model=AlumnoResponse, status_code=201)
def crear_alumno(alumno: AlumnoCreate, db: Session = Depends(get_db)):
    db_existente = db.query(models.AlumnoModel).filter(models.AlumnoModel.documento == alumno.documento).first()
    if db_existente:
        raise HTTPException(status_code=400, detail="Ya existe un alumno con este documento.")
    nuevo_alumno = models.AlumnoModel(**alumno.model_dump())
    db.add(nuevo_alumno)
    db.commit()
    db.refresh(nuevo_alumno)
    return nuevo_alumno


@router.get("/", response_model=List[AlumnoResponse])
def listar_alumnos(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return db.query(models.AlumnoModel).offset(skip).limit(limit).all()


@router.get("/{alumno_id}/historial")
def historial_alumno(alumno_id: int, db: Session = Depends(get_db)):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El estudiante no existe.")

    suscripciones = [
        suscripcion
        for suscripcion in actualizar_estados_vencidos(db)
        if suscripcion.alumno_id == alumno_id
    ]
    membresias = respuestas_suscripciones(db, suscripciones)
    pagos = db.query(models.PagoModel).filter(
        models.PagoModel.suscripcion_id.in_([suscripcion.id for suscripcion in suscripciones])
    ).order_by(models.PagoModel.fecha_pago.desc(), models.PagoModel.id.desc()).all() if suscripciones else []
    nombres_planes = {
        plan.id: plan.nombre
        for plan in db.query(models.PlanModel).all()
    }

    return {
        "alumno": AlumnoResponse.model_validate(alumno).model_dump(mode="json"),
        "membresias": [
            membresia.model_dump(mode="json")
            for membresia in membresias
        ],
        "pagos": [
            {
                "id": pago.id,
                "fecha_pago": pago.fecha_pago.isoformat(),
                "periodo_inicio": pago.periodo_inicio.isoformat() if pago.periodo_inicio else None,
                "periodo_fin": pago.periodo_fin.isoformat() if pago.periodo_fin else None,
                "plan": nombres_planes.get(pago.plan_id, "Plan histórico"),
                "monto": str(pago.monto),
                "metodo_pago": pago.metodo_pago,
                "referencia": pago.referencia,
            }
            for pago in pagos
        ],
    }


@router.put("/{alumno_id}", response_model=AlumnoResponse)
def actualizar_alumno(alumno_id: int, alumno: AlumnoCreate, db: Session = Depends(get_db)):
    alumno_db = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno_db:
        raise HTTPException(status_code=404, detail="El alumno no existe.")

    documento_existente = db.query(models.AlumnoModel).filter(
        models.AlumnoModel.documento == alumno.documento,
        models.AlumnoModel.id != alumno_id,
    ).first()
    if documento_existente:
        raise HTTPException(status_code=400, detail="Ya existe otro alumno con este documento.")

    for field, value in alumno.model_dump().items():
        setattr(alumno_db, field, value)
    db.commit()
    db.refresh(alumno_db)
    return alumno_db


@router.patch("/{alumno_id}/estado", response_model=AlumnoResponse)
def actualizar_estado_alumno(
    alumno_id: int,
    estado: AlumnoEstadoUpdate,
    db: Session = Depends(get_db),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El alumno no existe.")

    alumno.activo = estado.activo
    db.commit()
    db.refresh(alumno)
    return alumno


@router.delete("/{alumno_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_alumno(alumno_id: int, db: Session = Depends(get_db)):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El alumno no existe.")

    tiene_suscripciones = db.query(models.SuscripcionModel.id).filter(
        models.SuscripcionModel.alumno_id == alumno_id
    ).first()
    tiene_asistencias = db.query(models.AsistenciaModel.id).filter(
        models.AsistenciaModel.alumno_id == alumno_id
    ).first()
    if tiene_suscripciones or tiene_asistencias:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede eliminar el alumno porque tiene suscripciones o asistencias registradas.",
        )

    db.delete(alumno)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
