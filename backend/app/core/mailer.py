"""Optional SMTP mail. No provider is bundled: set SMTP_* to use any SMTP server (for example a Gmail app password).
Without SMTP, send_mail() returns False and callers fall back to DEMO_MODE behaviour (the code is returned in the API response)."""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from .config import settings

log = logging.getLogger("nexaretail.mail")


def send_mail(to: str, subject: str, body: str) -> bool:
    if not settings.smtp_host:
        log.warning("SMTP not configured; email to %s not sent (subject: %s)", to, subject)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_from or settings.smtp_user, to, subject
    msg.set_content(body)
    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, 465, context=ssl.create_default_context(), timeout=15) as s:
                if settings.smtp_user:
                    s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
                if settings.smtp_tls:
                    s.starttls(context=ssl.create_default_context())
                if settings.smtp_user:
                    s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
        return True
    except Exception as e:  # never break signup because mail failed; the user can resend
        log.error("SMTP send failed: %s", type(e).__name__)
        return False
