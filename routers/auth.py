import hashlib
import hmac
import logging
import math
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import case, func
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from jose import JWTError, jwt
from pydantic import BaseModel, Field, field_validator
import bcrypt

from access_restrictions import documentos_restringidos, documento_en_restricciones
from billing import sincronizar_suspension_por_mora
from database import get_db
from email_service import EmailError, enviar_correo, validar_configuracion_smtp
import models

router = APIRouter(tags=["Autenticación"])
logger = logging.getLogger(__name__)

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
if APP_ENV == "production":
    if len(SECRET_KEY.encode("utf-8")) < 32:
        raise RuntimeError("En producción, SECRET_KEY debe tener al menos 32 bytes.")
elif not SECRET_KEY:
    SECRET_KEY = secrets.token_urlsafe(32)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 # 24 horas
PASSWORD_HASH_PREFIX = "bcrypt-sha256$"
MAX_PASSWORD_BYTES = 1024
LOGIN_RATE_WINDOW = timedelta(minutes=15)
LOGIN_RATE_MAX_ATTEMPTS = 10

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")
_DUMMY_PASSWORD_HASH = bcrypt.hashpw(b"timing-only", bcrypt.gensalt())

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

class UsuarioCreate(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    email: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=8, max_length=MAX_PASSWORD_BYTES)
    rol: Optional[str] = "administrador"

    @field_validator("password")
    @classmethod
    def validar_tamano_password(cls, value):
        if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError("La contraseña no puede superar 1024 bytes.")
        return value


class PasswordResetRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=100)

    @field_validator("email")
    @classmethod
    def normalizar_email(cls, value):
        value = value.strip().lower()
        if "@" not in value:
            raise ValueError("Ingresa un correo electrónico válido.")
        return value


class PasswordResetConfirm(BaseModel):
    email: str = Field(..., min_length=3, max_length=100)
    temporary_password: str = Field(..., min_length=20, max_length=100)
    new_password: str = Field(..., min_length=8, max_length=MAX_PASSWORD_BYTES)

    @field_validator("email")
    @classmethod
    def normalizar_email(cls, value):
        value = value.strip().lower()
        if "@" not in value:
            raise ValueError("Ingresa un correo electrónico válido.")
        return value

    @field_validator("new_password")
    @classmethod
    def validar_tamano_password(cls, value):
        if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError("La contraseña no puede superar 1024 bytes.")
        return value


class ChangePasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=MAX_PASSWORD_BYTES)

    @field_validator("new_password")
    @classmethod
    def validar_tamano_password(cls, value):
        if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError("La contraseña no puede superar 1024 bytes.")
        return value


class MiCuentaUpdate(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    email: str = Field(..., min_length=3, max_length=100)

    @field_validator("username", "email", mode="before")
    @classmethod
    def quitar_espacios_extremos(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def validar_email(cls, value):
        if "@" not in value:
            raise ValueError("Ingresa un correo electrónico válido.")
        return value


def verificar_password(plain_password: str, hashed_password: str) -> bool:
    pwd_bytes = (
        hashlib.sha256(plain_password.encode("utf-8")).hexdigest().encode("ascii")
        if hashed_password.startswith(PASSWORD_HASH_PREFIX)
        else plain_password.encode("utf-8")[:72]
    )
    if hashed_password.startswith(PASSWORD_HASH_PREFIX):
        hashed_password = hashed_password[len(PASSWORD_HASH_PREFIX):]
    hashed_bytes = hashed_password.encode('utf-8')
    return bcrypt.checkpw(pwd_bytes, hashed_bytes)


def obtener_password_hash(password: str) -> str:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > MAX_PASSWORD_BYTES:
        raise ValueError("La contraseña no puede superar 1024 bytes.")
    pwd_bytes = hashlib.sha256(password_bytes).hexdigest().encode("ascii")
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return PASSWORD_HASH_PREFIX + hashed.decode("utf-8")


def _ip_hash(request: Request) -> str:
    ip_address = request.client.host if request.client else "unknown"
    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        ip_address.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _a_utc(fecha: datetime) -> datetime:
    return fecha.replace(tzinfo=timezone.utc) if fecha.tzinfo is None else fecha.astimezone(timezone.utc)


def _verificar_limite_login(db: Session, ip_hash: str, ahora: datetime):
    intento = db.get(models.LoginRateLimitModel, ip_hash)
    if not intento or ahora - _a_utc(intento.window_started_at) >= LOGIN_RATE_WINDOW:
        return
    if intento.attempts >= LOGIN_RATE_MAX_ATTEMPTS:
        reintenta_en = max(
            1,
            math.ceil(
                (LOGIN_RATE_WINDOW - (ahora - _a_utc(intento.window_started_at))).total_seconds()
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos. Espera antes de volver a iniciar sesión.",
            headers={"Retry-After": str(reintenta_en)},
        )


def _registrar_fallo_login(db: Session, ip_hash: str, ahora: datetime) -> int:
    rate_limit = models.LoginRateLimitModel
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        insertar = sqlite_insert(rate_limit)
    elif dialect == "postgresql":
        insertar = postgresql_insert(rate_limit)
    else:
        raise RuntimeError(f"No se admite el límite de inicio de sesión para {dialect}.")

    reiniciar_ventana = rate_limit.window_started_at <= ahora - LOGIN_RATE_WINDOW
    sentencia = insertar.values(
        ip_hash=ip_hash,
        attempts=1,
        window_started_at=ahora,
        last_attempt_at=ahora,
    ).on_conflict_do_update(
        index_elements=[rate_limit.ip_hash],
        set_={
            rate_limit.attempts: case(
                (reiniciar_ventana, 1),
                else_=rate_limit.attempts + 1,
            ),
            rate_limit.window_started_at: case(
                (reiniciar_ventana, ahora),
                else_=rate_limit.window_started_at,
            ),
            rate_limit.last_attempt_at: ahora,
        },
    )
    db.execute(sentencia)
    db.query(rate_limit).filter(
        rate_limit.last_attempt_at < ahora - (LOGIN_RATE_WINDOW * 2)
    ).delete(synchronize_session=False)
    db.commit()
    db.expire_all()
    return db.get(rate_limit, ip_hash).attempts

def crear_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

@router.post("/auth/registro", status_code=201)
def registrar_usuario(usuario: UsuarioCreate, db: Session = Depends(get_db)):
    try:
        db.add(models.InitialAdminSetupModel(id=1))
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El registro inicial ya se completó.",
        )
    if db.query(models.UsuarioModel.id).first():
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El registro inicial ya se completó.",
        )

    db_user = db.query(models.UsuarioModel).filter(
        func.lower(models.UsuarioModel.username) == usuario.username.lower()
    ).first()
    if db_user:
        raise HTTPException(status_code=400, detail="El nombre de usuario ya está registrado.")
    
    hashed_pwd = obtener_password_hash(usuario.password)
    nuevo_usuario = models.UsuarioModel(
        username=usuario.username,
        email=usuario.email,
        hashed_password=hashed_pwd,
        rol="administrador",
        activo=True,
    )
    db.add(nuevo_usuario)
    db.commit()
    db.refresh(nuevo_usuario)
    return {"mensaje": "Usuario administrador creado exitosamente", "username": nuevo_usuario.username}


@router.get("/auth/registro/disponible")
def consultar_registro_inicial(db: Session = Depends(get_db)):
    disponible = (
        db.query(models.UsuarioModel.id).first() is None
        and db.get(models.InitialAdminSetupModel, 1) is None
    )
    return {"disponible": disponible}


@router.post("/token", response_model=Token)
@router.post("/auth/login", response_model=Token, include_in_schema=False)
def login_para_access_token(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    ahora = datetime.now(timezone.utc)
    ip_hash = _ip_hash(request)
    _verificar_limite_login(db, ip_hash, ahora)

    username = form_data.username.lower()
    user = db.query(models.UsuarioModel).filter(
        func.lower(models.UsuarioModel.username) == username
    ).first()
    hash_guardado = user.hashed_password if user else _DUMMY_PASSWORD_HASH.decode("utf-8")
    password_correcta = verificar_password(form_data.password, hash_guardado)
    if user and password_correcta and user.rol == "alumno":
        sincronizar_suspension_por_mora(db, [user])
    if not user or not user.activo or not password_correcta:
        intentos = _registrar_fallo_login(db, ip_hash, ahora)
        if intentos > 1:
            time.sleep(min(0.25 * (2 ** min(intentos - 2, 3)), 2))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas (usuario o contraseña inválidos)",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if (
        not user.hashed_password.startswith(PASSWORD_HASH_PREFIX)
        and len(form_data.password.encode("utf-8")) <= MAX_PASSWORD_BYTES
    ):
        user.hashed_password = obtener_password_hash(form_data.password)
    intento = db.get(models.LoginRateLimitModel, ip_hash)
    if intento:
        db.delete(intento)
    db.commit()
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = crear_access_token(
        data={"sub": user.username, "ver": user.token_version},
        expires_delta=access_token_expires,
    )
    return {"access_token": access_token, "token_type": "bearer"}


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudo validar las credenciales",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        token_version = payload.get("ver", 0)
        if username is None:
            raise credentials_exception
        if type(token_version) is not int:
            raise credentials_exception
        token_data = TokenData(username=username)
    except JWTError:
        raise credentials_exception
        
    user = db.query(models.UsuarioModel).filter(models.UsuarioModel.username == token_data.username).first()
    if user and user.rol == "alumno":
        sincronizar_suspension_por_mora(db, [user])
    if user is None or not user.activo or user.token_version != token_version:
        raise credentials_exception
    return user


def alumnos_vinculados(db: Session, usuario: models.UsuarioModel):
    if usuario.rol not in {"alumno", "acudiente"}:
        return None
    restricciones = documentos_restringidos(db)
    return [
        alumno_id
        for alumno_id, documento in db.query(
            models.UsuarioAlumnoModel.alumno_id,
            models.AlumnoModel.documento,
        )
        .join(models.AlumnoModel, models.AlumnoModel.id == models.UsuarioAlumnoModel.alumno_id)
        .filter(models.UsuarioAlumnoModel.usuario_id == usuario.id)
        .filter(models.AlumnoModel.activo.is_(True))
        .all()
        if not documento_en_restricciones(documento, restricciones)
    ]


def alumnos_accesibles(db: Session, usuario: models.UsuarioModel):
    if usuario.rol in {"administrador", "colaborador"}:
        return None
    if usuario.rol in {"alumno", "acudiente"}:
        return alumnos_vinculados(db, usuario)
    if usuario.rol == "entrenador":
        categorias = [
            categoria
            for (categoria,) in db.query(models.HorarioCoachModel.categoria)
            .filter(models.HorarioCoachModel.coach_id == usuario.id)
            .distinct()
            .all()
        ]
        if not categorias:
            return []
        return [
            alumno_id
            for (alumno_id,) in db.query(models.AlumnoModel.id)
            .filter(
                models.AlumnoModel.activo.is_(True),
                models.AlumnoModel.categoria.in_(categorias),
            )
            .all()
        ]
    return []


def puede_acceder_alumno(
    db: Session,
    usuario: models.UsuarioModel,
    alumno_id: int,
) -> bool:
    accesibles = alumnos_accesibles(db, usuario)
    return accesibles is None or alumno_id in accesibles


@router.get("/auth/me")
def usuario_actual(current_user: models.UsuarioModel = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "rol": current_user.rol,
        "activo": current_user.activo,
    }


@router.put("/auth/me")
def actualizar_mi_cuenta(
    datos: MiCuentaUpdate,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    existente = db.query(models.UsuarioModel).filter(
        models.UsuarioModel.id != current_user.id,
        (func.lower(models.UsuarioModel.username) == datos.username.lower())
        | (func.lower(models.UsuarioModel.email) == datos.email.lower()),
    ).first()
    if existente:
        if existente.username.lower() == datos.username.lower():
            raise HTTPException(status_code=409, detail="Ese nombre de usuario ya está en uso.")
        raise HTTPException(status_code=409, detail="Ese correo electrónico ya está en uso.")

    current_user.username = datos.username
    current_user.email = datos.email
    db.commit()
    access_token = crear_access_token(
        data={"sub": current_user.username, "ver": current_user.token_version}
    )
    return {
        "username": current_user.username,
        "email": current_user.email,
        "access_token": access_token,
        "token_type": "bearer",
    }


@router.post("/auth/me/password")
def cambiar_mi_contrasena(
    datos: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: models.UsuarioModel = Depends(get_current_user),
):
    if verificar_password(datos.new_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="La nueva contraseña debe ser diferente.")

    current_user.hashed_password = obtener_password_hash(datos.new_password)
    current_user.token_version += 1
    db.commit()
    access_token = crear_access_token(
        data={"sub": current_user.username, "ver": current_user.token_version},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return {
        "mensaje": "Tu contraseña se actualizó correctamente.",
        "access_token": access_token,
        "token_type": "bearer",
    }


@router.post("/auth/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
def solicitar_restauracion_contrasena(
    datos: PasswordResetRequest,
    db: Session = Depends(get_db),
):
    try:
        validar_configuracion_smtp()
    except EmailError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    mensaje_generico = {
        "mensaje": "Si existe una cuenta con ese correo, recibirás una contraseña temporal por email."
    }
    usuario = db.query(models.UsuarioModel).filter(
        func.lower(models.UsuarioModel.email) == datos.email,
        models.UsuarioModel.activo.is_(True),
    ).first()
    if not usuario:
        return mensaje_generico

    try:
        emitir_clave_temporal_restauracion(db, usuario)
    except EmailError as error:
        logger.exception("No se pudo enviar el correo de restablecimiento para usuario_id=%s", usuario.id)
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error
    return mensaje_generico


def emitir_clave_temporal_restauracion(db: Session, usuario: models.UsuarioModel) -> bool:
    ahora = datetime.now(timezone.utc)
    token_reciente = db.query(models.PasswordResetTokenModel).filter(
        models.PasswordResetTokenModel.usuario_id == usuario.id,
        models.PasswordResetTokenModel.usado_en.is_(None),
    ).order_by(models.PasswordResetTokenModel.creado_en.desc()).first()
    if token_reciente:
        creado_en = token_reciente.creado_en
        if creado_en.tzinfo is None:
            creado_en = creado_en.replace(tzinfo=timezone.utc)
        if creado_en > ahora - timedelta(minutes=1):
            return False

    db.query(models.PasswordResetTokenModel).filter(
        models.PasswordResetTokenModel.usuario_id == usuario.id,
        models.PasswordResetTokenModel.usado_en.is_(None),
    ).update(
        {"usado_en": ahora},
        synchronize_session=False,
    )
    contraseña_temporal = secrets.token_urlsafe(24)
    token_guardado = models.PasswordResetTokenModel(
        usuario_id=usuario.id,
        token_hash=hashlib.sha256(contraseña_temporal.encode("utf-8")).hexdigest(),
        vence_en=ahora + timedelta(minutes=30),
    )
    db.add(token_guardado)
    db.commit()

    try:
        enviar_correo(
            usuario.email,
            "Contraseña temporal - FVC Volleyball Club Noeud Sportif",
            (
                "Recibimos una solicitud para restablecer la contraseña de tu cuenta.\n\n"
                f"Tu contraseña temporal es:\n{contraseña_temporal}\n\n"
                "En la pantalla de inicio, selecciona «Olvidé mi contraseña» e ingresa "
                "tu correo, esta contraseña temporal y una contraseña nueva. La contraseña "
                "temporal vence en 30 minutos y solo sirve para completar el restablecimiento; "
                "no permite iniciar sesión.\n\n"
                "Si no solicitaste este cambio, puedes ignorar este mensaje."
            ),
        )
    except EmailError:
        token_guardado.usado_en = ahora
        db.commit()
        raise
    return True


@router.post("/auth/password-reset/confirm")
def confirmar_restauracion_contrasena(
    datos: PasswordResetConfirm,
    db: Session = Depends(get_db),
):
    usuario = db.query(models.UsuarioModel).filter(
        func.lower(models.UsuarioModel.email) == datos.email,
        models.UsuarioModel.activo.is_(True),
    ).first()
    if not usuario:
        raise HTTPException(
            status_code=400,
            detail="El correo o la contraseña temporal no son válidos o ya vencieron.",
        )
    token_hash = hashlib.sha256(datos.temporary_password.encode("utf-8")).hexdigest()
    token_guardado = db.query(models.PasswordResetTokenModel).filter(
        models.PasswordResetTokenModel.usuario_id == usuario.id,
        models.PasswordResetTokenModel.token_hash == token_hash,
        models.PasswordResetTokenModel.usado_en.is_(None),
    ).first()
    ahora = datetime.now(timezone.utc)
    vence_en = token_guardado.vence_en if token_guardado else None
    if vence_en and vence_en.tzinfo is None:
        vence_en = vence_en.replace(tzinfo=timezone.utc)
    if not token_guardado or not vence_en or vence_en <= ahora:
        raise HTTPException(
            status_code=400,
            detail="El correo o la contraseña temporal no son válidos o ya vencieron.",
        )

    usuario.hashed_password = obtener_password_hash(datos.new_password)
    usuario.token_version += 1
    db.query(models.PasswordResetTokenModel).filter(
        models.PasswordResetTokenModel.usuario_id == usuario.id,
        models.PasswordResetTokenModel.usado_en.is_(None),
    ).update(
        {"usado_en": ahora},
        synchronize_session=False,
    )
    db.commit()
    return {"mensaje": "La contraseña se restableció correctamente. Ya puedes iniciar sesión."}


# Añade esta función al final de tu routers/auth.py existente:

def exigir_rol(rol_requerido: str):
    def role_dependency(current_user: models.UsuarioModel = Depends(get_current_user)):
        if current_user.rol != rol_requerido and current_user.rol != "administrador":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acceso denegado. Se requiere rol de '{rol_requerido}'."
            )
        return current_user
    return role_dependency


def exigir_roles(*roles_permitidos: str):
    def role_dependency(current_user: models.UsuarioModel = Depends(get_current_user)):
        if current_user.rol not in roles_permitidos and current_user.rol != "administrador":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permisos para realizar esta acción.",
            )
        return current_user
    return role_dependency
