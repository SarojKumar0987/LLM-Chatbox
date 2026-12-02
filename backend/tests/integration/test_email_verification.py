"""Email verification: link sent on registration and on request, verifyEmail, and the
cases a link must not work for."""

from app.core.config import settings
from app.core.security import create_access_token, create_email_verification_token
from app.services.email_service import EmailService
from tests.integration.conftest import gql, register_and_login
from tests.integration.helpers import user_by_email

ME = "{ me { isVerified } }"
VERIFY = "mutation($t: String!) { verifyEmail(token: $t) { success message } }"
REQUEST = "mutation { requestEmailVerification { success message } }"


def capture_links(monkeypatch) -> list[tuple[str, str]]:
    sent: list[tuple[str, str]] = []

    async def fake_send(self, to: str, link: str) -> bool:
        sent.append((to, link))
        return True

    monkeypatch.setattr(EmailService, "send_email_verification", fake_send)
    return sent


async def test_register_sends_link_and_verify_marks_account(client, monkeypatch):
    sent = capture_links(monkeypatch)
    headers = await register_and_login(client)
    assert sent and sent[0][0] == "user@example.com"
    assert sent[0][1].startswith(f"{settings.FRONTEND_URL}/verify-email?token=")
    assert (await gql(client, ME, headers=headers)).ok()["me"]["isVerified"] is False

    token = sent[0][1].split("token=", 1)[1]
    assert (await gql(client, VERIFY, {"t": token})).ok()["verifyEmail"]["success"]
    assert (await gql(client, ME, headers=headers)).ok()["me"]["isVerified"] is True
    assert (await gql(client, VERIFY, {"t": token})).ok()["verifyEmail"]["success"]
    result = (await gql(client, REQUEST, headers=headers)).ok()
    assert (
        result["requestEmailVerification"]["message"]
        == "Your email is already verified"
    )


async def test_links_that_must_not_work(client, ctx, monkeypatch):
    capture_links(monkeypatch)
    await register_and_login(client)
    async with ctx.session_factory() as session:
        user = await user_by_email(session, "user@example.com")
    for token in (
        "not-a-token",
        create_access_token(user.id)[0],
        create_email_verification_token(user.id, "old@example.com")[0],
    ):
        result = await gql(client, VERIFY, {"t": token})
        assert result.code == "BAD_REQUEST", result.response.text


async def test_request_is_rate_limited_per_account(client, monkeypatch, shared_limiter):
    sent = capture_links(monkeypatch)
    monkeypatch.setattr(settings, "RATE_LIMIT_PASSWORD_RESET_PER_HOUR", 2)
    headers = await register_and_login(client)
    for _ in range(2):
        assert (await gql(client, REQUEST, headers=headers)).ok()
    assert (await gql(client, REQUEST, headers=headers)).code == "RATE_LIMITED"
    assert len(sent) == 3
    assert (await gql(client, REQUEST)).code == "UNAUTHENTICATED"
