# Record Social

[![Backend CI](https://github.com/mark-ngo203/Record-Social/actions/workflows/backend-ci.yml/badge.svg?branch=main)](https://github.com/mark-ngo203/Record-Social/actions/workflows/backend-ci.yml)

A social platform where groups of friends vote on albums and listen to them together. Members suggest albums, the group votes, and everyone listens to the winner.

**The project is in early development.** Today it is a backend API with no screens yet.

| Works today | Not built yet |
|-------------|---------------|
| Sign up, log in and out, and manage your account | Suggesting albums |
| Create, join, leave and delete groups | Voting, and picking a winner |
| See the groups you're in | A web interface |

**Built with** Python 3.10, FastAPI, SQLAlchemy 2, PostgreSQL 18, Alembic, Docker and [uv](https://docs.astral.sh/uv/).

## Run the app

You need [Git](https://git-scm.com/downloads) and [Docker Desktop](https://docs.docker.com/get-started/get-docker/) (or Docker Engine with Compose). You don't need Python or PostgreSQL.

**1. Get the code**

```bash
git clone https://github.com/mark-ngo203/Record-Social.git
cd Record-Social
```

**2. Create your settings file**

```bash
cp .env.example .env
```

Open `.env` and fill in the two blanks:

- `POSTGRES_PASSWORD`: any password made of letters and digits.
- `JWT_SECRET_KEY`: a long random value. `openssl rand -hex 32` prints one (on Windows, run it in Git Bash).

**3. Start it**

```bash
docker compose up --build
```

This starts PostgreSQL, creates the tables, and starts the API. The first run takes longer because it downloads everything.

**4. Check that it works**

Open <http://localhost:8000/health>. You should see `{"status":"ok"}`.

The API reloads by itself when you save a change in `backend/`. Press `Ctrl+C` to stop the app. Your data is still there the next time you start it.

## Try the API

The easiest way is the interactive page at <http://localhost:8000/docs>:

1. Open `POST /api/v1/users/`, choose **Try it out**, and create an account. The password needs at least 8 characters.
2. Choose **Authorize** at the top and log in with that username and password. Leave the other fields empty.
3. Create a group with `POST /api/v1/groups/`, then see it in `GET /api/v1/groups/me`.

Or from a terminal:

```bash
# Create an account
curl -X POST http://localhost:8000/api/v1/users/ \
  -H "Content-Type: application/json" \
  -d '{"username": "miles", "password": "kind-of-blue"}'

# Log in, then copy the access_token from the response
curl -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=miles" -d "password=kind-of-blue"

# Create a group
curl -X POST http://localhost:8000/api/v1/groups/ \
  -H "Authorization: Bearer PASTE_TOKEN_HERE" \
  -H "Content-Type: application/json" \
  -d '{"name": "Jazz Club", "max_members": 5, "album_event_duration": "weekly"}'
```

### Endpoints

All paths except `/health` start with `/api/v1`. "Token" means you must be logged in.

| Method | Path | What it does | Access |
|--------|------|--------------|--------|
| `GET` | `/health` | Says whether the app can reach its database | Public |
| `POST` | `/auth/login` | Log in and get a token, valid for 30 minutes by default | Public |
| `POST` | `/auth/logout` | Log out: the token you send stops working. Your other logins stay active | Token |
| `POST` | `/users/` | Create an account | Public |
| `GET` | `/users/me` | Your account | Token |
| `GET` | `/users/{user_id}` | Someone's public profile | Public |
| `PUT` | `/users/{user_id}` | Change your username | Token, own account |
| `DELETE` | `/users/{user_id}` | Delete your account, once you own no groups | Token, own account |
| `POST` | `/groups/` | Create a group and become its owner | Token |
| `GET` | `/groups/me` | Groups you're in | Token |
| `GET` | `/groups/{group_id}` | A group's details | Public |
| `DELETE` | `/groups/{group_id}` | Delete a group | Token, owner |
| `POST` | `/groups/{group_id}/members` | Join a group | Token |
| `DELETE` | `/groups/{group_id}/members/me` | Leave a group. Owners can't leave their own | Token |

## Everyday commands

Run these from the repo's main folder.

| Command | What it does |
|---------|--------------|
| `docker compose up` | Start the app |
| `docker compose up --build` | Start it after the dependencies change |
| `docker compose up -d` | Start it in the background |
| `docker compose logs -f backend` | Follow the API's logs |
| `docker compose down` | Stop the app and keep the data |
| `docker compose run --rm backend uv run -m app.db.reset` | **Delete all data** and rebuild empty tables. Asks first |

## Settings

The app reads these from `.env`. [`.env.example`](.env.example) has a starting value for each required one, apart from the two secrets.

| Variable | Required | What it is |
|----------|----------|------------|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Yes | Database login and name |
| `JWT_SECRET_KEY` | Yes | Signs login tokens. Anyone who has it can log in as any user |
| `DB_HOST`, `DB_PORT` | Outside Docker | Where the database is. Docker Compose sets these for you |
| `APP_ENV` | No | `development` allows the reset command. Defaults to `production` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | How long a login lasts. Defaults to `30` |
| `DB_ECHO` | No | `true` logs every SQL query, without its values. Defaults to `false` |

## Develop

### Run the backend without Docker

This is handy for using a debugger. The database still runs in Docker. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), create `.env` as above, and then:

```bash
docker compose up -d db
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

If the whole app is already running, stop it first with `docker compose down`, because both use port 8000.

### Test and lint

From `backend/`:

```bash
uv sync
uv run pytest
uv run ruff check .
```

The tests need Docker running. They start their own temporary PostgreSQL, so they don't need a `.env` and never touch your data. Pull requests that change `backend/` run both checks.

### Find your way around

```
backend/
  app/
    api/v1/endpoint/   HTTP routes: read the request, call a service
    services/          Business rules and permissions
    repositories/      Database reads and writes
    models/            Database tables
    schemas/           Request and response shapes
    exceptions/        Errors the services raise
    core/              Settings, password hashing, login tokens
    db/                Database connection and the reset command
  migrations/          Alembic migrations
  tests/               Unit, integration and end-to-end tests
deploy/                Server settings: Caddy (HTTPS) and an example .env
docs/deploy.md         How to deploy, roll back and restore a backup
docker-compose.yml     The app and its database, for development
docker-compose.prod.yml   The same for the server, plus Caddy
```

A request goes from endpoint to service to repository, and each layer has one job. [CLAUDE.md](CLAUDE.md) has the full coding standards, and [backend/README.md](backend/README.md) covers migrations, the health check and logging.

## Fix common problems

| What you see | What to do |
|--------------|------------|
| `env file ... .env not found` | Create `.env` in the repo's main folder (step 2) |
| `Missing required environment variable: JWT_SECRET_KEY` | Fill in `JWT_SECRET_KEY` in `.env` |
| `Database is uninitialized and superuser password is not specified` | Fill in `POSTGRES_PASSWORD` in `.env` |
| `password authentication failed` | PostgreSQL keeps the password from its first start. Put the old one back in `.env`, or run `docker compose down -v`, which **deletes all data**, and start again |
| `address already in use` or `port is already allocated` | Something else uses port 8000 or 5432, often a PostgreSQL installed on your computer. Stop it and try again |
| `relation "users" already exists` | Your database is older than the migrations. Run the reset command above once, which **deletes all data** |

## Deploy

Everything above is for your own computer. To put a version on the server, see [Deploying](docs/deploy.md). The server uses its own files: `docker-compose.prod.yml`, which adds HTTPS and keeps the database off the internet, and `deploy/env.example` for its settings.

## Commit conventions

This project uses [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): description`.

The scope names the **domain/feature** a change touches, not the layer (service, repository, etc.). Keep each commit to one logical change.

| Scope | Use for |
|-------|---------|
| `user` | Users |
| `group` | Groups and group membership |
| `album` | Albums and candidate pools |
| `vote` | Album voting |
| `auth` | Authentication and authorization |
| `infra` | Database, config, Docker, app setup |
| `deps` | Dependency changes |
| `ci` | CI/CD pipelines |

Add a new domain scope here when a new feature area is introduced.

Examples:

```
feat(group): add group service with create and get
test(group): add group service unit tests
fix(user): reject duplicate usernames on update
```
