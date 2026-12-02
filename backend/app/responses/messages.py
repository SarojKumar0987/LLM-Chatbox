"""User-facing messages shared across the app. One-off, context-specific messages stay next to
the code that raises them; anything reused (or a default for an exception class) lives here."""

BAD_REQUEST = "The request is invalid"
VALIDATION_FAILED = "Invalid input"
NOT_AUTHENTICATED = "Not authenticated"
FORBIDDEN = "You don't have permission to do this"
FEATURE_UNAVAILABLE = "This feature isn't included in your plan"
NOT_FOUND = "Not found"
CONFLICT = "This conflicts with the current state"
DUPLICATE_RECORD = "A record with these details already exists"
RATE_LIMITED = "Too many requests"
USAGE_LIMIT_REACHED = "Usage limit reached"
INTERNAL_ERROR = "Something went wrong"
SERVICE_UNAVAILABLE = "The service is temporarily unavailable"
DATABASE_UNAVAILABLE = "The database is temporarily unavailable"
EXTERNAL_SERVICE_FAILED = "An external service failed"
EXTERNAL_SERVICE_TIMEOUT = "An external service timed out"
FILE_TOO_LARGE = "The file is too large"
UNSUPPORTED_FILE_TYPE = "Unsupported file type"
QUERY_TOO_COMPLEX = "The query is too complex"
SUBSCRIPTIONS_ONLY_OVER_WEBSOCKET = (
    "Only subscriptions can be sent over the WebSocket connection"
)
SUBSCRIPTIONS_REQUIRE_WEBSOCKET = (
    "Subscriptions are only available over the WebSocket (graphql-transport-ws)"
)
CSRF_HEADER_REQUIRED = "File uploads need the 'GraphQL-Require-Preflight' header"


def not_found(resource: str) -> str:
    return f"{resource} not found"


def already_exists(resource: str) -> str:
    return f"{resource} already exists"


INVALID_CREDENTIALS = "Invalid email or password"
ACCOUNT_DISABLED = "This account is disabled"
ACCOUNT_UNAVAILABLE = "Account not available"
EMAIL_ALREADY_REGISTERED = "An account with this email already exists"
INVALID_TOKEN = "Invalid token"
TOKEN_EXPIRED = "Token expired"
INVALID_REFRESH_TOKEN = "Invalid refresh token"
REFRESH_TOKEN_REUSED = "Refresh token was already used"
RESET_LINK_INVALID = "Reset link is invalid or has expired"
CURRENT_PASSWORD_INCORRECT = "Current password is incorrect"
LOGGED_OUT = "Logged out"
LOGGED_OUT_EVERYWHERE = "Logged out of all sessions"
RESET_LINK_SENT = "If that email is registered, a reset link has been sent"
PASSWORD_RESET = "Password updated. Please log in again."
VERIFICATION_SENT = "A verification link has been sent to your email"
ALREADY_VERIFIED = "Your email is already verified"
EMAIL_VERIFIED = "Your email is verified"
VERIFICATION_LINK_INVALID = "Verification link is invalid or has expired"
PASSWORD_CHANGED = "Password changed. Other sessions were logged out."
CANNOT_DEACTIVATE_SELF = "You can't deactivate your own account"
CANNOT_CHANGE_OWN_ROLE = "You can't change your own role"
SUPER_ADMIN_REQUIRED = "Only a Super Admin can do this"
LAST_SUPER_ADMIN = "This is the last active Super Admin; promote another user first"
PRIVILEGE_ESCALATION = "You can't grant permissions or roles beyond your own"
PROTECTED_ROLE = (
    "Built-in roles can't be renamed, deleted or have their permissions changed"
)
AUDIT_LOG_IMMUTABLE = "Audit records can't be changed"

GOOGLE_LOGIN_SUCCESS = "Signed in with Google"
GOOGLE_REGISTRATION_SUCCESS = "Account created with Google"
GOOGLE_ACCOUNT_LINKED = "Your Google account is linked"
GOOGLE_AUTH_DISABLED = "Google sign-in is not enabled"
GOOGLE_TOKEN_INVALID = "Google sign-in failed. Please try again."
GOOGLE_TOKEN_EXPIRED = "Your Google sign-in has expired. Please try again."
GOOGLE_AUDIENCE_INVALID = "This Google sign-in was issued for a different application"
GOOGLE_EMAIL_NOT_VERIFIED = "Your Google account's email address is not verified"
GOOGLE_LINKING_REQUIRED = (
    "An account with this email already exists. Sign in with your password, then link "
    "Google from your account settings."
)
GOOGLE_ALREADY_LINKED = "This Google account is linked to another user"
GOOGLE_OTHER_ACCOUNT_LINKED = "A different Google account is already linked"
GOOGLE_UNAVAILABLE = "Google sign-in is temporarily unavailable"

UNKNOWN_MODEL = "Unknown or inactive model"
REPLY_STOPPING = "Stopping"
FEEDBACK_THANKS = "Thanks for the feedback"

NOTIFICATION_READ = "Marked as read"

INVALID_WEBHOOK_SIGNATURE = "Invalid webhook signature"
INVALID_PAYMENT_SIGNATURE = "Invalid payment signature"
PAYMENT_GATEWAY_UNREACHABLE = "Could not reach the payment gateway"
PAYMENT_GATEWAY_REJECTED = "The payment gateway rejected the request"
