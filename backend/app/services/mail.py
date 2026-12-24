"""Outgoing email. Without a mail server, a development copy writes messages to the outbox folder instead."""
import smtplib
import ssl
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from email.message import EmailMessage

from app.core.config import REPO_ROOT, settings

OUTBOX = REPO_ROOT / "outbox"


def message(to: str, subject: str, text: str) -> EmailMessage:
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = settings.smtp_from, to, f"SecureFDR: {subject}"
    mail.set_content(text)
    return mail


@contextmanager
def server() -> Iterator[smtplib.SMTP]:
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        yield smtp


def deliver(mail: EmailMessage) -> None:
    if settings.smtp_host:
        with server() as smtp:
            smtp.send_message(mail)
    elif settings.app_env == "development":
        OUTBOX.mkdir(exist_ok=True)
        text = f"To: {mail['To']}\nSubject: {mail['Subject']}\n\n{mail.get_content()}"
        (OUTBOX / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{uuid.uuid4().hex[:6]}.txt").write_text(text, encoding="utf-8")
