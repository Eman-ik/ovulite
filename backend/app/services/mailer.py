"""Email, where the deployment has an email service (SRS FR1.10, FR1.24, CI-9; DEC-153).

Used only for a password-reset link and for confirming a sign-up's address. Configured by OVULITE_SMTP_HOST, OVULITE_SMTP_FROM and
OVULITE_APP_URL (and OVULITE_SMTP_PORT, OVULITE_SMTP_USER, OVULITE_SMTP_PASSWORD); with none of them nothing is sent and no screen
offers it. The connection is encrypted (TLS); a message's link is never logged (SEC-15).
"""
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 15


class NotSent(Exception):
    """The message could not be handed to the email service."""


def configured() -> bool:
    return all(os.getenv(name, "").strip() for name in ("OVULITE_SMTP_HOST", "OVULITE_SMTP_FROM", "OVULITE_APP_URL"))


def link(path: str) -> str:
    return os.environ["OVULITE_APP_URL"].rstrip("/") + path


def send(to: str, subject: str, text: str) -> None:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = os.environ["OVULITE_SMTP_FROM"], to, subject
    message.set_content(text)
    host, port = os.environ["OVULITE_SMTP_HOST"], int(os.getenv("OVULITE_SMTP_PORT", "587"))
    user = os.getenv("OVULITE_SMTP_USER", "").strip()
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS)
        with server:
            if port != 465:
                server.starttls(context=ssl.create_default_context())
            if user:
                server.login(user, os.getenv("OVULITE_SMTP_PASSWORD", ""))
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        logger.error("An email could not be sent (%s)", type(error).__name__)
        raise NotSent from error
