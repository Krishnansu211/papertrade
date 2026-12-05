"""Idempotent seeding: running it twice does not create duplicates."""
import json, urllib.parse, urllib.request
from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import (Sector, Instrument, IndexConstituent, PriceSnapshot, Ipo, MfScheme, MfNav)
from app.models.enums import InstrumentType as IT, PriceSource, IpoStatus, MfCategory, MfPlan
from . import data


def _one(db: Session, model, defaults=None, **where):
    obj = db.scalar(select(model).filter_by(**where))
    if obj is None:
        obj = model(**where, **(defaults or {}))
        db.add(obj); db.flush()
    return obj


def seed_sectors(db):
    return {n: _one(db, Sector, name=n) for n in data.SECTORS}


def seed_instruments(db, sectors):
    out = {}
    def add(symbol, exch, typ, name, prov, price, sector=None):
        ins = _one(db, Instrument, dict(name=name, provider_symbol=prov, sector_id=sector.id if sector else None),
                   symbol=symbol, exchange=exch, type=typ)
        p = price * 100
        if db.get(PriceSnapshot, ins.id) is None:
            db.add(PriceSnapshot(instrument_id=ins.id, ltp_paise=p, prev_close_paise=p, source=PriceSource.SIMULATED))
        out[symbol] = ins
    for s, n, sec, price in data.STOCKS: add(s, "NSE", IT.STOCK, n, f"{s}.NS", price, sectors[sec])
    for s, n, y, price, ex in data.INDICES: add(s, ex, IT.INDEX, n, y, price)
    for s, n, price in data.ETFS: add(s, "NSE", IT.ETF, n, f"{s}.NS", price)
    return out


def seed_index_members(db, ins):
    for idx, members in (("NIFTY50", [s[0] for s in data.STOCKS]), ("SENSEX", [s[0] for s in data.STOCKS]),
                         ("BANKNIFTY", data.BANK_STOCKS)):
        for sym in members:
            _one(db, IndexConstituent, index_id=ins[idx].id, instrument_id=ins[sym].id)


def seed_ipos(db, sectors):
    today = date.today()
    for row in data.sample_ipos(today):
        sec = sectors[row.pop("sector")]
        if db.scalar(select(Ipo).filter_by(symbol=row["symbol"])): continue
        if today > row["listing_date"]: st = IpoStatus.LISTED
        elif today > row["allotment_date"]: st = IpoStatus.ALLOTTED
        elif today > row["close_date"]: st = IpoStatus.CLOSED
        elif today >= row["open_date"]: st = IpoStatus.OPEN
        else: st = IpoStatus.UPCOMING
        listing = int(row["price_max_paise"] * 1.12) if st == IpoStatus.LISTED else None
        db.add(Ipo(sector_id=sec.id, status=st, listing_price_paise=listing, **row))


def seed_mf_base(db):
    for code, name, amc, cat, plan in data.MF_BASE:
        if db.get(MfScheme, code) is None:
            db.add(MfScheme(scheme_code=code, name=name, amc=amc, category=MfCategory(cat), plan=MfPlan(plan)))


def seed_mf_from_api(db):
    """Needs internet. Resolves fund names to AMFI scheme codes through mfapi.in and stores the latest NAV."""
    get = lambda u: json.load(urllib.request.urlopen(u, timeout=15))
    for query, cat in data.MF_QUERIES:
        try:
            hits = get("https://api.mfapi.in/mf/search?q=" + urllib.parse.quote(query))
            if not hits: print("  no match:", query); continue
            code, name = int(hits[0]["schemeCode"]), hits[0]["schemeName"]
            if db.get(MfScheme, code) is None:
                plan = MfPlan.DIRECT if "direct" in name.lower() else MfPlan.REGULAR
                db.add(MfScheme(scheme_code=code, name=name, category=MfCategory(cat), plan=plan)); db.flush()
            latest = get(f"https://api.mfapi.in/mf/{code}/latest")["data"][0]
            nav_date = datetime.strptime(latest["date"], "%d-%m-%Y").date()
            if db.get(MfNav, (code, nav_date)) is None:
                db.add(MfNav(scheme_code=code, nav_date=nav_date, nav=Decimal(latest["nav"])))
            print("  added:", name)
        except Exception as e:
            print(f"  skipped '{query}': {e}")


def run_all(db: Session, with_mf_api=False):
    sectors = seed_sectors(db)
    ins = seed_instruments(db, sectors)
    seed_index_members(db, ins)
    seed_ipos(db, sectors)
    seed_mf_base(db)
    if with_mf_api: seed_mf_from_api(db)
    db.commit()
