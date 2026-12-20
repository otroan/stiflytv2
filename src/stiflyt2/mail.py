"""E-mail, by the one way the server has: the SMTP server in the settings (`smtp_*`), from `alert_from`.

Used by the alerts to whoever looks after the server (`health`) and by the morning e-mail to people
(`digest`).
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from stiflyt2.config import settings


def can() -> bool:
    """Whether e-mail can be sent from here at all."""
    return bool(settings.smtp_host)


def send(to: str, subject: str, text: str, *, reply_to: str | None = None) -> None:
    """Send a plain text e-mail. Raises when it cannot be sent (no SMTP server set, or the server refuses)."""
    if not can():
        raise RuntimeError("no SMTP server is set up (STIFLYT2_SMTP_HOST)")
    mail = EmailMessage()
    mail["Subject"], mail["From"], mail["To"] = subject, settings.alert_from or settings.smtp_user, to
    if reply_to:
        mail["Reply-To"] = reply_to
    mail.set_content(text)
    with (smtplib.SMTP_SSL if settings.smtp_port == 465 else smtplib.SMTP)(settings.smtp_host, settings.smtp_port,
                                                                            timeout=30) as smtp:
        if settings.smtp_port != 465:
            smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(mail)
