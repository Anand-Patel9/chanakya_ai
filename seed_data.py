"""
Chanakya AI - Agent 1
A3: Synthetic AMC data (funds + holdings).

Deliberately seeded so that:
  - Chanakya Bluechip Equity Fund   -> TER 2.65%  CLEAR BREACH (cap 2.25%)
  - Chanakya Midcap Opportunities   -> TER 2.24%  BORDERLINE (just inside)
  - remaining three                 -> comfortably compliant
Also seeds one sector-concentration breach for a second demo scenario.

Run:
    python seed_data.py
"""

import random
from datetime import date, timedelta
from faker import Faker
from db import get_conn, init_db, log

fake = Faker("en_IN")
random.seed(42)   # reproducible demo - important when you're pitching live

SECTORS = ["Banking & Finance", "IT", "Pharma", "FMCG", "Auto",
           "Energy", "Metals", "Infrastructure"]

# (scheme_name, category, aum_crore, ter_pct)  -- TER is the demo lever
FUNDS = [
    ("Chanakya Bluechip Equity Fund",   "Equity", 4200.0, 2.65),  # BREACH
    ("Chanakya Midcap Opportunities",   "Equity", 1850.0, 2.24),  # borderline
    ("Chanakya Balanced Advantage",     "Hybrid", 3100.0, 1.95),  # ok
    ("Chanakya Short Duration Debt",    "Debt",   2400.0, 1.10),  # ok
    ("Chanakya Nifty 50 Index Fund",    "Equity",  900.0, 0.35),  # ok
]


def seed_funds():
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM holdings")
    c.execute("DELETE FROM funds")

    for i, (name, cat, aum, ter) in enumerate(FUNDS, start=1):
        code = f"CHK{1000 + i}"
        nav = round(random.uniform(18, 240), 4)
        inception = (date.today() - timedelta(days=random.randint(400, 2600))).isoformat()
        c.execute(
            """INSERT INTO funds
               (scheme_name, scheme_code, category, aum_crore, ter_pct, nav, inception)
               VALUES (?,?,?,?,?,?,?)""",
            (name, code, cat, aum, ter, nav, inception),
        )

    conn.commit()
    conn.close()
    print(f"Seeded {len(FUNDS)} funds.")


def seed_holdings():
    """Build holdings that sum to ~100% per fund.

    Fund 1 also gets a deliberate single-sector overweight (Banking ~38%)
    so you have a second, non-TER breach available if time allows.
    """
    conn = get_conn()
    c = conn.cursor()
    funds = c.execute("SELECT id, aum_crore FROM funds").fetchall()
    today = date.today().isoformat()

    for f in funds:
        fund_id, aum = f["id"], f["aum_crore"]

        if fund_id == 1:
            # concentrated book: Banking heavy
            plan = [("Banking & Finance", 38.0, 5), ("IT", 22.0, 4),
                    ("Pharma", 15.0, 3), ("FMCG", 13.0, 3), ("Auto", 12.0, 3)]
        else:
            picked = random.sample(SECTORS, 5)
            weights = [26.0, 22.0, 20.0, 18.0, 14.0]
            plan = [(s, w, random.randint(3, 5)) for s, w in zip(picked, weights)]

        for sector, sector_weight, n in plan:
            # split the sector weight across n stocks
            cuts = sorted(random.uniform(0, 1) for _ in range(n - 1))
            cuts = [0.0] + cuts + [1.0]
            for j in range(n):
                w = round(sector_weight * (cuts[j + 1] - cuts[j]), 3)
                if w <= 0.05:
                    w = 0.05
                stock = f"{fake.last_name()} {random.choice(['Industries','Ltd','Finance','Motors','Labs'])}"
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

    # quick verification
    conn = get_conn()
    print("\n--- Funds ---")
    for r in conn.execute("SELECT scheme_name, category, aum_crore, ter_pct FROM funds"):
        print(f"  {r['scheme_name']:35s} {r['category']:7s} "
              f"AUM {r['aum_crore']:8.1f} cr   TER {r['ter_pct']:.2f}%")

    print("\n--- Sector concentration (Fund 1) ---")
    q = """SELECT sector, ROUND(SUM(weight_pct),2) AS w
           FROM holdings WHERE fund_id=1 GROUP BY sector ORDER BY w DESC"""
    for r in conn.execute(q):
        print(f"  {r['sector']:20s} {r['w']:6.2f}%")
    conn.close()