"""
Chanakya AI - Agent 1 (Compliance & Reporting)
Database layer: schema creation + helpers.

Run directly to (re)create the database:
    python db.py
"""

import sqlite3
from datetime import datetime

DB_PATH = "chanakya.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # lets you access columns by name
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()

    # ---- 1. Circulars: raw regulatory text as ingested -------------------
    c.execute("""
    CREATE TABLE IF NOT EXISTS circulars (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        filename      TEXT NOT NULL,
        title         TEXT,
        circular_date TEXT,
        raw_text      TEXT,
        ingested_at   TEXT
    )""")

    # ---- 2. Obligations: structured rules extracted from text ------------
    # This table IS the "regulatory text -> machine-actionable rule" bridge.
    c.execute("""
    CREATE TABLE IF NOT EXISTS obligations (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        circular_id     INTEGER,
        category        TEXT,      -- e.g. 'TER', 'Disclosure', 'KYC'
        obligation_text TEXT,      -- plain-language statement of the duty
        type            TEXT,      -- numeric | procedural | ambiguous
        threshold       REAL,      -- numeric limit, NULL if not numeric
        threshold_unit  TEXT,      -- e.g. 'percent', 'days', 'INR_crore'
        comparator      TEXT,      -- e.g. '<=', '>=', '=='
        entity_type     TEXT,      -- e.g. 'AMC', 'Stockbroker', 'InvIT'
        citation        TEXT,      -- clause / para reference
        deadline        TEXT,
        severity        TEXT,      -- high | medium | low
        status          TEXT DEFAULT 'pending_review',
        FOREIGN KEY (circular_id) REFERENCES circulars(id)
    )""")

    # ---- 3. Funds: synthetic AMC scheme master ---------------------------
    c.execute("""
    CREATE TABLE IF NOT EXISTS funds (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        scheme_name  TEXT,
        scheme_code  TEXT,
        category     TEXT,      -- Equity | Debt | Hybrid
        aum_crore    REAL,
        ter_pct      REAL,
        nav          REAL,
        inception    TEXT
    )""")

    # ---- 4. Holdings: what each fund owns --------------------------------
    c.execute("""
    CREATE TABLE IF NOT EXISTS holdings (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        fund_id      INTEGER,
        stock_name   TEXT,
        sector       TEXT,
        weight_pct   REAL,
        market_value REAL,
        as_of_date   TEXT,
        FOREIGN KEY (fund_id) REFERENCES funds(id)
    )""")

    # ---- 5. Audit log: every decision, by agent or human ------------------
    # The problem statement names auditability twice. This is that answer.
    c.execute("""
    CREATE TABLE IF NOT EXISTS audit_log (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp     TEXT,
        stage         TEXT,   -- ingest | applicability | extraction | ...
        actor         TEXT,   -- agent | human
        input_summary TEXT,
        decision      TEXT,
        reasoning     TEXT,
        ref_id        INTEGER -- circular_id or obligation_id
    )""")

    # ---- 6. Tasks: procedural obligations become work items --------------
    c.execute("""
    CREATE TABLE IF NOT EXISTS tasks (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        obligation_id INTEGER,
        description   TEXT,
        owner         TEXT,
        due_date      TEXT,
        status        TEXT DEFAULT 'open',
        FOREIGN KEY (obligation_id) REFERENCES obligations(id)
    )""")

    conn.commit()
    conn.close()
    print(f"Database ready: {DB_PATH}")


def log(stage, actor, input_summary, decision, reasoning="", ref_id=None):
    """Append one row to the audit trail. Call this everywhere."""
    conn = get_conn()
    conn.execute(
        """INSERT INTO audit_log
           (timestamp, stage, actor, input_summary, decision, reasoning, ref_id)
           VALUES (?,?,?,?,?,?,?)""",
        (datetime.now().isoformat(timespec="seconds"), stage, actor,
         input_summary, decision, reasoning, ref_id),
    )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()