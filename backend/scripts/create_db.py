"""Create the application role plus the main and test databases on an existing server.

Reads names and the application password from .env and asks for the PostgreSQL
superuser password. The application role is NOT a superuser. Safe to run again.
"""
import getpass
import os
import sys
from pathlib import Path

import pg8000.native as pg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings  # noqa: E402


def main() -> int:
    admin = os.environ.get("PG_ADMIN_USER", "postgres")
    password = os.environ.get("PG_ADMIN_PASSWORD") or getpass.getpass(f"Password for PostgreSQL user '{admin}': ")
    try:
        con = pg.Connection(admin, host=settings.db_host, port=settings.db_port, database="postgres",
                            password=password, timeout=10)
    except (pg.InterfaceError, pg.DatabaseError) as exc:
        info = exc.args[0] if exc.args else exc
        print("Cannot connect:", info.get("M") if isinstance(info, dict) else info)
        return 1
    role, secret = pg.identifier(settings.db_user), pg.literal(settings.db_password.get_secret_value())
    exists = con.run("SELECT 1 FROM pg_roles WHERE rolname = :r", r=settings.db_user)
    con.run("SET password_encryption = 'scram-sha-256'")
    con.run(f"{'ALTER' if exists else 'CREATE'} ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {secret}")
    for name in (settings.db_name, f"{settings.db_name}_test"):
        if con.run("SELECT 1 FROM pg_database WHERE datname = :d", d=name):
            print(f"  exists   {name}")
        else:
            con.run(f"CREATE DATABASE {pg.identifier(name)} OWNER {role}")
            print(f"  created  {name}")
        con.run(f"REVOKE ALL ON DATABASE {pg.identifier(name)} FROM PUBLIC")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
