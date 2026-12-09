"""All cash movements go through credit() and debit(). Nothing else may touch accounts.cash_paise.

Rules:
- cash_paise is AVAILABLE cash. blocked_paise is held separately (IPO bids, margin) and is not in cash_paise.
- Every change writes one append-only ledger row with the resulting balance, in the caller's transaction.
- debit() is a single conditional UPDATE, so two simultaneous requests can never overdraw the account.
- These functions do NOT commit. The caller (e.g. the order engine) commits once, so a trade is all-or-nothing.
"""
from typing import Optional
from sqlalchemy import update
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.core.money import fmt_rupees, to_paise
from app.models import Account, WalletLedger
from app.models.enums import LedgerType
from app.repositories import wallet_repo
from app.schemas.wallet import AmountIn, BalanceOut, LedgerEntryOut, LedgerPage
from . import audit_service


def _post(db: Session, user_id: int, entry_type: LedgerType, signed: int, ref_type, ref_id, note) -> int:
    cash, _ = wallet_repo.balances(db, user_id)
    db.add(WalletLedger(user_id=user_id, entry_type=entry_type, amount_paise=signed, balance_after_paise=cash,
                        ref_type=ref_type, ref_id=ref_id, note=note))
    return cash


def credit(db: Session, user_id: int, amount_paise: int, entry_type: LedgerType, ref_type: Optional[str] = None,
           ref_id: Optional[int] = None, note: Optional[str] = None) -> int:
    if amount_paise <= 0: raise AppError(400, "INVALID_AMOUNT", "Amount must be positive.")
    db.execute(update(Account).where(Account.user_id == user_id).values(cash_paise=Account.cash_paise + amount_paise),
               execution_options={"synchronize_session": False})
    return _post(db, user_id, entry_type, amount_paise, ref_type, ref_id, note)


def debit(db: Session, user_id: int, amount_paise: int, entry_type: LedgerType, ref_type: Optional[str] = None,
          ref_id: Optional[int] = None, note: Optional[str] = None) -> int:
    if amount_paise <= 0: raise AppError(400, "INVALID_AMOUNT", "Amount must be positive.")
    res = db.execute(update(Account).where(Account.user_id == user_id, Account.cash_paise >= amount_paise)
                     .values(cash_paise=Account.cash_paise - amount_paise), execution_options={"synchronize_session": False})
    if res.rowcount == 0:
        raise AppError(400, "INSUFFICIENT_FUNDS", "Not enough available cash for this transaction.")
    return _post(db, user_id, entry_type, -amount_paise, ref_type, ref_id, note)


def balance(db: Session, user_id: int) -> BalanceOut:
    cash, blocked = wallet_repo.balances(db, user_id)
    return BalanceOut(cash_paise=cash, blocked_paise=blocked, total_paise=cash + blocked,
                      cash_rupees=fmt_rupees(cash), blocked_rupees=fmt_rupees(blocked))


def add_funds(db: Session, user_id: int, body: AmountIn) -> BalanceOut:
    paise = to_paise(body.amount)
    credit(db, user_id, paise, LedgerType.DEPOSIT, "funds", None, "Added virtual funds")
    audit_service.record(db, user_id, "FUNDS_ADD", "account", user_id, {"paise": paise})
    db.commit()
    return balance(db, user_id)


def withdraw(db: Session, user_id: int, body: AmountIn) -> BalanceOut:
    paise = to_paise(body.amount)
    try:
        debit(db, user_id, paise, LedgerType.WITHDRAW, "funds", None, "Withdrawn virtual funds")
    except AppError:
        db.rollback(); raise
    audit_service.record(db, user_id, "FUNDS_WITHDRAW", "account", user_id, {"paise": paise})
    db.commit()
    return balance(db, user_id)


def ledger(db: Session, user_id: int, limit: int, offset: int, entry_type: Optional[LedgerType]) -> LedgerPage:
    total, rows = wallet_repo.ledger_page(db, user_id, limit, offset, entry_type)
    items = [LedgerEntryOut(id=r.id, entry_type=r.entry_type.value, amount_paise=r.amount_paise, amount_rupees=fmt_rupees(r.amount_paise),
                            balance_after_paise=r.balance_after_paise, balance_after_rupees=fmt_rupees(r.balance_after_paise),
                            ref_type=r.ref_type, ref_id=r.ref_id, note=r.note, created_at=r.created_at) for r in rows]
    return LedgerPage(total=total, limit=limit, offset=offset, items=items)




# ---- blocked funds (IPO bids). cash_paise is available cash, so blocking moves money out of it into blocked_paise.
def block(db: Session, user_id: int, amount_paise: int, ref_type: Optional[str] = None, ref_id: Optional[int] = None,
          note: Optional[str] = None) -> int:
    """Available cash -> blocked. Ledger: IPO_BLOCK (negative, because available cash goes down)."""
    if amount_paise <= 0: raise AppError(400, "INVALID_AMOUNT", "Amount must be positive.")
    res = db.execute(update(Account).where(Account.user_id == user_id, Account.cash_paise >= amount_paise)
                     .values(cash_paise=Account.cash_paise - amount_paise, blocked_paise=Account.blocked_paise + amount_paise),
                     execution_options={"synchronize_session": False})
    if res.rowcount == 0: raise AppError(400, "INSUFFICIENT_FUNDS", "Not enough available cash for this transaction.")
    return _post(db, user_id, LedgerType.IPO_BLOCK, -amount_paise, ref_type, ref_id, note)


def release(db: Session, user_id: int, amount_paise: int, ref_type: Optional[str] = None, ref_id: Optional[int] = None,
            note: Optional[str] = None) -> int:
    """Blocked -> available cash. Ledger: IPO_REFUND (positive)."""
    if amount_paise <= 0: raise AppError(400, "INVALID_AMOUNT", "Amount must be positive.")
    res = db.execute(update(Account).where(Account.user_id == user_id, Account.blocked_paise >= amount_paise)
                     .values(blocked_paise=Account.blocked_paise - amount_paise, cash_paise=Account.cash_paise + amount_paise),
                     execution_options={"synchronize_session": False})
    if res.rowcount == 0: raise AppError(500, "BLOCKED_FUNDS_MISMATCH", "Blocked funds do not cover this release.")
    return _post(db, user_id, LedgerType.IPO_REFUND, amount_paise, ref_type, ref_id, note)


def consume_blocked(db: Session, user_id: int, amount_paise: int) -> None:
    """Blocked money becomes the payment for allotted shares. No cash moves, so there is no ledger row
    (the money already left available cash when it was blocked)."""
    res = db.execute(update(Account).where(Account.user_id == user_id, Account.blocked_paise >= amount_paise)
                     .values(blocked_paise=Account.blocked_paise - amount_paise), execution_options={"synchronize_session": False})
    if res.rowcount == 0: raise AppError(500, "BLOCKED_FUNDS_MISMATCH", "Blocked funds do not cover this payment.")