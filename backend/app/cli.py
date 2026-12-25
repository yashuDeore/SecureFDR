"""python -m app.cli seed | demo-password | create-admin --email E --name N | verify-audit"""
import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Institution, User
from app.models.enums import RoleName
from app.schemas.identity import UserCreate
from app.security.passwords import hash_password, policy_problem
from app.services import audit, mfa, users
from app.services.auth import revoke_user_sessions

INSTITUTIONS = [
    ("DEMO-0001", "Demo Institute of Technology, Pune", "Maharashtra", "Pune"),
    ("DEMO-0002", "Sample College of Engineering, Chennai", "Tamil Nadu", "Chennai"),
    ("DEMO-0003", "Example Polytechnic, Jaipur", "Rajasthan", "Jaipur"),
]
USERS = [
    ("superadmin@example.com", "Demo Super Admin", RoleName.SUPER_ADMIN, None),
    ("officer@example.com", "Demo Verification Officer", RoleName.VERIFICATION_OFFICER, None),
    ("bank@example.com", "Demo Bank Verifier (simulated)", RoleName.BANK_VERIFIER, None),
    ("pune.admin@example.com", "Pune Institution Admin", RoleName.INSTITUTION_ADMIN, "DEMO-0001"),
    ("chennai.admin@example.com", "Chennai Institution Admin", RoleName.INSTITUTION_ADMIN, "DEMO-0002"),
]


def seed() -> int:
    if settings.is_production and not settings.demo_mode:
        print("Refusing to create demo accounts in production.")
        return 1
    if not settings.seed_password:
        print("Set SEED_PASSWORD in .env first.")
        return 1
    for email, *_ in USERS:
        if problem := policy_problem(settings.seed_password.get_secret_value(), email):
            print(f"SEED_PASSWORD: {problem}.")
            return 1
    with SessionLocal() as db:
        for code, name, state, city in INSTITUTIONS:
            if not db.scalar(select(Institution.id).where(Institution.aicte_code == code)):
                db.add(Institution(aicte_code=code, name=name, state=state, city=city,
                                   contact_email=f"{city.lower()}@example.com"))
        db.commit()
        ids = dict(db.execute(select(Institution.aicte_code, Institution.id)).all())
        for email, name, role, code in USERS:
            if db.scalar(select(User.id).where(User.email == email)):
                print(f"  exists   {email}")
                continue
            body = UserCreate(email=email, full_name=name, role=role, institution_id=ids.get(code))
            users.create(db, None, body, settings.seed_password.get_secret_value())
            print(f"  created  {email}  ({role})")
    print("New demo accounts use the password in SEED_PASSWORD.")
    return 0


def demo_password() -> int:
    """Give every demo account a password you choose, unlock them and turn two-step sign-in off."""
    if settings.is_production:
        print("This only works on a development copy.")
        return 1
    print("Choose a password for the demo accounts: at least 12 characters, for example a few unrelated words.")
    print("Nothing appears on screen while you type.")
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Type it again: "):
        print("The two passwords do not match. Nothing was changed.")
        return 1
    emails = [email for email, *_ in USERS]
    for email in emails:
        if problem := policy_problem(password, email):
            print(f"{problem}. Nothing was changed.")
            return 1
    with SessionLocal() as db:
        accounts = db.scalars(select(User).where(User.email.in_(emails))).unique().all()
        for user in accounts:
            user.password_hash, user.must_change_password = hash_password(password), False
            user.failed_logins, user.locked_until = 0, None
            db.flush()
            mfa.remove(db, user.id)
            revoke_user_sessions(db, user.id, "password_reset")
            audit.record(db, "user.password_reset", target=("users", user.id), detail={"via": "command line"})
        db.commit()
    print(f"Done. {len(accounts)} demo accounts now use your new password. They are unlocked, and two-step sign-in is off:")
    print("\n".join(f"  {u.email}" for u in accounts))
    return 0


def create_admin(email: str, name: str) -> int:
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.")
        return 1
    if problem := policy_problem(password, email):
        print(problem)
        return 1
    with SessionLocal() as db:
        users.create(db, None, UserCreate(email=email, full_name=name, role=RoleName.SUPER_ADMIN), password)
    print(f"Created super administrator {email}.")
    return 0


def verify_audit() -> int:
    with SessionLocal() as db:
        r = audit.verify_chain(db)
    print(f"valid={r.valid} entries_checked={r.entries_checked} first_invalid_id={r.first_invalid_id}\nhead={r.head_hash}")
    return 0 if r.valid else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed")
    sub.add_parser("demo-password")
    admin = sub.add_parser("create-admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    sub.add_parser("verify-audit")
    a = parser.parse_args()
    sys.exit(seed() if a.command == "seed" else demo_password() if a.command == "demo-password" else verify_audit() if a.command == "verify-audit"
             else create_admin(a.email, a.name))
