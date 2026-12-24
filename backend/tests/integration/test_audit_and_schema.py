from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError

from app.core.database import SessionLocal, engine
from app.models import AuditLog, Base, Role
from app.security.permissions import ROLE_PERMISSIONS
from app.services import audit

from .conftest import ALEMBIC, sign_in


@pytest.mark.parametrize("sql", ["UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs", "TRUNCATE audit_logs"])
def test_audit_table_is_append_only(db, world, sql):
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text(sql))


@pytest.mark.parametrize("sql", [
    "UPDATE audit_logs SET actor_role = 'forged' WHERE id = :id",
    "UPDATE audit_logs SET detail = '{\"x\": 1}' WHERE id = :id",
    "DELETE FROM audit_logs WHERE id = :id"])
def test_chain_detects_tampering_by_database_owner(db, world, sql):
    """The owner can switch the trigger off. The chain still shows the change. Rolled back afterwards."""
    assert audit.verify_chain(db).valid
    ids = db.scalars(select(AuditLog.id).order_by(AuditLog.id)).all()
    db.execute(text("ALTER TABLE audit_logs DISABLE TRIGGER audit_logs_append_only"))
    db.execute(text(sql), {"id": ids[1]})
    db.expire_all()
    report = audit.verify_chain(db)
    assert not report.valid and report.first_invalid_id in ids[1:3]
    db.rollback()
    db.expire_all()
    assert audit.verify_chain(db).valid


def test_concurrent_writers_keep_one_chain(db, world):
    def write(i):
        with SessionLocal() as s:
            audit.record(s, "test.concurrent", detail={"i": i, "text": "नमस्ते"})
            s.commit()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(write, range(40)))
    assert audit.verify_chain(db).valid


def test_rolled_back_change_leaves_no_audit_entry(db, world):
    audit.record(db, "test.rolled_back")
    db.rollback()
    assert not db.scalar(select(AuditLog.id).where(AuditLog.action == "test.rolled_back"))


def test_verify_endpoint(client, world):
    r = client.get("/api/audit-logs/verify", headers=sign_in(client, world.root)).json()
    assert r["valid"] and r["entries_checked"] > 0


def test_models_match_migration():
    command.check(ALEMBIC)
    assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())


def test_database_permissions_match_code(db):
    stored = {r.name: {p.code for p in r.permissions} for r in db.scalars(select(Role))}
    assert stored == {str(k): {str(p) for p in v} for k, v in ROLE_PERMISSIONS.items()}


INSERT = """INSERT INTO fdr_records (id, institution_id, created_by, bank_name, branch, reference_number, amount,
            issue_date, maturity_date, verification_status, admin_status)
            VALUES (gen_random_uuid(), :i, :u, 'B', 'Br', 'R1', :amount, '2026-01-01', :maturity, :vs, :adm)"""


@pytest.mark.parametrize("bad,constraint", [
    ({"amount": 0}, "amount_positive"), ({"maturity": "2025-01-01"}, "maturity_after_issue"),
    ({"vs": "approved"}, "ck_fdr_records"), ({"adm": "active"}, "admin_requires_verified"),
    ({"vs": "submitted"}, "submitted_has_date")])
def test_fdr_constraints(db, world, bad, constraint):
    good = {"i": world.a.id, "u": world.a_admin.id, "amount": 100, "maturity": "2027-01-01", "vs": "draft", "adm": None}
    db.execute(text(INSERT), good)
    db.rollback()
    with pytest.raises(DBAPIError, match=constraint):
        db.execute(text(INSERT), {**good, **bad})


def test_downgrade_and_upgrade_again(database):
    """Last in the file: it empties the test database."""
    engine.dispose()
    command.downgrade(ALEMBIC, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(ALEMBIC, "head")
