from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import config

engine = create_engine(
    config.DB_URL,
    echo=True,
    pool_pre_ping=True,
    # Seconds. Without it, a database host that never answers blocks requests (and GET /health) for minutes.
    connect_args={"connect_timeout": 5},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create base class for models
Base = declarative_base()

# Get database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
