import asyncio
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from html import escape as html_escape

from app.core.config import Settings, settings
from app.core.logger import get_logger

logger = get_logger(__name__)
_background: set[asyncio.Task] = set()


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str | None = None


class EmailService:
    def __init__(self, config: Settings = settings):
        self.config = config

    @property
    def enabled(self) -> bool:
        return bool(self.config.SMTP_HOST)

    async def send(self, email: Email) -> bool:
        if not self.enabled:
            logger.warning("email_not_sent_no_smtp")
            return False
        try:
            await asyncio.to_thread(self._send_sync, self._build(email))
        except smtplib.SMTPException, OSError:
            logger.exception("email_send_failed", extra={"subject": email.subject})
            return False
        logger.info("email_sent", extra={"subject": email.subject})
        return True

    async def send_or_raise(self, email: Email) -> bool:
        if not self.enabled:
            return await self.send(email)
        await asyncio.to_thread(self._send_sync, self._build(email))
        logger.info("email_sent", extra={"subject": email.subject})
        return True

    def send_later(self, email: Email, idempotency_key: str | None = None) -> None:
        """Sends without making the caller wait: through the Celery worker (retried, sent
        once per idempotency_key) or as a task in this process (EMAIL_DELIVERY)."""
        if self.config.EMAIL_DELIVERY == "celery":
            from app.tasks.email_tasks import send_email

            send_email.delay(
                email.to, email.subject, email.text, email.html, idempotency_key
            )
            return
        task = asyncio.create_task(self.send(email))
        _background.add(task)
        task.add_done_callback(_background.discard)

    async def send_password_reset(self, to: str, reset_link: str) -> bool:
        minutes = self.config.PASSWORD_RESET_EXPIRE_MINUTES
        text = (
            "We received a request to reset your password.\n\n"
            f"Open this link to choose a new one (it expires in {minutes} minutes):\n"
            f"{reset_link}\n\n"
            "If you didn't ask for this, you can ignore this email."
        )
        html = (
            "<p>We received a request to reset your password.</p>"
            f'<p><a href="{html_escape(reset_link)}">Choose a new password</a> '
            f"(the link expires in {minutes} minutes).</p>"
            "<p>If you didn't ask for this, you can ignore this email.</p>"
        )
        return await self.send(
            Email(
                to=to,
                subject=f"Reset your {self.config.APP_NAME} password",
                text=text,
                html=html,
            )
        )

    async def send_email_verification(self, to: str, link: str) -> bool:
        hours = self.config.EMAIL_VERIFY_EXPIRE_HOURS
        text = (
            f"Please confirm your email address for {self.config.APP_NAME}.\n\n"
            f"Open this link (it expires in {hours} hours):\n{link}\n\n"
            "If you didn't create an account, you can ignore this email."
        )
        html = (
            f"<p>Please confirm your email address for {html_escape(self.config.APP_NAME)}.</p>"
            f'<p><a href="{html_escape(link)}">Verify my email</a> '
            f"(the link expires in {hours} hours).</p>"
            "<p>If you didn't create an account, you can ignore this email.</p>"
        )
        return await self.send(
            Email(
                to=to,
                subject=f"Verify your {self.config.APP_NAME} email",
                text=text,
                html=html,
            )
        )

    def _build(self, email: Email) -> EmailMessage:
        msg = EmailMessage()
        msg["From"] = self.config.EMAIL_FROM
        msg["To"] = email.to
        msg["Subject"] = email.subject
        msg.set_content(email.text)
        if email.html:
            msg.add_alternative(email.html, subtype="html")
        return msg

    def _send_sync(self, msg: EmailMessage) -> None:
        cfg = self.config
        context = ssl.create_default_context()
        smtp: smtplib.SMTP
        if cfg.SMTP_USE_SSL:
            smtp = smtplib.SMTP_SSL(
                cfg.SMTP_HOST, cfg.SMTP_PORT, timeout=15, context=context
            )
        else:
            smtp = smtplib.SMTP(cfg.SMTP_HOST, cfg.SMTP_PORT, timeout=15)
        with smtp:
            if cfg.SMTP_USE_TLS and not cfg.SMTP_USE_SSL:
                smtp.starttls(context=context)
            if cfg.SMTP_USERNAME:
                smtp.login(cfg.SMTP_USERNAME, cfg.SMTP_PASSWORD)
            smtp.send_message(msg)
