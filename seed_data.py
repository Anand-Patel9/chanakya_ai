"""
Chanakya AI - Agent 1
A3: Synthetic AMC data (funds + holdings).

The fields here were chosen AFTER seeing what the ingested circulars
actually regulate: NFO deployment timelines, NFO open period, portfolio
overlap between Value and Contra funds, and TER.

Deliberate breaches seeded for the demo:
  Bluechip  - 45 days since allotment, only 72% deployed -> breaches the
              30-business-day NFO deployment rule (circular clause 2(b))
  Nifty 50  - NFO stayed open 18 days -> breaches the 15-day cap (clause 1.7.1)
  Bluechip  - TER 2.65% -> breaches the 2.25% equity cap
  Value/Contra pair - high holdings overlap -> tests the 50% overlap rule

Run:
    python seed_data.py
"""

import random
from datetime import date, timedelta
from faker import Faker
from db import get_conn, init_db, log

fake = Faker("en_IN")
random.seed(42)   # reproducible - you do not want surprise numbers on stage

SECTORS = ["Banking & Finance", "IT", "Pharma", "FMCG", "Auto",
           "Energy", "Metals", "Infrastructure"]

# name, category, sub_category, aum_crore, ter_pct,
#   days_since_allotment, deployment_pct, nfo_open_days
FUNDS = [
    ("Chanakya Bluechip Equity Fund", "Equity", "Large Cap", 4200.0, 2.65,  45,  72.0, 12),
    ("Chanakya Midcap Opportunities", "Equity", "Mid Cap",   1850.0, 2.24,  28,  96.0, 10),
    ("Chanakya Value Fund",           "Equity", "Value",     3100.0, 1.95, 120, 100.0, 14),
    ("Chanakya Contra Fund",          "Equity", "Contra",    2400.0, 1.85, 140, 100.0, 13),
    ("Chanakya Nifty 50 Index Fund",  "Equity", "Index",      900.0, 0.35, 200, 100.0, 18),
]

# A shared stock universe so Value and Contra genuinely overlap.
SHARED_STOCKS = [
    ("HDFC Bank Ltd", "Banking & Finance"),
    ("ICICI Bank Ltd", "Banking & Finance"),
    ("Infosys Ltd", "IT"),
    ("Tata Consultancy Services", "IT"),
    ("Sun Pharmaceutical Ltd", "Pharma"),
    ("Hindustan Unilever Ltd", "FMCG"),
    ("Maruti Suzuki India Ltd", "Auto"),
    ("Reliance Industries Ltd", "Energy"),
    ("Tata Steel Ltd", "Metals"),
    ("Larsen & Toubro Ltd", "Infrastructure"),
]


def seed_funds():
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM holdings")
    c.execute("DELETE FROM funds")

    for i, (name, cat, sub, aum, ter, days, deploy, nfo_days) in enumerate(FUNDS, start=1):
        code = f"CHK{1000 + i}"
        nav = round(random.uniform(18, 240), 4)
        inception = (date.today() - timedelta(days=random.randint(400, 2600))).isoformat()
        allotment = (date.today() - timedelta(days=days)).isoformat()
        c.execute(
            """INSERT INTO funds
               (scheme_name, scheme_code, category, sub_category, aum_crore,
                ter_pct, nav, inception, nfo_allotment_date,
                days_since_allotment, deployment_pct, nfo_open_days)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (name, code, cat, sub, aum, ter, nav, inception,
             allotment, days, deploy, nfo_days),
        )

    conn.commit()
    conn.close()
    print(f"Seeded {len(FUNDS)} funds.")


def seed_holdings():
    """Holdings sum to ~100% per fund.

    Value (id 3) and Contra (id 4) deliberately share 7 of 10 stocks so the
    50% portfolio-overlap obligation has something real to detect.
    """
    conn = get_conn()
    c = conn.cursor()
    funds = c.execute(
        "SELECT id, aum_crore, sub_category FROM funds ORDER BY id").fetchall()
    today = date.today().isoformat()

    for f in funds:
        fund_id, aum, sub = f["id"], f["aum_crore"], f["sub_category"]

        if sub == "Large Cap":
            # concentrated book: Banking heavy (38%)
            plan = [("Banking & Finance", 38.0), ("IT", 22.0), ("Pharma", 15.0),
                    ("FMCG", 13.0), ("Auto", 12.0)]
            rows = []
            for sector, w in plan:
                n = 3
                cuts = sorted(random.uniform(0, 1) for _ in range(n - 1))
                cuts = [0.0] + cuts + [1.0]
                for j in range(n):
                    part = round(w * (cuts[j + 1] - cuts[j]), 3) or 0.05
                    stock = f"{fake.last_name()} {random.choice(['Industries','Ltd','Finance','Motors','Labs'])}"
                    rows.append((stock, sector, part))

        elif sub in ("Value", "Contra"):
            # Value and Contra: first 7 stocks shared, last 3 differ
            picks = SHARED_STOCKS[:7]
            if sub == "Value":
                picks = picks + SHARED_STOCKS[7:10]
            else:
                picks = picks + [("Bajaj Finance Ltd", "Banking & Finance"),
                                 ("Wipro Ltd", "IT"),
                                 ("Cipla Ltd", "Pharma")]
            each = round(100.0 / len(picks), 3)
            rows = [(s, sec, each) for s, sec in picks]

        else:
            picked = random.sample(SECTORS, 5)
            weights = [26.0, 22.0, 20.0, 18.0, 14.0]
            rows = []
            for sector, w in zip(picked, weights):
                n = random.randint(2, 4)
                cuts = sorted(random.uniform(0, 1) for _ in range(n - 1))
                cuts = [0.0] + cuts + [1.0]
                for j in range(n):
                    part = round(w * (cuts[j + 1] - cuts[j]), 3) or 0.05
                    stock = f"{fake.last_name()} {random.choice(['Industries','Ltd','Finance','Motors','Labs'])}"
                    rows.append((stock, sector, part))

        for stock, sector, w in rows:
            c.execute(
                """INSERT INTO holdings
                   (fund_id, stock_name, sector, weight_pct, market_value, as_of_date)
                   VALUES (?,?,?,?,?,?)""",
                (fund_id, stock, sector, w, round(aum * w / 100, 2), today),
            )

    conn.commit()
    conn.close()
    print("Seeded holdings for all funds.")


if __name__ == "__main__":
    init_db()
    seed_funds()
    seed_holdings()
    log("seed", "agent", "synthetic dataset",
        f"created {len(FUNDS)} funds with holdings",
        "Deterministic seed (42) for reproducible demo")

    conn = get_conn()
    print("\n--- Funds ---")
    q = """SELECT scheme_name, sub_category, aum_crore, ter_pct,
                  days_since_allotment, deployment_pct, nfo_open_days FROM funds"""
    for r in conn.execute(q):
        print(f"  {r['scheme_name']:32s} {r['sub_category']:10s} "
              f"TER {r['ter_pct']:.2f}%  "
              f"{r['days_since_allotment']:3d}d since allot  "
              f"{r['deployment_pct']:5.1f}% deployed  "
              f"NFO {r['nfo_open_days']:2d}d")

    print("\n--- Value / Contra overlap ---")
    vq = "SELECT stock_name FROM holdings WHERE fund_id=(SELECT id FROM funds WHERE sub_category=?)"
    v = {r["stock_name"] for r in conn.execute(vq, ("Value",))}
    ct = {r["stock_name"] for r in conn.execute(vq, ("Contra",))}
    common = v & ct
    print(f"  Value holds {len(v)}, Contra holds {len(ct)}, common: {len(common)}")
    print(f"  overlap = {round(100*len(common)/max(len(v),1),1)}%")

    print("\n--- Sector concentration (Fund 1) ---")
    q = """SELECT sector, ROUND(SUM(weight_pct),2) AS w
           FROM holdings
           WHERE fund_id=(SELECT id FROM funds WHERE sub_category='Large Cap')
           GROUP BY sector ORDER BY w DESC"""
    for r in conn.execute(q):
        print(f"  {r['sector']:20s} {r['w']:6.2f}%")
    conn.close()