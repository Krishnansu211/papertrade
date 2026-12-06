from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.models import Watchlist, WatchlistItem
from app.repositories import instrument_repo, social_repo
from app.schemas.social import WatchlistItemsOut, WatchlistOut
from .instrument_service import to_out

MAX_LISTS, MAX_ITEMS = 10, 100


def _out(db: Session, wl: Watchlist) -> WatchlistOut:
    return WatchlistOut(id=wl.id, name=wl.name, items_count=social_repo.item_count(db, wl.id))


def resolve(db: Session, user_id: int, ref: str) -> Watchlist:
    """`ref` is a watchlist id or the word 'default' (your first list)."""
    if ref == "default":
        wl = social_repo.first_watchlist(db, user_id)
        if wl is None:
            wl = Watchlist(user_id=user_id, name="My Watchlist"); db.add(wl); db.commit()
        return wl
    wl = social_repo.watchlist(db, user_id, int(ref)) if ref.isdigit() else None
    if wl is None: raise AppError(404, "WATCHLIST_NOT_FOUND", "Watchlist not found.")
    return wl


def list_all(db: Session, user_id: int):
    return [WatchlistOut(id=w.id, name=w.name, items_count=n) for w, n in social_repo.watchlists(db, user_id)]


def create(db: Session, user_id: int, name: str) -> WatchlistOut:
    if len(social_repo.watchlists(db, user_id)) >= MAX_LISTS: raise AppError(400, "TOO_MANY_WATCHLISTS", f"You can have at most {MAX_LISTS} watchlists.")
    if social_repo.name_taken(db, user_id, name): raise AppError(409, "NAME_TAKEN", "You already have a watchlist with this name.")
    wl = Watchlist(user_id=user_id, name=name); db.add(wl); db.commit()
    return _out(db, wl)


def rename(db: Session, user_id: int, ref: str, name: str) -> WatchlistOut:
    wl = resolve(db, user_id, ref)
    if social_repo.name_taken(db, user_id, name, except_id=wl.id): raise AppError(409, "NAME_TAKEN", "You already have a watchlist with this name.")
    wl.name = name; db.commit()
    return _out(db, wl)


def delete(db: Session, user_id: int, ref: str) -> None:
    wl = resolve(db, user_id, ref)
    if len(social_repo.watchlists(db, user_id)) <= 1: raise AppError(409, "LAST_WATCHLIST", "You must keep at least one watchlist.")
    db.delete(wl); db.commit()                       # its items are removed by the database (ON DELETE CASCADE)


def items(db: Session, user_id: int, ref: str) -> WatchlistItemsOut:
    wl = resolve(db, user_id, ref)
    return WatchlistItemsOut(watchlist=_out(db, wl), items=[to_out(*r) for r in social_repo.item_rows(db, wl.id)])


def add_item(db: Session, user_id: int, ref: str, symbol: str) -> WatchlistOut:
    wl = resolve(db, user_id, ref)
    row = instrument_repo.by_symbol(db, symbol)
    if not row: raise AppError(404, "INSTRUMENT_NOT_FOUND", f"No instrument with symbol '{symbol.upper()}'.")
    ins = row[0]
    if not social_repo.item_exists(db, wl.id, ins.id):          # adding twice is fine, nothing happens
        if social_repo.item_count(db, wl.id) >= MAX_ITEMS: raise AppError(400, "WATCHLIST_FULL", f"A watchlist holds at most {MAX_ITEMS} items.")
        db.add(WatchlistItem(watchlist_id=wl.id, instrument_id=ins.id)); db.commit()
    return _out(db, wl)


def remove_item(db: Session, user_id: int, ref: str, symbol: str) -> WatchlistOut:
    wl = resolve(db, user_id, ref)
    row = instrument_repo.by_symbol(db, symbol)
    if row:
        item = db.get(WatchlistItem, (wl.id, row[0].id))
        if item: db.delete(item); db.commit()                   # removing something that is not there is fine
    return _out(db, wl)
