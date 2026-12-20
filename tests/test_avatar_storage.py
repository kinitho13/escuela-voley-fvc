import avatar_storage


def test_subir_avatar_usa_storage_de_supabase(monkeypatch):
    solicitudes = []

    class RespuestaFalsa:
        def raise_for_status(self):
            pass

        def json(self):
            return {"public": False}

    def post(url, **kwargs):
        solicitudes.append((url, kwargs))
        return RespuestaFalsa()

    monkeypatch.setattr(avatar_storage.requests, "get", lambda *args, **kwargs: RespuestaFalsa())
    monkeypatch.setenv("SUPABASE_URL", "https://proyecto.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-test")
    monkeypatch.setenv("SUPABASE_AVATAR_BUCKET", "avatars")
    monkeypatch.setattr(avatar_storage.requests, "post", post)

    url = avatar_storage.subir_avatar_supabase("12-foto.png", b"imagen", "image/png")

    assert url == "supabase://avatars/12-foto.png"
    assert solicitudes[0][0] == (
        "https://proyecto.supabase.co/storage/v1/object/avatars/12-foto.png"
    )
    assert solicitudes[0][1]["headers"]["Authorization"] == (
        "Bearer service-role-test"
    )
    assert solicitudes[0][1]["data"] == b"imagen"


def test_descargar_avatar_usa_credenciales_del_servidor_en_bucket_privado(monkeypatch):
    solicitudes = []

    class RespuestaFalsa:
        content = b"imagen"
        headers = {"Content-Type": "image/png"}

        def raise_for_status(self):
            pass

        def json(self):
            return {"public": False}

    def get(url, **kwargs):
        solicitudes.append((url, kwargs))
        if "/storage/v1/bucket/" in url:
            return RespuestaFalsa()
        return RespuestaFalsa()

    monkeypatch.setenv("SUPABASE_URL", "https://proyecto.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-test")
    monkeypatch.setenv("SUPABASE_AVATAR_BUCKET", "avatars")
    monkeypatch.setattr(avatar_storage.requests, "get", get)

    contenido, tipo = avatar_storage.descargar_avatar_supabase(
        "supabase://avatars/12-foto.png"
    )

    assert contenido == b"imagen"
    assert tipo == "image/png"
    assert solicitudes[1][0] == (
        "https://proyecto.supabase.co/storage/v1/object/avatars/12-foto.png"
    )
    assert solicitudes[1][1]["headers"]["Authorization"] == (
        "Bearer service-role-test"
    )


def test_bucket_publico_no_permita_cargar_avatar(monkeypatch):
    class BucketPublico:
        def raise_for_status(self):
            pass

        def json(self):
            return {"public": True}

    monkeypatch.setenv("SUPABASE_URL", "https://proyecto.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-test")
    monkeypatch.setenv("SUPABASE_AVATAR_BUCKET", "avatars")
    monkeypatch.setattr(
        avatar_storage.requests,
        "get",
        lambda *args, **kwargs: BucketPublico(),
    )

    try:
        avatar_storage.subir_avatar_supabase("12-foto.png", b"imagen", "image/png")
    except avatar_storage.AvatarStorageError as error:
        assert "privado" in str(error)
    else:
        raise AssertionError("El bucket público no debe aceptar avatares.")


def test_eliminar_avatar_no_contacta_un_host_ajeno(monkeypatch):
    solicitudes = []
    monkeypatch.setenv("SUPABASE_URL", "https://proyecto.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-test")
    monkeypatch.setattr(
        avatar_storage.requests,
        "delete",
        lambda *args, **kwargs: solicitudes.append((args, kwargs)),
    )

    avatar_storage.eliminar_avatar_supabase(
        "https://otro-host.example/storage/v1/object/public/avatars/imagen.png"
    )

    assert solicitudes == []
