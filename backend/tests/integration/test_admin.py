"""Phase 8 administration: Super Admin authorization, privilege escalation, the last
Super Admin, sessions, LLM providers and models, plans and subscriptions, refunds,
invoices, the dashboard, notifications, and audit / API logs."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from app.models import AuditLog, Notification, Payment, Refund, Role, User
from app.repositories.misc_repository import AuditLogRepository
from app.responses.exceptions import ConflictException
from app.schemas.user_schema import AdminUserUpdate
from app.services.misc_service import AuditService
from tests.integration.conftest import gql, register_and_login
from tests.integration.helpers import (
    make_admin,
    make_super_admin,
    services,
    subscribe,
    user_by_email,
)

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"


async def user_id(ctx, email: str) -> str:
    async with ctx.session_factory() as session:
        return str((await user_by_email(session, email)).id)


async def role_ids(client, headers) -> dict[str, str]:
    data = (await gql(client, "{ roles { id name } }", headers=headers)).ok()
    return {r["name"]: r["id"] for r in data["roles"]}


UPDATE_USER = """mutation($id: UUID!, $i: UpdateUserInput!) {
  updateUser(id: $id, input: $i) { id isActive isVerified role { name } } }"""
ASSIGN_ROLE = """mutation($id: UUID!, $r: String!) {
  assignRole(userId: $id, role: $r) { id role { name } } }"""


async def test_admin_operations_need_permissions(client, ctx):
    user = await register_and_login(client)
    admin = await make_admin(client, ctx)
    root = await make_super_admin(client, ctx)
    support = await make_admin(client, ctx, "support@example.com", role="support")

    anonymous = await gql(client, "{ adminDashboard { users { total } } }")
    assert anonymous.code == "UNAUTHENTICATED"
    support_reads = {"{ adminSubscriptions { total } }", "{ adminInvoices { total } }"}
    for query in (
        "{ adminDashboard { users { total } } }",
        "{ auditLogs { total } }",
        "{ apiLogs { total } }",
        "{ adminNotifications { total } }",
        "{ adminLlmModels { id } }",
        "{ llmProviders { id } }",
        *sorted(support_reads),
    ):
        assert (await gql(client, query, headers=user)).code == "FORBIDDEN", query
        for_support = await gql(client, query, headers=support)
        if query in support_reads:
            for_support.ok()
        else:
            assert for_support.code == "FORBIDDEN", query
        (await gql(client, query, headers=root)).ok()

    (await gql(client, "{ adminDashboard { users { total } } }", headers=admin)).ok()
    (await gql(client, "{ adminLlmModels { id } }", headers=admin)).ok()
    assert (await gql(client, "{ llmProviders { id } }", headers=admin)).code == (
        "FORBIDDEN"
    )
    created = await gql(
        client,
        'mutation { createRole(input: {name: "auditor", permissions: ["logs:read"]}) { id } }',
        headers=admin,
    )
    assert created.code == "FORBIDDEN"
    assert created.errors[0]["message"] == "Only a Super Admin can do this"


async def test_privilege_escalation_is_blocked(client, ctx):
    await register_and_login(client)
    target = await user_id(ctx, EMAIL)
    admin = await make_admin(client, ctx)
    root = await make_super_admin(client, ctx)
    root_id = await user_id(ctx, "root@example.com")

    assert (
        await gql(client, ASSIGN_ROLE, {"id": target, "r": "super_admin"}, admin)
    ).code == "FORBIDDEN"
    created = await gql(
        client,
        """mutation { createUser(input: {email: "x@example.com", password: "password123",
        role: "super_admin"}) { id } }""",
        headers=admin,
    )
    assert created.code == "FORBIDDEN"
    assert (
        await gql(client, UPDATE_USER, {"id": root_id, "i": {"isActive": False}}, admin)
    ).code == "FORBIDDEN"
    assert (
        await gql(
            client,
            "mutation($id: UUID!) { revokeUserSessions(userId: $id) { id } }",
            {"id": root_id},
            admin,
        )
    ).code == "FORBIDDEN"

    (
        await gql(
            client,
            """mutation { createRole(input: {name: "user_manager",
            permissions: ["users:read", "users:write"]}) { id } }""",
            headers=root,
        )
    ).ok()
    manager = await make_admin(client, ctx, "manager@example.com", role="user_manager")
    escalated = await gql(client, ASSIGN_ROLE, {"id": target, "r": "admin"}, manager)
    assert escalated.code == "FORBIDDEN" and "missing" in str(escalated.errors[0])
    (await gql(client, ASSIGN_ROLE, {"id": target, "r": "user_manager"}, manager)).ok()
    manager_id = await user_id(ctx, "manager@example.com")
    own = await gql(client, ASSIGN_ROLE, {"id": manager_id, "r": "user"}, manager)
    assert own.code == "BAD_REQUEST"

    promoted = (
        await gql(client, ASSIGN_ROLE, {"id": target, "r": "super_admin"}, root)
    ).ok()
    assert promoted["assignRole"]["role"]["name"] == "super_admin"


async def test_last_super_admin_is_protected(client, ctx):
    root = await make_super_admin(client, ctx)
    second = await make_super_admin(client, ctx, "second@example.com")
    root_id = await user_id(ctx, "root@example.com")
    second_id = await user_id(ctx, "second@example.com")
    assert (
        await gql(client, UPDATE_USER, {"id": root_id, "i": {"role": "user"}}, root)
    ).code == "BAD_REQUEST"

    results = await asyncio.gather(
        gql(client, UPDATE_USER, {"id": second_id, "i": {"isActive": False}}, root),
        gql(client, UPDATE_USER, {"id": root_id, "i": {"isActive": False}}, second),
    )
    assert sum(not r.errors for r in results) == 1
    assert {r.code for r in results if r.errors} <= {"CONFLICT", "UNAUTHENTICATED"}
    async with ctx.session_factory() as session:
        active = await session.scalar(
            select(func.count())
            .select_from(User)
            .join(Role)
            .where(Role.name == "super_admin", User.is_active)
        )
    assert active == 1

    async with ctx.session_factory() as session:
        container = services(session, ctx)
        users = (
            (
                await session.execute(
                    select(User).join(Role).where(Role.name == "super_admin")
                )
            )
            .scalars()
            .all()
        )
        actor = next(u for u in users if not u.is_active)
        last = next(u for u in users if u.is_active)
        with pytest.raises(ConflictException):
            await container.users.admin_update(
                actor, last.id, AdminUserUpdate(is_active=False)
            )
        with pytest.raises(ConflictException):
            await container.users.admin_update(
                actor, last.id, AdminUserUpdate(role="admin")
            )


async def test_sessions_roles_and_verification(client, ctx):
    user = await register_and_login(client)
    target = await user_id(ctx, EMAIL)
    admin = await make_admin(client, ctx)

    verified = (
        await gql(client, UPDATE_USER, {"id": target, "i": {"isVerified": True}}, admin)
    ).ok()["updateUser"]
    assert verified["isVerified"] is True
    (await gql(client, ASSIGN_ROLE, {"id": target, "r": "support"}, admin)).ok()
    removed = (
        await gql(
            client,
            "mutation($id: UUID!) { removeUserRole(userId: $id) { role { name } } }",
            {"id": target},
            admin,
        )
    ).ok()
    assert removed["removeUserRole"]["role"]["name"] == settings.DEFAULT_USER_ROLE

    (
        await gql(
            client,
            "mutation($id: UUID!) { revokeUserSessions(userId: $id) { id } }",
            {"id": target},
            admin,
        )
    ).ok()
    refreshed = await gql(
        client,
        "mutation($t: String!) { refreshToken(input: {refreshToken: $t}) { accessToken } }",
        {"t": user["_refresh"]},
    )
    assert refreshed.errors

    logs = (
        await gql(
            client,
            """query($f: AuditLogFilter) { auditLogs(filter: $f) { total items {
            action entityType entityId requestId newValues actor { email } } } }""",
            {"f": {"entityId": target}},
            admin,
        )
    ).ok()["auditLogs"]
    actions = [i["action"] for i in logs["items"]]
    assert {"verify", "change_role", "revoke_sessions"} <= set(actions)
    assert all(
        i["requestId"] and i["actor"]["email"] == "admin@example.com"
        for i in logs["items"]
    )
    revoke = next(i for i in logs["items"] if i["action"] == "revoke_sessions")
    assert revoke["newValues"]["revoked"] >= 1


MODEL_FIELDS = (
    "id name provider isDefault isActive inputPricePerMillion maxOutputTokens settings"
)


async def test_llm_provider_and_model_admin(client, ctx):
    root = await make_super_admin(client, ctx)
    admin = await make_admin(client, ctx)

    providers = (
        await gql(
            client, "{ llmProviders { name configured modelCount } }", headers=root
        )
    ).ok()
    by_name = {p["name"]: p for p in providers["llmProviders"]}
    assert by_name["anthropic"]["modelCount"] >= 1
    fields = (
        await gql(
            client, '{ __type(name: "LLMProvider") { fields { name } } }', headers=root
        )
    ).ok()["__type"]["fields"]
    assert not [
        f for f in fields if "key" in f["name"].lower() or "secret" in f["name"].lower()
    ]

    created = (
        await gql(
            client,
            """mutation { createLlmProvider(input: {name: "mistral", displayName: "Mistral"})
            { id name configured modelCount } }""",
            headers=root,
        )
    ).ok()["createLlmProvider"]
    assert created["configured"] is False and created["modelCount"] == 0
    assert (
        await gql(
            client,
            'mutation { createLlmProvider(input: {name: "mistral", displayName: "X"}) { id } }',
            headers=root,
        )
    ).code == "CONFLICT"
    assert (
        await gql(
            client,
            'mutation { createLlmProvider(input: {name: "Bad Name", displayName: "X"}) { id } }',
            headers=root,
        )
    ).code == "VALIDATION_ERROR"

    create_model = f"""mutation($i: CreateLLMModelInput!) {{
      createLlmModel(input: $i) {{ {MODEL_FIELDS} }} }}"""
    leaked = await gql(
        client,
        create_model,
        {
            "i": {
                "providerId": created["id"],
                "name": "m1",
                "displayName": "M1",
                "settings": {"api_key": "sk-123"},
            }
        },
        admin,
    )
    assert leaked.code == "VALIDATION_ERROR"
    model = (
        await gql(
            client,
            create_model,
            {
                "i": {
                    "providerId": created["id"],
                    "name": "mistral-large",
                    "displayName": "Large",
                    "inputPricePerMillion": "2.5",
                    "maxOutputTokens": 8192,
                    "settings": {"effort": "low"},
                }
            },
            admin,
        )
    ).ok()["createLlmModel"]
    assert (
        model["provider"] == "mistral" and model["inputPricePerMillion"] == "2.500000"
    )

    updated = (
        await gql(
            client,
            f"""mutation($id: UUID!) {{ updateLlmModel(id: $id,
            input: {{outputPricePerMillion: "10", maxOutputTokens: 4096}}) {{ {MODEL_FIELDS} outputPricePerMillion }} }}""",
            {"id": model["id"]},
            admin,
        )
    ).ok()["updateLlmModel"]
    assert (
        updated["maxOutputTokens"] == 4096
        and updated["outputPricePerMillion"] == "10.000000"
    )

    default = (
        await gql(
            client,
            "mutation($id: UUID!) { setDefaultLlmModel(id: $id) { isDefault } }",
            {"id": model["id"]},
            admin,
        )
    ).ok()
    assert default["setDefaultLlmModel"]["isDefault"] is True
    models = (
        await gql(client, "{ adminLlmModels { id isDefault } }", headers=admin)
    ).ok()
    assert [m["id"] for m in models["adminLlmModels"] if m["isDefault"]] == [
        model["id"]
    ]
    public = (await gql(client, "{ models { id isDefault } }", headers=admin)).ok()[
        "models"
    ]
    assert [m["id"] for m in public if m["isDefault"]] == [model["id"]]

    deactivate = await gql(
        client,
        "mutation($id: UUID!) { updateLlmModel(id: $id, input: {isActive: false}) { id } }",
        {"id": model["id"]},
        admin,
    )
    assert deactivate.code == "BAD_REQUEST"
    assert (
        await gql(
            client,
            "mutation($id: UUID!) { updateLlmProvider(id: $id, input: {isActive: false}) { id } }",
            {"id": created["id"]},
            root,
        )
    ).code == "BAD_REQUEST"
    assert (
        await gql(
            client,
            "mutation($id: UUID!) { deleteLlmProvider(id: $id) { success } }",
            {"id": created["id"]},
            root,
        )
    ).code == "CONFLICT"

    old_default = next(m for m in models["adminLlmModels"] if not m["isDefault"])
    async with ctx.session_factory() as session:
        seeded = await session.scalar(
            text("SELECT id FROM llm_models WHERE name = 'claude-opus-5-5'")
        )
    (
        await gql(
            client,
            "mutation($id: UUID!) { setDefaultLlmModel(id: $id) { isDefault } }",
            {"id": str(seeded or old_default["id"])},
            admin,
        )
    ).ok()
    (
        await gql(
            client,
            "mutation($id: UUID!) { deleteLlmModel(id: $id) { success } }",
            {"id": model["id"]},
            admin,
        )
    ).ok()
    (
        await gql(
            client,
            "mutation($id: UUID!) { deleteLlmProvider(id: $id) { success } }",
            {"id": created["id"]},
            root,
        )
    ).ok()

    async with ctx.session_factory() as session:
        actions = (
            await session.execute(
                select(AuditLog.action, AuditLog.entity_type).where(
                    AuditLog.entity_type.in_(["llm_model", "llm_provider"])
                )
            )
        ).all()
    assert ("set_default", "llm_model") in actions and (
        "delete",
        "llm_provider",
    ) in actions


async def test_used_model_cannot_be_deleted(client, ctx):
    from tests.integration.helpers import new_conversation, send_chat

    await register_and_login(client)
    admin = await make_admin(client, ctx)
    conversation = await new_conversation(ctx, EMAIL)
    await send_chat(ctx, EMAIL, conversation)
    async with ctx.session_factory() as session:
        used = await session.scalar(
            text("SELECT model_id FROM messages WHERE model_id IS NOT NULL LIMIT 1")
        )
        await session.execute(text("UPDATE llm_models SET is_default = false"))
        await session.commit()
    result = await gql(
        client,
        "mutation($id: UUID!) { deleteLlmModel(id: $id) { success } }",
        {"id": str(used)},
        admin,
    )
    assert result.code == "CONFLICT"


SUBSCRIPTION_FIELDS = (
    "id status currentPeriodEnd endReason plan { code } user { email }"
)


async def test_plans_and_subscription_admin(client, ctx):
    user = await register_and_login(client)
    admin = await make_admin(client, ctx)
    sub = await subscribe(ctx, EMAIL, "monthly")
    target = await user_id(ctx, EMAIL)
    plans = {
        p["code"]: p["id"]
        for p in (await gql(client, "{ adminPlans { id code } }", headers=admin)).ok()[
            "adminPlans"
        ]
    }
    delete = "mutation($id: UUID!) { deletePlan(id: $id) { success } }"
    assert (
        await gql(client, delete, {"id": plans["monthly"]}, admin)
    ).code == "CONFLICT"
    assert (
        await gql(client, delete, {"id": plans["free"]}, admin)
    ).code == "BAD_REQUEST"
    temp = (
        await gql(
            client,
            'mutation { createPlan(input: {code: "temp", name: "Temp", price: "99"}) { id } }',
            headers=admin,
        )
    ).ok()["createPlan"]["id"]
    (await gql(client, delete, {"id": temp}, admin)).ok()

    listing = (
        await gql(
            client,
            f"""query($f: AdminSubscriptionFilter) {{ adminSubscriptions(filter: $f)
            {{ total items {{ {SUBSCRIPTION_FIELDS} }} }} }}""",
            {"f": {"userId": target}},
            admin,
        )
    ).ok()["adminSubscriptions"]
    assert listing["total"] >= 2
    assert {i["user"]["email"] for i in listing["items"]} == {EMAIL}
    paid = (
        await gql(
            client,
            f"""query($f: AdminSubscriptionFilter) {{ adminSubscriptions(filter: $f)
            {{ total items {{ {SUBSCRIPTION_FIELDS} }} }} }}""",
            {"f": {"paidOnly": True, "status": "ACTIVE", "planCode": "monthly"}},
            admin,
        )
    ).ok()["adminSubscriptions"]
    assert [i["id"] for i in paid["items"]] == [str(sub.id)]

    short = await gql(
        client,
        'mutation($u: UUID!) { adminExtendSubscription(userId: $u, days: 5, reason: "x") { id } }',
        {"u": target},
        admin,
    )
    assert short.code == "VALIDATION_ERROR"
    extended = (
        await gql(
            client,
            f"""mutation($u: UUID!) {{ adminExtendSubscription(userId: $u, days: 5,
            reason: "Outage compensation") {{ {SUBSCRIPTION_FIELDS} }} }}""",
            {"u": target},
            admin,
        )
    ).ok()["adminExtendSubscription"]
    new_end = datetime.fromisoformat(extended["currentPeriodEnd"])
    assert new_end - sub.current_period_end == timedelta(days=5)

    cancelled = (
        await gql(
            client,
            f"""mutation($u: UUID!) {{ adminCancelSubscription(userId: $u,
            reason: "Requested by support ticket", immediately: true) {{ {SUBSCRIPTION_FIELDS} }} }}""",
            {"u": target},
            admin,
        )
    ).ok()["adminCancelSubscription"]
    assert cancelled["plan"]["code"] == "free"
    current = (
        await gql(client, "{ currentSubscription { plan { code } } }", headers=user)
    ).ok()
    assert current["currentSubscription"]["plan"]["code"] == "free"
    history = (
        await gql(
            client,
            f"""query($f: AdminSubscriptionFilter) {{ adminSubscriptions(filter: $f)
            {{ total items {{ {SUBSCRIPTION_FIELDS} }} }} }}""",
            {"f": {"userId": target}},
            admin,
        )
    ).ok()["adminSubscriptions"]
    assert history["total"] == listing["total"] + 1
    ended = next(i for i in history["items"] if i["id"] == str(sub.id))
    assert (ended["status"], ended["endReason"]) == ("CANCELLED", "cancelled_by_admin")

    async with ctx.session_factory() as session:
        audit = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_type == "subscription",
                        AuditLog.entity_id == str(sub.id),
                    )
                )
            )
            .scalars()
            .all()
        )
        notes = (
            (
                await session.execute(
                    select(Notification.type).where(Notification.user_id == sub.user_id)
                )
            )
            .scalars()
            .all()
        )
    assert {a.action for a in audit} >= {"extend", "cancel"}
    assert next(a for a in audit if a.action == "cancel").new_values["reason"] == (
        "Requested by support ticket"
    )
    assert {"subscription_extended", "subscription_cancelled"} <= set(notes)


async def test_refund_idempotency_under_concurrency(client, ctx):
    await register_and_login(client)
    admin = await make_admin(client, ctx)
    sub = await subscribe(ctx, EMAIL, "monthly")
    async with ctx.session_factory() as session:
        payment_id = await session.scalar(
            select(Payment.id).where(Payment.subscription_id == sub.id)
        )
    refund = """mutation($id: UUID!, $key: String) { refundPayment(paymentId: $id,
      input: {amount: "100.00", reason: "Goodwill"}, idempotencyKey: $key) { id } }"""
    results = await asyncio.gather(
        *(
            gql(client, refund, {"id": str(payment_id), "key": "same-key"}, admin)
            for _ in range(3)
        )
    )
    ids = {r.ok()["refundPayment"]["id"] for r in results}
    assert len(ids) == 1
    async with ctx.session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Refund)) == 1
    assert len(ctx.razorpay.refunds) == 1


async def test_admin_invoices_and_payment_filters(client, ctx):
    await register_and_login(client)
    admin = await make_admin(client, ctx)
    await subscribe(ctx, EMAIL, "monthly")
    target = await user_id(ctx, EMAIL)

    invoices = (
        await gql(
            client,
            """query($f: AdminInvoiceFilter) { adminInvoices(filter: $f) { total
            items { invoiceNumber kind totalAmount } } }""",
            {"f": {"userId": target, "kind": "INVOICE"}},
            admin,
        )
    ).ok()["adminInvoices"]
    assert invoices["total"] == 1
    number = invoices["items"][0]["invoiceNumber"]
    by_number = (
        await gql(
            client,
            "query($n: String) { adminInvoices(filter: {invoiceNumber: $n}) { total } }",
            {"n": number},
            admin,
        )
    ).ok()
    assert by_number["adminInvoices"]["total"] == 1

    payments = "query($p: PaymentProvider) { adminPayments(provider: $p) { total } }"
    assert (await gql(client, payments, {"p": "RAZORPAY"}, admin)).ok()[
        "adminPayments"
    ]["total"] == 1
    assert (await gql(client, payments, {"p": "STRIPE"}, admin)).ok()["adminPayments"][
        "total"
    ] == 0
    now = datetime.now(UTC)
    bad = await gql(
        client,
        "query($s: DateTime, $u: DateTime) { adminPayments(since: $s, until: $u) { total } }",
        {"s": now.isoformat(), "u": (now - timedelta(days=1)).isoformat()},
        admin,
    )
    assert bad.code == "BAD_REQUEST"


DASHBOARD = """query($s: DateTime, $u: DateTime) { adminDashboard(since: $s, until: $u) {
  since until generatedAt
  users { total active verified new activeInPeriod }
  subscriptions { activePaid activeFree pending newPaid byPlan { planCode count } }
  revenue { currency gross refunded net payments }
  chat { conversations newConversations messages failedMessages }
  usage { inputTokens outputTokens totalTokens cost llmCalls }
  providers { provider llmCalls cost }
  api { requests clientErrors serverErrors averageDurationMs graphqlRequests }
  cache { redisOk }
} }"""


async def test_dashboard(client, ctx):
    from tests.integration.helpers import new_conversation, send_chat

    await register_and_login(client)
    admin = await make_admin(client, ctx)
    await subscribe(ctx, EMAIL, "monthly")
    await send_chat(ctx, EMAIL, await new_conversation(ctx, EMAIL))

    data = (await gql(client, DASHBOARD, headers=admin)).ok()["adminDashboard"]
    assert data["users"]["total"] == 2 and data["users"]["new"] == 2
    assert data["subscriptions"]["activePaid"] == 1
    assert {"planCode": "monthly", "count": 1} in data["subscriptions"]["byPlan"]
    inr = next(r for r in data["revenue"] if r["currency"] == "INR")
    assert inr["gross"] == "499.00" and inr["net"] == "499.00" and inr["payments"] == 1
    assert data["chat"]["conversations"] == 1 and data["chat"]["messages"] == 2
    assert data["usage"]["llmCalls"] >= 1 and data["usage"]["totalTokens"] > 0
    assert data["providers"] and data["cache"]["redisOk"] is True

    again = (await gql(client, DASHBOARD, headers=admin)).ok()["adminDashboard"]
    assert again["generatedAt"] == data["generatedAt"]

    now = datetime.now(UTC)
    for since, until in (
        (now, now - timedelta(days=1)),
        (now - timedelta(days=400), now),
    ):
        bad = await gql(
            client,
            DASHBOARD,
            {"s": since.isoformat(), "u": until.isoformat()},
            admin,
        )
        assert bad.code == "BAD_REQUEST"
    old = (
        await gql(
            client,
            DASHBOARD,
            {
                "s": (now - timedelta(days=90)).isoformat(),
                "u": (now - timedelta(days=60)).isoformat(),
            },
            admin,
        )
    ).ok()["adminDashboard"]
    assert (
        old["users"]["new"] == 0
        and old["revenue"] == []
        and old["chat"]["messages"] == 0
    )


SEND = """mutation($u: UUID!, $i: SendNotificationInput!) {
  sendNotification(userId: $u, input: $i) { id title user { email } } }"""
BULK = """mutation($i: SendNotificationInput!, $a: NotificationAudienceInput, $k: String) {
  sendBulkNotification(input: $i, audience: $a, idempotencyKey: $k) { idempotencyKey created } }"""


async def test_notifications_admin(client, ctx):
    user = await register_and_login(client)
    other = await register_and_login(client, "other@example.com")
    admin = await make_admin(client, ctx)
    await subscribe(ctx, EMAIL, "monthly")
    target = await user_id(ctx, EMAIL)

    sent = (
        await gql(
            client, SEND, {"u": target, "i": {"title": "Hello", "body": "Hi"}}, admin
        )
    ).ok()["sendNotification"]
    assert sent["user"]["email"] == EMAIL
    assert (
        await gql(client, SEND, {"u": target, "i": {"title": "Hi"}}, user)
    ).code == "FORBIDDEN"
    missing = await gql(
        client,
        SEND,
        {"u": "00000000-0000-0000-0000-000000000000", "i": {"title": "Hi"}},
        admin,
    )
    assert missing.code == "NOT_FOUND"

    mine = "{ notifications(unreadOnly: true) { total items { id title } } }"
    item = next(
        i
        for i in (await gql(client, mine, headers=user)).ok()["notifications"]["items"]
        if i["title"] == "Hello"
    )
    read = "mutation($id: UUID!) { markNotificationRead(id: $id) { success } }"
    unread = "mutation($id: UUID!) { markNotificationUnread(id: $id) { success } }"
    (await gql(client, read, {"id": item["id"]}, user)).ok()
    assert item["id"] not in str((await gql(client, mine, headers=user)).ok())
    (await gql(client, unread, {"id": item["id"]}, user)).ok()
    assert item["id"] in str((await gql(client, mine, headers=user)).ok())
    assert (await gql(client, unread, {"id": item["id"]}, other)).code == "NOT_FOUND"

    everyone = (
        await gql(client, BULK, {"i": {"title": "Maintenance"}, "k": "maint-1"}, admin)
    ).ok()["sendBulkNotification"]
    assert everyone == {"idempotencyKey": "maint-1", "created": 3}
    repeated = (
        await gql(client, BULK, {"i": {"title": "Maintenance"}, "k": "maint-1"}, admin)
    ).ok()["sendBulkNotification"]
    assert repeated["created"] == 0
    monthly = (
        await gql(
            client,
            BULK,
            {"i": {"title": "Thanks"}, "a": {"planCode": "monthly"}},
            admin,
        )
    ).ok()["sendBulkNotification"]
    assert monthly["created"] == 1 and monthly["idempotencyKey"]

    history = (
        await gql(
            client,
            """query($f: AdminNotificationFilter) { adminNotifications(filter: $f) {
            total items { title user { email } } } }""",
            {"f": {"search": "maint"}},
            admin,
        )
    ).ok()["adminNotifications"]
    assert history["total"] == 3
    async with ctx.session_factory() as session:
        bulk_audit = await session.scalar(
            select(AuditLog)
            .where(
                AuditLog.action == "send_bulk_notification",
                AuditLog.entity_id == "maint-1",
            )
            .limit(1)
        )
    assert bulk_audit is not None and bulk_audit.new_values["created"] == 3


async def test_audit_log_masking_and_immutability(client, ctx):
    await register_and_login(client)
    actor_id = await user_id(ctx, EMAIL)
    async with ctx.session_factory() as session:
        audit = AuditService(AuditLogRepository(session))
        await audit.log(
            (await user_by_email(session, EMAIL)).id,
            "update",
            "settings",
            "x",
            {
                "password": "hunter2",
                "nested": {"api_key": "sk-1", "list": [{"refresh_token": "t"}]},
            },
            {
                "daily_token_limit": 500,
                "max_output_tokens": 10,
                "webhook_secret": "s",
                "card": {"number": "4111"},
                "key_secret": "k",
                "plain": "ok",
            },
        )
        await session.commit()
        row = await session.scalar(
            select(AuditLog).where(AuditLog.entity_type == "settings")
        )
    assert row.old_values == {
        "password": "[redacted]",
        "nested": {"api_key": "[redacted]", "list": [{"refresh_token": "[redacted]"}]},
    }
    assert row.new_values == {
        "daily_token_limit": 500,
        "max_output_tokens": 10,
        "webhook_secret": "[redacted]",
        "card": "[redacted]",
        "key_secret": "[redacted]",
        "plain": "ok",
    }

    for statement in (
        "UPDATE audit_logs SET action = 'tampered'",
        "DELETE FROM audit_logs",
    ):
        async with ctx.session_factory() as session:
            with pytest.raises(DBAPIError, match="immutable"):
                await session.execute(text(statement))
    async with ctx.session_factory() as session:
        repo = AuditLogRepository(session)
        record = await repo.get(row.id)
        with pytest.raises(Exception, match="can't be changed"):
            await repo.update(record, {"action": "x"})
        with pytest.raises(Exception, match="can't be changed"):
            await repo.delete(record)

    async with ctx.session_factory() as session:
        await session.execute(
            text("DELETE FROM users WHERE id = :id"), {"id": actor_id}
        )
        await session.commit()
        kept = await session.get(AuditLog, row.id, populate_existing=True)
    assert kept is not None and kept.user_id is None and kept.action == "update"


async def test_api_logs(client, ctx, monkeypatch):
    monkeypatch.setattr(settings, "API_LOG_TO_DB", True)
    admin = await make_admin(client, ctx)
    (await gql(client, "{ me { email } }", headers=admin)).ok()
    await gql(client, "{ auditLogs { total } }")
    logs = (
        await gql(
            client,
            """query($f: ApiLogFilter) { apiLogs(filter: $f) { total items {
            method path statusCode requestId user { email } } } }""",
            {"f": {"path": "/graphql"}},
            admin,
        )
    ).ok()["apiLogs"]
    assert logs["total"] >= 3
    assert all(i["path"] == "/graphql" and i["requestId"] for i in logs["items"])
    assert any(
        i["user"] and i["user"]["email"] == "admin@example.com" for i in logs["items"]
    )
    dashboard = (
        await gql(
            client,
            "{ adminDashboard { api { requests graphqlRequests } } }",
            headers=admin,
        )
    ).ok()["adminDashboard"]["api"]
    assert dashboard["graphqlRequests"] >= 3


async def test_audit_log_filters_and_pagination(client, ctx):
    await register_and_login(client)
    target = await user_id(ctx, EMAIL)
    admin = await make_admin(client, ctx)
    for verified in (True, False, True):
        (
            await gql(
                client,
                UPDATE_USER,
                {"id": target, "i": {"isVerified": verified}},
                admin,
            )
        ).ok()
    query = """query($f: AuditLogFilter, $o: Int!, $l: Int!) { auditLogs(filter: $f,
      offset: $o, limit: $l) { total hasMore items { action } } }"""
    first = (
        await gql(client, query, {"f": {"action": "verify"}, "o": 0, "l": 1}, admin)
    ).ok()
    assert first["auditLogs"]["total"] == 2 and first["auditLogs"]["hasMore"] is True
    assert (
        await gql(client, query, {"f": {}, "o": 0, "l": 101}, admin)
    ).code == "VALIDATION_ERROR"
    searched = (
        await gql(client, query, {"f": {"search": "unverif"}, "o": 0, "l": 10}, admin)
    ).ok()
    assert [i["action"] for i in searched["auditLogs"]["items"]] == ["unverify"]
    future = datetime.now(UTC) + timedelta(days=1)
    none = (
        await gql(
            client, query, {"f": {"since": future.isoformat()}, "o": 0, "l": 10}, admin
        )
    ).ok()
    assert none["auditLogs"]["total"] == 0


async def test_role_permission_cache_follows_changes(client, ctx):
    root = await make_super_admin(client, ctx)
    roles = await role_ids(client, root)
    support = await make_admin(client, ctx, "support@example.com", role="support")
    query = "{ adminDashboard { users { total } } }"
    assert (await gql(client, query, headers=support)).code == "FORBIDDEN"
    (
        await gql(
            client,
            """mutation($id: UUID!) { assignPermission(roleId: $id,
            permissions: ["dashboard:read"]) { name } }""",
            {"id": roles["support"]},
            root,
        )
    ).ok()
    (await gql(client, query, headers=support)).ok()


async def test_seeder_bootstraps_the_first_super_admin(client, ctx):
    from app.seeders.run import promote_super_admin

    headers = await register_and_login(client)
    assert (await gql(client, "{ llmProviders { id } }", headers=headers)).code == (
        "FORBIDDEN"
    )
    async with ctx.session_factory() as session, session.begin():
        await promote_super_admin(session, EMAIL.upper())
    (await gql(client, "{ llmProviders { id } }", headers=headers)).ok()
    async with ctx.session_factory() as session:
        with pytest.raises(SystemExit):
            await promote_super_admin(session, "nobody@example.com")
        entry = await session.scalar(
            select(AuditLog).where(AuditLog.new_values["via"].astext == "seeder")
        )
    assert entry is not None and entry.user_id is None
