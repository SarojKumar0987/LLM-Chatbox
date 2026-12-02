"""Every cache key in one place (relative to the cache namespace; CacheService adds the prefix).

What's cached, and what drops it:
- plans:active             active plans list        plan create/update/(de)activate
- plan:config:{plan_id}    limits/features/models   the same, and model/provider changes
- models:active            active LLM models        LLM model/provider changes
- perms:role:{role_id}     a role's permissions     role/permission changes
- user:{user_id}:subscription  current subscription  any change to the user's subscriptions
                                                     (payments, refunds, plan changes, expiry)
- dashboard:{since}:{until}  admin dashboard figures  expires (DASHBOARD_TTL_SECONDS)
Never cached: passwords and their hashes, JWTs or refresh tokens, payment credentials or
gateway secrets (CacheService.set refuses values with such fields).
"""

import uuid
from datetime import datetime

ACTIVE_PLANS = "plans:active"
ACTIVE_MODELS = "models:active"
PLAN_CONFIG_PATTERN = "plan:config:*"
ROLE_PERMISSIONS_PATTERN = "perms:role:*"
DASHBOARD_TTL_SECONDS = 60

NAMESPACES: dict[str, str] = {
    "PLANS": "plan*",
    "MODELS": "models:*",
    "PERMISSIONS": "perms:*",
    "SUBSCRIPTIONS": "user:*:subscription",
    "DASHBOARD": "dashboard:*",
    "ALL": "*",
}


def plan_config(plan_id: uuid.UUID) -> str:
    return f"plan:config:{plan_id}"


def role_permissions(role_id: uuid.UUID) -> str:
    return f"perms:role:{role_id}"


def dashboard(since: datetime, until: datetime) -> str:
    return f"dashboard:{since.isoformat()}:{until.isoformat()}"


def user_subscription(user_id: uuid.UUID) -> str:
    return f"user:{user_id}:subscription"
