# One search box over parts and supplies (what the page and the connector ask).

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..searching import Hit, search

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=list[Hit])
def search_everything(q: str = "", include_used: bool = False, db: Session = Depends(get_db)):
    return search(db, q, include_used)
