from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select, text

from app.api.auth import COOKIE
from app.models import RefreshToken
from app.services import auth as auth_service

from .conftest import PASSWORD, audits, events, reload_user, sign_in


def test_login_me_and_cookie_flags(client, world):
    r = client.post("/api/auth/login", json={"email": world.a_admin.email.upper(), "password": PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/auth" in cookie
    assert "refresh" not in r.json()
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["role"] == "institution_admin" and me["institution"]["id"] == str(world.a.id)
    assert "password_hash" not in me


def test_failures_are_indistinguishable(client, db, world):
    world_user = reload_user(db, world.b_admin)
    world_user.is_active = False
    db.commit()
    tries = [(world.a_admin.email, "wrong"), ("nobody@example.com", "wrong"), (world.b_admin.email, PASSWORD)]
    replies = [client.post("/api/auth/login", json={"email": e, "password": p}) for e, p in tries]
    assert {r.status_code for r in replies} == {401}
    assert len({r.json()["error"]["message"] for r in replies}) == 1


def test_lockout_blocks_correct_password_then_unlock(client, db, world):
    for _ in range(5):
        client.post("/api/auth/login", json={"email": world.a_admin.email, "password": "wrong"})
    assert client.post("/api/auth/login", json={"email": world.a_admin.email, "password": PASSWORD}).status_code == 401
    assert events(db, "login.account_locked", world.a_admin)
    root = sign_in(client, world.root)
    assert client.post(f"/api/users/{world.a_admin.id}/unlock", headers=root).status_code == 200
    sign_in(client, world.a_admin)


def test_parallel_guesses_all_count(client, world, db):
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda _: client.post("/api/auth/login", json={"email": world.a_admin.email, "password": "no"}),
                      range(5)))
    assert reload_user(db, world.a_admin).locked_until is not None


def test_login_rate_limit(client, db):
    codes = [client.post("/api/auth/login", json={"email": "x@example.com", "password": "x"},
                         headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code for i in range(12)]
    assert codes == [401] * 10 + [429] * 2  # a forged X-Forwarded-For does not help
    assert len(events(db, "rate_limit.exceeded")) == 1


def test_refresh_rotates_and_reuse_kills_session(client, db, world):
    sign_in(client, world.a_admin)
    old = client.cookies.get(COOKIE)
    r = client.post("/api/auth/refresh")
    assert r.status_code == 200
    fresh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    new = client.cookies.get(COOKIE)
    assert new != old
    client.cookies.clear()
    assert client.post("/api/auth/refresh", headers={"Cookie": f"{COOKIE}={old}"}).status_code == 401
    assert client.post("/api/auth/refresh", headers={"Cookie": f"{COOKIE}={new}"}).status_code == 401
    assert client.get("/api/auth/me", headers=fresh).status_code == 401
    assert events(db, "session.refresh_reuse", world.a_admin)[0].severity == "critical"


def test_refresh_token_stored_only_as_hash(client, db, world):
    sign_in(client, world.a_admin)
    raw = client.cookies.get(COOKIE)
    hashes = db.scalars(select(RefreshToken.token_hash).where(RefreshToken.user_id == world.a_admin.id)).all()
    assert raw not in hashes and auth_service.hash_refresh_token(raw) in hashes


def test_logout_revokes_access_token(client, db, world):
    h = sign_in(client, world.a_admin)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert audits(db, "auth.logout", actor_id=world.a_admin.id)


def test_cross_site_refresh_refused(client, world):
    sign_in(client, world.a_admin)
    assert client.post("/api/auth/refresh", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/auth/refresh", headers={"Origin": "http://localhost:5173"}).status_code == 200


def test_temporary_password_must_be_changed(client, world):
    root = sign_in(client, world.root)
    r = client.post("/api/users", headers=root, json={
        "email": f"new{world.n}@example.com", "full_name": "New", "role": "verification_officer"})
    assert r.status_code == 201
    temp = r.json()["temporary_password"]
    login = client.post("/api/auth/login", json={"email": f"new{world.n}@example.com", "password": temp}).json()
    h = {"Authorization": f"Bearer {login['access_token']}"}
    assert login["must_change_password"]
    assert client.get("/api/institutions", headers=h).json()["error"]["code"] == "password_change_required"
    assert client.get("/api/auth/me", headers=h).status_code == 200
    weak = client.post("/api/auth/change-password", headers=h, json={"current_password": temp, "new_password": "Password1234!"})
    assert weak.status_code == 422
    assert client.post("/api/auth/change-password", headers=h, json={
        "current_password": temp, "new_password": PASSWORD}).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401  # old session ended
    h = {"Authorization": "Bearer " + client.post("/api/auth/login", json={
        "email": f"new{world.n}@example.com", "password": PASSWORD}).json()["access_token"]}
    assert client.get("/api/institutions", headers=h).status_code == 200


def test_change_password_guesses_lock_and_end_session(client, world):
    h = sign_in(client, world.a_admin)
    for _ in range(5):
        client.post("/api/auth/change-password", headers=h, json={"current_password": "no", "new_password": PASSWORD})
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_secrets_never_reach_the_logs(client, db, world):
    h = sign_in(client, world.a_admin)
    raw = client.cookies.get(COOKIE)
    client.post("/api/auth/login", json={"email": world.a_admin.email, "password": "my-wrong-guess-77"})
    dump = "\n".join(str(r) for t in ("audit_logs", "security_events") for r in db.execute(text(f"SELECT * FROM {t}")))
    for secret in (PASSWORD, "my-wrong-guess-77", raw, h["Authorization"][7:]):
        assert secret not in dump
