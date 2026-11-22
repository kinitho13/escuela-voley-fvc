from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from jose import JWTError, jwt
from pydantic import BaseModel, Field
import bcrypt

from database import get_db
import models

router = APIRouter(tags=["Autenticación"])

SECRET_KEY = "clave-secreta-super-segura-escuela-voley-2026"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 # 24 horas

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

class UsuarioCreate(BaseModel):
    username: str
    email: str
    password: str = Field(..., min_length=8)
    rol: Optional[str] = "administrador"

def verificar_password(plain_password: str, hashed_password: str) -> bool:
    # Convertir a bytes asegurando límite de 72 bytes de bcrypt
    pwd_bytes = plain_password.encode('utf-8')[:72]
    hashed_bytes = hashed_password.encode('utf-8')
    return bcrypt.checkpw(pwd_bytes, hashed_bytes)

def obtener_password_hash(password: str) -> str:
    pwd_bytes = password.encode('utf-8')[:72]
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return hashed.decode('utf-8')

def crear_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

@router.post("/auth/registro", status_code=201)
def registrar_usuario(usuario: UsuarioCreate, db: Session = Depends(get_db)):
    if db.query(models.UsuarioModel.id).first():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El registro inicial ya se completó.",
        )

    db_user = db.query(models.UsuarioModel).filter(models.UsuarioModel.username == usuario.username).first()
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
    disponible = db.query(models.UsuarioModel.id).first() is None
    return {"disponible": disponible}


@router.post("/token", response_model=Token)
@router.post("/auth/login", response_model=Token, include_in_schema=False)
def login_para_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.UsuarioModel).filter(models.UsuarioModel.username == form_data.username).first()
    if not user or not user.activo or not verificar_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas (usuario o contraseña inválidos)",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = crear_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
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
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except JWTError:
        raise credentials_exception
        
    user = db.query(models.UsuarioModel).filter(models.UsuarioModel.username == token_data.username).first()
    if user is None or not user.activo:
        raise credentials_exception
    return user


@router.get("/auth/me")
def usuario_actual(current_user: models.UsuarioModel = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "rol": current_user.rol,
        "activo": current_user.activo,
    }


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
