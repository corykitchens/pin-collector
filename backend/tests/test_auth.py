from tests.conftest import EMAIL, PASSWORD


def test_health_is_public(anon):
    r = anon.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_protected_routes_need_a_session(anon):
    r = anon.get("/api/pins")
    assert r.status_code == 401
    assert r.json()["code"] == "not_authenticated"


def test_unknown_api_path_is_json_404(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json()["code"] == "not_found"


def test_login_requires_csrf_header(anon, user):
    r = anon.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}, headers={"X-Requested-With": ""})
    assert r.status_code == 403 and r.json()["code"] == "csrf_failed"


def test_foreign_origin_rejected(anon, user):
    r = anon.post(
        "/api/auth/login",
        json={"email": EMAIL, "password": PASSWORD},
        headers={"Origin": "https://evil.example"},
    )
    assert r.status_code == 403


def test_wrong_password_is_generic(anon, user):
    for email in (EMAIL, "nobody@example.com"):
        r = anon.post("/api/auth/login", json={"email": email, "password": "wrong password!"})
        assert r.status_code == 401
        assert r.json()["detail"] == "Email or password is incorrect"


def test_rate_limit_after_five_failures(anon, user):
    for _ in range(5):
        anon.post("/api/auth/login", json={"email": EMAIL, "password": "nope nope nope"})
    r = anon.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 429
    assert r.json()["retry_after"] > 0


def test_login_me_sessions_logout(anon, user):
    r = anon.post("/api/auth/login", json={"email": EMAIL.upper(), "password": PASSWORD})
    assert r.status_code == 204
    assert anon.get("/api/auth/me").json() == {"email": EMAIL}

    sessions = anon.get("/api/auth/sessions").json()
    assert len(sessions) == 1 and sessions[0]["current"] is True

    assert anon.post("/api/auth/logout").status_code == 204
    assert anon.get("/api/auth/me").status_code == 401


def test_change_password(client):
    r = client.post("/api/auth/change-password", json={"current_password": "wrong", "new_password": "x" * 12})
    assert r.status_code == 422 and "current_password" in r.json()["fields"]

    r = client.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "short"})
    assert r.status_code == 422 and "new_password" in r.json()["fields"]

    r = client.post(
        "/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "a brand new passphrase"}
    )
    assert r.status_code == 204
    assert client.get("/api/auth/me").status_code == 200  # this device got a fresh session
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": EMAIL, "password": "a brand new passphrase"})
    assert r.status_code == 204
