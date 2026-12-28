import base64
import time

import pytest

from app.admin import reset_two_factor
from app.services import two_factor
from tests.conftest import PASSWORD, Api


def test_codes_match_the_published_vectors():
    """RFC 6238, appendix B."""
    for at, want in ((59, "94287082"), (1111111109, "07081804"), (1234567890, "89005924"), (20000000000, "65353130")):
        assert two_factor.code_at(b"12345678901234567890", at // 30, 8) == want


@pytest.fixture
def clock(monkeypatch):
    """Lets a test move to the next code without waiting."""
    state = {"now": time.time()}
    monkeypatch.setattr(two_factor.time, "time", lambda: state["now"])
    return state


def enable(user: Api, clock):
    secret = base64.b32decode(user.post("/auth/two-factor/setup", {"password": PASSWORD}).json()["secret"])

    def code() -> str:
        clock["now"] += 30
        return two_factor.code_at(secret, int(clock["now"]) // 30)
    r = user.post("/auth/two-factor/enable", {"code": code()})
    assert r.status_code == 200, r.text
    return code, r.json()["recovery_codes"]


def login(email: str, **extra):
    api = Api(email)
    return api, api.post("/auth/login", {"email": email, "password": PASSWORD, **extra})


def test_password_alone_is_not_enough(owner, clock, jobs, sql):
    _, other_session = login(owner.email)
    assert other_session.status_code == 200
    code, _ = enable(owner, clock)
    assert "turned on" in jobs.emails[-1][1]
    assert sql("SELECT count(*) FROM user_sessions")[0][0] == 1  # the other session ended
    api, r = login(owner.email)
    assert r.status_code == 401 and r.json()["error"]["code"] == "two_factor_required" and api.get("/auth/me").status_code == 401
    assert login(owner.email, code="000000")[1].json()["error"]["code"] == "two_factor_invalid"
    now = code()
    assert login(owner.email, code=now)[1].status_code == 200
    assert login(owner.email, code=now)[1].status_code == 401  # used up


def test_a_wrong_password_never_reveals_that_two_factor_is_on(owner, clock):
    enable(owner, clock)
    r = Api().post("/auth/login", {"email": owner.email, "password": "wrong-password-1"})
    assert r.json()["error"]["code"] == "invalid_credentials"


def test_recovery_codes_work_once(owner, clock):
    code, recovery = enable(owner, clock)
    assert len(set(recovery)) == 10
    assert login(owner.email, code=recovery[0].upper())[1].status_code == 200
    assert login(owner.email, code=recovery[0])[1].status_code == 401
    fresh = owner.post("/auth/two-factor/recovery-codes", {"password": PASSWORD, "code": code()}).json()["recovery_codes"]
    assert login(owner.email, code=recovery[1])[1].status_code == 401 and login(owner.email, code=fresh[0])[1].status_code == 200


def test_a_password_reset_does_not_get_around_it(owner, clock, jobs):
    enable(owner, clock)
    owner.post("/auth/forgot-password", {"email": owner.email})
    assert owner.post("/auth/reset-password", {"token": jobs.token(owner.email), "password": "another-long-one-7"}).status_code == 200
    r = Api().post("/auth/login", {"email": owner.email, "password": "another-long-one-7"})
    assert r.json()["error"]["code"] == "two_factor_required"


def test_turning_it_off_and_deleting_need_a_code(owner, clock):
    code, _ = enable(owner, clock)
    assert owner.post("/auth/two-factor/disable", {"password": PASSWORD}).status_code == 401
    assert owner.post("/organization/delete", {"name": "Acme Books", "password": PASSWORD}).status_code == 401
    assert owner.post("/auth/delete-account", {"password": PASSWORD}).status_code == 401
    assert owner.post("/auth/two-factor/disable", {"password": PASSWORD, "code": code()}).status_code == 204
    assert login(owner.email)[1].status_code == 200


def test_an_unfinished_setup_changes_nothing(owner):
    owner.post("/auth/two-factor/setup", {"password": PASSWORD})
    assert owner.post("/auth/two-factor/enable", {"code": "123456"}).status_code == 400
    assert login(owner.email)[1].status_code == 200


def test_an_organization_can_require_it(owner, join, clock):
    member = join("reviewer")
    assert owner.call("PATCH", "/organization", json={"require_two_factor": True}).json()["error"]["code"] == "enable_yours_first"
    enable(owner, clock)
    assert owner.call("PATCH", "/organization", json={"require_two_factor": True}).status_code == 200
    r = member.get("/documents")
    assert r.status_code == 403 and r.json()["error"]["code"] == "two_factor_setup"
    enable(member, clock)
    assert member.get("/documents").status_code == 200
    assert all(m["two_factor"] for m in owner.get("/members").json())


def test_the_secret_is_encrypted_and_never_returned_again(owner, clock, sql):
    enable(owner, clock)
    stored = bytes(sql("SELECT totp_secret FROM users")[0][0])
    assert stored.startswith(b"gAAAA") and "secret" not in owner.get("/auth/me").text


def test_the_operator_can_reset_a_lost_device(owner, clock, jobs):
    enable(owner, clock)
    assert reset_two_factor(owner.email.upper()) and not reset_two_factor("nobody@x.example")
    assert owner.get("/auth/me").status_code == 401 and login(owner.email)[1].status_code == 200
    assert "by support" in jobs.emails[-1][1]
