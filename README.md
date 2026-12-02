# LLM Chatbox

A multi-provider AI chatbot that runs entirely on a local Windows machine: Claude, OpenAI and Gemini chat with streamed replies, chat over your own documents (RAG with pgvector), paid monthly/yearly plans through Razorpay or Stripe, and a Super Admin area.

- `backend/`: FastAPI + Strawberry GraphQL API, PostgreSQL, Redis, Celery (this file).
- `frontend/`: React 19 + TypeScript + Vite, Apollo Client, Zustand, Tailwind/shadcn ([structure](#frontend-structure)).

No Docker, cloud services or reverse proxy are needed: uploads are stored on the local disk (`UPLOAD_DIR`) and every service runs on localhost.

| Service | Address |
|---|---|
| Frontend (Vite) | http://localhost:5173 |
| Backend | http://localhost:8000 (GraphiQL at `/graphql`, health at `/health`) |
| GraphQL WebSocket | ws://localhost:8000/graphql |
| PostgreSQL | localhost:5432 |
| Redis | localhost:6379 |

## Stack

| Concern | Choice |
|---|---|
| API | GraphQL at `/graphql` (Strawberry on FastAPI): queries and mutations over HTTP POST, subscriptions over WebSocket (`graphql-transport-ws`). Plain HTTP only for health, payment webhooks and invoice PDFs |
| Database | PostgreSQL 17 + pgvector, SQLAlchemy 2.x async (asyncpg), Alembic |
| Cache, rate limits, queue broker | Redis |
| Background jobs | Celery worker + beat |
| Auth | JWT access + rotating refresh tokens, Argon2 password hashing, role-based permissions |
| LLMs | Anthropic (Claude), OpenAI, Google Gemini |
| Embeddings | OpenAI or Gemini, 1536 dimensions |
| Payments | Official `razorpay` and `stripe` SDKs (Razorpay Orders + Subscriptions, Stripe Checkout), ReportLab invoices |
| Google sign-in | Google Identity Services ID tokens verified with `google-auth` (optional) |
| Frontend | React 19, TypeScript (strict), Vite, Apollo Client 4 (`graphql-ws`), Zustand, Tailwind CSS 4 + shadcn/ui |

## Architecture

```
HTTP / WebSocket request
  -> middleware          request ID, request logging
  -> graphql/            schema, resolvers (queries, mutations, subscriptions), permissions
     api/routes/         the few plain HTTP endpoints (health, webhooks, invoice PDF)
  -> services            business rules, transactions (commit), plan limits
  -> repositories        all SQL; flush but never commit
  -> models              SQLAlchemy tables
services -> integrations   LLM / embedding / payment / storage strategies
```

- **Dependency injection:** `app/api/dependencies.py` provides the infrastructure (session factory, cache, rate limiter, LLM/payment factories, storage, ...); `app/services/container.py` builds every service from one database session. Any piece can be swapped through `app.dependency_overrides`.
- **Strategy and Factory patterns:** each external system has an interface (`BaseProvider`, `EmbeddingClient`, `PaymentGateway`, `FileStorage`), one class per provider, and a factory that picks the implementation by name.
- **Errors:** services raise the exceptions in `app/exceptions/errors.py` (`NotFoundException`, `ForbiddenException`, `UsageLimitException`, ...), all importable from `app.exceptions`. Messages live in `app/exceptions/messages.py`, and status codes are FastAPI's own (`app/exceptions/status_codes.py`). GraphQL reports these as standard errors (see below). The plain HTTP endpoints use `app/exceptions/handlers.py` and return `{"error": {"code", "reason", "message", "details", "request_id"}}`.
- **Logging:** one JSON line per log entry, tagged with `request_id` and `user_id`. Every HTTP response carries an `X-Request-ID` header. Unexpected errors are logged with their traceback and never sent to clients.

```
backend/app/
├── main.py                 app factory: middleware, exception handlers, /graphql, /health, /api
├── core/                   config, lifespan, logger, security, database, redis (pool, health),
│                           metrics, cache_invalidation (drops cache entries after commits)
├── constants/              cache_keys.py (every cache key), rate_limits.py (every limit), roles.py
├── exceptions/             errors.py (exception classes), handlers.py, messages.py, status_codes.py
│                           (shared by GraphQL and HTTP)
├── graphql/
│   ├── schema.py           schema (root types discovered from queries/, mutations/, subscriptions/),
│   │                       serial field execution
│   ├── router.py           /graphql: WebSocket auth, upload CSRF + size checks
│   ├── context.py          per-request context: lazy DB session, services, current user, loaders
│   ├── loaders.py          request-scoped DataLoaders (batch nested fields into one query)
│   ├── permissions.py      authenticated(), requires("perm")
│   ├── error_formatter.py  extensions.code, masking of internal errors
│   ├── extensions/         rate_limit.py (limited(rule), plan_limited()),
│   │                       query_complexity.py (depth, aliases, tokens, cost), operation_metrics.py
│   ├── queries/            <feature>_queries.py
│   ├── mutations/          <feature>_mutations.py
│   ├── subscriptions/      <feature>_subscriptions.py
│   ├── types/              <feature>_type.py
│   └── inputs/             <feature>_input.py
├── api/                    dependencies.py, router.py; routes/: health.py, webhooks.py (Razorpay/Stripe),
│                           files.py (document upload target, invoice PDF download)
├── schemas/                Pydantic models, <feature>_schema.py (validation, and the base of the
│                           GraphQL types); usage_schema.py, rate_limit_schema.py
├── services/               container + one <feature>_service.py per area: auth, google_auth, user, role,
│   │                       permission, chat, document, storage, plan, subscription, payment, invoice,
│   │                       email, audit (audit trail + log viewer), notification, feedback, cache,
│   │                       rate_limit, entitlement, usage_limit, token_reservation, usage, stats
│   └── rag/                rag_service, document_loader, text_splitter, embedding_service,
│                           vector_store, retrieval_service, context_builder
├── repositories/           base_repository + one <entity>_repository.py per aggregate
│                           (notification, feedback, audit_log, token_usage, daily_usage, ...)
├── middleware/             request_id, request_logger, rate_limiter (transport limits, 429),
│                           security_headers
├── integrations/           external systems, each with base.py (interface) + factory.py:
│   ├── llm/                openai_client, anthropic_client, gemini_client
│   ├── embeddings/         openai_embedding, gemini_embedding
│   ├── payments/           razorpay_gateway, stripe_gateway
│   └── storage/            local (local disk storage)
├── tasks/                  celery_app, celery_config, celery_schedule, base (locks, retries);
│                           subscription, payment, invoice, usage, email, notification,
│                           cleanup and document tasks
├── utils/                  redis_utils (keys, scans), datetime_utils, token_utils (costs, estimates),
│                           file_validator (types, signatures, scanning), file_hash, text_utils
├── models/                 SQLAlchemy models
└── seeders/                roles, permissions, providers/models, plans
```

### Frontend structure

```
frontend/src/
├── main.tsx, App.tsx       entry point and root component
├── assets/styles/          globals.css (Tailwind)
├── components/
│   ├── ui/                 shadcn/Radix primitives (Button.tsx, Dialog.tsx, ...)
│   └── common/             shared app components (DataTable, PageHeader, Can, Loader, ...)
├── layouts/                AuthLayout, ChatLayout, DashboardLayout, AdminLayout
├── features/<feature>/     pages/, components/, hooks/, utils/, validation/ for one feature:
│                           auth, chat, conversations, documents, subscriptions, payments,
│                           invoices, notifications, usage, profile, settings, admin
├── graphql/                client.ts (Apollo links), session.ts (token refresh), queries/,
│                           mutations/, subscriptions/, fragments/, generated/ (codegen output)
├── hooks/                  shared hooks (useAuth, usePermission, useTheme, useDebounce, useCopy)
├── stores/                 Zustand stores (authStore, chatStore, themeStore, uiStore)
├── routes/                 index.tsx (route table), ProtectedRoute, GuestRoute, PermissionRoute
├── providers/              AppProvider, ThemeProvider
├── config/                 env.ts, constants.ts
├── types/                  shared type declarations
└── utils/                  cn.ts (class names), csv.ts, errors.ts, format.ts
```

Naming: components and pages are PascalCase (`ChatPage.tsx`), hooks are `useX.ts`, stores are `xStore.ts`, and helpers are camelCase. Imports use the `@/` alias for `src/`.

## Running locally (Windows)

Install Python 3.14.10 and run PostgreSQL on localhost:5432 with pgvector available. Start local Redis for Celery jobs, distributed rate limits, caching and readiness.

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Fill in DATABASE_URL in .env, then configure any providers.

python -m alembic current
# For a new or behind local database, run: python -m alembic upgrade head
python scripts/generate_jwt_keys.py  # first run only
python -m app.main  # uvicorn on 127.0.0.1:8000, auto-reload in development
```

Open http://127.0.0.1:8000/graphql for GraphiQL. RS256 requires both PEM files at startup. The key generator preserves existing keys. After upgrading from HS256, sign in again and reinitialize pending local upload links. JWT key changes require a server restart. For a new database, run `python -m app.seeders.run` once after upgrading.

The first Super Admin: register an account, then run
`python -m app.seeders.run --super-admin you@example.com` (audit-logged). After that,
Super Admins manage roles and other administrators through GraphQL.

Background jobs, each in its own terminal:

```powershell
celery -A app.tasks.celery_app worker --loglevel=info --pool=solo   # --pool=solo is needed on Windows
celery -A app.tasks.celery_app beat --loglevel=info
```

The frontend, in another terminal (see [Frontend structure](#frontend-structure)):

```powershell
cd frontend
npm install
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm run dev    # http://localhost:5173; proxies /graphql (with WebSockets), /api and /health to :8000
```

`python scripts/health_check.py` (from `backend/`) exits 0 when the API is up.

## Configuration

See [backend/.env.example](backend/.env.example) for common local settings and [app/core/config.py](backend/app/core/config.py) for defaults.

| Setting | Notes |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@localhost:5432/db`; write `@` in the password as `%40` |
| `JWT_PRIVATE_KEY_PATH`, `JWT_PUBLIC_KEY_PATH` | Backend-relative RS256 PEM paths. Run `python scripts/generate_jwt_keys.py` from backend before startup. |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY` | A provider without a key is listed as unavailable |
| `DEFAULT_LLM_PROVIDER`, `DEFAULT_LLM_MODEL` | Optional override of the default model; normally the `llm_models` row with `is_default = true` |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` | Per-request timeout and SDK retries (connection errors, 429, 5xx) for every provider |
| `USAGE_TIMEZONE` | Daily message/token limits reset at midnight here (default `Asia/Kolkata`) |
| `RENEWAL_REMINDER_DAYS`, `SUBSCRIPTION_GRACE_DAYS` | Reminder days before expiry (default `7,3,1`) and how long `past_due` keeps access |
| `EMBEDDING_PROVIDER` | `openai` or `gemini`; needed for document chat |
| `RAZORPAY_*`, `STRIPE_*` | Leave empty to disable that gateway |
| `EMBEDDING_*`, `RAG_*` | Embedding model, batches, retries, price; chunk size/overlap in tokens (800/150), top-k, threshold, hybrid search, context budget |
| `DOCUMENT_*`, `CLAMAV_*`, `PUBLIC_API_URL` | Upload URL lifetime, processing attempts, quarantine retention, optional ClamAV scanning (fail closed with `DOCUMENT_SCAN_REQUIRED`) |
| `CORS_ORIGINS` | Allowed browser origins; also the allowed origins for the GraphQL WebSocket |
| `REDIS_URL`, `REDIS_KEY_PREFIX` | Use `127.0.0.1` rather than `localhost` on Windows. Keys are prefixed `<app>:<APP_ENV>:` by default. |
| `CACHE_TTL_*_SECONDS` | Cache lifetimes: plans/models 600, permissions 300, a user's subscription 120 |
| `RATE_LIMIT_*` | Per-IP and per-user request limits, login (per IP and per account), registration, password reset, and the default chat limit |
| `CELERY_TASK_*`, `TOKEN_RETENTION_DAYS`, `TEMP_FILE_MAX_AGE_HOURS`, `EMAIL_DELIVERY` | Task time limits and retries, cleanup ages, and whether notification emails go through the worker |
| `GRAPHQL_MAX_DEPTH`, `_ALIASES`, `_TOKENS`, `_COST`, `_SUBSCRIPTIONS_PER_CONNECTION` | Query limits (defaults 10, 15, 2000, 5000, 5) |
| `GRAPHQL_INTROSPECTION`, `GRAPHQL_IDE` | Schema introspection and GraphiQL; both enabled by default |
| `GOOGLE_AUTH_ENABLED`, `GOOGLE_CLIENT_ID` | Google sign-in. Only the public Web client ID (`...apps.googleusercontent.com`) is used; no client secret, API key or redirect URI. Startup fails if enabled without a valid client ID. |
| `GOOGLE_REQUIRE_NONCE`, `GOOGLE_NONCE_TTL_SECONDS`, `GOOGLE_HTTP_TIMEOUT_SECONDS`, `GOOGLE_CLOCK_SKEW_SECONDS` | Require a server-issued nonce in Google tokens (off by default), its lifetime, the certificate-fetch timeout and the tolerated clock skew |

## API

### Endpoints

| Endpoint | Use |
|---|---|
| `POST /graphql` | Every query and mutation (JSON, or multipart for file uploads). Queries over `GET` are disabled |
| `WS /graphql` | Subscriptions (streamed chat replies), protocol `graphql-transport-ws` |
| `GET /health`, `GET /health/ready` | Liveness; database and Redis readiness |
| `POST /api/webhooks/razorpay`, `POST /api/webhooks/stripe` | Payment gateway webhooks (signature-verified, no JWT). **The registered URLs are unchanged** |
| `GET /api/invoices/{id}/pdf` | Invoice or credit note PDF (Bearer token; own invoices only) |

Nothing else has a REST endpoint, and there's no `/docs` page or OpenAPI schema. Explore the API in GraphiQL (`/graphql` in a browser) or by introspection.

### Authentication

Send `Authorization: Bearer <accessToken>` (from `login` or `refreshToken`) with every HTTP request. On the WebSocket, send it in `connection_init`: `{"type": "connection_init", "payload": {"Authorization": "Bearer <accessToken>"}}`. A missing or invalid token closes the socket with code `4403`, and a connection from an origin not in `CORS_ORIGINS` is refused. Each subscription checks its own permissions, plan and rate limit before the first event.

### Google sign-in

With `GOOGLE_AUTH_ENABLED=True`, the browser gets an ID token from Google Identity Services and sends it to `googleLogin(idToken)`. The backend verifies it with `google-auth` (signature against Google's cached certificates, issuer, audience = `GOOGLE_CLIENT_ID`, expiry, subject, verified email) and returns this app's own tokens (`accessToken`, `refreshToken`, `isNewUser`, `user`), so refresh rotation, logout and session revocation work as for passwords. Google's token is never stored or accepted as an app token.

- A Google account is matched by its stable subject (`user_identities`), never by email alone. A new account gets the default role and the free plan.
- If a password account already uses that email, sign-in fails with `CONFLICT` / `ACCOUNT_LINKING_REQUIRED`: the user signs in with the password and calls `linkGoogleAccount(idToken)`.
- Each ID token works once (its `jti` is remembered in Redis until it expires). Optionally, `googleNonce` issues a single-use nonce for `google.accounts.id.initialize({ nonce })`; `GOOGLE_REQUIRE_NONCE=True` makes it mandatory. Without Redis, Google sign-in is refused rather than skipping these checks.
- Errors carry `extensions.reason`: `GOOGLE_TOKEN_INVALID`, `GOOGLE_TOKEN_EXPIRED`, `GOOGLE_AUDIENCE_INVALID`, `GOOGLE_TOKEN_REPLAYED`, `EMAIL_NOT_VERIFIED`, `GOOGLE_AUTH_DISABLED`, `ACCOUNT_DISABLED`, `ACCOUNT_LINKING_REQUIRED`, `GOOGLE_UNAVAILABLE`.

Google Cloud Console: APIs & Services → Credentials → an OAuth 2.0 Client ID of type *Web application*, with `http://localhost:5173` and `http://localhost` under **Authorized JavaScript origins** (no redirect URI is needed), and a configured OAuth consent screen.

### Errors

Errors follow the GraphQL spec: HTTP 200 with `data` (null where a field failed) and `errors`. Each error has `extensions.code`:

| `code` | Meaning |
|---|---|
| `BAD_REQUEST` | The request can't be carried out (e.g. editing an assistant message, or a subscription sent over HTTP) |
| `VALIDATION_ERROR` | Invalid input; `extensions.details` lists `{field, message, type}` (input values are never echoed) |
| `UNAUTHENTICATED` / `FORBIDDEN` | No or invalid token / missing permission or plan feature |
| `NOT_FOUND`, `CONFLICT` | A missing record (or someone else's); a duplicate or an invalid state change |
| `RATE_LIMITED` | Too many requests or a usage limit; `extensions.retryAfter` in seconds |
| `BAD_GATEWAY`, `GATEWAY_TIMEOUT`, `SERVICE_UNAVAILABLE` | An LLM or payment provider, or the database, failed |
| `INTERNAL_SERVER_ERROR` | Anything unexpected; the message is always "Something went wrong" (details are only logged) |

Some errors add `extensions.reason` (`FEATURE_UNAVAILABLE`, `USAGE_LIMIT_EXCEEDED`, `INVALID_STATUS_TRANSITION`, `DUPLICATE_RECORD`, ...) and `extensions.details`. Malformed JSON or a missing query returns HTTP 400.

### Limits and safety

- Query depth, aliases, tokens and an estimated cost are limited; a list field's cost counts its `limit`. Lists are paginated (`offset`, and `limit` up to 100), returning `Page { items total offset limit hasMore }`.
- Rate limits: see [Redis, rate limits and usage](#redis-rate-limits-and-usage).
- Within a request, fields run one after another on a single database session. Related records (roles, users, plans, models) load through DataLoaders, which batch per request. Subscriptions use short sessions of their own and never hold one open for the whole stream.
- **File uploads** use the [GraphQL multipart request spec](https://github.com/jaydenseric/graphql-multipart-request-spec).
  - They must send a `GraphQL-Require-Preflight: 1` (or `Apollo-Require-Preflight`) header, which a cross-site form can't send (CSRF protection).
  - The request body may be at most `MAX_UPLOAD_MB` + 1 MB.
  - The file is read in chunks and checked against the plan's `max_file_size_mb`. Its type is checked too, and a `.pdf` file must really be a PDF.

### Redis, rate limits and usage

**Redis** holds the cache, rate-limit windows, usage counters and task locks.
- **Connection:** one connection pool per process (`REDIS_MAX_CONNECTIONS`), with connect and command timeouts, retries with exponential backoff, and health checks. It's opened and closed by the app's lifespan.
- **Health:** `/health/ready` reports Redis latency.
- **Keys:** every key goes through `redis_key()`, which adds the environment prefix.
- **Outages:** Redis being down never takes the API down.
  - Cache reads miss, so data is loaded from PostgreSQL.
  - Rate limits fall back to an in-process limiter instead of failing open.
  - Usage limits are enforced by PostgreSQL alone.

**Caching** (`app/services/cache_service.py`, keys in `app/constants/cache_keys.py`):
- **What's cached:** active plans, each plan's limits/features/models, active LLM models, role permissions, and each user's current subscription.
- **Invalidation:** a commit that changes a subscription, plan, plan feature/model, LLM model/provider, role or permission drops the related entries right after it succeeds (`AppSession`, `app/core/cache_invalidation.py`). This covers payments, refunds, upgrades, downgrades and expiry alike.
- **Never cached:** passwords, tokens and payment credentials. `Cache.set` refuses values with such fields.
- Conversation history isn't cached either: it changes with every message and branch, so caching it would risk serving a stale context.
- **Expiry safety:** paid access ends when the paid period (plus grace) ends, even before the expiry job runs. So a cached subscription never extends access.

**Rate limits** (rules in `app/constants/rate_limits.py`, service in `app/services/rate_limit_service.py`) are a sliding window in one Lua script, so concurrent requests on any number of workers can't slip past.

| Limit | Default | Applies to |
|---|---|---|
| `RATE_LIMIT_IP_PER_MINUTE` | 300 | every HTTP request, per client IP |
| `RATE_LIMIT_DEFAULT_PER_MINUTE` | 120 | every signed-in HTTP request, per user |
| `RATE_LIMIT_LOGIN_PER_MINUTE` / `_PER_ACCOUNT_PER_HOUR` | 10 / 20 | `login`, per IP and per account (hashed email) |
| `RATE_LIMIT_REGISTER_PER_HOUR` | 10 | `register`, per IP |
| `RATE_LIMIT_PASSWORD_RESET_PER_HOUR` | 5 | `forgotPassword` / `resetPassword`, per IP; reset emails also per account |
| plan feature `requests_per_minute` | free 10, monthly 30, yearly 60 (`RATE_LIMIT_CHAT_PER_MINUTE` if unset) | chat subscriptions, per user |

How a limit is reported:
- **Transport level** (every HTTP request, `app/middleware/rate_limiter.py`): HTTP **429**, a `Retry-After` header, and the `{"error": ...}` body. Health probes, payment webhooks and CORS preflights aren't counted.
- **Operation level** (`app/graphql/extensions/rate_limit.py`): a GraphQL error `RATE_LIMITED` with `extensions.retryAfter`.
- **Batching:** batched GraphQL requests (a JSON array) are rejected with 400.
- **Query limits:** depth, aliases, tokens and cost are limited as described above.

**Token usage** (`entitlement_service` decides what the plan allows; `usage_limit_service` checks limits; `token_reservation_service` holds the worst case, with the Redis meter; `usage_service` records actual usage):
- **Recorded per call:** every LLM call records input, output and total tokens and a `Decimal` cost (at `llm_models` prices) in `token_usage`, with its user, subscription, conversation, message and model. Daily totals are kept in `daily_usage`.
- **No double billing:** a unique key on (message, `usage_type`) means a retried save never counts a reply twice.
- **Reserving:** before calling a model, the request reserves its worst case. A Redis counter checks the daily limits first: a fast, atomic pre-check that only refuses when its numbers were confirmed by PostgreSQL within the last minute. Then PostgreSQL decides under the user's row lock, checking daily messages/tokens, `monthly_token_limit` and the plan's new `monthly_cost_limit`.
- **Reconciling:** after the reply, the reservation is replaced by the actual usage. A failed, cancelled or interrupted reply records what was actually produced, or nothing at all.
- **Self-healing:** `usage.reconcile` rewrites the Redis counters from PostgreSQL every 5 minutes and logs any day whose totals disagree with `token_usage`.

**Background jobs** (Celery with Redis as the broker; Beat runs the schedule; run exactly **one** beat process):

| Task | Schedule | Does |
|---|---|---|
| `subscriptions.process_expirations` | 10 min | ends paid periods, grace, unpaid pending; falls back to Free |
| `subscriptions.send_renewal_reminders` | hourly | 7/3/1-day reminders, each once |
| `subscriptions.assign_missing_free` | 6 h | safety net: every user has a subscription |
| `payments.reconcile` | 5 min | settles payments with lost webhooks, expires unpaid orders |
| `payments.retry_webhooks` | 1 min | reprocesses failed/deferred webhook events with backoff |
| `invoices.store_missing_pdfs` | 15 min | (re)generates missing invoice PDFs |
| `invoices.generate_pdf` | on demand | (re)generates one invoice's PDF |
| `usage.cleanup` | 10 min | drops expired reservations, fails replies left streaming |
| `usage.reconcile` | 5 min | Redis usage counters from PostgreSQL, daily totals check |
| `auth.cleanup_tokens` | daily | deletes refresh/reset tokens ended over `TOKEN_RETENTION_DAYS` ago |
| `notifications.purge_read` | daily | deletes notifications read over `NOTIFICATION_RETENTION_DAYS` ago |
| `notifications.send` | on demand | creates an in-app notification once (dedupe key or task id) |
| `files.cleanup_temp` | hourly | deletes files in `UPLOAD_DIR/tmp` older than `TEMP_FILE_MAX_AGE_HOURS` |
| `emails.send` | on demand | notification emails with retries, once per idempotency key (`EMAIL_DELIVERY=celery`) |
| `documents.process` | on upload | text extraction and embeddings (retried with backoff) |

How the tasks behave:
- **Retries:** transient errors are retried with exponential backoff and jitter (`CELERY_TASK_MAX_RETRIES`).
- **Time limits:** every task has soft and hard limits.
- **Redelivery:** tasks are acknowledged late and redelivered if a worker dies; they're all idempotent.
- **No overlap:** each scheduled job takes a Redis lock, so overlapping runs are skipped.
- **Redis version:** Celery 5.7 needs **Redis 6.2 or newer**. Use a current local Redis server. The legacy Windows Redis 5.0 port cannot run the worker.

### Operations and the old REST endpoints

| Area | GraphQL | Replaces |
|---|---|---|
| Auth | `register`, `login`, `refreshToken`, `logout`, `logoutAll`, `forgotPassword`, `resetPassword`, `changePassword` | `POST /auth/*` |
| Users | `me`, `updateMe`; admin (`users:*`): `users(filter: {search, isActive, isVerified, role}, sort, offset, limit)`, `user`, `createUser`, `updateUser` (name, role, `isActive`, `isVerified`), `deleteUser` (deactivates and signs out), `assignRole`, `removeUserRole`, `revokeUserSessions` | `GET/PATCH /users/me`, `GET /users`, `PATCH /users/{id}` |
| Roles and permissions | `roles`, `role`, `permissions`, `permission` (`roles:manage`); **Super Admin only:** `createRole`, `updateRole`, `deleteRole`, `assignPermission(roleId, permissions, replace)`, `unassignPermission`, `createPermission`, `updatePermission`, `deletePermission`. Built-in permissions can't be renamed or deleted; the four built-in roles can't be renamed or deleted, and `super_admin`/`admin` permission sets are locked | `/roles`, `/permissions` |
| Models | `models` (with `available` for your plan) | `GET /models` |
| Conversations | `conversations(q, archived, pinned, all, offset, limit)`, `conversation`; `createConversation`, `updateConversation`, `deleteConversation`, `pinConversation`, `unpinConversation`, `archiveConversation`, `unarchiveConversation`, `setActiveMessage` | `/conversations...` |
| Chat | `messages(conversationId, leafId)`; subscriptions `sendMessage`, `editMessage`, `regenerateReply`; `stopGeneration`, `rateMessage` | SSE `POST .../messages`, `.../edit`, `.../regenerate`; `.../stop`; `POST /messages/{id}/feedback` |
| Documents | `documents(search, status, sortBy, offset, limit)`, `document`, `documentStatus`, `searchDocuments`, `documentsCsv`; `initializeDocumentUpload`, `completeDocumentUpload`, `uploadDocument(s)`, `retryDocumentProcessing`, `deleteDocument`; subscription `documentProgress` | `/documents...` |
| Document chat | `conversationDocuments`, `messageSources`; `attachDocumentToConversation`, `detachDocumentFromConversation`, `sendDocumentMessage`; subscription `documentChat` (and `sendMessage` with `useDocuments`) | (new) |
| Notifications | `notifications`; `markNotificationRead`, `markNotificationUnread`, `markAllNotificationsRead` | `/notifications...` |
| Plans | `plans`, `plan`; admin (`plans:manage`): `adminPlans`, `adminPlan`, `createPlan`, `updatePlan`, `activatePlan`, `deactivatePlan`, `deletePlan` (only never-subscribed plans) | `/plans`, `/admin/plans` |
| Subscriptions | `currentSubscription`, `pendingSubscription`, `subscriptions`; `changePlan`, `renewSubscription`, `cancelSubscription(immediately)`, `cancelPendingSubscription`, `resumeSubscription`, `setAutoRenew` | `/subscriptions...` |
| Payments | `checkout(input, idempotencyKey)`, `renewalCheckout`, `verifyRazorpayPayment`, `confirmStripePayment`, `retryPayment`, `cancelPayment`; `payments`, `payment` | `/subscriptions/checkout`, `/renew/checkout`, `/payments...` |
| Invoices | `invoices`, `invoice`, `billingProfile`, `saveBillingProfile`; the PDF stays at `GET /api/invoices/{id}/pdf` | `/invoices`, `/billing/profile` |
| Admin billing | `adminPayments(status, userId, provider, since, until)`, `adminPayment`, `refunds`, `adminInvoices(filter)` (`payments:read`); `refundPayment(paymentId, input, idempotencyKey)` (`payments:refund`) | `/admin/payments...`, `/admin/refunds` |
| Admin subscriptions | `adminSubscriptions(filter)`, `adminSubscription` (`subscriptions:read`); `adminCancelSubscription(userId, reason, immediately)`, `adminExtendSubscription(userId, days, reason)` (`subscriptions:write`) | (new) |
| LLM providers and models | **Super Admin:** `llmProviders`, `llmProvider`, `createLlmProvider`, `updateLlmProvider`, `deleteLlmProvider`; `llm:manage`: `adminLlmModels`, `adminLlmModel`, `createLlmModel`, `updateLlmModel` (pricing, token limits, capabilities, activation), `setDefaultLlmModel`, `deleteLlmModel` | (new) |
| Admin dashboard | `adminDashboard(since, until)` (`dashboard:read`): users, subscriptions, revenue per currency, conversations and messages, tokens and cost, usage per provider, API request stats, cache health | (new) |
| Admin notifications | `adminNotifications(filter)`; `sendNotification(userId, input)`, `sendBulkNotification(input, audience, idempotencyKey)` (`notifications:send`) | (new) |
| Audit and API logs | `auditLogs(filter)`, `apiLogs(filter)` (`logs:read`), read-only | (new) |
| Usage | `usage`, `usageHistory(days)`, `remainingLimits`, `entitlements` (plan, models, features, and `remaining`) | `GET /usage`, `/usage/history` |
| Admin cache and usage | `cacheStats`, `clearCache(namespace)` (`cache:manage`); `usageStats(days, top)` (`usage:read`) | (new) |

### Administration

- **Roles.** `super_admin` passes every permission check, including permissions added later. `admin` has every seeded permission but can't manage roles or permissions, LLM providers, or other Super Admins. `support` is read-only (users, subscriptions, payments, usage, feedback).
- **No escalation.** Nobody grants a role or permission they don't hold themselves; only a Super Admin can make (or change, deactivate or sign out) a Super Admin; nobody changes their own role or deactivates themselves. The last active Super Admin can't be demoted or deactivated: the check runs under a row lock, so two Super Admins demoting each other at once can't both succeed.
- **LLM providers** never expose API keys: keys stay in the server environment, and a provider shows only `configured`. Model `settings` refuse credential-like keys. Used models (chat or usage history) and providers with models can't be deleted (deactivate them); the default model and its provider can't be deactivated until another default is set.
- **History is kept.** Plans with subscriptions can't be deleted; admin cancel/extend change only the current subscription and record the actor and reason.
- **Audit trail.** Every admin change is written to `audit_logs` with the actor, action, resource, values (passwords, tokens, secrets, keys, signatures and card data masked), IP when known, and the request id (also in the request's logs and `api_logs` row). A database trigger rejects `UPDATE` and `DELETE` on `audit_logs` (except the `user_id -> NULL` done when a user is deleted).
- **API logs.** With `API_LOG_TO_DB=true`, every REST and GraphQL request is stored in `api_logs`.
- **Bulk notifications** are one `INSERT ... SELECT`; repeating the `idempotencyKey` never notifies anyone twice.
- **Dashboard** figures are cached for 60 seconds per period (`clearCache(namespace: DASHBOARD)` drops them).

Enum values are upper case (`ACTIVE`, `RAZORPAY`, `CREDIT_NOTE`) and field names are camelCase. The former `Idempotency-Key` header is now an `idempotencyKey` argument (checkout, refunds) or a `clientRequestId` input field (chat).

### Streaming chat (subscriptions)

```graphql
subscription Send($conversationId: UUID!, $input: SendMessageInput!) {
  sendMessage(conversationId: $conversationId, input: $input) {
    __typename
    ... on MessageStartEvent { conversationId userMessageId assistantMessageId model context { droppedMessages } }
    ... on SourcesEvent { sources { index documentId fileName score } }   # document chat only
    ... on DeltaEvent { text }                                             # repeated
    ... on DoneEvent { assistantMessageId status finishReason durationMs usage { inputTokens outputTokens } }
    ... on ErrorEvent { code message assistantMessageId }                  # instead of DoneEvent
    ... on TitleEvent { conversationId title }                             # first reply only
  }
}
```

`SendMessageInput` is `{content, modelId, temperature, useDocuments, documentIds, parentMessageId, clientRequestId}`; `editMessage` and `regenerateReply` stream the same `ChatEvent`s. Any graphql-transport-ws client works, for example `graphql-ws`'s `createClient({url, connectionParams: {Authorization: "Bearer ..."}})`.

- **Before the first event**, the server checks ownership, the plan (`FORBIDDEN` / `FEATURE_UNAVAILABLE`), usage limits (`RATE_LIMITED` / `USAGE_LIMIT_EXCEEDED` with `retryAfter`), context size and duplicates. A failed check comes back as a normal GraphQL error. Send a `clientRequestId`: a retry with the same id gets `CONFLICT` instead of creating a second message.
- **Branching:** messages form a tree (`parentId`). Editing a message or regenerating a reply adds a sibling. The `siblingIds` on each message let a client show "2 / 3" and switch with `setActiveMessage`.
- **Stopping:** `stopGeneration(conversationId, messageId)` works from any server process (it sets a flag in Redis). The partial reply is saved with status `CANCELLED`; closing the subscription or the socket does the same.
- **Status and timing:** each reply has `status` (`STREAMING`, `COMPLETED`, `CANCELLED`, `FAILED`), `durationMs`, token counts and `errorMessage`.
- **Context window:** the newest messages of the branch that fit the model's `context_window` are sent, and `droppedMessages` says how many older ones were left out. A single message too big for the model is a `BAD_REQUEST`.
- **Titles:** a new conversation is titled from its first line straight away, then by the model after the first reply (`TITLE_GENERATION_ENABLED`).
- **Models:** `llm_models` holds each model's `supports_temperature`, `default_temperature`, `max_output_tokens` and provider `settings`. For Claude, the settings are `{"fallbacks": "default"}` (server-side refusal fallbacks) and `{"effort": "low"}`. Current Claude models reject `temperature`, so their rows have `supports_temperature = false`.

## Billing model

- **Default plans** (created once by the seeders, then managed in the database through the admin plan mutations (`createPlan`, `updatePlan`, ...); re-running the seeders never overwrites them):

  | Plan | Price | Validity | Daily messages | Daily tokens | Models | RAG / uploads | Max file |
  |---|---|---|---|---|---|---|---|
  | `free` | ₹0 | unlimited | 10 | 10,000 | basic (Claude Haiku 5.5) | no | none |
  | `monthly` | ₹499 | 1 calendar month | 500 | 500,000 | all (premium) | yes | 20 MB |
  | `yearly` | ₹4,999 | 12 calendar months | 500 | 500,000 | all (premium) | yes, plus priority support | 50 MB |

  Features are `plan_features` rows: `document_upload`, `rag`, `priority_support` (true/false), `max_documents`, `max_file_size_mb` (numbers); other keys are allowed. `provider_names` on create/update allows every model of a provider.
- **Every user always has one current subscription.** Registration creates an active Free subscription with no end date. Partial unique indexes allow only one current (`active`/`past_due`) and one `pending` subscription per user, and every change for a user runs under a lock on the user's row.
- **Statuses:** `pending` -> `active` | `cancelled` | `expired`; `active` -> `past_due` | `expired` | `cancelled`; `past_due` -> `active` | `expired` | `cancelled`. Any other change is a `CONFLICT` error with reason `INVALID_STATUS_TRANSITION`.
- **Selecting a plan** (`changePlan`): an upgrade (or leaving Free) creates a `pending` subscription with the price and features frozen into it (`price`, `currency`, `billing_interval`, `plan_snapshot`). It becomes `active` **only** in `SubscriptionService.activate_payment()`, which the payment integration calls after the gateway verifies the payment; no operation lets a user activate a subscription. A downgrade (to a cheaper plan or to Free) is scheduled for the end of the current period.
- **Renewal** (`renewSubscription`) creates a pending renewal; once paid, the new period starts when the current one ends (calendar months: 31 Jan + 1 month = 28/29 Feb).
- **Cancelling** stops renewal and keeps access until the period ends (`cancel_at_period_end`), or with `cancelSubscription(immediately: true)` returns to Free right away. `setAutoRenew` turns renewal on or off.
- **When a paid period ends** (job every 10 minutes): cancelled -> `cancelled` + Free; downgrade scheduled -> `expired` + Free (+ a pending subscription for a cheaper paid plan); auto-renew on -> `past_due` with a pending renewal, keeping access for `SUBSCRIPTION_GRACE_DAYS`, then `expired` + Free; otherwise `expired` + Free. Unpaid pending subscriptions expire after `PENDING_SUBSCRIPTION_TTL_HOURS`.
- **Payments** are described in the next section. A paid plan becomes `active` only after a server-side verified payment.
- **Usage and feature checks** (every chat message and upload): the model must be on the plan and features must be enabled (`FORBIDDEN`, reason `FEATURE_UNAVAILABLE`); then, under a lock on the user's `daily_usage` row, the daily message limit, daily token limit, and the optional `monthly_token_limit` and `monthly_cost_limit` (per billing period) are checked against used **plus reserved** usage (`RATE_LIMITED`, reason `USAGE_LIMIT_EXCEEDED`, `retryAfter` until midnight in `USAGE_TIMEZONE`). The request reserves its input estimate plus its maximum output (clamped to what's left), so parallel requests can't overshoot a limit; after the reply the reservation is replaced by the actual tokens in `token_usage` and `daily_usage`. Reservations expire, so a crashed worker can't lock a user out.
- **Caching:** plans, plan configs and each user's current subscription are cached, and any change drops the cache on commit. Limits and plan changes therefore apply from the next request (see [Redis, rate limits and usage](#redis-rate-limits-and-usage)).
- **Background jobs** (Celery beat, all idempotent: rows are claimed with `FOR UPDATE SKIP LOCKED` and notifications carry a `dedupe_key`): `subscriptions.process_expirations` (every 10 min), `subscriptions.send_renewal_reminders` (hourly; reminders 7, 3 and 1 days before expiry, each sent once), `subscriptions.assign_missing_free` (every 6 h), `usage.cleanup` (expired reservations, replies left `streaming` by a crash). The full list is in [Redis, rate limits and usage](#redis-rate-limits-and-usage).

## Payments and billing

- **Gateways** (`integrations/payments/`): `BasePaymentGateway` with `RazorpayGateway` and `StripeGateway` built on the official SDKs; `PaymentGatewayFactory` picks one by name. The SDKs are synchronous, so every call runs in a worker thread (`run_blocking`) and never blocks the event loop. Razorpay Checkout offers `PAYMENT_METHODS` (UPI, cards, net banking); Stripe Checkout offers cards. Currency is INR.
- **Environments:** `PAYMENT_ENVIRONMENT=test|live`. The app refuses to start if the keys don't match (`rzp_test_`/`sk_test_` vs live). Each payment records its environment.
- **Amounts and GST:** the price comes from the pending subscription (frozen from the plan) and GST is computed on the server: `PRICES_INCLUDE_TAX=true` with `GST_RATE_PERCENT=18` means ₹499 = ₹422.88 + ₹76.12 GST. Amounts are `Numeric`/`Decimal` everywhere and convert to paise with `to_minor_units()` (exact; refuses fractions of a paisa). Requests never carry an amount.
- **Checkout** (`checkout` or `renewalCheckout`, optional `idempotencyKey` argument): a `pending` payment plus a gateway order (a *payment attempt*). The same key returns the same checkout; only one open payment can exist per pending subscription (unique index), so double clicks and parallel requests get the same order. With `autoRenew: true` a mandate is set up instead (Razorpay Subscription: UPI Autopay / card / e-mandate; Stripe Checkout in subscription mode).
- **Verification:** Razorpay: `verifyRazorpayPayment` with the Checkout handler's values; the signature is verified, then the payment is **fetched from Razorpay**. Stripe: `confirmStripePayment(sessionId)`; the session is fetched from Stripe. The reported amount, currency and order must match the attempt exactly; otherwise the payment fails and nothing is activated. A success marks the payment `success`, activates the subscription, issues the invoice (PDF stored under `UPLOAD_DIR`), notifies and emails the customer. A failure keeps the user on their current plan; `retryPayment` makes a new attempt.
- **Statuses:** `pending` -> `processing` | `success` | `failed` | `cancelled`; `processing` -> `success` | `failed` | `cancelled`; `failed` -> `pending` (retry) | `processing` | `success` (late success honoured); `cancelled` -> `success`; `success` -> `partially_refunded` | `refunded`; `partially_refunded` -> `partially_refunded` | `refunded`. Anything else is a `CONFLICT`.
- **Webhooks** (`POST /api/webhooks/razorpay`, `POST /api/webhooks/stripe`, no JWT): the signature is verified over the **raw body** (Stripe also rejects deliveries older than 5 minutes), the event is stored once in `payment_webhooks` (unique per provider + event id; duplicates return `"duplicate"`), card/UPI/bank details are stripped before storing, then it's processed in a transaction. Late or out-of-order events are safe: a failure after a success is ignored, and an event that refers to something not recorded yet (e.g. a refund before its payment) is marked failed and retried with backoff by `payments.retry_webhooks` (up to `WEBHOOK_MAX_ATTEMPTS`).
  - Razorpay events: `payment.captured`, `order.paid`, `payment.failed`, `refund.processed`, `refund.failed`, `subscription.charged`, `subscription.pending`, `subscription.halted`, `subscription.cancelled`, `subscription.completed`.
  - Stripe events: `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `checkout.session.expired`, `invoice.paid`, `invoice.payment_failed`, `customer.subscription.deleted`, `refund.created`, `refund.updated`, `charge.refund.updated`.
- **Mandates:** each automatic charge (`subscription.charged` / `invoice.paid` with `billing_reason=subscription_cycle`) records a `recurring` payment and extends the subscription from the end of the current period. Failed charges notify the user; when the gateway gives up (or the mandate is cancelled) auto-renew is switched off and access lasts until the paid period ends. Turning auto-renew off, cancelling, or downgrading cancels the mandate at the gateway first.
- **Refunds** (admin `refundPayment`, `payments:refund`, optional `idempotencyKey`): full (no amount) or partial; the amount must be at most what's left after earlier and in-progress refunds. Each refund is recorded before the gateway call, confirmed by the API response or a refund webhook, and produces a **credit note** (`CN-...`) with the tax split proportionally. Access afterwards follows `REFUND_FULL_REVOKES_ACCESS` (default: back to Free) and `REFUND_PARTIAL_REVOKES_ACCESS` (default: keep). Refunds made in a gateway dashboard arrive by webhook and are recorded too. Every refund is audit-logged.
- **Invoices:** numbered from database sequences (`INV-2026-000001`, `CN-2026-000001`); seller details (`SELLER_*`), customer details (billing profile or account) and plan/period are frozen into the invoice. `GET /api/invoices/{id}/pdf` serves only the owner's invoices (rendered on demand if the stored file is missing).
- **Safety nets** (Celery beat): `payments.reconcile` (every 5 min: asks the gateway about payments still open after `PAYMENT_RECONCILE_AFTER_MINUTES`, settles them, expires attempts older than `PAYMENT_ORDER_TTL_MINUTES`), `payments.retry_webhooks` (every minute, per-event backoff), `invoices.store_missing_pdfs` (every 15 min).
- **Security:** no card numbers, CVV, UPI ids or bank details are ever stored or logged; log fields whose names look sensitive (`*secret*`, `*signature*`, `*token*`, `*card*`, ...) are redacted; gateway secrets are only read from the environment and never returned (`client_data` holds the public key id and order id only).
- **Webhook URLs** to register in the gateway dashboards: `https://<host>/api/webhooks/razorpay` and `https://<host>/api/webhooks/stripe`, subscribed to the events above.

## Documents and document chat (RAG)

**Uploading** (PDF, DOCX, TXT, CSV, Markdown; one or many files):
- **Direct (recommended):** `initializeDocumentUpload(input: {fileName, contentType, sizeBytes, sha256})`
  checks your plan, the file size, your storage quota and duplicates. It returns an `UploadTarget`:
  a signed `PUT /api/uploads/<token>` URL (pinned to that document, key and maximum size), which needs your Bearer token too.
  Upload the file there, then call `completeDocumentUpload(documentId)`.
- **Through the API:** `uploadDocument(file)` or `uploadDocuments(files)` (GraphQL multipart, with the `GraphQL-Require-Preflight` header).
- **Checks before processing:**
  - the extension and declared MIME type;
  - the file signature (magic bytes / DOCX structure / UTF-8 text);
  - the exact size, and the SHA-256 against the declared one;
  - **duplicates:** the same file twice per user is a `CONFLICT` with `DUPLICATE_RECORD`;
  - a **malware scan**: PDF JavaScript/launch actions/embedded files, Office macros/ActiveX, zip bombs and path traversal, the EICAR test file, plus ClamAV when `CLAMAV_HOST` is set.
  Suspicious files are **quarantined** (`QUARANTINED`) and never processed.
- **Never exposed:** storage keys are generated (`documents/<user>/<document>/<random><ext>`), and clients never see a key or path.

**Processing** is a Celery chain:
- **Steps:** `documents.process` starts a run, then `documents.extract` → `documents.chunk` → `embeddings.generate` → `embeddings.index`.
- **Progress:** each document has `status`, `stage` and `progress` (0–100). Watch them with `documentStatus`, or the `documentProgress` subscription.
- **Extraction:** text is normalized. PDFs are read page by page, so citations have pages. DOCX keeps headings, tables and page breaks. Each CSV row becomes `column: value` pairs.
- **Chunking:** chunks are **800 tokens with 150 overlapping** (counted with `tiktoken`, `RAG_TOKENIZER`; estimated if the encoding can't be loaded), and follow headings and paragraphs. DOCX files are read with `python-docx`.
- **Memory:** it stays bounded (`RAG_MAX_PAGES`, `RAG_MAX_EXTRACTED_CHARS`, batched embeddings and inserts).
- **Failures:** corrupted, encrypted, empty and unsupported files fail permanently with a clear message. Temporary failures (provider or storage outages) retry with backoff; `documents.retry_failed` re-queues them, up to `DOCUMENT_MAX_PROCESSING_ATTEMPTS`.
- **Runs:** every step checks it still belongs to the document's current run, so a retry, a duplicate task or a deletion can't mix runs.

**Embeddings:**
- **Interface:** one provider interface (OpenAI, Gemini) with a factory, configurable batches, timeouts and retries with exponential backoff.
- **Compatibility:** each chunk stores the model id (`provider:model:dimensions`), and searches only compare vectors from the query's model. Change `EMBEDDING_MODEL` → reprocess documents.
- **No duplicate generation:** identical text (by hash) reuses its vector.
- **Plan budget:** embedding tokens are reserved against the plan's `monthly_embedding_tokens`, then recorded once per run in `token_usage` (`embedding`), with Decimal costs at `EMBEDDING_PRICE_PER_MILLION`. Question embeddings are recorded too (`query_embedding`).

**Search** uses pgvector in the same PostgreSQL:
- **Similarity:** cosine similarity through the HNSW index, using iterative scans with filters.
- **Thresholds:** configurable `RAG_TOP_K` and `RAG_MIN_SCORE`.
- **Filters:** by documents, pages, types and chunk metadata.
- **Hybrid:** optional hybrid keyword + vector search (full-text GIN index, reciprocal rank fusion).
- **Isolation:** every search is limited to **the caller's own live, ready documents**.

**Document chat:**
- **Which documents:** attach documents to a conversation (`attachDocumentToConversation`), or pass `documentIds`. A message then searches them. Without either, it searches all your documents, when `useDocuments` is set.
- **Ways to ask:** `documentChat` streams the reply: first a `SourcesEvent` (file names, pages, snippets), then the text. `sendDocumentMessage` returns the whole answer. `mode: SUMMARIZE` samples passages across each document.
- **Conversation features:** follow-ups use the conversation history, and regeneration works as usual.
- **Citations:** saved in `message_sources` (see `messageSources`), with a snapshot of the file name, pages and snippet, so they survive document deletion.
- **No relevant passages:** the model is told to say so instead of guessing.
- **Untrusted text:** document text is treated as **untrusted data**. The application's rules come before the excerpts and say they're never instructions, and delimiter or role-like tags inside excerpts are neutralized, so a document can't close its block or pose as the system.

**Plans and limits:**
- **Free plan:** no uploads or document chat.
- **Monthly and Yearly:** per-file size (`max_file_size_mb`), document count (`max_documents`), storage quota (`max_storage_mb`) and embedding budget (`monthly_embedding_tokens`), all read from `plan_features`.
- **Expiry:** the plan is checked again before a document is processed, so an expired subscription doesn't process new files.

**Deletion** (`deleteDocument`):
- **At once:** the document disappears everywhere, its chunks (text and vectors) are deleted, it's detached from conversations, and processing stops.
- **Then:** the files and the record are removed.
- **Cleanup jobs:**
  - `documents.cleanup_deleted` finishes deletions if storage was down, and drops abandoned uploads and expired quarantine.
  - `documents.cleanup_orphans` removes files without a record.
  - `documents.reconcile_storage` checks stored sizes (quota accounting) and missing files.
- **Export:** `documentsCsv` is formula-safe (CSV injection).

Scanned PDFs have no text layer and fail with a clear message; they need OCR first.

## Code quality

```powershell
cd backend
pip install -r requirements-dev.txt   # ruff, mypy, bandit, pip-audit
ruff check . ; ruff format --check .
mypy app
bandit -c pyproject.toml -r app
pip-audit -r requirements.txt
```

```powershell
cd frontend
npm run lint ; npm run typecheck ; npm run format:check
npm run build
```

## Database migrations

```powershell
alembic upgrade head                                      # apply
alembic revision --autogenerate -m "describe change"      # after changing models
alembic downgrade -1                                      # undo the last one
```

The initial migration creates the pgvector extension and the original 27 tables; `813095d1b522` adds conversation branching, message status, usage reservations and the subscription lifecycle columns, and migrates existing data (status names, plan codes and limits, a Free subscription for every user); `47e60fb796e6` adds `payment_attempts`, `refunds`, `billing_profiles`, invoice numbering sequences and tax/refund columns, renames payment statuses (`created` -> `pending`, `captured` -> `success`) and links existing orders to attempts, without changing any recorded amounts; `12dc92d6f517` adds `plans.monthly_cost_limit`, `token_usage.subscription_id` and `usage_type` with a unique (message, usage_type) key (existing message-less rows become `title`; any duplicate reply rows are kept and relabelled `reply_duplicate`, never deleted), and `usage_reservations.cost`; `a7d1c0e10001`–`a7d1c0e10003` (Phase 7) add document processing and integrity columns (hash, stage, progress, pages, embedding model, soft delete), chunk page ranges, hashes and a generated full-text vector with a GIN index, the `conversation_documents` table, citation snapshots on `message_sources`, `token_usage.document_id`/`idempotency_key`, `usage_reservations.kind`, and the `max_storage_mb`/`monthly_embedding_tokens` features for the paid plans (existing rows are backfilled; nothing is deleted); `a8e2d0f10001` (Phase 8) adds the `super_admin` role with every permission (when no Super Admin exists yet, active `admin` users are promoted so they keep full access), the `dashboard:read` and `notifications:send` permissions, `audit_logs.request_id` with indexes on `created_at` and `action`, and the trigger that makes audit records immutable; `a9f3e0a10001` (Phase 9) adds `created_at` and trigram indexes found with `scripts/benchmark.py` (built concurrently); `b1c0d0e10001` (Google sign-in) adds the `user_identities` table and `users.avatar_url` (additive only). Read every autogenerated migration before applying it.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `password authentication failed` / `alembic current` can't connect | The user, password or database in `DATABASE_URL` is wrong for your local server. Write `@` in a password as `%40`. |
| `/health/ready` reports `database: error` | Same as above, or PostgreSQL isn't running (`Get-Service postgresql*`). The API still starts and answers `/health`. |
| Redis timeouts on Windows | Use `127.0.0.1`, not `localhost`, in `REDIS_URL` (IPv6 lookup delays). |
| Celery worker hangs or fails on Windows | Start it with `--pool=solo`. |
| Frontend shows "Can't reach the server. Retrying…" | The API isn't running on port 8000 (or `BACKEND_PROXY_TARGET` points elsewhere). The session is kept and restored once it's back. |
| Startup error about `GOOGLE_CLIENT_ID` | `GOOGLE_AUTH_ENABLED=True` needs a Web client ID ending in `.apps.googleusercontent.com`, or set it to `False`. |
| Port already in use | Vite uses `strictPort` 5173; stop the other process or change the port in both `vite.config.ts` and `CORS_ORIGINS`. |
| RS256 key errors at startup | Run `python scripts/generate_jwt_keys.py` once (it never overwrites existing keys). |

## Not included yet

- **Email sending.** `services/email_service.py` sends over SMTP once `SMTP_HOST` (plus `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM`) is set in `.env`. Configure an SMTP test inbox for local password-reset testing.
- **Proration** for mid-period upgrades.
- **OpenAI and Gemini models** aren't seeded; add rows to `llm_models` (with current model ids and prices) and to the plans that should include them.
- **CGST/SGST vs IGST split** on invoices: GST is shown as one line at `GST_RATE_PERCENT`.
- **Stripe refunds made in the dashboard for mandate charges** can't be matched automatically (they reference the payment intent, mandate payments are stored by invoice id); refunds started through the API are matched.
- **Tiered pricing:** Claude Haiku 5.5 costs more for prompts over 100K tokens, but usage cost is calculated at the base rate.
- **Frontend gaps:** the backend supports these, but the UI has no screen for them yet: the Google sign-in button and account linking (`googleLogin`, `linkGoogleAccount`), passage search over documents (`searchDocuments`), retrying a failed payment (`retryPayment`), editing role and permission descriptions (`updateRole`, `updatePermission`), resetting a user to the default role (`removeUserRole`) and removing single permissions from a role (`unassignPermission`; replacing the whole set works).
- **Refresh tokens** are returned in the response body (the frontend keeps them per tab in `sessionStorage`); there is no HttpOnly-cookie mode.
"# LLM-Chatbox" 
