from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

import models
from database import SessionLocal, get_db
from routers.auth import alumnos_vinculados, exigir_rol, get_current_user


router = APIRouter(prefix="/kits", tags=["Kits deportivos"])
MAX_COMPROBANTE_SIZE = 5 * 1024 * 1024
MAX_IMAGEN_PRODUCTO_SIZE = 3 * 1024 * 1024
MEDIOS_PAGO = {"NEQUI", "DAVIPLATA"}


class KitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tipo: str
    nombre: str
    categoria_producto: str
    contenido: Optional[str] = None
    precio: Decimal
    activo: bool
    tiene_imagen: bool


class ProductoKitDatos(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=80)
    categoria_producto: Literal["Kit", "Accesorio"]
    contenido: Optional[str] = Field(None, max_length=1000)
    precio: Decimal = Field(..., ge=0, max_digits=10, decimal_places=2)
    activo: bool = True


class PrecioKitUpdate(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=80)
    contenido: Optional[str] = Field(default=None, max_length=1000)
    precio: Decimal = Field(..., ge=0, max_digits=10, decimal_places=2)
    activo: bool = True


class SolicitudKitResponse(BaseModel):
    id: int
    alumno_id: int
    alumno: str
    solicitante: str
    rol_solicitante: str
    tipo_kit: str
    categoria_producto: str
    monto: Decimal
    talla: Optional[str]
    medio_pago: str
    referencia: Optional[str]
    estado: str
    observacion_admin: Optional[str]
    creado_en: str
    tiene_comprobante: bool
    entregado: bool
    fecha_entrega: Optional[str]
    entregado_por: Optional[str]


class EntregaKitUpdate(BaseModel):
    entregado: bool


def inicializar_productos_kits():
    with SessionLocal() as db:
        for tipo, nombre in (("Mas", "Kit deportivo masculino"), ("Fem", "Kit deportivo femenino")):
            if not db.query(models.KitProductoModel.id).filter(
                models.KitProductoModel.tipo == tipo
            ).first():
                db.add(models.KitProductoModel(tipo=tipo, nombre=nombre, precio=0, activo=True))
        db.commit()


def _tipo_comprobante(contents: bytes, content_type: str) -> Optional[str]:
    if contents.startswith(b"%PDF-") and content_type == "application/pdf":
        return "application/pdf"
    if contents.startswith(b"\x89PNG\r\n\x1a\n") and content_type == "image/png":
        return "image/png"
    if contents.startswith(b"\xff\xd8\xff") and content_type == "image/jpeg":
        return "image/jpeg"
    return None


def _tipo_imagen_producto(contents: bytes, content_type: str) -> Optional[str]:
    if contents.startswith(b"\x89PNG\r\n\x1a\n") and content_type == "image/png":
        return "image/png"
    if contents.startswith(b"\xff\xd8\xff") and content_type == "image/jpeg":
        return "image/jpeg"
    if (
        len(contents) >= 12
        and contents.startswith(b"RIFF")
        and contents[8:12] == b"WEBP"
        and content_type == "image/webp"
    ):
        return "image/webp"
    return None


def _solicitud_response(db: Session, solicitud: models.SolicitudKitModel) -> SolicitudKitResponse:
    alumno = db.get(models.AlumnoModel, solicitud.alumno_id)
    producto = db.get(models.KitProductoModel, solicitud.producto_id)
    solicitante = db.get(models.UsuarioModel, solicitud.usuario_id)
    entregado_por = db.get(models.UsuarioModel, solicitud.entregado_por) if solicitud.entregado_por else None
    return SolicitudKitResponse(
        id=solicitud.id,
        alumno_id=solicitud.alumno_id,
        alumno=alumno.nombre_completo if alumno else "Deportista no disponible",
        solicitante=solicitante.username if solicitante else "Cuenta no disponible",
        rol_solicitante=solicitante.rol if solicitante else "desconocido",
        tipo_kit=producto.nombre if producto else "Kit no disponible",
        categoria_producto=producto.categoria_producto if producto else "Kit",
        monto=solicitud.monto,
        talla=solicitud.talla,
        medio_pago=solicitud.medio_pago,
        referencia=solicitud.referencia,
        estado=solicitud.estado,
        observacion_admin=solicitud.observacion_admin,
        creado_en=solicitud.creado_en.isoformat(),
        tiene_comprobante=bool(solicitud.comprobante),
        entregado=solicitud.entregado,
        fecha_entrega=solicitud.fecha_entrega.isoformat() if solicitud.fecha_entrega else None,
        entregado_por=entregado_por.username if entregado_por else None,
    )


@router.get("/", response_model=list[KitResponse])
def listar_kits(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    return db.query(models.KitProductoModel).order_by(
        models.KitProductoModel.categoria_producto,
        models.KitProductoModel.nombre,
    ).all()


@router.post(
    "/productos",
    response_model=KitResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def crear_producto_kit(datos: ProductoKitDatos, db: Session = Depends(get_db)):
    producto = models.KitProductoModel(
        tipo=f"P{uuid4().hex[:8].upper()}",
        nombre=datos.nombre.strip(),
        categoria_producto=datos.categoria_producto,
        contenido=datos.contenido.strip() or None if datos.contenido else None,
        precio=datos.precio,
        activo=datos.activo,
    )
    db.add(producto)
    db.commit()
    db.refresh(producto)
    return producto


@router.put(
    "/productos/{producto_id}",
    response_model=KitResponse,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def actualizar_producto_kit(
    producto_id: int,
    datos: ProductoKitDatos,
    db: Session = Depends(get_db),
):
    producto = db.get(models.KitProductoModel, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="El producto no existe.")
    if producto.categoria_producto != datos.categoria_producto and db.query(
        models.SolicitudKitModel.id
    ).filter(models.SolicitudKitModel.producto_id == producto_id).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede cambiar el tipo de un producto con compras registradas.",
        )
    producto.nombre = datos.nombre.strip()
    producto.categoria_producto = datos.categoria_producto
    producto.contenido = datos.contenido.strip() or None if datos.contenido else None
    producto.precio = datos.precio
    producto.activo = datos.activo
    db.commit()
    db.refresh(producto)
    return producto


@router.delete(
    "/productos/{producto_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def eliminar_producto_kit(producto_id: int, db: Session = Depends(get_db)):
    producto = db.get(models.KitProductoModel, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="El producto no existe.")
    tiene_solicitudes = db.query(models.SolicitudKitModel.id).filter(
        models.SolicitudKitModel.producto_id == producto_id
    ).first()
    if tiene_solicitudes:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede eliminar el producto porque tiene solicitudes de compra registradas.",
        )
    db.delete(producto)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/productos/{producto_id}/imagen")
def ver_imagen_producto(
    producto_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    producto = db.get(models.KitProductoModel, producto_id)
    if not producto or not producto.imagen_contenido or not producto.imagen_tipo:
        raise HTTPException(status_code=404, detail="La imagen del producto no existe.")
    return Response(
        content=producto.imagen_contenido,
        media_type=producto.imagen_tipo,
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/productos/{producto_id}/imagen",
    response_model=KitResponse,
    dependencies=[Depends(exigir_rol("administrador"))],
)
async def subir_imagen_producto(
    producto_id: int,
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    producto = db.get(models.KitProductoModel, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="El producto no existe.")
    contenido = await archivo.read(MAX_IMAGEN_PRODUCTO_SIZE + 1)
    await archivo.close()
    if len(contenido) > MAX_IMAGEN_PRODUCTO_SIZE:
        raise HTTPException(status_code=413, detail="La imagen supera el límite de 3 MB.")
    tipo_archivo = _tipo_imagen_producto(contenido, archivo.content_type or "")
    if not tipo_archivo:
        raise HTTPException(status_code=400, detail="Adjunta una imagen PNG, JPEG o WebP válida.")
    producto.imagen_contenido = contenido
    producto.imagen_tipo = tipo_archivo
    db.commit()
    db.refresh(producto)
    return producto


@router.delete(
    "/productos/{producto_id}/imagen",
    response_model=KitResponse,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def eliminar_imagen_producto(producto_id: int, db: Session = Depends(get_db)):
    producto = db.get(models.KitProductoModel, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="El producto no existe.")
    producto.imagen_contenido = None
    producto.imagen_tipo = None
    db.commit()
    db.refresh(producto)
    return producto


@router.put("/{tipo}/precio", response_model=KitResponse, dependencies=[Depends(exigir_rol("administrador"))])
def actualizar_precio_kit(tipo: str, datos: PrecioKitUpdate, db: Session = Depends(get_db)):
    if tipo not in {"Mas", "Fem"}:
        raise HTTPException(status_code=404, detail="El tipo de kit no existe.")
    producto = db.query(models.KitProductoModel).filter(models.KitProductoModel.tipo == tipo).first()
    if not producto:
        raise HTTPException(status_code=404, detail="El kit no existe.")
    producto.nombre = datos.nombre.strip()
    if datos.contenido is not None:
        producto.contenido = datos.contenido.strip() or None
    producto.precio = datos.precio
    producto.activo = datos.activo
    db.commit()
    db.refresh(producto)
    return producto


@router.post("/solicitudes", status_code=status.HTTP_201_CREATED)
async def solicitar_kit(
    alumno_id: int = Form(...),
    tipo: str = Form(...),
    talla: Optional[str] = Form(None, max_length=20),
    medio_pago: str = Form(...),
    referencia: Optional[str] = Form(None, max_length=100),
    comprobante: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Solo deportistas y acudientes pueden solicitar un kit.")
    if medio_pago not in MEDIOS_PAGO:
        raise HTTPException(status_code=422, detail="El pago debe hacerse por NEQUI o DAVIPLATA.")
    vinculados = alumnos_vinculados(db, current_user) or []
    if alumno_id not in vinculados:
        raise HTTPException(status_code=404, detail="El deportista no está vinculado a esta cuenta.")
    producto = db.query(models.KitProductoModel).filter(
        models.KitProductoModel.tipo == tipo,
        models.KitProductoModel.activo.is_(True),
    ).first()
    if not producto:
        raise HTTPException(status_code=404, detail="El kit no está disponible.")
    if Decimal(str(producto.precio)) <= 0:
        raise HTTPException(status_code=409, detail="El precio de este kit aún no ha sido configurado.")
    contenido = await comprobante.read(MAX_COMPROBANTE_SIZE + 1)
    await comprobante.close()
    if len(contenido) > MAX_COMPROBANTE_SIZE:
        raise HTTPException(status_code=413, detail="El comprobante supera el límite de 5 MB.")
    tipo_archivo = _tipo_comprobante(contenido, comprobante.content_type or "")
    if not tipo_archivo:
        raise HTTPException(status_code=400, detail="Adjunta un comprobante PDF, PNG o JPEG válido.")
    solicitud = models.SolicitudKitModel(
        usuario_id=current_user.id,
        alumno_id=alumno_id,
        producto_id=producto.id,
        monto=producto.precio,
        talla=talla.strip() if talla and talla.strip() else None,
        medio_pago=medio_pago,
        referencia=referencia.strip() if referencia and referencia.strip() else None,
        nombre_archivo=Path(comprobante.filename or "comprobante").name[:120],
        tipo_archivo=tipo_archivo,
        comprobante=contenido,
    )
    db.add(solicitud)
    db.commit()
    db.refresh(solicitud)
    return {
        "id": solicitud.id,
        "monto": solicitud.monto,
        "estado": solicitud.estado,
        "mensaje": "Solicitud enviada. La compra se confirmará cuando administración revise el soporte.",
    }


@router.get("/mis-solicitudes", response_model=list[SolicitudKitResponse])
def mis_solicitudes_kit(
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if current_user.rol not in {"alumno", "acudiente"}:
        raise HTTPException(status_code=403, detail="Este historial es solo para deportistas y acudientes.")
    deportistas_vinculados = alumnos_vinculados(db, current_user) or []
    if not deportistas_vinculados:
        return []
    solicitudes = db.query(models.SolicitudKitModel).filter(
        models.SolicitudKitModel.alumno_id.in_(deportistas_vinculados)
    ).order_by(models.SolicitudKitModel.creado_en.desc()).all()
    return [_solicitud_response(db, solicitud) for solicitud in solicitudes]


@router.get("/solicitudes", response_model=list[SolicitudKitResponse], dependencies=[Depends(exigir_rol("administrador"))])
def listar_solicitudes_kit(estado: str = "Pendiente", db: Session = Depends(get_db)):
    if estado not in {"Pendiente", "Aprobada", "Rechazada", "Todas"}:
        raise HTTPException(status_code=422, detail="El estado de solicitud no es válido.")
    consulta = db.query(models.SolicitudKitModel)
    if estado != "Todas":
        consulta = consulta.filter(models.SolicitudKitModel.estado == estado)
    solicitudes = consulta.order_by(models.SolicitudKitModel.creado_en.desc()).all()
    return [_solicitud_response(db, solicitud) for solicitud in solicitudes]


@router.patch(
    "/solicitudes/{solicitud_id}/entrega",
    response_model=SolicitudKitResponse,
    dependencies=[Depends(exigir_rol("administrador"))],
)
def actualizar_entrega_kit(
    solicitud_id: int,
    datos: EntregaKitUpdate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(exigir_rol("administrador")),
):
    solicitud = db.query(models.SolicitudKitModel).filter(
        models.SolicitudKitModel.id == solicitud_id
    ).with_for_update().first()
    if not solicitud:
        raise HTTPException(status_code=404, detail="La solicitud de kit no existe.")
    if datos.entregado and solicitud.estado != "Aprobada":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solo se puede marcar como entregado un pedido con el pago aprobado.",
        )
    solicitud.entregado = datos.entregado
    solicitud.fecha_entrega = datetime.now(timezone.utc) if datos.entregado else None
    solicitud.entregado_por = current_user.id if datos.entregado else None
    db.commit()
    db.refresh(solicitud)
    return _solicitud_response(db, solicitud)


@router.get("/solicitudes/{solicitud_id}/comprobante")
def ver_comprobante_kit(
    solicitud_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    solicitud = db.get(models.SolicitudKitModel, solicitud_id)
    if not solicitud:
        raise HTTPException(status_code=404, detail="La solicitud de kit no existe.")
    if current_user.rol != "administrador" and (
        current_user.rol not in {"alumno", "acudiente"}
        or solicitud.usuario_id != current_user.id
    ):
        raise HTTPException(status_code=403, detail="No tienes permiso para consultar este soporte.")
    extension = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg"}[solicitud.tipo_archivo]
    return Response(
        content=solicitud.comprobante,
        media_type=solicitud.tipo_archivo,
        headers={
            "Content-Disposition": f'inline; filename="kit-{solicitud.id}.{extension}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/solicitudes/{solicitud_id}/aprobar", dependencies=[Depends(exigir_rol("administrador"))])
def aprobar_solicitud_kit(
    solicitud_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(exigir_rol("administrador")),
):
    solicitud = db.query(models.SolicitudKitModel).filter(
        models.SolicitudKitModel.id == solicitud_id
    ).with_for_update().first()
    if not solicitud:
        raise HTTPException(status_code=404, detail="La solicitud de kit no existe.")
    if solicitud.estado != "Pendiente":
        raise HTTPException(status_code=409, detail="La solicitud ya fue revisada.")
    producto = db.get(models.KitProductoModel, solicitud.producto_id)
    if not producto:
        raise HTTPException(status_code=409, detail="El producto de la solicitud ya no existe.")
    solicitud.estado = "Aprobada"
    solicitud.revisado_por = current_user.id
    solicitud.revisado_en = datetime.now(timezone.utc)
    db.flush()
    db.add(models.MovimientoFinancieroModel(
        tipo="Ingreso",
        categoria="Ingresos de actividades ordinarias",
        concepto=f"Venta de {producto.nombre}"[:160],
        monto=solicitud.monto,
        fecha=date.today(),
        referencia=solicitud.referencia or f"Solicitud de kit #{solicitud.id}",
        solicitud_kit_id=solicitud.id,
        creado_por=current_user.id,
    ))
    db.commit()
    return {"id": solicitud.id, "estado": solicitud.estado}


@router.post("/solicitudes/{solicitud_id}/rechazar", dependencies=[Depends(exigir_rol("administrador"))])
def rechazar_solicitud_kit(
    solicitud_id: int,
    observacion: str = Form(..., min_length=1, max_length=255),
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(exigir_rol("administrador")),
):
    solicitud = db.query(models.SolicitudKitModel).filter(
        models.SolicitudKitModel.id == solicitud_id
    ).with_for_update().first()
    if not solicitud:
        raise HTTPException(status_code=404, detail="La solicitud de kit no existe.")
    if solicitud.estado != "Pendiente":
        raise HTTPException(status_code=409, detail="La solicitud ya fue revisada.")
    solicitud.estado = "Rechazada"
    solicitud.observacion_admin = observacion.strip()
    solicitud.revisado_por = current_user.id
    solicitud.revisado_en = datetime.now(timezone.utc)
    db.commit()
    return {"id": solicitud.id, "estado": solicitud.estado}
