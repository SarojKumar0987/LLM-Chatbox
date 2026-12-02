import asyncio

import pytest
from sqlalchemy import select

from app.models import AuditLog
from tests.integration.conftest import gql, register_and_login
from tests.integration.helpers import make_admin, make_super_admin

pytestmark = pytest.mark.integration

ME = "{ me { id email role permissions fullName } }"
USERS = """query($filter: UserFilter, $sort: UserSort, $offset: Int!, $limit: Int!) {
  users(filter: $filter, sort: $sort, offset: $offset, limit: $limit) {
    total offset limit hasMore items { id email isActive role { name } }
  }
}"""


async def test_register_login_me_refresh_logout(client):
    headers = await register_and_login(client)
    me = (await gql(client, ME, headers=headers)).ok()["me"]
    assert (
        me["email"] == "user@example.com"
        and me["role"] == "user"
        and me["permissions"] == []
    )

    duplicate = await gql(
        client,
        "mutation($i: RegisterInput!) { register(input: $i) { id } }",
        {"i": {"email": "USER@example.com", "password": "password123"}},
    )
    assert duplicate.code == "CONFLICT" and duplicate.data is None

    refresh = "mutation($i: RefreshTokenInput!) { refreshToken(input: $i) { accessToken refreshToken } }"
    rotated = (
        await gql(client, refresh, {"i": {"refreshToken": headers["_refresh"]}})
    ).ok()["refreshToken"]
    reused = await gql(client, refresh, {"i": {"refreshToken": headers["_refresh"]}})
    assert reused.code == "UNAUTHENTICATED"
    after = await gql(client, refresh, {"i": {"refreshToken": rotated["refreshToken"]}})
    assert after.code == "UNAUTHENTICATED"


async def test_concurrent_refresh_rotates_only_once(client):
    headers = await register_and_login(client)
    mutation = (
        "mutation($i: RefreshTokenInput!) { refreshToken(input: $i) { refreshToken } }"
    )
    variables = {"i": {"refreshToken": headers["_refresh"]}}
    replies = await asyncio.gather(
        gql(client, mutation, variables), gql(client, mutation, variables)
    )

    successful = [response for response in replies if response.code is None]
    rejected = [response.code for response in replies if response.code is not None]
    assert len(successful) == 1
    assert rejected == ["UNAUTHENTICATED"]
    replacement = successful[0].ok()["refreshToken"]["refreshToken"]
    replay = await gql(client, mutation, {"i": {"refreshToken": replacement}})
    assert replay.code == "UNAUTHENTICATED"


async def test_login_errors_and_validation(client):
    await register_and_login(client)
    wrong = await gql(
        client,
        "mutation($i: LoginInput!) { login(input: $i) { accessToken } }",
        {"i": {"email": "user@example.com", "password": "wrong-pass"}},
    )
    assert wrong.code == "UNAUTHENTICATED" and wrong.errors[0]["path"] == ["login"]
    invalid = await gql(
        client,
        "mutation($i: RegisterInput!) { register(input: $i) { id } }",
        {"i": {"email": "not-an-email", "password": "x"}},
    )
    assert invalid.code == "VALIDATION_ERROR"
    fields = {d["field"] for d in invalid.errors[0]["extensions"]["details"]}
    assert fields == {"email", "password"}
    assert "not-an-email" not in str(invalid.errors)


async def test_private_operations_need_a_token(client):
    anonymous = await gql(client, ME)
    assert anonymous.code == "UNAUTHENTICATED" and anonymous.response.status_code == 200
    bad = await gql(client, ME, headers={"Authorization": "Bearer not-a-jwt"})
    assert bad.code == "UNAUTHENTICATED"


async def test_password_change_and_reset_flows(client):
    headers = await register_and_login(client)
    change = """mutation($i: ChangePasswordInput!) { changePassword(input: $i) { success message } }"""
    wrong = await gql(
        client,
        change,
        {"i": {"currentPassword": "nope", "newPassword": "newpassword1"}},
        headers,
    )
    assert wrong.code == "UNAUTHENTICATED"
    ok = (
        await gql(
            client,
            change,
            {"i": {"currentPassword": "password123", "newPassword": "newpassword1"}},
            headers,
        )
    ).ok()
    assert ok["changePassword"]["success"] is True
    forgot = "mutation($i: ForgotPasswordInput!) { forgotPassword(input: $i) { success message } }"
    known = (await gql(client, forgot, {"i": {"email": "user@example.com"}})).ok()[
        "forgotPassword"
    ]
    unknown = (await gql(client, forgot, {"i": {"email": "nobody@example.com"}})).ok()[
        "forgotPassword"
    ]
    assert known == unknown
    bad_reset = await gql(
        client,
        "mutation($i: ResetPasswordInput!) { resetPassword(input: $i) { success } }",
        {"i": {"token": "invalid", "newPassword": "whatever123"}},
    )
    assert bad_reset.code == "UNAUTHENTICATED"


async def test_users_query_rbac_search_sort_and_pagination(client, ctx):
    user = await register_and_login(client)
    denied = await gql(client, USERS, {"offset": 0, "limit": 10}, user)
    assert denied.code == "FORBIDDEN" and denied.errors[0]["extensions"]["details"][
        "missing"
    ] == ["users:read"]

    admin = await make_admin(client, ctx)
    for name in ("alice", "bob", "carol"):
        await register_and_login(client, f"{name}@example.com")
    page = (
        await gql(
            client,
            USERS,
            {"offset": 0, "limit": 2, "sort": {"field": "EMAIL", "direction": "ASC"}},
            admin,
        )
    ).ok()["users"]
    assert page["total"] == 5 and page["hasMore"] is True
    assert [u["email"] for u in page["items"]] == [
        "admin@example.com",
        "alice@example.com",
    ]
    found = (
        await gql(
            client, USERS, {"offset": 0, "limit": 10, "filter": {"search": "bo"}}, admin
        )
    ).ok()["users"]
    assert [u["email"] for u in found["items"]] == ["bob@example.com"]
    admins = (
        await gql(
            client,
            USERS,
            {"offset": 0, "limit": 10, "filter": {"role": "admin"}},
            admin,
        )
    ).ok()["users"]
    assert [u["role"]["name"] for u in admins["items"]] == ["admin"]
    too_big = await gql(client, USERS, {"offset": 0, "limit": 1000}, admin)
    assert too_big.code == "VALIDATION_ERROR"


async def test_admin_user_management(client, ctx):
    admin = await make_admin(client, ctx)
    create = """mutation($i: CreateUserInput!) { createUser(input: $i) { id email isActive role { name } } }"""
    created = (
        await gql(
            client,
            create,
            {
                "i": {
                    "email": "staff@example.com",
                    "password": "password123",
                    "role": "support",
                }
            },
            admin,
        )
    ).ok()["createUser"]
    assert created["role"]["name"] == "support" and created["isActive"] is True
    unknown_role = await gql(
        client,
        create,
        {"i": {"email": "x@example.com", "password": "password123", "role": "nope"}},
        admin,
    )
    assert unknown_role.code == "BAD_REQUEST"

    update = "mutation($id: UUID!, $i: UpdateUserInput!) { updateUser(id: $id, input: $i) { fullName } }"
    assert (
        await gql(
            client, update, {"id": created["id"], "i": {"fullName": "Staff One"}}, admin
        )
    ).ok()["updateUser"]["fullName"] == "Staff One"
    assign = 'mutation($id: UUID!) { assignRole(userId: $id, role: "user") { role { name } } }'
    assert (await gql(client, assign, {"id": created["id"]}, admin)).ok()["assignRole"][
        "role"
    ]["name"] == "user"

    staff = await register_and_login(client, "staff2@example.com")
    staff_id = (await gql(client, ME, headers=staff)).ok()["me"]["id"]
    deleted = (
        await gql(
            client,
            "mutation($id: UUID!) { deleteUser(id: $id) { isActive } }",
            {"id": staff_id},
            admin,
        )
    ).ok()["deleteUser"]
    assert deleted["isActive"] is False
    assert (await gql(client, ME, headers=staff)).code == "UNAUTHENTICATED"
    self_delete = await gql(
        client,
        "mutation($id: UUID!) { deleteUser(id: $id) { id } }",
        {"id": (await gql(client, ME, headers=admin)).ok()["me"]["id"]},
        admin,
    )
    assert self_delete.code == "BAD_REQUEST"

    async with ctx.session_factory() as session:
        actions = (
            (
                await session.execute(
                    select(AuditLog.action).where(AuditLog.entity_type == "user")
                )
            )
            .scalars()
            .all()
        )
    assert {"create", "update"} <= set(actions)


async def test_roles_and_permissions(client, ctx):
    admin = await make_super_admin(client, ctx)
    perms = (
        await gql(
            client,
            "{ permissions(limit: 100) { total items { id name isBuiltIn } } }",
            headers=admin,
        )
    ).ok()["permissions"]
    built_in = {p["name"]: p for p in perms["items"]}
    assert built_in["roles:manage"]["isBuiltIn"] is True

    created = (
        await gql(
            client,
            """mutation { createPermission(input: {name: "reports:export",
        description: "Export reports"}) { id name isBuiltIn } }""",
            headers=admin,
        )
    ).ok()["createPermission"]
    assert created["isBuiltIn"] is False
    bad_name = await gql(
        client,
        'mutation { createPermission(input: {name: "Bad Name"}) { id } }',
        headers=admin,
    )
    assert bad_name.code == "VALIDATION_ERROR"

    role = (
        await gql(
            client,
            """mutation { createRole(input: {name: "analyst", permissions: ["usage:read"]}) {
        id name permissions { name } } }""",
            headers=admin,
        )
    ).ok()["createRole"]
    granted = (
        await gql(
            client,
            """mutation($id: UUID!) { assignPermission(roleId: $id,
        permissions: ["reports:export"]) { permissions { name } } }""",
            {"id": role["id"]},
            admin,
        )
    ).ok()
    assert sorted(p["name"] for p in granted["assignPermission"]["permissions"]) == [
        "reports:export",
        "usage:read",
    ]

    renamed = (
        await gql(
            client,
            """mutation($id: UUID!) { updatePermission(id: $id,
        input: {name: "reports:download"}) { name } }""",
            {"id": created["id"]},
            admin,
        )
    ).ok()
    assert renamed["updatePermission"]["name"] == "reports:download"
    builtin_rename = await gql(
        client,
        """mutation($id: UUID!) { updatePermission(id: $id,
        input: {name: "roles:edit"}) { name } }""",
        {"id": built_in["roles:manage"]["id"]},
        admin,
    )
    assert builtin_rename.code == "BAD_REQUEST"
    builtin_delete = await gql(
        client,
        "mutation($id: UUID!) { deletePermission(id: $id) { success } }",
        {"id": built_in["roles:manage"]["id"]},
        admin,
    )
    assert builtin_delete.code == "BAD_REQUEST"
    assert (
        await gql(
            client,
            "mutation($id: UUID!) { deletePermission(id: $id) { success } }",
            {"id": created["id"]},
            admin,
        )
    ).ok()["deletePermission"]["success"] is True
    role_now = (
        await gql(
            client,
            "query($id: UUID!) { role(id: $id) { permissions { name } } }",
            {"id": role["id"]},
            admin,
        )
    ).ok()["role"]
    assert [p["name"] for p in role_now["permissions"]] == ["usage:read"]

    roles = (await gql(client, "{ roles { name } }", headers=admin)).ok()["roles"]
    assert {"admin", "user", "analyst"} <= {r["name"] for r in roles}
    admin_role = next(
        r
        for r in (await gql(client, "{ roles { id name } }", headers=admin)).ok()[
            "roles"
        ]
        if r["name"] == "admin"
    )
    protected = await gql(
        client,
        "mutation($id: UUID!) { deleteRole(id: $id) { success } }",
        {"id": admin_role["id"]},
        admin,
    )
    assert protected.code == "BAD_REQUEST"
    missing = await gql(
        client,
        'query { role(id: "00000000-0000-0000-0000-000000000000") { id } }',
        headers=admin,
    )
    assert missing.code == "NOT_FOUND"


async def test_query_limits_and_bad_requests(client, ctx):
    admin = await make_admin(client, ctx)
    syntax = await gql(client, "{ me { ", headers=admin)
    assert syntax.code == "BAD_REQUEST" and syntax.data is None
    unknown_field = await gql(client, "{ me { password } }", headers=admin)
    assert unknown_field.code == "BAD_REQUEST"
    aliases = "{ " + " ".join(f"a{i}: me {{ id }}" for i in range(20)) + " }"
    assert (await gql(client, aliases, headers=admin)).errors
    wide = (
        "{ users(limit: 100) { items { id role { id name } } } "
        + " ".join(
            f"u{i}: users(limit: 100) {{ items {{ id email fullName }} }}"
            for i in range(14)
        )
        + " }"
    )
    too_costly = await gql(client, wide, headers=admin)
    assert too_costly.errors and "too complex" in too_costly.errors[0]["message"]


async def test_protected_roles(client, ctx):
    admin = await make_super_admin(client, ctx)
    roles = {
        r["name"]: r["id"]
        for r in (await gql(client, "{ roles { id name } }", headers=admin)).ok()[
            "roles"
        ]
    }
    for name in ("super_admin", "admin", "support", "user"):
        deleted = await gql(
            client,
            "mutation($id: UUID!) { deleteRole(id: $id) { success } }",
            {"id": roles[name]},
            admin,
        )
        assert deleted.code == "BAD_REQUEST", name
        renamed = await gql(
            client,
            "mutation($id: UUID!, $n: String!) { updateRole(id: $id, input: {name: $n}) { name } }",
            {"id": roles[name], "n": "x" + name},
            admin,
        )
        assert renamed.code == "BAD_REQUEST", name
    locked = await gql(
        client,
        """mutation($id: UUID!) {
        assignPermission(roleId: $id, permissions: [], replace: true) { name } }""",
        {"id": roles["admin"]},
        admin,
    )
    assert locked.code == "BAD_REQUEST"
    names = {
        r["name"]
        for r in (await gql(client, "{ roles { name } }", headers=admin)).ok()["roles"]
    }
    assert {"admin", "user"} <= names
