"""PaperTrade - demo stock trading backend (virtual money, real/simulated prices)."""
import sqlite3, secrets, hashlib, threading, time, random, datetime as dt
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

DB = "trading.db"
START_CASH = 1_000_000.0
ENFORCE_MARKET_HOURS = False      # set True to block orders outside 9:15-15:30 IST Mon-Fri
REFRESH_SECONDS = 10

# symbol: fallback base price (used only if live data is unavailable)
STOCKS = {"RELIANCE": 1400, "TCS": 3200, "HDFCBANK": 1000, "INFY": 1600, "ICICIBANK": 1350,
          "SBIN": 850, "BHARTIARTL": 1950, "ITC": 420, "LT": 3600, "HINDUNILVR": 2400,
          "KOTAKBANK": 2100, "AXISBANK": 1150, "MARUTI": 12500, "SUNPHARMA": 1700,
          "TATAMOTORS": 700, "WIPRO": 270, "ASIANPAINT": 2400, "ADANIENT": 2300,
          "TITAN": 3600, "ZOMATO": 270}
INDICES = {"NIFTY 50": ("^NSEI", 25800), "SENSEX": ("^BSESN", 84500), "BANK NIFTY": ("^NSEBANK", 58000)}

PRICES = {}          # key -> {price, prev, source, ts}
LOCK = threading.Lock()
live_retry_at = 0.0

# ---------------- database ----------------
def db():
    c = sqlite3.connect(DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, salt TEXT, pw TEXT, cash REAL);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER);
    CREATE TABLE IF NOT EXISTS holdings(user_id INTEGER, symbol TEXT, qty INTEGER, avg REAL, PRIMARY KEY(user_id,symbol));
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER, symbol TEXT, side TEXT, type TEXT,
        qty INTEGER, limit_price REAL, status TEXT, price REAL, charges REAL, note TEXT, created TEXT);
    CREATE TABLE IF NOT EXISTS watchlist(user_id INTEGER, symbol TEXT, PRIMARY KEY(user_id,symbol));
    CREATE TABLE IF NOT EXISTS txns(id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, amount REAL, note TEXT, ts TEXT);
    """)
    c.commit(); c.close()

def now(): return dt.datetime.now().isoformat(timespec="seconds")

# ---------------- prices ----------------
def is_market_open():
    ist = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))
    return ist.weekday() < 5 and dt.time(9, 15) <= ist.time() <= dt.time(15, 30)

def fetch_live(yf_sym):
    import yfinance as yf
    fi = yf.Ticker(yf_sym).fast_info
    return float(fi["last_price"]), float(fi["previous_close"])

def update_one(item):
    key, yf_sym, base = item
    global live_retry_at
    old = PRICES.get(key)
    if time.time() >= live_retry_at:
        try:
            p, prev = fetch_live(yf_sym)
            return key, {"price": p, "prev": prev, "source": "live", "ts": now()}
        except Exception:
            live_retry_at = time.time() + 120      # live feed down -> pause retries for 2 min
    if old:   # simulated random walk keeps the demo "moving"
        p = round(old["price"] * (1 + random.gauss(0, 0.0006)), 2)
        return key, {**old, "price": p, "source": "simulated", "ts": now()}
    return key, {"price": float(base), "prev": float(base) * (1 + random.uniform(-0.01, 0.01)),
                 "source": "simulated", "ts": now()}

def refresh_prices():
    items = [(s, s + ".NS", b) for s, b in STOCKS.items()] + [(n, t, b) for n, (t, b) in INDICES.items()]
    with ThreadPoolExecutor(8) as ex:
        for k, v in ex.map(update_one, items):
            PRICES[k] = v

def background():
    while True:
        try:
            refresh_prices()
            match_pending_orders()
        except Exception as e:
            print("bg error:", e)
        time.sleep(REFRESH_SECONDS)

def quote(sym):
    q = PRICES.get(sym)
    if not q: raise HTTPException(404, "Unknown symbol")
    return {"symbol": sym, "price": round(q["price"], 2), "prev": round(q["prev"], 2),
            "change": round(q["price"] - q["prev"], 2),
            "pct": round((q["price"] - q["prev"]) / q["prev"] * 100, 2), "source": q["source"]}

# ---------------- trading engine ----------------
def charges(value, side):
    brokerage = min(20.0, value * 0.001)
    total = brokerage * 1.18 + (value * 0.001 if side == "SELL" else 0)   # GST + STT
    return round(total, 2)

def fill(c, order, price):
    """Execute an order. Caller holds LOCK. Returns (ok, note)."""
    uid, sym, qty, side = order["user_id"], order["symbol"], order["qty"], order["side"]
    value = price * qty; fee = charges(value, side)
    cash = c.execute("SELECT cash FROM users WHERE id=?", (uid,)).fetchone()["cash"]
    h = c.execute("SELECT * FROM holdings WHERE user_id=? AND symbol=?", (uid, sym)).fetchone()
    if side == "BUY":
        if cash < value + fee: return False, "Insufficient funds"
        nq = (h["qty"] if h else 0) + qty
        navg = ((h["qty"] * h["avg"] if h else 0) + value) / nq
        c.execute("INSERT OR REPLACE INTO holdings VALUES(?,?,?,?)", (uid, sym, nq, navg))
        c.execute("UPDATE users SET cash=cash-? WHERE id=?", (value + fee, uid))
    else:
        if not h or h["qty"] < qty: return False, "Not enough shares to sell"
        if h["qty"] == qty: c.execute("DELETE FROM holdings WHERE user_id=? AND symbol=?", (uid, sym))
        else: c.execute("UPDATE holdings SET qty=qty-? WHERE user_id=? AND symbol=?", (qty, uid, sym))
        c.execute("UPDATE users SET cash=cash+? WHERE id=?", (value - fee, uid))
    c.execute("UPDATE orders SET status='EXECUTED', price=?, charges=?, note='' WHERE id=?", (price, fee, order["id"]))
    c.execute("INSERT INTO txns(user_id,kind,amount,note,ts) VALUES(?,?,?,?,?)",
              (uid, side, -(value + fee) if side == "BUY" else value - fee, f"{side} {qty} {sym} @ {price:.2f}", now()))
    return True, ""

def match_pending_orders():
    with LOCK:
        c = db()
        if ENFORCE_MARKET_HOURS and not is_market_open(): c.close(); return
        for o in c.execute("SELECT * FROM orders WHERE status='PENDING'").fetchall():
            p = PRICES[o["symbol"]]["price"]
            hit = (o["side"] == "BUY" and p <= o["limit_price"]) or (o["side"] == "SELL" and p >= o["limit_price"])
            if hit:
                ok, note = fill(c, o, round(p, 2))
                if not ok: c.execute("UPDATE orders SET status='REJECTED', note=? WHERE id=?", (note, o["id"]))
        c.commit(); c.close()

# ---------------- API ----------------
@asynccontextmanager
async def lifespan(app):
    init_db(); refresh_prices()
    threading.Thread(target=background, daemon=True).start()
    yield

app = FastAPI(title="PaperTrade", lifespan=lifespan)

class Cred(BaseModel): email: str; password: str
class Amount(BaseModel): amount: float
class OrderIn(BaseModel):
    symbol: str; side: str; type: str = "MARKET"; qty: int; limit_price: Optional[float] = None

def hash_pw(pw, salt): return hashlib.sha256((salt + pw).encode()).hexdigest()

def new_session(c, uid):
    t = secrets.token_hex(24); c.execute("INSERT INTO sessions VALUES(?,?)", (t, uid)); c.commit(); return t

def user_of(authorization: Optional[str]):
    token = (authorization or "").replace("Bearer ", "")
    c = db()
    r = c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?", (token,)).fetchone()
    c.close()
    if not r: raise HTTPException(401, "Please log in")
    return dict(r)

@app.post("/api/register")
def register(b: Cred):
    if len(b.password) < 6: raise HTTPException(400, "Password must be at least 6 characters")
    c = db(); salt = secrets.token_hex(8)
    try:
        cur = c.execute("INSERT INTO users(email,salt,pw,cash) VALUES(?,?,?,?)",
                        (b.email.lower(), salt, hash_pw(b.password, salt), START_CASH))
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Email already registered")
    c.execute("INSERT INTO txns(user_id,kind,amount,note,ts) VALUES(?,?,?,?,?)",
              (cur.lastrowid, "DEPOSIT", START_CASH, "Welcome virtual funds", now()))
    c.commit(); t = new_session(c, cur.lastrowid); c.close(); return {"token": t}

@app.post("/api/login")
def login(b: Cred):
    c = db(); u = c.execute("SELECT * FROM users WHERE email=?", (b.email.lower(),)).fetchone()
    if not u or u["pw"] != hash_pw(b.password, u["salt"]): raise HTTPException(401, "Wrong email or password")
    t = new_session(c, u["id"]); c.close(); return {"token": t}

@app.get("/api/market")
def market():
    return {"open": is_market_open(), "indices": [{"name": n, **quote(n)} for n in INDICES]}

@app.get("/api/stocks")
def stocks(): return [quote(s) for s in STOCKS]

@app.get("/api/history/{sym}")
def history(sym: str):
    q = quote(sym)
    try:
        import yfinance as yf
        h = yf.Ticker(sym + ".NS").history(period="3mo")
        if len(h) < 5: raise ValueError
        return {"source": "live", "points": [{"d": str(i.date()), "c": round(float(r["Close"]), 2)} for i, r in h.iterrows()]}
    except Exception:
        random.seed(sym); p = q["price"]; pts = []
        for i in range(60):
            pts.append({"d": str(dt.date.today() - dt.timedelta(days=i)), "c": round(p, 2)})
            p /= 1 + random.gauss(0.0004, 0.012)
        return {"source": "simulated", "points": pts[::-1]}

@app.post("/api/funds/add")
def add_funds(b: Amount, authorization: Optional[str] = Header(None)):
    u = user_of(authorization)
    if b.amount <= 0 or b.amount > 10_000_000: raise HTTPException(400, "Enter an amount up to ₹1 crore")
    with LOCK:
        c = db(); c.execute("UPDATE users SET cash=cash+? WHERE id=?", (b.amount, u["id"]))
        c.execute("INSERT INTO txns(user_id,kind,amount,note,ts) VALUES(?,?,?,?,?)", (u["id"], "DEPOSIT", b.amount, "Added virtual funds", now()))
        c.commit(); c.close()
    return {"ok": True}

@app.post("/api/funds/withdraw")
def withdraw(b: Amount, authorization: Optional[str] = Header(None)):
    u = user_of(authorization)
    with LOCK:
        c = db(); cash = c.execute("SELECT cash FROM users WHERE id=?", (u["id"],)).fetchone()["cash"]
        if b.amount <= 0 or b.amount > cash: raise HTTPException(400, "Invalid amount")
        c.execute("UPDATE users SET cash=cash-? WHERE id=?", (b.amount, u["id"]))
        c.execute("INSERT INTO txns(user_id,kind,amount,note,ts) VALUES(?,?,?,?,?)", (u["id"], "WITHDRAW", -b.amount, "Withdrawn", now()))
        c.commit(); c.close()
    return {"ok": True}

@app.post("/api/orders")
def place_order(b: OrderIn, authorization: Optional[str] = Header(None)):
    u = user_of(authorization); sym = b.symbol.upper(); side = b.side.upper(); typ = b.type.upper()
    if sym not in STOCKS: raise HTTPException(404, "Unknown stock")
    if side not in ("BUY", "SELL") or typ not in ("MARKET", "LIMIT") or b.qty < 1:
        raise HTTPException(400, "Invalid order")
    if typ == "LIMIT" and (not b.limit_price or b.limit_price <= 0): raise HTTPException(400, "Enter a limit price")
    if ENFORCE_MARKET_HOURS and not is_market_open(): raise HTTPException(400, "Market is closed (9:15-15:30 IST, Mon-Fri)")
    price = PRICES[sym]["price"]
    with LOCK:
        c = db()
        cur = c.execute("INSERT INTO orders(user_id,symbol,side,type,qty,limit_price,status,created) VALUES(?,?,?,?,?,?,?,?)",
                        (u["id"], sym, side, typ, b.qty, b.limit_price, "PENDING", now()))
        o = dict(c.execute("SELECT * FROM orders WHERE id=?", (cur.lastrowid,)).fetchone())
        immediate = typ == "MARKET" or (side == "BUY" and price <= b.limit_price) or (side == "SELL" and price >= b.limit_price)
        if immediate:
            ok, note = fill(c, o, round(price, 2))
            if not ok:
                c.rollback(); c.close(); raise HTTPException(400, note)
        c.commit(); status = c.execute("SELECT status FROM orders WHERE id=?", (o["id"],)).fetchone()["status"]; c.close()
    return {"id": o["id"], "status": status}

@app.get("/api/orders")
def orders(authorization: Optional[str] = Header(None)):
    u = user_of(authorization); c = db()
    r = [dict(x) for x in c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 100", (u["id"],))]
    c.close(); return r

@app.delete("/api/orders/{oid}")
def cancel(oid: int, authorization: Optional[str] = Header(None)):
    u = user_of(authorization)
    with LOCK:
        c = db()
        n = c.execute("UPDATE orders SET status='CANCELLED' WHERE id=? AND user_id=? AND status='PENDING'", (oid, u["id"])).rowcount
        c.commit(); c.close()
    if not n: raise HTTPException(400, "Only pending orders can be cancelled")
    return {"ok": True}

@app.get("/api/portfolio")
def portfolio(authorization: Optional[str] = Header(None)):
    u = user_of(authorization); c = db()
    hs = []
    for h in c.execute("SELECT * FROM holdings WHERE user_id=?", (u["id"],)):
        p = PRICES[h["symbol"]]["price"]; inv = h["qty"] * h["avg"]; cur = h["qty"] * p
        hs.append({"symbol": h["symbol"], "qty": h["qty"], "avg": round(h["avg"], 2), "price": round(p, 2),
                   "invested": round(inv, 2), "current": round(cur, 2), "pnl": round(cur - inv, 2),
                   "pnl_pct": round((cur - inv) / inv * 100, 2)})
    txns = [dict(x) for x in c.execute("SELECT * FROM txns WHERE user_id=? ORDER BY id DESC LIMIT 50", (u["id"],))]
    c.close()
    inv = sum(h["invested"] for h in hs); cur = sum(h["current"] for h in hs)
    return {"email": u["email"], "cash": round(u["cash"], 2), "holdings": hs, "invested": round(inv, 2),
            "current": round(cur, 2), "pnl": round(cur - inv, 2), "total_value": round(u["cash"] + cur, 2), "txns": txns}

@app.get("/api/watchlist")
def get_watchlist(authorization: Optional[str] = Header(None)):
    u = user_of(authorization); c = db()
    r = [quote(x["symbol"]) for x in c.execute("SELECT symbol FROM watchlist WHERE user_id=?", (u["id"],))]
    c.close(); return r

@app.post("/api/watchlist/{sym}")
def add_watch(sym: str, authorization: Optional[str] = Header(None)):
    u = user_of(authorization); sym = sym.upper()
    if sym not in STOCKS: raise HTTPException(404, "Unknown stock")
    c = db(); c.execute("INSERT OR IGNORE INTO watchlist VALUES(?,?)", (u["id"], sym)); c.commit(); c.close()
    return {"ok": True}

@app.delete("/api/watchlist/{sym}")
def del_watch(sym: str, authorization: Optional[str] = Header(None)):
    u = user_of(authorization); c = db()
    c.execute("DELETE FROM watchlist WHERE user_id=? AND symbol=?", (u["id"], sym.upper())); c.commit(); c.close()
    return {"ok": True}

@app.get("/")
def index(): return FileResponse("static/index.html")
app.mount("/static", StaticFiles(directory="static"), name="static")
