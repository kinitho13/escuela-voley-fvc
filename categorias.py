from datetime import date


CATEGORIAS = [
    "Mini - Masculino",
    "Mini - Femenino",
    "Infantil - Masculino",
    "Infantil - Femenino",
    "Menores - Masculino",
    "Menores - Femenino",
    "Juvenil - Masculino",
    "Juvenil - Femenino",
    "Mayores - Masculino",
    "Mayores - Femenino",
]


def calcular_edad(fecha_nacimiento: date, hoy: date = None) -> int:
    hoy = hoy or date.today()
    return hoy.year - fecha_nacimiento.year - (
        (hoy.month, hoy.day) < (fecha_nacimiento.month, fecha_nacimiento.day)
    )


def normalizar_sexo(sexo) -> str | None:
    if sexo is None:
        return None
    texto = str(sexo).strip().lower()
    if texto in {"m", "masc", "masculino", "hombre", "varon", "varón"}:
        return "Masculino"
    if texto in {"f", "fem", "femenino", "mujer", "dama"}:
        return "Femenino"
    return None


def categoria_por_edad_sexo(fecha_nacimiento: date, sexo, hoy: date = None) -> str | None:
    sexo_normalizado = normalizar_sexo(sexo)
    if not fecha_nacimiento or not sexo_normalizado:
        return None
    edad = calcular_edad(fecha_nacimiento, hoy)
    if edad <= 10:
        rama = "Mini"
    elif edad <= 12:
        rama = "Infantil"
    elif edad <= 15:
        rama = "Menores"
    elif edad <= 17:
        rama = "Juvenil"
    else:
        rama = "Mayores"
    return f"{rama} - {sexo_normalizado}"


def sexo_desde_categoria(categoria) -> str | None:
    if not categoria:
        return None
    texto = str(categoria).lower()
    if "masculino" in texto or " masculino" in texto:
        return "Masculino"
    if "femenino" in texto or " femenino" in texto:
        return "Femenino"
    return None
