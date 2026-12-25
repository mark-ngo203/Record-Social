import os

from dotenv import load_dotenv

load_dotenv()


def _require_env(name: str) -> str:
    """Read a required env var, failing fast at startup instead of running insecurely."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


class Config:
    # Development-only commands (app.db.reset) refuse to run unless this is "development".
    # Defaults to production so that forgetting to set it is the safe mistake.
    APP_ENV = os.getenv("APP_ENV", "production")

    DB_URL = f"postgresql://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('POSTGRES_DB')}"

    # Log every SQL query, for debugging. Off by default; the values in the queries are never logged.
    DB_ECHO = os.getenv("DB_ECHO", "false").lower() == "true"

    # Signs and verifies JWTs. Anyone with this value can forge tokens for any user.
    JWT_SECRET_KEY = _require_env("JWT_SECRET_KEY")
    JWT_ALGORITHM = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

config = Config()
