"""EmailService with smtplib replaced by an in-memory recorder (no SMTP server)."""

import asyncio
import smtplib

import pytest

from app.core.config import settings
from app.services import email_service as email_module
from app.services.email_service import Email, EmailService


class FakeSMTP:
    instances: list["FakeSMTP"] = []
    fail_with: Exception | None = None

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.ssl = False
        self.tls = False
        self.login_as = None
        self.sent = []
        self.closed = False
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True
        return False

    def starttls(self, context=None):
        self.tls = True

    def login(self, username, password):
        self.login_as = (username, password)

    def send_message(self, msg):
        if FakeSMTP.fail_with is not None:
            raise FakeSMTP.fail_with
        self.sent.append(msg)


class FakeSMTPSSL(FakeSMTP):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ssl = True


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.instances = []
    FakeSMTP.fail_with = None
    monkeypatch.setattr(email_module.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(email_module.smtplib, "SMTP_SSL", FakeSMTPSSL)
    return FakeSMTP


def service(**overrides) -> EmailService:
    values = {
        "SMTP_HOST": "smtp.test",
        "SMTP_PORT": 2525,
        "SMTP_USE_SSL": False,
        "SMTP_USE_TLS": True,
        "SMTP_USERNAME": "mailer",
        "SMTP_PASSWORD": "secret",
        "EMAIL_FROM": "noreply@app.test",
        "EMAIL_DELIVERY": "background",
    }
    values.update(overrides)
    return EmailService(settings.model_copy(update=values))


EMAIL = Email(to="a@example.com", subject="Hi", text="Plain body", html="<p>Hi</p>")


async def test_send_without_smtp_host_is_skipped(smtp):
    mailer = service(SMTP_HOST="")
    assert mailer.enabled is False
    assert await mailer.send(EMAIL) is False
    assert await mailer.send_or_raise(EMAIL) is False
    assert smtp.instances == []


async def test_send_over_starttls_with_login(smtp):
    assert await service().send(EMAIL) is True
    (conn,) = smtp.instances
    assert (conn.host, conn.port, conn.timeout) == ("smtp.test", 2525, 15)
    assert conn.tls and not conn.ssl and conn.closed
    assert conn.login_as == ("mailer", "secret")
    (msg,) = conn.sent
    assert msg["From"] == "noreply@app.test" and msg["To"] == "a@example.com"
    assert msg["Subject"] == "Hi"
    assert msg.is_multipart()
    parts = {p.get_content_type(): p.get_content() for p in msg.iter_parts()}
    assert parts["text/plain"].strip() == "Plain body"
    assert parts["text/html"].strip() == "<p>Hi</p>"


async def test_send_over_ssl_without_login_or_html(smtp):
    mailer = service(SMTP_USE_SSL=True, SMTP_USERNAME="")
    assert await mailer.send(Email("b@example.com", "Plain", "Only text")) is True
    (conn,) = smtp.instances
    assert conn.ssl and not conn.tls and conn.context is not None
    assert conn.login_as is None
    (msg,) = conn.sent
    assert not msg.is_multipart() and msg.get_content().strip() == "Only text"


async def test_plain_smtp_without_tls(smtp):
    assert await service(SMTP_USE_TLS=False).send(EMAIL) is True
    assert not smtp.instances[0].tls


@pytest.mark.parametrize(
    "error", [smtplib.SMTPServerDisconnected("gone"), ConnectionRefusedError()]
)
async def test_send_failures_return_false(smtp, error):
    smtp.fail_with = error
    assert await service().send(EMAIL) is False


async def test_send_or_raise_propagates_failures(smtp):
    mailer = service()
    assert await mailer.send_or_raise(EMAIL) is True
    smtp.fail_with = smtplib.SMTPServerDisconnected("gone")
    with pytest.raises(smtplib.SMTPServerDisconnected):
        await mailer.send_or_raise(EMAIL)


async def test_send_later_in_process(smtp):
    service().send_later(EMAIL)
    pending = list(email_module._background)
    assert pending
    await asyncio.gather(*pending)
    assert len(smtp.instances[0].sent) == 1
    assert not email_module._background


def test_send_later_through_celery(monkeypatch, smtp):
    from app.tasks.email_tasks import send_email

    queued = []
    monkeypatch.setattr(send_email, "delay", lambda *args: queued.append(args))
    service(EMAIL_DELIVERY="celery").send_later(EMAIL, idempotency_key="k1")
    assert queued == [("a@example.com", "Hi", "Plain body", "<p>Hi</p>", "k1")]
    assert smtp.instances == []


async def test_password_reset_email_escapes_the_link(smtp):
    link = 'https://app.test/reset?t=a&b="x"'
    assert await service().send_password_reset("c@example.com", link) is True
    (msg,) = smtp.instances[0].sent
    assert msg["To"] == "c@example.com"
    assert msg["Subject"] == f"Reset your {settings.APP_NAME} password"
    parts = {p.get_content_type(): p.get_content() for p in msg.iter_parts()}
    assert link in parts["text/plain"]
    assert str(settings.PASSWORD_RESET_EXPIRE_MINUTES) in parts["text/plain"]
    assert "a&amp;b=&quot;x&quot;" in parts["text/html"]


async def test_verification_email(smtp):
    link = "https://app.test/verify?t=abc"
    assert await service().send_email_verification("d@example.com", link) is True
    (msg,) = smtp.instances[0].sent
    assert msg["Subject"] == f"Verify your {settings.APP_NAME} email"
    parts = {p.get_content_type(): p.get_content() for p in msg.iter_parts()}
    assert link in parts["text/plain"] and link in parts["text/html"]
    assert f"{settings.EMAIL_VERIFY_EXPIRE_HOURS} hours" in parts["text/plain"]
