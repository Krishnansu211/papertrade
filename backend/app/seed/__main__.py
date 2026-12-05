import sys
from app.core.db import SessionLocal
from .run import run_all

with SessionLocal() as db:
    run_all(db, with_mf_api="--mf" in sys.argv)
    print("Seed complete." + ("" if "--mf" in sys.argv else " (run with --mf to also fetch mutual funds from mfapi.in)"))
