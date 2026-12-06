"""Adds real mutual funds to your catalogue using the free mfapi.in search. Needs internet.

    python -m app.jobs.mf_import                       (imports a default list of popular funds)
    python -m app.jobs.mf_import "Axis Bluechip Direct Growth" EQUITY
Categories: EQUITY, DEBT, HYBRID, INDEX"""
import sys
import httpx
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import MfScheme
from app.models.enums import MfCategory, MfOption, MfPlan
from app.services import mf_nav_service

DEFAULTS = [
    ("UTI Nifty 50 Index Fund Direct Growth", "INDEX"), ("HDFC Index Fund Nifty 50 Direct Growth", "INDEX"),
    ("Parag Parikh Flexi Cap Direct Growth", "EQUITY"), ("HDFC Flexi Cap Direct Growth", "EQUITY"),
    ("SBI Small Cap Direct Growth", "EQUITY"), ("Mirae Asset Large Cap Direct Growth", "EQUITY"),
    ("Nippon India Small Cap Direct Growth", "EQUITY"), ("ICICI Prudential Balanced Advantage Direct Growth", "HYBRID"),
    ("HDFC Balanced Advantage Direct Growth", "HYBRID"), ("HDFC Short Term Debt Direct Growth", "DEBT"),
    ("ICICI Prudential Corporate Bond Direct Growth", "DEBT"), ("SBI Liquid Direct Growth", "DEBT"),
]


def pick(hits: list) -> dict:
    """Prefer a Direct + Growth variant."""
    for h in hits:
        n = h["schemeName"].lower()
        if "direct" in n and "growth" in n and "idcw" not in n and "dividend" not in n: return h
    return hits[0]


def run(items) -> None:
    with SessionLocal() as db:
        for query, cat in items:
            try:
                hits = httpx.get("https://api.mfapi.in/mf/search", params={"q": query}, timeout=15).json()
                if not hits: print(f"  no match: {query}"); continue
                h = pick(hits); code, name = int(h["schemeCode"]), h["schemeName"]
                if db.get(MfScheme, code) is None:
                    low = name.lower()
                    db.add(MfScheme(scheme_code=code, name=name, category=MfCategory(cat),
                                    plan=MfPlan.DIRECT if "direct" in low else MfPlan.REGULAR,
                                    option=MfOption.IDCW if ("idcw" in low or "dividend" in low) else MfOption.GROWTH))
                    db.commit()
                mf_nav_service.refresh_scheme(db, code, force=True)
                print(f"  added: {name} ({code})")
            except Exception as e:
                print(f"  skipped '{query}': {e}")


if __name__ == "__main__":
    run([(sys.argv[1], sys.argv[2].upper())] if len(sys.argv) >= 3 else DEFAULTS)
    print("Done.")
