from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.db import get_db
from app.models import User
from app.schemas.social import WatchlistIn, WatchlistItemsOut, WatchlistOut
from app.services import watchlist_service as svc

router = APIRouter(prefix="/watchlists", tags=["Watchlists"])
# `{wl}` is a watchlist id, or the word "default" for your first list (handy for a star button).


@router.get("", response_model=List[WatchlistOut])
def list_watchlists(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.list_all(db, user.id)


@router.post("", response_model=WatchlistOut, status_code=201)
def create_watchlist(body: WatchlistIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.create(db, user.id, body.name)


@router.patch("/{wl}", response_model=WatchlistOut)
def rename_watchlist(wl: str, body: WatchlistIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.rename(db, user.id, wl, body.name)


@router.delete("/{wl}")
def delete_watchlist(wl: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    svc.delete(db, user.id, wl)
    return {"ok": True}


@router.get("/{wl}/items", response_model=WatchlistItemsOut)
def watchlist_items(wl: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The stocks in a list, each with its live price."""
    return svc.items(db, user.id, wl)


@router.put("/{wl}/items/{symbol}", response_model=WatchlistOut)
def add_item(wl: str, symbol: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Adds a stock. Safe to call twice."""
    return svc.add_item(db, user.id, wl, symbol)


@router.delete("/{wl}/items/{symbol}", response_model=WatchlistOut)
def remove_item(wl: str, symbol: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.remove_item(db, user.id, wl, symbol)
