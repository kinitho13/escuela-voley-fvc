import os
from urllib.parse import quote, unquote, urlsplit

import requests


class AvatarStorageError(RuntimeError):
    pass


def _configuracion():
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    clave = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("SUPABASE_AVATAR_BUCKET", "avatars").strip()
    parsed_url = urlsplit(url)
    if not url or parsed_url.scheme != "https" or not parsed_url.netloc:
        raise AvatarStorageError("SUPABASE_URL debe ser una URL HTTPS válida.")
    if not clave or not bucket:
        raise AvatarStorageError(
            "Faltan SUPABASE_SERVICE_ROLE_KEY o SUPABASE_AVATAR_BUCKET."
        )
    return url, clave, bucket


def _validar_bucket_privado(url: str, clave: str, bucket: str):
    try:
        respuesta = requests.get(
            f"{url}/storage/v1/bucket/{quote(bucket, safe='')}",
            headers={
                "Authorization": f"Bearer {clave}",
                "apikey": clave,
            },
            timeout=20,
        )
        respuesta.raise_for_status()
    except requests.HTTPError as error:
        estado = error.response.status_code if error.response is not None else "desconocido"
        raise AvatarStorageError(
            f"Supabase rechazó la consulta del bucket (HTTP {estado})."
        ) from error
    except requests.RequestException as error:
        raise AvatarStorageError("No se pudo verificar la privacidad del bucket.") from error

    try:
        es_publico = respuesta.json().get("public")
    except (AttributeError, ValueError) as error:
        raise AvatarStorageError("Supabase devolvió una configuración de bucket inválida.") from error
    if es_publico is not False:
        raise AvatarStorageError("El bucket de avatares debe estar configurado como privado.")


def subir_avatar_supabase(ruta: str, contenido: bytes, tipo_contenido: str) -> str:
    url, clave, bucket = _configuracion()
    _validar_bucket_privado(url, clave, bucket)
    ruta_codificada = quote(ruta, safe="/")
    try:
        respuesta = requests.post(
            f"{url}/storage/v1/object/{quote(bucket, safe='')}/{ruta_codificada}",
            headers={
                "Authorization": f"Bearer {clave}",
                "apikey": clave,
                "Cache-Control": "max-age=3600",
                "Content-Type": tipo_contenido,
                "x-upsert": "true",
            },
            data=contenido,
            timeout=20,
        )
        respuesta.raise_for_status()
    except requests.HTTPError as error:
        estado = error.response.status_code if error.response is not None else "desconocido"
        raise AvatarStorageError(
            f"Supabase rechazó el avatar (HTTP {estado}); verifica el bucket y sus permisos."
        ) from error
    except requests.RequestException as error:
        raise AvatarStorageError("No se pudo conectar con Supabase Storage.") from error

    return f"supabase://{quote(bucket, safe='')}/{ruta_codificada}"


def _ruta_objeto_supabase(referencia: str, url: str, bucket: str):
    parsed = urlsplit(referencia)
    if (
        parsed.scheme == "supabase"
        and parsed.netloc == bucket
        and not parsed.query
        and not parsed.fragment
    ):
        ruta = unquote(parsed.path.lstrip("/"))
    elif (
        parsed.scheme == "https"
        and parsed.netloc == urlsplit(url).netloc
        and parsed.path.startswith(
            f"/storage/v1/object/public/{quote(bucket, safe='')}/"
        )
        and not parsed.query
        and not parsed.fragment
    ):
        prefijo = f"/storage/v1/object/public/{quote(bucket, safe='')}/"
        ruta = unquote(parsed.path[len(prefijo):])
    else:
        return None

    if not ruta or ".." in ruta.split("/"):
        raise AvatarStorageError("La ruta del avatar en Supabase no es válida.")
    return ruta


def descargar_avatar_supabase(referencia: str) -> tuple[bytes, str]:
    url, clave, bucket = _configuracion()
    _validar_bucket_privado(url, clave, bucket)
    ruta = _ruta_objeto_supabase(referencia, url, bucket)
    if ruta is None:
        raise AvatarStorageError("La referencia del avatar en Supabase no es válida.")
    ruta_codificada = quote(ruta, safe="/")
    try:
        respuesta = requests.get(
            f"{url}/storage/v1/object/{quote(bucket, safe='')}/{ruta_codificada}",
            headers={
                "Authorization": f"Bearer {clave}",
                "apikey": clave,
            },
            timeout=20,
        )
        respuesta.raise_for_status()
    except requests.HTTPError as error:
        estado = error.response.status_code if error.response is not None else "desconocido"
        raise AvatarStorageError(
            f"Supabase rechazó la descarga del avatar (HTTP {estado})."
        ) from error
    except requests.RequestException as error:
        raise AvatarStorageError("No se pudo conectar con Supabase Storage.") from error

    return respuesta.content, respuesta.headers.get("Content-Type", "").split(";")[0].lower()


def eliminar_avatar_supabase(url_avatar: str):
    url, clave, bucket = _configuracion()
    ruta = _ruta_objeto_supabase(url_avatar, url, bucket)
    if ruta is None:
        return

    try:
        respuesta = requests.delete(
            f"{url}/storage/v1/object/{quote(bucket, safe='')}",
            headers={
                "Authorization": f"Bearer {clave}",
                "apikey": clave,
            },
            json={"prefixes": [ruta]},
            timeout=20,
        )
        respuesta.raise_for_status()
    except requests.HTTPError as error:
        estado = error.response.status_code if error.response is not None else "desconocido"
        raise AvatarStorageError(
            f"Supabase rechazó la eliminación del avatar (HTTP {estado})."
        ) from error
    except requests.RequestException as error:
        raise AvatarStorageError("No se pudo conectar con Supabase Storage.") from error
