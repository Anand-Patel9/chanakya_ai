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
    conn.row_factory = sqlite3.Row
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
    c.execute("""
    CREATE TABLE IF NOT EXISTS obligations (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        circular_id     INTEGER,
        category        TEXT,
        obligation_text TEXT,
        type            TEXT,
        threshold       REAL,
        threshold_unit  TEXT,
        comparator      TEXT,
        entity_type     TEXT,
        citation        TEXT,
        deadline        TEXT,
        severity        TEXT,
        check_field     TEXT,
        check_scope     TEXT,
        status          TEXT DEFAULT 'pending_review',
        FOREIGN KEY (circular_id) REFERENCES circulars(id)
    )""")

    # ---- 3. Funds: synthetic AMC scheme master ---------------------------
    # Columns chosen to match what the ingested circulars actually regulate:
    # NFO deployment timelines, NFO open period, sub-category, TER.
    c.execute("""
    CREATE TABLE IF NOT EXISTS funds (
        id                   INTEGER PRIMARY KEY AUTOINCREMENT,
        scheme_name          TEXT,
        scheme_code          TEXT,
        category             TEXT,
        sub_category         TEXT,
        aum_crore            REAL,
        ter_pct              REAL,
        nav                  REAL,
        inception            TEXT,
        nfo_allotment_date   TEXT,
        days_since_allotment INTEGER,
        deployment_pct       REAL,
        nfo_open_days        INTEGER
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
    c.execute("""
    CREATE TABLE IF NOT EXISTS audit_log (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp     TEXT,
        stage         TEXT,
        actor         TEXT,
        input_summary TEXT,
        decision      TEXT,
        reasoning     TEXT,
        ref_id        INTEGER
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

    # ---- 7. Breaches: results of executing rules against data ------------
    c.execute("""
    CREATE TABLE IF NOT EXISTS breaches (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        obligation_id INTEGER,
        fund_id       INTEGER,
        scheme_name   TEXT,
        observed      REAL,
        threshold     REAL,
        comparator    TEXT,
        unit          TEXT,
        severity      TEXT,
        citation      TEXT,
        detected_at   TEXT,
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