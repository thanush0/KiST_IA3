"""Outgoing email for claim invitations and email verification.

Backends (MAIL_BACKEND):
  console  development only. Logs a *masked* link; the full message goes to a
           git-ignored local outbox directory so the flow can be clicked through.
  smtp     real delivery, configured purely through environment variables.
  memory   tests only; keeps messages in a list.

`send` never raises: a delivery problem returns False so the caller can record
it and the issuer can re-send. Secrets (tokens, SMTP password) are never logged.
"""

import logging
import re
import smtplib
import ssl
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from .config import Settings, get_settings

log = logging.getLogger("proofpass.mail")

_FRAGMENT_TOKEN = re.compile(r"(#t=)([A-Za-z0-9_-]{4})[A-Za-z0-9_-]*")


@dataclass(frozen=True)
class Message:
    to: str
    subject: str
    body: str


class MailConfigError(Exception):
    pass


def mask_links(text: str) -> str:
    """Keeps the first 4 token characters (of 43) so log lines can be correlated."""
    return _FRAGMENT_TOKEN.sub(r"\1\2…", text)


def mask_email(address: str) -> str:
    local, _, domain = address.partition("@")
    return f"{local[:1]}***@{domain}" if domain else "***"


class Mailer(Protocol):
    def send(self, message: Message) -> bool: ...


class ConsoleMailer:
    def __init__(self, settings: Settings) -> None:
        self._outbox: Path = settings.dev_outbox_dir

    def send(self, message: Message) -> bool:
        log.info(
            "MAIL (console backend) to=%s subject=%r\n%s",
            mask_email(message.to),
            message.subject,
            mask_links(message.body),
        )
        try:
            self._outbox.mkdir(mode=0o700, exist_ok=True)
            path = self._outbox / f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.txt"
            path.write_text(
                f"To: {message.to}\nSubject: {message.subject}\n\n{message.body}\n",
                encoding="utf-8",
            )
            path.chmod(0o600)
            log.info("Full development message written to %s", path)
        except OSError as exc:
            log.warning("Could not write the development outbox (%s)", type(exc).__name__)
        return True


@dataclass
class MemoryMailer:
    sent: list[Message] = field(default_factory=list)
    fail: bool = False

    def send(self, message: Message) -> bool:
        if self.fail:
            return False
        self.sent.append(message)
        return True

    def to(self, address: str) -> list[Message]:
        return [m for m in self.sent if m.to == address]


class SmtpMailer:
    def __init__(self, settings: Settings) -> None:
        if not settings.smtp_host or not settings.mail_from:
            raise MailConfigError("SMTP_HOST and MAIL_FROM must be set")
        if not 0 < settings.smtp_port < 65536:
            raise MailConfigError("SMTP_PORT is invalid")
        if bool(settings.smtp_username) != bool(settings.smtp_password.get_secret_value()):
            raise MailConfigError("SMTP_USERNAME and SMTP_PASSWORD must be set together")
        self._s = settings

    def send(self, message: Message) -> bool:
        s = self._s
        try:
            mail = EmailMessage()  # rejects CR/LF in headers, preventing header injection
            mail["From"] = s.mail_from
            mail["To"] = message.to
            mail["Subject"] = message.subject
            mail.set_content(message.body)
            context = ssl.create_default_context()
            if s.smtp_ssl:
                server: smtplib.SMTP = smtplib.SMTP_SSL(
                    s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=context
                )
            else:
                server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
            with server:
                if s.smtp_starttls and not s.smtp_ssl:
                    server.starttls(context=context)
                if s.smtp_username:
                    server.login(s.smtp_username, s.smtp_password.get_secret_value())
                server.send_message(mail)
            return True
        except (smtplib.SMTPException, OSError, ValueError) as exc:
            # Only the error class: messages can echo addresses or credentials.
            log.error("SMTP delivery failed (%s)", type(exc).__name__)
            return False


class UnavailableMailer:
    """Stands in for a misconfigured backend so the app still starts."""

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def send(self, message: Message) -> bool:
        log.error("Email is not configured (%s); message not sent", self.reason)
        return False


@lru_cache
def get_mailer() -> Mailer:
    settings = get_settings()
    if settings.mail_backend == "memory":
        return MemoryMailer()
    if settings.mail_backend == "smtp":
        try:
            return SmtpMailer(settings)
        except MailConfigError as exc:
            log.error("MAIL_BACKEND=smtp but %s", exc)
            return UnavailableMailer(str(exc))
    return ConsoleMailer(settings)


def send(message: Message) -> bool:
    return get_mailer().send(message)


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _when(moment: datetime) -> str:
    return moment.strftime("%d %B %Y, %H:%M UTC")


def invitation_message(*, to: str, college_name: str, link: str, expires_at: datetime) -> Message:
    college = _one_line(college_name)
    return Message(
        to=to,
        subject=f"{college} has issued you a credential",
        body=(
            f"{college} has issued a credential for you on ProofPass.\n\n"
            "A credential lets you prove a fact (for example, that you are a student) "
            "to a merchant without handing over the credential itself.\n\n"
            "To add it to your wallet:\n"
            "  1. Open the link below.\n"
            "  2. Register or log in with THIS email address, and verify the address.\n"
            "  3. Choose \"Claim credential\".\n\n"
            f"{link}\n\n"
            f"This link works once and expires on {_when(expires_at)}.\n"
            "Anyone with the link could try to claim it, so do not forward it. "
            "If you did not expect this email, you can ignore it.\n"
        ),
    )


def verification_message(*, to: str, name: str, link: str, expires_at: datetime) -> Message:
    return Message(
        to=to,
        subject="Verify your ProofPass email address",
        body=(
            f"Hello {_one_line(name)},\n\n"
            "Confirm that this is your email address by opening the link below:\n\n"
            f"{link}\n\n"
            f"The link works once and expires on {_when(expires_at)}.\n"
            "If you did not create a ProofPass account, ignore this email.\n"
        ),
    )
