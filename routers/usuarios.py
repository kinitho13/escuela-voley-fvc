from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from database import get_db
from routers.auth import exigir_rol, get_current_user, obtener_password_hash
import models

router = APIRouter(
    prefix="/usuarios",
    tags=["Usuarios"],
    dependencies=[Depends(exigir_rol("administrador"))],
)


class UsuarioBase(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    email: str = Field(..., min_length=3, max_length=100)
    rol: Literal["administrador", "colaborador"] = "colaborador"

    @field_validator("username", "email")
    @classmethod
    def quitar_espacios(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Este campo no puede estar vacío.")
        return value


class UsuarioCreate(UsuarioBase):
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def password_cabe_en_bcrypt(cls, value):
        if len(value.encode("utf-8")) > 72:
            raise ValueError("La contraseña no puede superar 72 bytes.")
        return value


class UsuarioUpdate(UsuarioBase):
    activo: bool
    password: Optional[str] = Field(None, min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def password_cabe_en_bcrypt(cls, value):
        if value is not None and len(value.encode("utf-8")) > 72:
            raise ValueError("La contraseña no puede superar 72 bytes.")
        return value


class UsuarioResponse(UsuarioBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    activo: bool


def _verificar_usuario_unico(db: Session, username: str, email: str, usuario_id: Optional[int] = None):
    consulta = db.query(models.UsuarioModel).filter(
        (models.UsuarioModel.username == username) | (models.UsuarioModel.email == email)
    )
    if usuario_id is not None:
        consulta = consulta.filter(models.UsuarioModel.id != usuario_id)
    existente = consulta.first()
    if existente:
        if existente.username == username:
            raise HTTPException(status_code=409, detail="El nombre de usuario ya está en uso.")
        raise HTTPException(status_code=409, detail="El correo electrónico ya está en uso.")


def _evitar_perder_ultimo_admin(db: Session, usuario: models.UsuarioModel):
    if usuario.rol != "administrador" or not usuario.activo:
        return
    otros_admins = db.query(models.UsuarioModel.id).filter(
        models.UsuarioModel.rol == "administrador",
        models.UsuarioModel.activo.is_(True),
        models.UsuarioModel.id != usuario.id,
    ).first()
    if not otros_admins:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede desactivar o eliminar al último administrador activo.",
        )


@router.get("/", response_model=list[UsuarioResponse])
def listar_usuarios(db: Session = Depends(get_db)):
    return db.query(models.UsuarioModel).order_by(models.UsuarioModel.username).all()


@router.post("/", response_model=UsuarioResponse, status_code=status.HTTP_201_CREATED)
def crear_usuario(
    datos: UsuarioCreate,
    db: Session = Depends(get_db),
):
    _verificar_usuario_unico(db, datos.username, datos.email)
    usuario = models.UsuarioModel(
        username=datos.username,
        email=datos.email,
        hashed_password=obtener_password_hash(datos.password),
        rol=datos.rol,
        activo=True,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


@router.put("/{usuario_id}", response_model=UsuarioResponse)
def actualizar_usuario(
    usuario_id: int,
    datos: UsuarioUpdate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    usuario = db.query(models.UsuarioModel).filter(models.UsuarioModel.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail="El usuario no existe.")

    if usuario.id == current_user.id and (datos.rol != "administrador" or not datos.activo):
        raise HTTPException(status_code=409, detail="No puedes cambiar tu propia cuenta a colaborador o desactivarla.")
    _verificar_usuario_unico(db, datos.username, datos.email, usuario_id)
    nuevo_rol = datos.rol
    nuevo_estado = datos.activo
    if usuario.rol == "administrador" and usuario.activo and (
        nuevo_rol != "administrador" or not nuevo_estado
    ):
        _evitar_perder_ultimo_admin(db, usuario)

    usuario.username = datos.username
    usuario.email = datos.email
    usuario.rol = nuevo_rol
    usuario.activo = nuevo_estado
    if datos.password:
        usuario.hashed_password = obtener_password_hash(datos.password)
    db.commit()
    db.refresh(usuario)
    return usuario


@router.delete("/{usuario_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_usuario(
    usuario_id: int,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    usuario = db.query(models.UsuarioModel).filter(models.UsuarioModel.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail="El usuario no existe.")
    if usuario.id == current_user.id:
        raise HTTPException(status_code=409, detail="No puedes eliminar tu propia cuenta.")
    _evitar_perder_ultimo_admin(db, usuario)
    db.delete(usuario)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
