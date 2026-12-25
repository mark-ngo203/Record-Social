from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import config

engine = create_engine(
    config.DB_URL,
    echo=config.DB_ECHO,
    # Keep query values, such as password hashes, out of the query log and out of error messages we log.
    hide_parameters=True,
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
