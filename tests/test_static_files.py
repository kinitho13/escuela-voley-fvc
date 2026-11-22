def test_root_redirects_to_login_and_static_files_are_served(client):
    root = client.get("/", follow_redirects=False)
    assert root.status_code == 307
    assert root.headers["location"] == "/login"

    assert client.get("/login").status_code == 200
    assert client.get("/app").status_code == 200

    logo = client.get("/static/logo.png")
    assert logo.status_code == 200
    assert logo.headers["content-type"] == "image/png"
