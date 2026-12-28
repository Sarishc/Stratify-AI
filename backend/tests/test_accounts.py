from app.core.security import digest
from tests.conftest import PASSWORD, Api


def test_register_verify_login_logout(anon, jobs):
    body = {"email": "New@Example.com", "password": PASSWORD, "full_name": "New Person"}
    assert anon.post("/auth/register", body).status_code == 202
    login = {"email": "new@example.com", "password": PASSWORD}
    assert anon.post("/auth/login", login).json()["error"]["code"] == "email_unverified"
    token = jobs.token("new@example.com")
    assert anon.post("/auth/verify-email", {"token": token, "password": "not-the-password"}).status_code == 400
    assert anon.post("/auth/verify-email", {"token": token, "password": PASSWORD}).status_code == 200  # a typo did not burn the link
    assert anon.post("/auth/verify-email", {"token": token, "password": PASSWORD}).status_code == 400  # but it works once
    assert anon.get("/auth/me").json()["email"] == "new@example.com"
    assert anon.post("/auth/logout").status_code == 204
    assert anon.get("/auth/me").status_code == 401
    r = anon.post("/auth/login", login)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_registration_does_not_reveal_accounts(anon, signup, jobs):
    signup("taken@example.com", None)
    make = lambda e: anon.post("/auth/register", {"email": e, "password": PASSWORD, "full_name": "X"})  # noqa: E731
    a, b = make("taken@example.com"), make("free@example.com")
    assert (a.status_code, a.json()) == (b.status_code, b.json())
    assert "already have" in jobs.emails[-2][1]
    a, b = (anon.post("/auth/forgot-password", {"email": e}) for e in ("taken@example.com", "nobody@example.com"))
    assert (a.status_code, a.json()) == (b.status_code, b.json())


def test_attacker_cannot_pre_register_a_victim(anon, jobs):
    """Clicking a link for an account someone else registered must not activate the password they chose."""
    anon.post("/auth/register", {"email": "victim@example.com", "password": "attacker-chosen-1", "full_name": "Mallory"})
    r = Api().post("/auth/verify-email", {"token": jobs.token("victim@example.com"), "password": PASSWORD})
    assert r.status_code == 400
    assert anon.post("/auth/login", {"email": "victim@example.com", "password": "attacker-chosen-1"}).status_code == 403


def test_password_reset_ends_every_session(signup, anon, jobs):
    user = signup("u@example.com", None)
    anon.post("/auth/forgot-password", {"email": "u@example.com"})
    token = jobs.token("u@example.com")
    assert anon.post("/auth/reset-password", {"token": token, "password": "a-brand-new-secret"}).status_code == 200
    assert anon.post("/auth/reset-password", {"token": token, "password": "another-new-secret"}).status_code == 400
    assert user.get("/auth/me").status_code == 401
    assert anon.post("/auth/login", {"email": "u@example.com", "password": PASSWORD}).status_code == 401
    assert anon.post("/auth/login", {"email": "u@example.com", "password": "a-brand-new-secret"}).status_code == 200


def test_expired_tokens_and_sessions_are_refused(signup, anon, jobs, sql):
    user = signup("u@example.com", None)
    anon.post("/auth/forgot-password", {"email": "u@example.com"})
    sql("UPDATE auth_tokens SET expires_at = now() - interval '1 second'")
    assert anon.post("/auth/reset-password", {"token": jobs.token("u@example.com"), "password": "a-brand-new-secret"}).status_code == 400
    sql("UPDATE user_sessions SET last_seen_at = now() - interval '2 days'")
    assert user.get("/auth/me").status_code == 401


def test_secrets_are_stored_hashed(signup, sql):
    user = signup("u@example.com", None)
    cookie = user.http.cookies["stratify_session"]
    stored = sql("SELECT token_hash FROM user_sessions")[0][0]
    assert stored == digest(cookie) != cookie
    assert sql("SELECT password_hash FROM users")[0][0].startswith("$argon2id$")


def test_login_is_rate_limited(anon, signup):
    signup("u@example.com", None)
    codes = [anon.post("/auth/login", {"email": "u@example.com", "password": "wrong-wrong"}).status_code for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429
    r = anon.post("/auth/login", {"email": "u@example.com", "password": PASSWORD})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_state_change_needs_same_origin_header(owner):
    r = owner.http.post("/api/v1/auth/logout", headers={"X-Requested-With": ""})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf"


def test_validation_errors_never_echo_input(anon):
    r = anon.post("/auth/register", {"email": "bad", "password": "hunter2", "full_name": "x"})
    assert r.status_code == 422 and "hunter2" not in r.text
    assert set(r.json()["error"]["fields"]) == {"email", "password"}


def test_change_password_keeps_only_this_session(signup):
    a = signup("u@example.com", None)
    b = Api()
    b.post("/auth/login", {"email": "u@example.com", "password": PASSWORD})
    assert a.post("/auth/change-password", {"current_password": "nope", "new_password": "a-brand-new-secret"}).status_code == 400
    assert a.post("/auth/change-password", {"current_password": PASSWORD, "new_password": "a-brand-new-secret"}).status_code == 204
    assert a.get("/auth/me").status_code == 200 and b.get("/auth/me").status_code == 401


def test_delete_account_removes_solo_organization_and_files(owner, invoice, sql):
    from app.core import storage
    doc = owner.add(invoice()[0])
    key = sql("SELECT storage_key FROM documents")[0][0]
    assert storage.get(key)
    assert owner.post("/auth/delete-account", {"password": "wrong"}).status_code == 400
    assert owner.post("/auth/delete-account", {"password": PASSWORD}).status_code == 204
    for table in ("users", "organizations", "documents", "extracted_fields", "audit_events", "user_sessions"):
        assert sql(f"SELECT count(*) FROM {table}")[0][0] == 0, table
    try:
        storage.get(key)
        raise AssertionError(f"file for {doc['id']} still exists")
    except FileNotFoundError:
        pass


def test_sole_owner_of_a_team_cannot_vanish(owner, join):
    reviewer = join("reviewer")
    assert owner.post("/auth/delete-account", {"password": PASSWORD}).json()["error"]["code"] == "sole_owner"
    assert reviewer.post("/auth/delete-account", {"password": PASSWORD}).status_code == 204
    assert [m["role"] for m in owner.get("/members").json()] == ["owner"]
