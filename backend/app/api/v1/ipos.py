from typing import List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_kyc
from app.core.db import get_db
from app.models import User
from app.models.enums import IpoStatus
from app.schemas.ipo import ApplicationOut, ApplyIn, IpoOut, IpoPage
from app.services import ipo_service as svc

router = APIRouter(prefix="/ipos", tags=["IPOs"])
# Fixed paths (applications) must come before /{ipo_id}.


@router.get("", response_model=IpoPage)
def list_ipos(status: Optional[IpoStatus] = None, db: Session = Depends(get_db)):
    """Open IPOs first, then upcoming, closed, allotted and listed. Public."""
    return svc.list_ipos(db, status)


@router.get("/applications", response_model=List[ApplicationOut])
def my_applications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.my_applications(db, user)


@router.delete("/applications/{application_id}", response_model=ApplicationOut)
def cancel_application(application_id: int, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    """Possible only while the IPO is open. Your blocked money is released."""
    return svc.cancel(db, user, application_id)


@router.get("/{ipo_id}", response_model=IpoOut)
def get_ipo(ipo_id: int, db: Session = Depends(get_db)):
    return svc.get_ipo(db, ipo_id)


@router.post("/{ipo_id}/apply", response_model=ApplicationOut, status_code=201)
def apply(ipo_id: int, body: ApplyIn, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    """Apply at the cut-off (upper) price. The money is blocked, not spent, until allotment."""
    return svc.apply(db, user, ipo_id, body)
