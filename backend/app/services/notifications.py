"""In-app notices, with optional email.

Notices say that something happened, never the details: they may be sent by email, which is not private.
Each has a dedupe key that is unique per user, so running a check twice never repeats a notice.
"""
import logging
import smtplib
import ssl
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import FdrRecord, Institution, InstitutionUser, Notification, Permission, Role, User
from app.security.permissions import P

log = logging.getLogger("securefdr")


def holders(db: Session, permission: P, institution_id: uuid.UUID | None = None) -> list[uuid.UUID]:
    """Active users with a permission, limited to one institution if given."""
    stmt = select(User.id).where(User.is_active, User.role.has(Role.permissions.any(Permission.code == permission)))
    if institution_id:
        stmt = stmt.join(InstitutionUser, InstitutionUser.user_id == User.id).join(
            Institution, Institution.id == InstitutionUser.institution_id).where(
            Institution.id == institution_id, Institution.is_active)
    return list(db.scalars(stmt))


def notify(db: Session, users: Iterable[uuid.UUID], kind: str, key: object, title: str, body: str,
           fdr: FdrRecord, actor: uuid.UUID | None = None) -> None:
    """Joins the caller's transaction, so a notice exists only if the change does."""
    rows = [{"id": uuid.uuid4(), "user_id": u, "fdr_id": fdr.id, "kind": kind, "title": title, "body": body,
             "dedupe_key": f"{kind}:{key}"} for u in users if u != actor]
    if rows:
        db.execute(insert(Notification).values(rows).on_conflict_do_nothing(index_elements=["user_id", "dedupe_key"]))


def tell_institution(db: Session, fdr: FdrRecord, kind: str, key: object, title: str, body: str) -> None:
    notify(db, holders(db, P.FDR_CREATE, fdr.institution_id), kind, key, title, body, fdr)


def send_emails(db: Session) -> int:
    """Send recent notices that were not emailed yet. Does nothing unless SMTP is configured."""
    if not settings.smtp_host:
        return 0
    recent = datetime.now(UTC) - timedelta(days=2)  # switching email on must not release an old backlog
    ids = db.scalars(select(Notification.id).where(
        Notification.emailed_at.is_(None), Notification.created_at > recent).order_by(Notification.created_at).limit(200)).all()
    db.commit()
    if not ids:
        return 0
    sent = 0
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        for notice_id in ids:
            # Locked and re-read, so two processes cannot both send it.
            row = db.execute(select(Notification, User.email).join(User, User.id == Notification.user_id).where(
                Notification.id == notice_id, Notification.emailed_at.is_(None), User.is_active)
                .with_for_update(of=Notification, skip_locked=True)).first()
            if row:
                notice, address = row
                mail = EmailMessage()
                mail["From"], mail["To"], mail["Subject"] = settings.smtp_from, address, f"SecureFDR: {notice.title}"
                mail.set_content(f"{notice.body}\n\nSign in to see it: {settings.cors_origins[0]}/notifications\n")
                smtp.send_message(mail)
                notice.emailed_at = datetime.now(UTC)
                sent += 1
            db.commit()
    return sent
