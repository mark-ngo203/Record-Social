from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.exceptions.health_exceptions import DatabaseUnavailableError
from app.repositories.health_repository import HealthRepository
from app.schemas.health_dto import HealthResponse
from app.services.health_service import HealthService

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


# Public on purpose (listed in PUBLIC_ROUTES in tests/integration/routers/test_auth_guard.py).
@router.get("/health", status_code=200, responses={503: {"description": "The database can't be reached"}})
def check_health(db: DbSession) -> HealthResponse:
    try:
        service = HealthService(HealthRepository(db))
        return service.check()
    except DatabaseUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))
