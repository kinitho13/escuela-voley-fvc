import re


def test_root_redirects_to_login_and_static_files_are_served(client):
    root = client.get("/", follow_redirects=False)
    assert root.status_code == 307
    assert root.headers["location"] == "/login"

    login = client.get("/login")
    assert login.status_code == 200
    assert login.headers["cache-control"] == "no-cache"
    app = client.get("/app")
    assert app.status_code == 200
    assert app.headers["cache-control"] == "no-cache"
    assert "/static/css/app.css" in app.text
    assert "/static/js/app.js" in app.text
    assert "/static/manifest.webmanifest" in app.text
    assert "/static/js/pwa.js" in app.text

    logo = client.get("/static/logo.png")
    assert logo.status_code == 200
    assert logo.headers["content-type"] == "image/png"

    stylesheet = client.get("/static/css/app.css")
    assert stylesheet.status_code == 200
    assert "text/css" in stylesheet.headers["content-type"]

    script = client.get("/static/js/app.js")
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]

    manifest = client.get("/static/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.json()["start_url"] == "/login"
    worker = client.get("/service-worker.js")
    assert worker.status_code == 200
    assert "CACHEABLE_PATHS" in worker.text
    login = client.get("/login")
    assert "/static/js/pwa.js" in login.text
    assert "cdn.tailwindcss.com" not in login.text


def test_app_module_only_imports_exports_from_core(client):
    app_module = client.get("/static/js/app.js").text
    core_module = client.get("/static/js/core.js").text
    imports = re.search(
        r"import\s*\{([^}]+)\}\s*from\s*['\"]\.\/core\.js(?:\?[^'\"]*)?['\"]",
        app_module,
        re.DOTALL,
    )
    assert imports
    import_names = {
        item.strip().split(" as ", 1)[0].rstrip(",")
        for item in imports.group(1).splitlines()
        if item.strip()
    }
    export_names = set(
        re.findall(
            r"^export\s+(?:async\s+)?(?:const|let|var|function|class)\s+([\w$]+)",
            core_module,
            re.MULTILINE,
        )
    )
    assert import_names <= export_names
