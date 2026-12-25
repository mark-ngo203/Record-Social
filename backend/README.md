# Record Social Backend API

A backend FastAPI service for Record Social, a platform for managing and organizing social media content.

## Table of Contents

- [Installation](#installation)
- [Technologies & Dependencies](#technologies--dependencies)
- [Database Migrations](#database-migrations)
- [Running the Server](#running-the-server)
- [Health Check](#health-check)
- [JSON Logging Format](#json-logging-format)

## Installation

This project uses `uv` as the package manager for fast, reliable Python dependency management.

### Installing uv

#### macOS

```bash
# Using Homebrew
brew install uv

# Or using curl
curl -LsSf https://astral.sh/uv/install.sh | sh
```

#### Windows

```bash
# Using PowerShell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# Or using pip
pip install uv
```

#### Linux

```bash
# Using curl
curl -LsSf https://astral.sh/uv/install.sh | sh

# Or using your package manager (e.g., for Ubuntu/Debian)
sudo apt-get install uv
```

### Setting Up the Project

After installing `uv`, install the project dependencies:

```bash
uv sync
```

This will install all dependencies specified in `pyproject.toml`.

## Technologies & Dependencies

This project uses the following technologies and dependencies:

- **Python**: >= 3.10
- **FastAPI** (>= 0.136.0): Modern, fast web framework for building APIs with Python
- **Uvicorn** (>= 0.46.0): ASGI web server implementation
- **SQLAlchemy** (>= 2.0.49): Python SQL toolkit and Object-Relational Mapping (ORM)
- **Alembic** (>= 1.20.1): Database schema migrations
- **psycopg2** (>= 2.9.12): PostgreSQL adapter for Python
- **python-dotenv** (>= 1.2.2): Loads environment variables from `.env` files
- **python-json-logger** (>= 4.1.0): Structured JSON logging for Python

## Database Migrations

The app never creates or drops tables when it starts, so data is kept across restarts. The tables are managed by [Alembic](https://alembic.sqlalchemy.org/) migrations in `migrations/versions/`.

Run these from `backend/`, with the database running and its settings in the environment or `.env`. With Docker Compose, put `docker compose run --rm backend` in front of the command.

### Running migrations

```bash
uv run alembic upgrade head
```

This applies every migration the database doesn't have yet. `docker compose up` does it for you when the backend container starts. Anywhere else, run it before starting the new version of the app, including on every deploy.

### Creating a migration

After changing a model in `app/models/`:

1. Bring your database up to date: `uv run alembic upgrade head`
2. Generate the migration: `uv run alembic revision --autogenerate -m "add bio to users"`
3. Read the new file in `migrations/versions/` and correct it if needed. Autogenerate sees a renamed column as a drop plus an add, which would lose its data.
4. Apply it: `uv run alembic upgrade head`
5. Commit it together with the model change.

A new model must also be imported in `app/models/__init__.py`, or Alembic won't see it. The test suite fails if the models and migrations don't match.

### Starting again with an empty database (development only)

```bash
uv run -m app.db.reset
```

This deletes **all** data and rebuilds the tables from the migrations. It asks first (`--yes` skips the question) and refuses to run unless `APP_ENV=development`. Docker Compose sets that for you; otherwise add it to your own `.env`. Never set it in production.

If your database was created before migrations were added, `alembic upgrade head` fails with `relation "users" already exists`. Run the reset once to fix it.

## Running the Server

To start the development server, use the following command:

```bash
uv run -m app.main
```

The server will start and be available at `http://localhost:8000` by default.

### Additional Server Options

You can also pass additional arguments to the server:

```bash
# Run on a specific port
uv run -m app.main --port 8080

# Run with auto-reload (development mode)
uv run -m app.main --reload
```

## Health Check

`GET /health` tells a deploy whether the app is up. It needs no token.

| Response | Meaning |
|----------|---------|
| `200` `{"status": "ok"}` | The app is running and can reach the database |
| `503` `{"detail": "Database unavailable"}` | The app is running but can't reach the database; the cause is in the logs |

Set a timeout of about 10 seconds on the caller and treat no answer as a failure. The app gives up on a new database connection after 5 seconds, but if the database freezes while a connection is already open, `/health` waits with it.

## JSON Logging Format

The application uses structured JSON logging for better log aggregation and analysis. Logs are formatted with the following standard structure:

```json
{
  "asctime": "2026-04-29T10:30:45.123456Z",
  "name": "app.main",
  "levelname": "INFO",
  "message": "Server started successfully"
}
```

### Fields Description

- **asctime**: ISO 8601 formatted timestamp when the log message was generated
- **name**: Logger name, typically the module or component name
- **levelname**: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
- **message**: The actual log message content

### Configuring Logging

Logging configuration can be customized by modifying the application's logging setup. By default, logs are output to `stdout` in JSON format for easy integration with log aggregation services.

### Seeing the SQL queries

SQL queries aren't logged by default. To see them while debugging, set `DB_ECHO=true` in your `.env` and restart the app. The values in each query stay hidden, because they include password hashes.
