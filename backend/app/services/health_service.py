import logging

from sqlalchemy.exc import SQLAlchemyError

from app.exceptions.health_exceptions import DatabaseUnavailableError
from app.repositories.health_repository import HealthRepository
from app.schemas.health_dto import HealthResponse

logger = logging.getLogger("health_service")


class HealthService:
    def __init__(self, repo: HealthRepository):
        self.repo = repo

    def check(self) -> HealthResponse:
        try:
            self.repo.ping()
        # The base class, because a used-up connection pool raises TimeoutError rather than OperationalError.
        except SQLAlchemyError as e:
            # The cause goes to the log only: the route is public and the error names the database host.
            logger.error("Health check failed", extra={"error": str(e)})
            raise DatabaseUnavailableError from e

        return HealthResponse()
