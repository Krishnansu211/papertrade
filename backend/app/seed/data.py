"""Seed data. Prices here are rough placeholders used only until the price job writes real or simulated values.
Verify provider_symbol values against Yahoo Finance when you first test live prices."""
from datetime import date, timedelta

SECTORS = ["Information Technology", "Banking", "Energy", "FMCG", "Automobile", "Pharma",
           "Metals", "Telecom", "Infrastructure", "Consumer", "Financial Services"]

# symbol, name, sector, placeholder price in rupees
STOCKS = [
    ("RELIANCE", "Reliance Industries", "Energy", 1400), ("TCS", "Tata Consultancy Services", "Information Technology", 3200),
    ("HDFCBANK", "HDFC Bank", "Banking", 1000), ("INFY", "Infosys", "Information Technology", 1600),
    ("ICICIBANK", "ICICI Bank", "Banking", 1350), ("SBIN", "State Bank of India", "Banking", 850),
    ("BHARTIARTL", "Bharti Airtel", "Telecom", 1950), ("ITC", "ITC", "FMCG", 420),
    ("LT", "Larsen & Toubro", "Infrastructure", 3600), ("HINDUNILVR", "Hindustan Unilever", "FMCG", 2400),
    ("KOTAKBANK", "Kotak Mahindra Bank", "Banking", 2100), ("AXISBANK", "Axis Bank", "Banking", 1150),
    ("MARUTI", "Maruti Suzuki", "Automobile", 12500), ("SUNPHARMA", "Sun Pharmaceutical", "Pharma", 1700),
    ("HCLTECH", "HCL Technologies", "Information Technology", 1500), ("WIPRO", "Wipro", "Information Technology", 270),
    ("ASIANPAINT", "Asian Paints", "Consumer", 2400), ("TITAN", "Titan Company", "Consumer", 3600),
    ("NTPC", "NTPC", "Energy", 330), ("TATASTEEL", "Tata Steel", "Metals", 160),
]
# symbol, name, Yahoo symbol, placeholder price
INDICES = [("NIFTY50", "Nifty 50", "^NSEI", 25800, "NSE"), ("SENSEX", "BSE Sensex", "^BSESN", 84500, "BSE"),
           ("BANKNIFTY", "Nifty Bank", "^NSEBANK", 58000, "NSE")]
ETFS = [("NIFTYBEES", "Nippon India ETF Nifty 50 BeES", 280), ("BANKBEES", "Nippon India ETF Bank BeES", 560),
        ("GOLDBEES", "Nippon India ETF Gold BeES", 90), ("ITBEES", "Nippon India ETF Nifty IT", 40),
        ("JUNIORBEES", "Nippon India ETF Nifty Next 50 Junior BeES", 750)]
# Simplified membership (a subset of the real indices)
BANK_STOCKS = ["HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "AXISBANK"]


def sample_ipos(today: date):
    """Fictional IPOs, dates relative to today so the demo always has open, upcoming and listed ones."""
    d = lambda n: today + timedelta(days=n)
    # name, symbol, sector, band_min, band_max (rupees), lot, issue size (rupees), open offset, subscription
    rows = [
        ("Nova Renewables Ltd", "NOVAREN", "Energy", 270, 285, 52, 8_500_000_000, -1, 3.4),
        ("Bharat Fintech Ltd", "BHARATFIN", "Financial Services", 410, 432, 34, 12_000_000_000, 0, 1.2),
        ("Kaveri Foods Ltd", "KAVERIFD", "FMCG", 120, 128, 117, 4_200_000_000, 6, 0),
        ("Medilife Diagnostics Ltd", "MEDILIFE", "Pharma", 560, 590, 25, 9_800_000_000, 9, 0),
        ("Urbanline Logistics Ltd", "URBANLOG", "Infrastructure", 190, 201, 74, 6_300_000_000, -9, 18.7),
        ("Sagar Textiles Ltd", "SAGARTEX", "Consumer", 95, 100, 150, 2_100_000_000, -20, 42.1),
    ]
    for name, sym, sec, lo, hi, lot, size, off, sub in rows:
        yield dict(name=name, symbol=sym, sector=sec, price_min_paise=lo * 100, price_max_paise=hi * 100, lot_size=lot,
                   issue_size_paise=size * 100, open_date=d(off), close_date=d(off + 2), allotment_date=d(off + 5),
                   listing_date=d(off + 7), subscription_x=sub,
                   about="Fictional company created for this demo.")

# Always present offline. More funds are resolved from mfapi.in by `python -m app.seed --mf`.
MF_BASE = [(100822, "UTI Nifty Index Fund - Regular Plan - Growth Option", "UTI Mutual Fund", "INDEX", "REGULAR")]
MF_QUERIES = [("UTI Nifty 50 Index Direct Growth", "INDEX"), ("HDFC Flexi Cap Direct Growth", "EQUITY"),
              ("Parag Parikh Flexi Cap Direct Growth", "EQUITY"), ("SBI Small Cap Direct Growth", "EQUITY"),
              ("ICICI Prudential Balanced Advantage Direct Growth", "HYBRID"), ("HDFC Short Term Debt Direct Growth", "DEBT")]
