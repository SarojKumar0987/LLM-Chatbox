from typing import cast

import strawberry
from fastapi import BackgroundTasks

from app.core.config import settings
from app.core.constants.rate_limits import (
    auth_rule,
    email_verification_rule,
    login_account_rule,
    login_rule,
    password_reset_account_rule,
    password_reset_rule,
    register_rule,
)
from app.graphql.context import GQLInfo
from app.graphql.extensions.rate_limit import limit_account, limited
from app.graphql.inputs.user_inputs import (
    ChangePasswordInput,
    ForgotPasswordInput,
    LoginInput,
    RefreshTokenInput,
    RegisterInput,
    ResetPasswordInput,
)
from app.graphql.permissions import authenticated
from app.graphql.types.common import OperationResult, convert
from app.graphql.types.user_types import (
    GoogleAuthPayloadType,
    TokenPairType,
    UserType,
)
from app.responses import messages as msg
from app.schemas.auth_schema import GoogleLoginRequest


def _client(info: GQLInfo) -> tuple[str | None, str | None]:
    connection = info.context.connection
    return connection.headers.get(
        "user-agent"
    ), connection.client.host if connection.client else None


def _send_verification(info: GQLInfo, email: str, token: str | None) -> None:
    if token:
        link = f"{settings.FRONTEND_URL}/verify-email?token={token}"
        cast("BackgroundTasks", info.context.background_tasks).add_task(
            info.context.infra.email.send_email_verification, email, link
        )


@strawberry.type
class AuthMutation:
    @strawberry.mutation(extensions=[limited(register_rule)])
    async def register(self, info: GQLInfo, input: RegisterInput) -> UserType:
        services = await info.context.services()
        user = await services.auth.register(input.to_pydantic())
        _send_verification(
            info, user.email, services.auth.email_verification_token(user)
        )
        return convert(UserType, user)

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Email a new verification link to the signed-in user",
    )
    async def request_email_verification(self, info: GQLInfo) -> OperationResult:
        user = await info.context.require_user()
        services = await info.context.services()
        token = services.auth.email_verification_token(user)
        if token is None:
            return OperationResult(success=True, message=msg.ALREADY_VERIFIED)
        await limit_account(info, email_verification_rule, user.email)
        _send_verification(info, user.email, token)
        return OperationResult(success=True, message=msg.VERIFICATION_SENT)

    @strawberry.mutation(
        extensions=[limited(auth_rule)],
        description="Confirm an email address with the token from the verification link",
    )
    async def verify_email(self, info: GQLInfo, token: str) -> OperationResult:
        services = await info.context.services()
        await services.auth.verify_email(token)
        return OperationResult(success=True, message=msg.EMAIL_VERIFIED)

    @strawberry.mutation(extensions=[limited(login_rule)])
    async def login(self, info: GQLInfo, input: LoginInput) -> TokenPairType:
        data = input.to_pydantic()
        await limit_account(info, login_account_rule, data.email)
        services = await info.context.services()
        return convert(
            TokenPairType,
            await services.auth.login(data.email, data.password, *_client(info)),
        )

    @strawberry.mutation(
        extensions=[limited(login_rule)],
        description="Sign in (or sign up) with a Google ID token from Google Identity "
        "Services. Returns this app's tokens; Google's token is verified and discarded.",
    )
    async def google_login(self, info: GQLInfo, id_token: str) -> GoogleAuthPayloadType:
        data = GoogleLoginRequest(id_token=id_token)
        services = await info.context.services()
        result = await services.google_auth.login(data, *_client(info))
        return GoogleAuthPayloadType(
            access_token=result.tokens.access_token,
            refresh_token=result.tokens.refresh_token,
            token_type=result.tokens.token_type,
            expires_in=result.tokens.expires_in,
            is_new_user=result.is_new_user,
            message=result.message,
            user=convert(UserType, result.user),
        )

    @strawberry.mutation(
        extensions=[limited(auth_rule)],
        description="A single-use nonce to pass to google.accounts.id.initialize; the ID "
        "token must then carry it (required when GOOGLE_REQUIRE_NONCE is on)",
    )
    async def google_nonce(self, info: GQLInfo) -> str:
        services = await info.context.services()
        return await services.google_auth.issue_nonce()

    @strawberry.mutation(
        extensions=[limited(auth_rule, signed_in=True)],
        description="Link a Google account to the signed-in account, so it can sign in "
        "with Google too",
    )
    async def link_google_account(self, info: GQLInfo, id_token: str) -> UserType:
        data = GoogleLoginRequest(id_token=id_token)
        user = await info.context.require_user()
        services = await info.context.services()
        linked = await services.google_auth.link(user, data, _client(info)[1])
        return convert(UserType, linked)

    @strawberry.mutation(
        extensions=[limited(auth_rule)],
        description="Exchange a refresh token for a new pair (each refresh token works once)",
    )
    async def refresh_token(
        self, info: GQLInfo, input: RefreshTokenInput
    ) -> TokenPairType:
        services = await info.context.services()
        return convert(
            TokenPairType,
            await services.auth.refresh(input.refresh_token, *_client(info)),
        )

    @strawberry.mutation(extensions=[limited(auth_rule)])
    async def logout(self, info: GQLInfo, input: RefreshTokenInput) -> OperationResult:
        services = await info.context.services()
        await services.auth.logout(input.refresh_token)
        return OperationResult(success=True, message=msg.LOGGED_OUT)

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Sign out every session of the current user",
    )
    async def logout_all(self, info: GQLInfo) -> OperationResult:
        user = await info.context.require_user()
        services = await info.context.services()
        await services.auth.logout_all(user)
        return OperationResult(success=True, message=msg.LOGGED_OUT_EVERYWHERE)

    @strawberry.mutation(
        extensions=[limited(password_reset_rule)],
        description="Always succeeds, so it never reveals which emails are registered",
    )
    async def forgot_password(
        self, info: GQLInfo, input: ForgotPasswordInput
    ) -> OperationResult:
        data = input.to_pydantic()
        await limit_account(info, password_reset_account_rule, data.email)
        services = await info.context.services()
        token = await services.auth.forgot_password(data.email)
        if token:
            reset_link = f"{settings.FRONTEND_URL}/reset-password?token={token}"
            cast("BackgroundTasks", info.context.background_tasks).add_task(
                info.context.infra.email.send_password_reset, data.email, reset_link
            )
        return OperationResult(success=True, message=msg.RESET_LINK_SENT)

    @strawberry.mutation(extensions=[limited(password_reset_rule)])
    async def reset_password(
        self, info: GQLInfo, input: ResetPasswordInput
    ) -> OperationResult:
        data = input.to_pydantic()
        services = await info.context.services()
        await services.auth.reset_password(data.token, data.new_password)
        return OperationResult(success=True, message=msg.PASSWORD_RESET)

    @strawberry.mutation(extensions=[authenticated()])
    async def change_password(
        self, info: GQLInfo, input: ChangePasswordInput
    ) -> OperationResult:
        data = input.to_pydantic()
        user = await info.context.require_user()
        services = await info.context.services()
        await services.auth.change_password(
            user, data.current_password, data.new_password
        )
        return OperationResult(success=True, message=msg.PASSWORD_CHANGED)
