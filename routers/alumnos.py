import logging
import os
import json
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from unicodedata import combining, normalize
from zipfile import BadZipFile
from typing import List, Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.utils.datetime import from_excel
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_serializer, field_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from access_restrictions import (
    aplicar_restriccion,
    documento_en_restricciones,
    documentos_restringidos,
    normalizar_documento_acceso,
)
from account_provisioning import (
    crear_cuenta_con_acceso_temporal,
    enviar_aviso_acceso_existente,
    enviar_correo_acceso_temporal,
    invalidar_clave_temporal,
    normalizar_email,
)
from avatar_storage import (
    AvatarStorageError,
    descargar_avatar_supabase,
    eliminar_avatar_supabase,
    subir_avatar_supabase,
)
from database import SessionLocal, get_db
from email_service import EmailError, validar_configuracion_smtp
from routers.auth import (
    alumnos_accesibles,
    emitir_clave_temporal_restauracion,
    exigir_roles,
    get_current_user,
    puede_acceder_alumno,
)
from routers.evaluaciones import Evaluacion as EvaluacionModel
from routers.suscripciones import actualizar_estados_vencidos, respuestas_suscripciones
import models
from categorias import categoria_por_edad_sexo, normalizar_sexo

router = APIRouter(
    prefix="/alumnos",
    tags=["Deportistas"],
    dependencies=[Depends(get_current_user)],
)
logger = logging.getLogger(__name__)

MAX_EXCEL_SIZE = 5 * 1024 * 1024
MAX_EXCEL_ROWS = 2000


class AlumnoCreate(BaseModel):
    documento: Optional[str] = Field(None, max_length=20)
    nombre_completo: str = Field(..., max_length=120)
    fecha_nacimiento: Optional[date] = None
    sexo: Optional[Literal["Masculino", "Femenino"]] = None
    categoria: Optional[str] = Field(None, max_length=50)
    telefono: Optional[str] = Field(None, max_length=20)
    nombre_acudiente: Optional[str] = Field(None, max_length=120)
    telefono_acudiente: Optional[str] = Field(None, max_length=20)

    @field_validator("documento")
    @classmethod
    def validar_documento(cls, value):
        if value is None or not value.strip():
            return None
        normalizar_documento_acceso(value)
        return value.strip()

    @field_validator("nombre_completo")
    @classmethod
    def validar_nombre_completo(cls, value):
        nombre = value.strip()
        if not nombre:
            raise ValueError("Ingresa el nombre completo del deportista.")
        return nombre


class AlumnoEstadoUpdate(BaseModel):
    activo: bool


class RestriccionAccesoCreate(BaseModel):
    documento: str = Field(..., min_length=1, max_length=50)

    @field_validator("documento")
    @classmethod
    def validar_documento(cls, value):
        return normalizar_documento_acceso(value)


class RestriccionAccesoResponse(BaseModel):
    id: int
    documento: str
    creado_en: datetime


class AlumnoResponse(AlumnoCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fecha_ingreso: Optional[date]
    activo: bool
    avatar_url: Optional[str] = None

    @field_serializer("avatar_url")
    def serializar_avatar_privado(self, value):
        return f"/alumnos/{self.id}/avatar" if value else None


def preparar_alumno(data):
    valores = data.model_dump()
    sexo = normalizar_sexo(valores.get("sexo"))
    if sexo:
        valores["sexo"] = sexo
    categoria_automatica = categoria_por_edad_sexo(valores.get("fecha_nacimiento"), sexo)
    if categoria_automatica:
        valores["categoria"] = categoria_automatica
    elif not valores.get("categoria"):
        valores["categoria"] = "Sin categoría"
    return valores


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


AVATAR_DIR = Path(__file__).resolve().parent.parent / "static" / "avatars"
MAX_AVATAR_SIZE = 3 * 1024 * 1024
MAX_DOCUMENTO_ALUMNO_SIZE = 5 * 1024 * 1024
TIPOS_DOCUMENTO_DEPORTISTA = (
    "Documento de identidad",
    "Registro civil",
    "Certificado médico",
    "Afiliación a salud/EPS",
    "Autorización del acudiente",
    "Otros documentos",
)
AVATAR_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


@router.get("/{alumno_id}/avatar", include_in_schema=False)
def descargar_avatar_alumno(
    alumno_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    alumno = db.get(models.AlumnoModel, alumno_id)
    if not alumno or not alumno.avatar_url or not puede_acceder_alumno(
        db, current_user, alumno_id
    ):
        raise HTTPException(status_code=404, detail="El avatar no existe.")

    headers = {
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if alumno.avatar_url.startswith("/static/avatars/"):
        archivo = (AVATAR_DIR / Path(alumno.avatar_url).name).resolve()
        if archivo.parent != AVATAR_DIR.resolve() or not archivo.is_file():
            raise HTTPException(status_code=404, detail="El avatar no existe.")
        return FileResponse(archivo, headers=headers)

    try:
        contenido, tipo_contenido = descargar_avatar_supabase(alumno.avatar_url)
    except AvatarStorageError as error:
        logger.error("No se pudo recuperar el avatar del deportista %s: %s", alumno_id, error)
        raise HTTPException(
            status_code=502,
            detail="No fue posible recuperar el avatar del almacenamiento externo.",
        ) from error
    if tipo_contenido not in AVATAR_TYPES:
        raise HTTPException(status_code=415, detail="El almacenamiento devolvió un tipo de imagen no permitido.")
    return Response(content=contenido, media_type=tipo_contenido, headers=headers)


def _avatar_extension(contents: bytes, content_type: str) -> str:
    if content_type not in AVATAR_TYPES:
        raise HTTPException(status_code=415, detail="El avatar debe ser una imagen JPG, PNG o WEBP.")
    if contents.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if contents.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if contents.startswith(b"RIFF") and contents[8:12] == b"WEBP":
        return ".webp"
    raise HTTPException(status_code=415, detail="El archivo no contiene una imagen válida.")


def _eliminar_archivo_avatar(avatar_url: Optional[str]):
    if not avatar_url:
        return
    if avatar_url.startswith(("https://", "supabase://")):
        try:
            eliminar_avatar_supabase(avatar_url)
        except AvatarStorageError as error:
            logger.error("No se pudo eliminar el avatar remoto: %s", error)
            raise HTTPException(
                status_code=502,
                detail="No fue posible eliminar el avatar del almacenamiento externo.",
            ) from error
        return
    if not avatar_url.startswith("/static/avatars/"):
        return
    archivo = AVATAR_DIR / Path(avatar_url).name
    if archivo.exists():
        archivo.unlink()


def _validar_archivo_documento(contenido: bytes, content_type: str) -> bool:
    return (
        content_type == "application/pdf" and contenido.startswith(b"%PDF-")
    ) or (
        content_type == "image/jpeg" and contenido.startswith(b"\xff\xd8\xff")
    ) or (
        content_type == "image/png" and contenido.startswith(b"\x89PNG\r\n\x1a\n")
    )


def _documento_alumno_respuesta(documento: models.DocumentoAlumnoModel) -> dict:
    return {
        "id": documento.id,
        "tipo": documento.tipo,
        "nombre_archivo": documento.nombre_archivo,
        "tipo_archivo": documento.tipo_archivo,
        "creado_en": documento.creado_en.isoformat() if documento.creado_en else None,
    }


@router.get(
    "/{alumno_id}/documentos",
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def listar_documentos_alumno(alumno_id: int, db: Session = Depends(get_db)):
    if not db.query(models.AlumnoModel.id).filter(models.AlumnoModel.id == alumno_id).first():
        raise HTTPException(status_code=404, detail="El deportista no existe.")
    documentos = db.query(models.DocumentoAlumnoModel).filter(
        models.DocumentoAlumnoModel.alumno_id == alumno_id,
    ).order_by(models.DocumentoAlumnoModel.id).all()
    return [_documento_alumno_respuesta(documento) for documento in documentos]


@router.post(
    "/{alumno_id}/documentos",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
async def cargar_documento_alumno(
    alumno_id: int,
    tipo: str = Form(..., min_length=1, max_length=80),
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El deportista no existe.")
    tipo = tipo.strip()
    if tipo not in TIPOS_DOCUMENTO_DEPORTISTA:
        raise HTTPException(status_code=422, detail="Selecciona un tipo de documento válido.")
    if not archivo.filename:
        raise HTTPException(status_code=400, detail="Selecciona un documento.")

    contenido = await archivo.read(MAX_DOCUMENTO_ALUMNO_SIZE + 1)
    await archivo.close()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")
    if len(contenido) > MAX_DOCUMENTO_ALUMNO_SIZE:
        raise HTTPException(status_code=413, detail="El documento supera el límite de 5 MB.")
    tipo_archivo = archivo.content_type or ""
    if not _validar_archivo_documento(contenido, tipo_archivo):
        raise HTTPException(status_code=415, detail="El documento debe ser un PDF, JPG o PNG válido.")

    documento = db.query(models.DocumentoAlumnoModel).filter(
        models.DocumentoAlumnoModel.alumno_id == alumno_id,
        models.DocumentoAlumnoModel.tipo == tipo,
    ).first()
    nombre_archivo = "".join(
            caracter for caracter in Path(archivo.filename).name if caracter.isprintable()
        ).replace('"', "_")[:120] or "documento"
    if documento is None:
        documento = models.DocumentoAlumnoModel(alumno_id=alumno_id, tipo=tipo)
        db.add(documento)
    documento.nombre_archivo = nombre_archivo
    documento.tipo_archivo = tipo_archivo
    documento.contenido = contenido
    db.commit()
    db.refresh(documento)
    return _documento_alumno_respuesta(documento)


@router.get(
    "/{alumno_id}/documentos/{documento_id}",
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def descargar_documento_alumno(alumno_id: int, documento_id: int, db: Session = Depends(get_db)):
    documento = db.query(models.DocumentoAlumnoModel).filter(
        models.DocumentoAlumnoModel.id == documento_id,
        models.DocumentoAlumnoModel.alumno_id == alumno_id,
    ).first()
    if not documento:
        raise HTTPException(status_code=404, detail="El documento no existe.")
    return Response(
        content=documento.contenido,
        media_type=documento.tipo_archivo,
        headers={
            "Content-Disposition": f'inline; filename="{documento.nombre_archivo}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/{alumno_id}/documentos/{documento_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def eliminar_documento_alumno(alumno_id: int, documento_id: int, db: Session = Depends(get_db)):
    documento = db.query(models.DocumentoAlumnoModel).filter(
        models.DocumentoAlumnoModel.id == documento_id,
        models.DocumentoAlumnoModel.alumno_id == alumno_id,
    ).first()
    if not documento:
        raise HTTPException(status_code=404, detail="El documento no existe.")
    db.delete(documento)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/plantilla-excel", include_in_schema=False)
def descargar_plantilla_excel():
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Deportistas"
    worksheet.append([
        "Documento",
        "Nombre completo",
        "Sexo",
        "Fecha nacimiento",
        "Teléfono",
        "Nombre acudiente",
        "Teléfono acudiente",
        "Correo deportista",
        "Correo acudiente",
        "Primer nombre deportista",
        "Primer apellido deportista",
        "Primer nombre acudiente",
        "Primer apellido acudiente",
    ])
    worksheet["B1"].comment = Comment(
        "El usuario de acceso se genera como primer_nombre.primer_apellido, "
        "en minúsculas y sin tildes. Completa las columnas opcionales de nombre "
        "y apellido para indicar exactamente qué partes usar; si las dejas "
        "vacías, el sistema las infiere del nombre completo.",
        "FVC",
    )
    for columna in ("J1", "K1", "L1", "M1"):
        worksheet[columna].comment = Comment(
            "Opcional. Si completas este dato, completa también el campo "
            "complementario para definir el usuario de acceso.",
            "FVC",
        )
    worksheet.append([
        "12345678",
        "Nombre del deportista",
        "Masculino",
        "01/01/2010",
        "",
        "Nombre del acudiente",
        "",
        "deportista@example.com",
        "acudiente@example.com",
        "",
        "",
        "",
        "",
    ])
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="plantilla_deportistas.xlsx"'},
    )


@router.post(
    "/importar-excel",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
async def importar_alumnos_excel(
    background_tasks: BackgroundTasks,
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if not archivo.filename or Path(archivo.filename).suffix.lower() != ".xlsx":
        raise HTTPException(status_code=400, detail="El archivo debe ser un Excel .xlsx.")
    contents = await archivo.read(MAX_EXCEL_SIZE + 1)
    await archivo.close()
    if len(contents) > MAX_EXCEL_SIZE:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 5 MB.")
    if not contents:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")

    trabajo = models.ImportacionDeportistasModel(
        usuario_id=current_user.id,
        estado="Pendiente",
        etapa="En cola",
    )
    db.add(trabajo)
    db.commit()
    db.refresh(trabajo)
    background_tasks.add_task(
        _ejecutar_importacion_alumnos_excel,
        trabajo.id,
        contents,
        sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind()),
    )
    return {"id": trabajo.id, "estado": trabajo.estado}


@router.get(
    "/importar-excel/{importacion_id}",
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def consultar_importacion_alumnos_excel(
    importacion_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    trabajo = db.get(models.ImportacionDeportistasModel, importacion_id)
    if not trabajo or (
        current_user.rol != "administrador"
        and trabajo.usuario_id != current_user.id
    ):
        raise HTTPException(status_code=404, detail="No se encontró la importación.")
    resultado = json.loads(trabajo.resultado) if trabajo.resultado else None
    return {
        "id": trabajo.id,
        "estado": trabajo.estado,
        "etapa": trabajo.etapa,
        "progreso": trabajo.progreso,
        "total_filas": trabajo.total_filas,
        "filas_procesadas": trabajo.filas_procesadas,
        "deportistas_importados": trabajo.deportistas_importados,
        "detalle_error": trabajo.detalle_error,
        "resultado": resultado,
    }


def _ejecutar_importacion_alumnos_excel(
    importacion_id: int,
    contents: bytes,
    session_factory=SessionLocal,
):
    with session_factory() as db:
        trabajo = db.get(models.ImportacionDeportistasModel, importacion_id)
        if not trabajo:
            logger.error("No existe el trabajo de importación %s", importacion_id)
            return
        trabajo.estado = "Procesando"
        trabajo.etapa = "Leyendo archivo"
        trabajo.progreso = 2
        db.commit()
        try:
            resultado = _procesar_importacion_alumnos_excel(contents, db, trabajo)
            trabajo = db.get(models.ImportacionDeportistasModel, importacion_id)
            trabajo.estado = "Completada"
            trabajo.etapa = "Importación completada"
            trabajo.progreso = 100
            trabajo.resultado = json.dumps(resultado, ensure_ascii=False)
            trabajo.finalizado_en = datetime.now(timezone.utc)
            db.commit()
        except Exception as error:
            db.rollback()
            trabajo = db.get(models.ImportacionDeportistasModel, importacion_id)
            if trabajo:
                detalle = (
                    str(error.detail)
                    if isinstance(error, HTTPException)
                    else "Ocurrió un error al procesar la importación. El equipo puede revisar los registros."
                )
                trabajo.estado = "Error"
                trabajo.etapa = "No se pudo completar"
                trabajo.detalle_error = str(detalle)
                trabajo.finalizado_en = datetime.now(timezone.utc)
                db.commit()
            logger.exception("Falló importación de deportistas trabajo_id=%s", importacion_id)


def _procesar_importacion_alumnos_excel(
    contents: bytes,
    db: Session,
    trabajo: models.ImportacionDeportistasModel,
):
    try:
        workbook = load_workbook(BytesIO(contents), read_only=True, data_only=True)
    except (InvalidFileException, BadZipFile, OSError, ValueError) as error:
        raise HTTPException(
            status_code=400,
            detail="No se pudo leer el Excel. Verifica que sea un archivo .xlsx válido.",
        ) from error

    try:
        worksheet = workbook.active
        trabajo.total_filas = max(worksheet.max_row - 1, 0)
        trabajo.etapa = "Validando filas del archivo"
        trabajo.progreso = 5
        db.commit()
        if worksheet.max_row > MAX_EXCEL_ROWS + 1:
            raise HTTPException(status_code=400, detail=f"El Excel puede contener máximo {MAX_EXCEL_ROWS} deportistas.")
        if worksheet.max_column > 20:
            raise HTTPException(status_code=400, detail="El Excel contiene demasiadas columnas.")

        aliases = {
            "nombre": "nombre_completo",
            "fecha_de_nacimiento": "fecha_nacimiento",
            "telefono_del_acudiente": "telefono_acudiente",
            "acudiente": "nombre_acudiente",
            "correo": "email",
            "correo_deportista": "email",
            "correo_electronico": "email",
            "email_deportista": "email",
            "correo_acudiente": "email_acudiente",
            "correo_del_acudiente": "email_acudiente",
            "email_del_acudiente": "email_acudiente",
        }
        headers = {}
        for index, cell in enumerate(worksheet[1], start=1):
            normalized = _normalizar_encabezado(cell.value)
            name = aliases.get(normalized, normalized)
            if name:
                headers[name] = index

        required = {"nombre_completo"}
        missing = sorted(required - headers.keys())
        if missing:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Faltan columnas obligatorias: "
                    + ", ".join(missing)
                ),
            )

        existing_documents = set()
        for alumno_id, documento_existente in db.query(
            models.AlumnoModel.id,
            models.AlumnoModel.documento,
        ).all():
            try:
                existing_documents.add(
                    normalizar_documento_acceso(documento_existente or "")
                )
            except ValueError:
                logger.warning(
                    "Se omitió un documento no válido durante la importación alumno_id=%s",
                    alumno_id,
                )
        documentos_con_restriccion = documentos_restringidos(db)
        usuarios_existentes = {
            usuario.email.lower(): usuario
            for usuario in db.query(models.UsuarioModel).all()
        }
        seen_documents = set()
        seen_student_emails = set()
        candidatos = []
        errores = []
        omitidos = []
        filas_procesadas = 0

        for row_number, row in enumerate(worksheet.iter_rows(min_row=2, values_only=True), start=2):
            if (row_number - 1) % 25 == 0:
                trabajo.filas_procesadas = row_number - 1
                trabajo.progreso = min(
                    30,
                    5 + int(25 * (row_number - 1) / max(trabajo.total_filas, 1)),
                )
                db.commit()
            if not any(value not in (None, "") for value in row):
                continue
            filas_procesadas += 1
            record = {
                name: row[index - 1] if index <= len(row) else None
                for name, index in headers.items()
                if name in AlumnoCreate.model_fields
            }
            email_deportista = _valor_texto(
                row[headers["email"] - 1]
                if headers.get("email") and headers["email"] <= len(row)
                else None
            )
            email_acudiente = _valor_texto(
                row[headers["email_acudiente"] - 1]
                if headers.get("email_acudiente")
                and headers["email_acudiente"] <= len(row)
                else None
            )
            username_parts = {
                field: _valor_texto(
                    row[headers[field] - 1]
                    if headers.get(field) and headers[field] <= len(row)
                    else None
                )
                for field in (
                    "primer_nombre_deportista",
                    "primer_apellido_deportista",
                    "primer_nombre_acudiente",
                    "primer_apellido_acudiente",
                )
            }
            documento = _valor_texto(record.get("documento"))
            try:
                for nombre_field, apellido_field, label in (
                    (
                        "primer_nombre_deportista",
                        "primer_apellido_deportista",
                        "deportista",
                    ),
                    (
                        "primer_nombre_acudiente",
                        "primer_apellido_acudiente",
                        "acudiente",
                    ),
                ):
                    if bool(username_parts[nombre_field]) != bool(
                        username_parts[apellido_field]
                    ):
                        raise ValueError(
                            f"Completa el primer nombre y el primer apellido del {label}, "
                            "o deja ambos campos vacíos."
                        )
                documento_normalizado = (
                    normalizar_documento_acceso(documento) if documento else None
                )
            except ValueError as error:
                errores.append({"fila": row_number, "error": str(error)})
                continue
            if documento_normalizado and documento_normalizado in existing_documents:
                omitidos.append({
                    "fila": row_number,
                    "motivo": f"Ya existe un deportista con el documento {documento}.",
                })
                continue
            if documento_normalizado and documento_normalizado in seen_documents:
                omitidos.append({
                    "fila": row_number,
                    "motivo": f"Documento repetido en el archivo: {documento}.",
                })
                continue
            try:
                email_deportista = normalizar_email(email_deportista) if email_deportista else None
                email_acudiente = normalizar_email(email_acudiente) if email_acudiente else None
                if any(
                    len(email) > 100
                    for email in (email_deportista, email_acudiente)
                    if email
                ):
                    raise ValueError("Los correos no pueden superar 100 caracteres.")
                if email_deportista and email_deportista in usuarios_existentes:
                    raise ValueError(
                        f"El correo del deportista ya pertenece a una cuenta: {email_deportista}"
                    )
                acudiente_existente = usuarios_existentes.get(email_acudiente) if email_acudiente else None
                if acudiente_existente and (
                    acudiente_existente.rol != "acudiente"
                    or (
                        not acudiente_existente.activo
                        and not acudiente_existente.desactivado_por_ficha_incompleta
                    )
                ):
                    raise ValueError(
                        "El correo del acudiente ya pertenece a otra cuenta o está inactiva."
                    )
                if email_deportista and email_deportista in seen_student_emails:
                    raise ValueError(
                        f"Correo de deportista repetido en el archivo: {email_deportista}"
                    )
                record["documento"] = documento
                record["nombre_completo"] = _valor_texto(record.get("nombre_completo"))
                record["categoria"] = _valor_texto(record.get("categoria"))
                record["fecha_nacimiento"] = _valor_fecha(record.get("fecha_nacimiento"), workbook.epoch)
                record["sexo"] = _valor_texto(record.get("sexo"))
                for field in ("telefono", "nombre_acudiente", "telefono_acudiente"):
                    record[field] = _valor_texto(record.get(field))
                alumno = AlumnoCreate(**record)
            except (ValidationError, ValueError, TypeError) as error:
                detail = error.errors() if isinstance(error, ValidationError) else str(error)
                errores.append({"fila": row_number, "error": str(detail)})
                continue
            if documento_normalizado:
                seen_documents.add(documento_normalizado)
            if email_deportista:
                seen_student_emails.add(email_deportista)
            candidatos.append({
                "fila": row_number,
                "alumno": alumno,
                "email": email_deportista,
                "email_acudiente": email_acudiente,
                "primer_nombre_deportista": username_parts["primer_nombre_deportista"],
                "primer_apellido_deportista": username_parts["primer_apellido_deportista"],
                "primer_nombre_acudiente": username_parts["primer_nombre_acudiente"],
                "primer_apellido_acudiente": username_parts["primer_apellido_acudiente"],
            })

        trabajo.filas_procesadas = trabajo.total_filas
        trabajo.progreso = 30
        db.commit()
        if not filas_procesadas:
            raise HTTPException(status_code=400, detail="El Excel no contiene deportistas para importar.")

        correos_deportistas = {candidato["email"] for candidato in candidatos}
        candidatos_validos = []
        for candidato in candidatos:
            if (
                candidato["email_acudiente"]
                and candidato["email_acudiente"] != candidato["email"]
                and candidato["email_acudiente"] in correos_deportistas
            ):
                errores.append({
                    "fila": candidato["fila"],
                    "error": "El correo del acudiente también está asignado a un deportista.",
                })
            else:
                candidatos_validos.append(candidato)

        requiere_correo = any(
            (candidato["email"] or candidato["email_acudiente"])
            and candidato["alumno"].documento
            and normalizar_documento_acceso(candidato["alumno"].documento)
            not in documentos_con_restriccion
            for candidato in candidatos_validos
        )
        if requiere_correo:
            try:
                validar_configuracion_smtp()
            except EmailError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        trabajo.etapa = "Creando deportistas y accesos"
        trabajo.progreso = 32
        trabajo.filas_procesadas = 0
        db.commit()
        acudientes_nuevos = {}
        avisos_acudientes_existentes = {}
        correos_pendientes = []
        deportistas_importados = 0
        cuentas_deportistas_creadas = 0
        accesos_restringidos = 0
        fichas_sin_correo_deportista = 0
        fichas_sin_correo_acudiente = 0
        fichas_sin_documento = 0
        accesos_inactivos_por_documento_pendiente = 0
        fichas_sin_acceso_acudiente_por_correo_compartido = 0
        try:
            total_candidatos = len(candidatos_validos)
            for indice, candidato in enumerate(candidatos_validos, start=1):
                alumno = models.AlumnoModel(**preparar_alumno(candidato["alumno"]))
                db.add(alumno)
                db.flush()
                if not alumno.documento:
                    fichas_sin_documento += 1
                if alumno.documento and normalizar_documento_acceso(
                    alumno.documento
                ) in documentos_con_restriccion:
                    deportistas_importados += 1
                    accesos_restringidos += 1
                    if indice % 10 == 0 or indice == total_candidatos:
                        trabajo.filas_procesadas = indice
                        trabajo.deportistas_importados = deportistas_importados
                        trabajo.progreso = min(
                            78,
                            32 + int(46 * indice / max(total_candidatos, 1)),
                        )
                        db.commit()
                    continue
                if candidato["email"]:
                    usuario, clave_temporal = crear_cuenta_con_acceso_temporal(
                        db,
                        nombre=alumno.nombre_completo,
                        identificador=alumno.documento or candidato["email"].split("@", 1)[0],
                        email=candidato["email"],
                        rol="alumno",
                        alumno_id=alumno.id,
                        activo=bool(alumno.documento),
                        pendiente_documento=not bool(alumno.documento),
                        primer_nombre_usuario=candidato["primer_nombre_deportista"],
                        primer_apellido_usuario=candidato["primer_apellido_deportista"],
                    )
                    if clave_temporal:
                        correos_pendientes.append({
                            "filas": [candidato["fila"]],
                            "rol": "deportista",
                            "usuario": usuario,
                            "nombre": alumno.nombre_completo,
                            "clave_temporal": clave_temporal,
                        })
                    cuentas_deportistas_creadas += 1
                    if not alumno.documento:
                        accesos_inactivos_por_documento_pendiente += 1
                else:
                    fichas_sin_correo_deportista += 1

                email_acudiente = candidato["email_acudiente"]
                if email_acudiente and email_acudiente != candidato["email"]:
                    acudiente = acudientes_nuevos.get(email_acudiente)
                    if not acudiente:
                        acudiente = usuarios_existentes.get(email_acudiente)
                        if acudiente is None:
                            acudiente, clave_acudiente = crear_cuenta_con_acceso_temporal(
                                db,
                                nombre=alumno.nombre_acudiente or f"Acudiente de {alumno.nombre_completo}",
                                identificador=email_acudiente.split("@", 1)[0],
                                email=email_acudiente,
                                rol="acudiente",
                                alumno_id=alumno.id,
                                activo=bool(alumno.documento),
                                pendiente_documento=not bool(alumno.documento),
                                primer_nombre_usuario=candidato["primer_nombre_acudiente"],
                                primer_apellido_usuario=candidato["primer_apellido_acudiente"],
                            )
                            acudientes_nuevos[email_acudiente] = acudiente
                            if clave_acudiente:
                                correos_pendientes.append({
                                    "filas": [candidato["fila"]],
                                    "rol": "acudiente",
                                    "usuario": acudiente,
                                    "nombre": alumno.nombre_acudiente or f"Acudiente de {alumno.nombre_completo}",
                                    "clave_temporal": clave_acudiente,
                                })
                            if not alumno.documento:
                                accesos_inactivos_por_documento_pendiente += 1
                        else:
                            db.add(models.UsuarioAlumnoModel(
                                usuario_id=acudiente.id,
                                alumno_id=alumno.id,
                            ))
                            if acudiente.activo:
                                aviso = avisos_acudientes_existentes.setdefault(
                                    email_acudiente,
                                    {
                                        "usuario": acudiente,
                                        "nombre": alumno.nombre_acudiente or "Acudiente",
                                        "filas": [],
                                    },
                                )
                                aviso["filas"].append(candidato["fila"])
                    else:
                        db.add(models.UsuarioAlumnoModel(
                            usuario_id=acudiente.id,
                            alumno_id=alumno.id,
                        ))
                        for pendiente in correos_pendientes:
                            if pendiente["rol"] == "acudiente" and pendiente["usuario"].id == acudiente.id:
                                pendiente["filas"].append(candidato["fila"])
                                break
                elif not email_acudiente:
                    fichas_sin_correo_acudiente += 1
                else:
                    fichas_sin_acceso_acudiente_por_correo_compartido += 1
                deportistas_importados += 1
                if indice % 10 == 0 or indice == total_candidatos:
                    trabajo.filas_procesadas = indice
                    trabajo.deportistas_importados = deportistas_importados
                    trabajo.progreso = min(
                        78,
                        32 + int(46 * indice / max(total_candidatos, 1)),
                    )
                    db.commit()
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            raise

        correos_enviados = 0
        errores_correo = []
        trabajo.etapa = "Enviando accesos por correo"
        trabajo.progreso = 80
        db.commit()
        total_notificaciones = len(correos_pendientes) + len(avisos_acudientes_existentes)
        notificaciones_procesadas = 0
        for pendiente in correos_pendientes:
            try:
                enviar_correo_acceso_temporal(
                    pendiente["usuario"],
                    pendiente["nombre"],
                    pendiente["clave_temporal"],
                )
                correos_enviados += 1
            except EmailError as error:
                invalidar_clave_temporal(
                    db,
                    pendiente["usuario"].id,
                    pendiente["clave_temporal"],
                )
                logger.exception(
                    "No se pudo enviar acceso temporal usuario_id=%s",
                    pendiente["usuario"].id,
                )
                errores_correo.append({
                    "filas": pendiente["filas"],
                    "cuenta": pendiente["rol"],
                    "correo": pendiente["usuario"].email,
                    "error": str(error),
                })
            notificaciones_procesadas += 1
            trabajo.progreso = min(
                99,
                80 + int(19 * notificaciones_procesadas / max(total_notificaciones, 1)),
            )
            trabajo.etapa = (
                f"Enviando correos ({notificaciones_procesadas}/{total_notificaciones})"
                if total_notificaciones
                else "Finalizando importación"
            )
            db.commit()
        for aviso in avisos_acudientes_existentes.values():
            try:
                enviar_aviso_acceso_existente(aviso["usuario"], aviso["nombre"])
                correos_enviados += 1
            except EmailError as error:
                logger.exception(
                    "No se pudo enviar aviso a acudiente usuario_id=%s",
                    aviso["usuario"].id,
                )
                errores_correo.append({
                    "filas": aviso["filas"],
                    "cuenta": "acudiente",
                    "correo": aviso["usuario"].email,
                    "error": str(error),
                })
            notificaciones_procesadas += 1
            trabajo.progreso = min(
                99,
                80 + int(19 * notificaciones_procesadas / max(total_notificaciones, 1)),
            )
            trabajo.etapa = (
                f"Enviando correos ({notificaciones_procesadas}/{total_notificaciones})"
                if total_notificaciones
                else "Finalizando importación"
            )
            db.commit()
        if errores_correo:
            db.commit()

        return {
            "importados": deportistas_importados,
            "con_error": len(errores),
            "errores": errores,
            "omitidos_duplicados": len(omitidos),
            "omitidos": omitidos,
            "cuentas_deportistas_creadas": cuentas_deportistas_creadas,
            "cuentas_acudientes_nuevas": len(acudientes_nuevos),
            "fichas_sin_correo_deportista": fichas_sin_correo_deportista,
            "fichas_sin_correo_acudiente": fichas_sin_correo_acudiente,
            "fichas_sin_documento": fichas_sin_documento,
            "accesos_inactivos_por_documento_pendiente": (
                accesos_inactivos_por_documento_pendiente
            ),
            "fichas_sin_acceso_acudiente_por_correo_compartido": (
                fichas_sin_acceso_acudiente_por_correo_compartido
            ),
            "correos_enviados": correos_enviados,
            "correos_con_error": errores_correo,
            "accesos_restringidos": accesos_restringidos,
        }
    finally:
        workbook.close()


@router.get(
    "/restricciones-acceso",
    response_model=list[RestriccionAccesoResponse],
    dependencies=[Depends(exigir_roles("administrador"))],
)
def listar_restricciones_acceso(db: Session = Depends(get_db)):
    return db.query(models.RestriccionAccesoDeportistaModel).order_by(
        models.RestriccionAccesoDeportistaModel.documento,
    ).all()


@router.post(
    "/restricciones-acceso",
    response_model=RestriccionAccesoResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_roles("administrador"))],
)
def crear_restriccion_acceso(
    datos: RestriccionAccesoCreate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    restriccion, creada = aplicar_restriccion(db, datos.documento, current_user.id)
    if not creada:
        raise HTTPException(status_code=409, detail="Ese documento ya tiene una restricción de acceso.")
    db.commit()
    db.refresh(restriccion)
    return restriccion


@router.delete(
    "/restricciones-acceso/{documento}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_roles("administrador"))],
)
def eliminar_restriccion_acceso(documento: str, db: Session = Depends(get_db)):
    try:
        documento_normalizado = normalizar_documento_acceso(documento)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    restriccion = db.query(models.RestriccionAccesoDeportistaModel).filter_by(
        documento=documento_normalizado,
    ).first()
    if not restriccion:
        raise HTTPException(status_code=404, detail="No existe una restricción para ese documento.")
    db.delete(restriccion)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/",
    response_model=AlumnoResponse,
    status_code=201,
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def crear_alumno(alumno: AlumnoCreate, db: Session = Depends(get_db)):
    db_existente = None
    if alumno.documento:
        db_existente = db.query(models.AlumnoModel).filter(
            models.AlumnoModel.documento == alumno.documento
        ).first()
    if db_existente:
        raise HTTPException(status_code=400, detail="Ya existe un deportista con este documento.")
    nuevo_alumno = models.AlumnoModel(**preparar_alumno(alumno))
    db.add(nuevo_alumno)
    db.commit()
    db.refresh(nuevo_alumno)
    return nuevo_alumno


@router.get("/", response_model=List[AlumnoResponse])
def listar_alumnos(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    consulta = db.query(models.AlumnoModel)
    accesibles = alumnos_accesibles(db, current_user)
    if accesibles is not None:
        consulta = consulta.filter(models.AlumnoModel.id.in_(accesibles))
    return consulta.order_by(models.AlumnoModel.id).offset(skip).limit(limit).all()


@router.get("/{alumno_id}/historial")
def historial_alumno(
    alumno_id: int,
    db: Session = Depends(get_db),
    _current_user: models.UsuarioModel = Depends(exigir_roles("administrador", "colaborador")),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El deportista no existe.")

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


def activar_accesos_de_ficha_completa(db: Session, alumno_id: int):
    usuarios = db.query(models.UsuarioModel).join(
        models.UsuarioAlumnoModel,
        models.UsuarioAlumnoModel.usuario_id == models.UsuarioModel.id,
    ).filter(
        models.UsuarioAlumnoModel.alumno_id == alumno_id,
        models.UsuarioModel.activo.is_(False),
        models.UsuarioModel.desactivado_por_ficha_incompleta.is_(True),
    ).all()
    restricciones = documentos_restringidos(db)
    activados = []
    for usuario in usuarios:
        documentos = db.query(models.AlumnoModel.documento).join(
            models.UsuarioAlumnoModel,
            models.UsuarioAlumnoModel.alumno_id == models.AlumnoModel.id,
        ).filter(
            models.UsuarioAlumnoModel.usuario_id == usuario.id,
        ).all()
        if not documentos or any(
            not documento or documento_en_restricciones(documento, restricciones)
            for (documento,) in documentos
        ):
            continue
        usuario.activo = True
        usuario.desactivado_por_ficha_incompleta = False
        usuario.token_version += 1
        activados.append(usuario)

    if not activados:
        return
    db.commit()
    for usuario in activados:
        try:
            emitir_clave_temporal_restauracion(db, usuario)
        except EmailError:
            logger.exception(
                "Se activó el acceso al completar el documento, "
                "pero no se pudo enviar la clave temporal usuario_id=%s",
                usuario.id,
            )


@router.put(
    "/{alumno_id}",
    response_model=AlumnoResponse,
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def actualizar_alumno(alumno_id: int, alumno: AlumnoCreate, db: Session = Depends(get_db)):
    alumno_db = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno_db:
        raise HTTPException(status_code=404, detail="El deportista no existe.")

    if alumno_db.documento and not alumno.documento:
        raise HTTPException(
            status_code=400,
            detail="No puedes quitar el documento de una ficha ya identificada.",
        )
    documento_existente = None
    if alumno.documento:
        documento_existente = db.query(models.AlumnoModel).filter(
            models.AlumnoModel.documento == alumno.documento,
            models.AlumnoModel.id != alumno_id,
        ).first()
    if documento_existente:
        raise HTTPException(status_code=400, detail="Ya existe otro deportista con este documento.")

    for field, value in preparar_alumno(alumno).items():
        setattr(alumno_db, field, value)
    db.commit()
    db.refresh(alumno_db)
    if alumno_db.documento:
        activar_accesos_de_ficha_completa(db, alumno_id)
    return alumno_db


@router.post(
    "/{alumno_id}/avatar",
    response_model=AlumnoResponse,
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def actualizar_avatar_alumno(
    alumno_id: int,
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El deportista no existe.")
    if not archivo.filename:
        raise HTTPException(status_code=400, detail="Selecciona una imagen.")

    try:
        contents = archivo.file.read(MAX_AVATAR_SIZE + 1)
    finally:
        archivo.file.close()
    if len(contents) > MAX_AVATAR_SIZE:
        raise HTTPException(status_code=413, detail="El avatar supera el límite de 3 MB.")
    if not contents:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")

    extension = _avatar_extension(contents, archivo.content_type or "")
    nombre = f"{alumno_id}-{uuid4().hex}{extension}"
    backend = os.getenv("AVATAR_STORAGE_BACKEND", "local").strip().lower()
    if backend == "supabase":
        try:
            avatar_url = subir_avatar_supabase(
                nombre, contents, archivo.content_type or ""
            )
        except AvatarStorageError as error:
            logger.error("No se pudo guardar el avatar en Supabase: %s", error)
            raise HTTPException(
                status_code=502,
                detail="No fue posible guardar el avatar en el almacenamiento externo.",
            ) from error
    elif backend == "local":
        AVATAR_DIR.mkdir(parents=True, exist_ok=True)
        (AVATAR_DIR / nombre).write_bytes(contents)
        avatar_url = f"/static/avatars/{nombre}"
    else:
        raise HTTPException(
            status_code=500,
            detail="AVATAR_STORAGE_BACKEND debe ser 'local' o 'supabase'.",
        )

    avatar_anterior = alumno.avatar_url
    alumno.avatar_url = avatar_url
    db.commit()
    db.refresh(alumno)
    _eliminar_archivo_avatar(avatar_anterior)
    return alumno


@router.delete(
    "/{alumno_id}/avatar",
    response_model=AlumnoResponse,
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def eliminar_avatar_alumno(
    alumno_id: int,
    db: Session = Depends(get_db),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El deportista no existe.")
    avatar_anterior = alumno.avatar_url
    alumno.avatar_url = None
    db.commit()
    db.refresh(alumno)
    _eliminar_archivo_avatar(avatar_anterior)
    return alumno


@router.patch("/{alumno_id}/estado", response_model=AlumnoResponse)
def actualizar_estado_alumno(
    alumno_id: int,
    estado: AlumnoEstadoUpdate,
    db: Session = Depends(get_db),
    _current_user: models.UsuarioModel = Depends(exigir_roles("administrador", "colaborador")),
):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El deportista no existe.")

    alumno.activo = estado.activo
    db.commit()
    db.refresh(alumno)
    return alumno


@router.delete(
    "/{alumno_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_roles("administrador", "colaborador"))],
)
def eliminar_alumno(alumno_id: int, db: Session = Depends(get_db)):
    alumno = db.query(models.AlumnoModel).filter(models.AlumnoModel.id == alumno_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="El deportista no existe.")

    tiene_suscripciones = db.query(models.SuscripcionModel.id).filter(
        models.SuscripcionModel.alumno_id == alumno_id
    ).first()
    tiene_asistencias = db.query(models.AsistenciaModel.id).filter(
        models.AsistenciaModel.alumno_id == alumno_id
    ).first()
    tiene_evaluaciones = db.query(EvaluacionModel.id).filter(
        EvaluacionModel.alumno_id == alumno_id
    ).first()
    tiene_solicitudes_kit = db.query(models.SolicitudKitModel.id).filter(
        models.SolicitudKitModel.alumno_id == alumno_id
    ).first()
    if tiene_suscripciones or tiene_asistencias or tiene_evaluaciones or tiene_solicitudes_kit:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede eliminar el deportista porque tiene suscripciones, "
                "asistencias, evaluaciones o solicitudes de kits registradas."
            ),
        )

    tiene_accesos = db.query(models.UsuarioAlumnoModel.id).filter(
        models.UsuarioAlumnoModel.alumno_id == alumno_id
    ).first()
    if tiene_accesos:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede eliminar el deportista mientras tenga cuentas vinculadas.",
        )

    avatar_anterior = alumno.avatar_url
    db.query(models.DocumentoAlumnoModel).filter(
        models.DocumentoAlumnoModel.alumno_id == alumno_id
    ).delete(synchronize_session=False)
    db.delete(alumno)
    db.commit()
    _eliminar_archivo_avatar(avatar_anterior)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
