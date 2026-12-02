"""Built-in roles. Their names are checked by code, so they can't be renamed or deleted.

- super_admin: everything, including managing roles/permissions, LLM providers and other
  administrators. Only a Super Admin can create, change or remove another Super Admin,
  and the last active Super Admin can't be demoted, deactivated or deleted.
- admin: the admin panel (all permissions it's granted), but no role management and no
  changes to Super Admins.
- support: read-only help desk access.
- user: regular chatbot users (the default for sign-ups, DEFAULT_USER_ROLE).
"""

SUPER_ADMIN = "super_admin"
ADMIN = "admin"
SUPPORT = "support"
USER = "user"

BUILT_IN_ROLES = frozenset({SUPER_ADMIN, ADMIN, SUPPORT, USER})
# Roles whose permission set is fixed (super_admin has every permission implicitly).
LOCKED_ROLES = frozenset({SUPER_ADMIN, ADMIN})
# The marker PermissionService adds for Super Admins: passes every permission check.
ALL_PERMISSIONS = "*"
