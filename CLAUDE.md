# Record-Social

Social platform where groups vote on albums and listen to them together. FastAPI + SQLAlchemy 2 + PostgreSQL, managed with `uv`. All backend code lives in `backend/`.

These are the project's standards. Follow them when writing code, and check changes against them when reviewing.

## Commands

Run from `backend/`:

```bash
uv sync                    # install deps (incl. dev group)
uv run ruff check .        # lint (rules pinned in pyproject.toml)
uv run pytest              # full suite; needs Docker running (testcontainers starts Postgres 18)
uv run uvicorn app.main:app --reload   # dev server on :8000
uv run alembic upgrade head   # apply migrations; the app never touches the schema on startup
uv run -m app.db.reset     # dev only: delete all data and rebuild the tables
```

## Architecture: endpoint → service → repository

Each layer has one job. Code in the wrong layer is a review finding.

| Layer | Location | Does | Never does |
|-------|----------|------|------------|
| Endpoint | `app/api/v1/endpoint/` | Parse the request, build `XService(XRepository(db))`, call one service method, map domain exceptions to `HTTPException` | Query the DB, call repository methods directly, contain business rules |
| Service | `app/services/` | Business rules and authorization, translate `NoResultFound`/`IntegrityError` into domain exceptions, return DTOs via `Model.model_validate(orm_obj)` | Raise `HTTPException`, import FastAPI |
| Repository | `app/repositories/` | Database reads/writes, return ORM models, let `NoResultFound` propagate | Check permissions, raise HTTP or domain errors, know about the current user |

- Domain exceptions live in `app/exceptions/<domain>_exceptions.py`, one file per domain. Add new ones there rather than raising bare `Exception` or `ValueError`.
- Endpoints accept request DTOs and return response DTOs from `app/schemas/<domain>_dto.py`. Never return an ORM model from an endpoint; that's how fields like `hashed_password` leak.
- Response DTOs use `model_config = {"from_attributes": True}`.
- Status code mapping used so far: not found → 404, duplicate/unique conflict → 409, authenticated but not allowed → 403, bad/missing credentials → 401.

## Authorization

Most of the risk in this app is one user acting on another user's or group's data.

- **Every route requires `CurrentUser` unless it's deliberately public.** A public route must be added to `PUBLIC_ROUTES` in `tests/integration/routers/test_auth_guard.py` with a comment saying why. That test fails for any unlisted route that doesn't return 401 without a token.
- **Authorization rules live in the service**, as in `GroupService._authorize_owner`. Don't check ownership in endpoints.
- **Load the resource, then decide:** "not found" (404) is decided before "not allowed" (403).
- **Identity comes from the token, never the request body.** Fields like `owner_id`, `user_id` or `voter_id` are set from `current_user`, not from client input (prevents mass assignment).
- **Group-scoped actions check membership, not just login.** Viewing or adding to a group's candidate pool, or voting, requires the caller to be a member of that group; owner-only actions require the owner.
- Credential failures return the same generic message regardless of cause (see `InvalidCredentialsError` and `deps._credentials_exception`). Don't add messages that reveal whether a username exists.

## Data integrity

- Uniqueness rules (one vote per user per album per pool, one membership per user per group, unique group names) are enforced by a **database unique constraint**, not only an application check, so concurrent requests can't both succeed. The service catches `IntegrityError`, calls `rollback()`, and raises a domain exception.
- An operation that writes several rows (e.g. create group + add owner membership) must commit **once**. Don't chain repository methods that each commit, or a failure halfway leaves partial data.
- New foreign keys state their `ondelete` behaviour deliberately (cascade vs. restrict), and the relationship's `cascade` setting matches it.
- Avoid N+1 queries when listing related rows (members of a group, candidates in a pool); use `selectinload`/`joinedload` or a single query.
- A model change comes with an Alembic migration in the same PR (`uv run alembic revision --autogenerate -m "..."`, then review it). New models are imported in `app/models/__init__.py`.
- No raw SQL built with string formatting or f-strings.

## Security and config

- Config comes from environment variables via `app/core/config.py`. Required secrets use `_require_env` so the app fails fast at startup. No hard-coded secrets, keys or credentials anywhere, including tests (tests use the placeholder values in `conftest.py`).
- Passwords: `SecretStr` in request DTOs, with a `max_length`, hashed only through `app/core/security.py`. Never log, return or compare plaintext.
- JWTs are created and decoded only through `app/core/security.py`.
- Logging uses module loggers (`logging.getLogger(...)`) with structured `extra={...}`. Never log passwords, password hashes, tokens or the `Authorization` header.

## Tests

The suite runs against a real Postgres 18 via testcontainers. Each test runs in a transaction that is rolled back afterwards.

- New service logic → unit tests in `tests/unit/services/`. New repository methods → `tests/unit/repositories/`. New routes → integration tests in `tests/integration/routers/`.
- Route tests cover the happy path **and** the unauthenticated (401), forbidden (403) and not-found (404) cases that apply.
- Build data with the helpers in `tests/factories.py`; don't construct ORM rows by hand in tests.
- Auth in tests:
  - `login_as(user)` for business-rule tests where *who* is calling matters but *how they authenticated* doesn't.
  - `auth_headers(user_id)` (`tests/auth_helpers.py`) for tests of the real auth chain. Never use `login_as` to test token handling; it bypasses it entirely.
- A bug fix comes with a test that fails without the fix.
- Don't skip, `xfail` or delete a failing test to make CI green.

## Style

- Type hints on all function signatures; return types say what is actually returned (no `Optional` when the function never returns `None`).
- Lint with ruff using the rules pinned in `backend/pyproject.toml`; CI fails on any lint error. Don't add blanket `# noqa` without a rule code.
- Dependencies are added with `uv add` so `uv.lock` stays in sync. Test and lint tools (pytest, ruff, httpx, testcontainers) go in the `dev` group (`uv add --dev`), not the runtime dependencies.

## Commits and PRs

- Conventional Commits, `type(scope): description`, with the domain scopes listed in `README.md` (`user`, `group`, `album`, `vote`, `auth`, `infra`, `deps`, `ci`). Add a new scope to the README when introducing a new domain.
- Branches follow the same types: `feat/...`, `fix/...`, `chore/...`, `test/...`.
- One logical change per commit and per PR.
