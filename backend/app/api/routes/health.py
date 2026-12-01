from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.database.session import TEST_DATABASE_MODE, get_db

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/")
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))

        result = {
            "application": "ORBIT",
            "status": "healthy",
            "database": "connected",
            "message": "ORBIT backend is running successfully"
        }
        if TEST_DATABASE_MODE == "mysql":
            result["test_schema"] = db.scalar(text("SELECT DATABASE()"))
        return result

    except Exception:
        raise HTTPException(
            status_code=503,
            detail={
                "application": "ORBIT",
                "status": "unhealthy",
                "database": "disconnected"
            }
        )
