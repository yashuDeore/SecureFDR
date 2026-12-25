import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.models import Institution

from .conftest import audits, events, reload_user, sign_in

NEW_INST = {"name": "X", "state": "S", "city": "C", "contact_email": "x@example.com"}


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/auth/me"), ("GET", "/api/institutions"), ("POST", "/api/institutions"), ("GET", "/api/users"),
    ("POST", "/api/users"), ("GET", "/api/roles"), ("GET", "/api/audit-logs"), ("GET", "/api/audit-logs/verify"),
    ("GET", "/api/security/events")])
def test_anonymous_gets_401(client, method, path):
    assert client.request(method, path).status_code == 401


def test_role_matrix(client, world):
    """Expected status per role: institution admin, officer, super admin, bank."""
    uid = world.b_admin.id
    table = [
        ("GET", "/api/institutions", None, (200, 200, 200, 403)),
        ("POST", "/api/institutions", {}, (403, 403, 422, 403)),
        ("PUT", f"/api/institutions/{world.a.id}", {"contact_phone": "+91 20 5550 1000"}, (200, 403, 200, 403)),
        ("GET", "/api/users", None, (403, 403, 200, 403)),
        ("GET", f"/api/users/{uid}", None, (403, 403, 200, 403)),
        ("GET", "/api/roles", None, (403, 403, 200, 403)),
        ("PATCH", f"/api/users/{uid}", {"full_name": "Z"}, (403, 403, 200, 403)),
        ("POST", f"/api/users/{uid}/unlock", None, (403, 403, 200, 403)),
        ("PUT", f"/api/users/{uid}/role", {"role": "bogus"}, (403, 403, 422, 403)),
        ("POST", f"/api/users/{uid}/mfa-off", None, (403, 403, 409, 403)),
        ("GET", "/api/audit-logs", None, (403, 403, 200, 403)),
        ("GET", "/api/audit-logs/verify", None, (403, 403, 200, 403)),
        ("GET", "/api/security/events", None, (403, 403, 200, 403)),
        ("GET", "/api/settings", None, (403, 403, 200, 403)),
        ("PUT", "/api/settings", {}, (403, 403, 422, 403)),
        ("GET", "/api/security/summary", None, (403, 403, 200, 403)),
        ("GET", "/api/reports/fdr", None, (200, 200, 200, 403)),
        ("GET", "/api/reports/fdr.csv", None, (200, 200, 200, 403)),
    ]
    headers = [sign_in(client, u) for u in (world.a_admin, world.officer, world.root, world.bank)]
    wrong = []
    for method, path, body, expected in table:
        got = tuple(client.request(method, path, json=body, headers=h).status_code for h in headers)
        if got != expected:
            wrong.append((method, path, got, expected))
    assert not wrong


def test_other_institution_looks_missing_and_is_reported(client, db, world):
    h = sign_in(client, world.a_admin)
    other = client.get(f"/api/institutions/{world.b.id}", headers=h)
    absent = client.get(f"/api/institutions/{uuid.uuid4()}", headers=h)
    strip = lambda r: {k: v for k, v in r.json()["error"].items() if k != "request_id"}  # noqa: E731
    assert other.status_code == absent.status_code == 404 and strip(other) == strip(absent)
    assert client.put(f"/api/institutions/{world.b.id}", headers=h, json={"address": "pwned"}).status_code == 404
    assert len(events(db, "access.cross_tenant", world.a_admin)) == 2
    assert audits(db, "access.cross_tenant", actor_id=world.a_admin.id)[0].outcome == "denied"
    assert db.get(Institution, world.b.id).address is None


def test_list_is_scoped_even_with_filters(client, world):
    h = sign_in(client, world.a_admin)
    for q in ("", "?search=Inst", "?page_size=100", f"?search={world.b.name}"):
        ids = {i["id"] for i in client.get(f"/api/institutions{q}", headers=h).json()["items"]}
        assert ids <= {str(world.a.id)}


@pytest.mark.parametrize("extra", [{"is_active": False}, {"name": "Renamed"}])
def test_institution_admin_cannot_change_restricted_fields(client, db, world, extra):
    h = sign_in(client, world.a_admin)
    assert client.put(f"/api/institutions/{world.a.id}", headers=h, json={"address": "New", **extra}).status_code == 403
    assert db.get(Institution, world.a.id).address is None


@pytest.mark.parametrize("extra", [{"id": str(uuid.uuid4())}, {"aicte_code": "HACK-1"}, {"created_at": "2020-01-01"}])
def test_mass_assignment_rejected(client, world, extra):
    h = sign_in(client, world.a_admin)
    assert client.put(f"/api/institutions/{world.a.id}", headers=h, json={"address": "x", **extra}).status_code == 422


def test_user_update_cannot_smuggle_role_or_hash(client, world):
    h = sign_in(client, world.root)
    for extra in ({"role": "super_admin"}, {"role_id": 3}, {"password_hash": "x"}, {"must_change_password": False}):
        r = client.patch(f"/api/users/{world.a_admin.id}", headers=h, json={"full_name": "x", **extra})
        assert r.status_code == 422


def test_role_change_applies_at_once_and_is_audited(client, db, world):
    victim, root = sign_in(client, world.officer), sign_in(client, world.root)
    r = client.put(f"/api/users/{world.officer.id}/role", headers=root, json={"role": "bank_verifier"})
    assert r.status_code == 200 and r.json()["role"] == "bank_verifier"
    assert client.get("/api/auth/me", headers=victim).status_code == 401
    entry = audits(db, "user.role_change", target_id=str(world.officer.id))[0]
    assert entry.detail["from"] == "verification_officer" and entry.detail["to"] == "bank_verifier"


def test_moving_user_between_institutions_moves_access(client, world):
    root = sign_in(client, world.root)
    r = client.put(f"/api/users/{world.a_admin.id}/role", headers=root,
                   json={"role": "institution_admin", "institution_id": str(world.b.id)})
    assert r.json()["institution"]["id"] == str(world.b.id)
    h = sign_in(client, world.a_admin)
    assert client.get(f"/api/institutions/{world.a.id}", headers=h).status_code == 404
    assert client.get(f"/api/institutions/{world.b.id}", headers=h).status_code == 200


def test_admin_cannot_change_own_role_status_or_password(client, world):
    h, me = sign_in(client, world.root), f"/api/users/{world.root.id}"
    assert client.put(f"{me}/role", headers=h, json={"role": "bank_verifier"}).status_code == 403
    assert client.patch(me, headers=h, json={"is_active": False}).status_code == 403
    assert client.post(f"{me}/reset-password", headers=h).status_code == 403


def test_deactivation_ends_sessions(client, db, world):
    victim, root = sign_in(client, world.officer), sign_in(client, world.root)
    assert client.patch(f"/api/users/{world.officer.id}", headers=root, json={"is_active": False}).status_code == 200
    assert client.get("/api/auth/me", headers=victim).status_code == 401
    assert reload_user(db, world.officer).is_active is False


def test_deactivated_institution_blocks_its_users(client, world):
    victim, root = sign_in(client, world.a_admin), sign_in(client, world.root)
    client.put(f"/api/institutions/{world.a.id}", headers=root, json={"is_active": False})
    assert client.get("/api/auth/me", headers=victim).status_code == 401


def test_duplicates_conflict(client, world):
    h = sign_in(client, world.root)
    assert client.post("/api/institutions", headers=h, json={**NEW_INST, "aicte_code": world.a.aicte_code.lower()}
                       ).status_code == 409
    assert client.post("/api/users", headers=h, json={"email": world.bank.email.upper(), "full_name": "x",
                                                      "role": "bank_verifier"}).status_code == 409


def test_simultaneous_duplicates_give_one_success(client, world):
    h = sign_in(client, world.root)
    body = {**NEW_INST, "aicte_code": f"RACE-{world.n}"}
    with ThreadPoolExecutor(5) as pool:
        codes = sorted(pool.map(lambda _: client.post("/api/institutions", headers=h, json=body).status_code, range(5)))
    assert codes == [201, 409, 409, 409, 409]


@pytest.mark.parametrize("payload", ["' OR '1'='1", "'; DROP TABLE users; --", "%", "_", "\\", "1) UNION SELECT 1--"])
def test_search_treats_injection_as_text(client, world, payload):
    h = sign_in(client, world.root)
    r = client.get("/api/institutions", headers=h, params={"search": payload})
    assert r.status_code == 200 and r.json()["total"] == 0
    assert client.get("/api/users", headers=h, params={"search": world.root.email}).json()["total"] == 1


def test_hostile_input_never_causes_500(client, world):
    h = sign_in(client, world.root)
    for path in ("/api/users/' OR 1=1", "/api/institutions/%00", "/api/institutions?search=%00", "/api/users?page=0",
                 "/api/users?page_size=100000", "/api/audit-logs?action=x'--", "/api/security/events?since=garbage"):
        r = client.get(path, headers=h)
        assert r.status_code in (404, 422), (path, r.status_code)
        assert "Traceback" not in r.text and "sqlalchemy" not in r.text.lower()
