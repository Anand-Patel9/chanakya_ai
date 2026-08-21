"""
Chanakya AI - Agent 1
C1: RULE EXECUTION.

Approved, executable obligations are tested against actual fund data.

NOTE: there is deliberately NO AI in this module. Once an obligation has been
translated into a structured rule and a human has approved it, testing it is
arithmetic. Using an LLM here would make results non-deterministic and
unauditable - exactly what a compliance function cannot accept.

Run:
    python execute.py
"""

from datetime import datetime
import pandas as pd
from db import get_conn, log

# ---------------------------------------------------------------------------
# Rule handlers. Each takes (obligation_row, conn) and returns a list of dicts:
#   {fund_id, scheme_name, observed, passed, detail}
#
# Handlers are matched to obligations by check_field, which the routing agent
# chose. Adding a new testable field means adding one handler here.
# ---------------------------------------------------------------------------


def check_deployment(ob, conn):
    """NFO deployment: if days_since_allotment exceeds the threshold,
    deployment_pct must be 100."""
    limit = ob["threshold"] or 30
    df = pd.read_sql_query(
        "SELECT id, scheme_name, days_since_allotment, deployment_pct FROM funds",
        conn)
    out = []
    for _, r in df.iterrows():
        overdue = r["days_since_allotment"] > limit
        undeployed = r["deployment_pct"] < 100
        passed = not (overdue and undeployed)
        out.append({
            "fund_id": int(r["id"]),
            "scheme_name": r["scheme_name"],
            "observed": float(r["days_since_allotment"]),
            "passed": passed,
            "detail": (f"{int(r['days_since_allotment'])} days since allotment, "
                       f"{r['deployment_pct']:.0f}% deployed"),
        })
    return out


def check_nfo_period(ob, conn):
    """NFO subscription window must not exceed the stated maximum."""
    limit = ob["threshold"] or 15
    df = pd.read_sql_query(
        "SELECT id, scheme_name, nfo_open_days FROM funds", conn)
    out = []
    for _, r in df.iterrows():
        passed = r["nfo_open_days"] <= limit
        out.append({
            "fund_id": int(r["id"]),
            "scheme_name": r["scheme_name"],
            "observed": float(r["nfo_open_days"]),
            "passed": passed,
            "detail": f"NFO open {int(r['nfo_open_days'])} days (limit {limit:.0f})",
        })
    return out


def check_portfolio_overlap(ob, conn):
    """Portfolio overlap between a Value fund and a Contra fund.

    Overlap is the sum of the minimum weight of each commonly held stock -
    the standard market definition, and the method the routing agent described.
    """
    limit = ob["threshold"] or 50
    funds = pd.read_sql_query(
        "SELECT id, scheme_name, sub_category FROM funds", conn)
    value = funds[funds["sub_category"] == "Value"]
    contra = funds[funds["sub_category"] == "Contra"]
    if value.empty or contra.empty:
        return []

    out = []
    for _, v in value.iterrows():
        for _, c in contra.iterrows():
            hv = pd.read_sql_query(
                "SELECT stock_name, weight_pct FROM holdings WHERE fund_id=?",
                conn, params=(int(v["id"]),))
            hc = pd.read_sql_query(
                "SELECT stock_name, weight_pct FROM holdings WHERE fund_id=?",
                conn, params=(int(c["id"]),))
            merged = hv.merge(hc, on="stock_name", suffixes=("_v", "_c"))
            overlap = float(
                merged[["weight_pct_v", "weight_pct_c"]].min(axis=1).sum())
            passed = overlap <= limit
            out.append({
                "fund_id": int(v["id"]),
                "scheme_name": f"{v['scheme_name']} vs {c['scheme_name']}",
                "observed": round(overlap, 2),
                "passed": passed,
                "detail": (f"{len(merged)} common holdings, "
                           f"overlap {overlap:.1f}% (limit {limit:.0f}%)"),
            })
    return out


def check_ter(ob, conn):
    """Total Expense Ratio against a cap."""
    limit = ob["threshold"] or 2.25
    df = pd.read_sql_query(
        "SELECT id, scheme_name, ter_pct FROM funds WHERE category='Equity'", conn)
    out = []
    for _, r in df.iterrows():
        passed = r["ter_pct"] <= limit
        out.append({
            "fund_id": int(r["id"]),
            "scheme_name": r["scheme_name"],
            "observed": float(r["ter_pct"]),
            "passed": passed,
            "detail": f"TER {r['ter_pct']:.2f}% (cap {limit:.2f}%)",
        })
    return out


HANDLERS = {
    "deployment_pct": check_deployment,
    "days_since_allotment": check_deployment,
    "nfo_open_days": check_nfo_period,
    "weight_pct": check_portfolio_overlap,
    "ter_pct": check_ter,
}


def run():
    conn = get_conn()

    obligations = conn.execute(
        """SELECT * FROM obligations
           WHERE status='approved' AND type='numeric' AND check_field IS NOT NULL
           ORDER BY id"""
    ).fetchall()

    if not obligations:
        print("No approved executable obligations. Run route.py then review.py.")
        conn.close()
        return

    conn.execute("DELETE FROM breaches")
    conn.commit()

    print(f"Executing {len(obligations)} approved rule(s) against fund data\n")

    total_breaches = 0
    for ob in obligations:
        handler = HANDLERS.get(ob["check_field"])
        print("=" * 74)
        print(f"Rule #{ob['id']}  [{ob['category']}]   citation: {ob['citation']}")
        print(f"  {ob['obligation_text'][:150]}")
        print(f"  test: {ob['check_field']} {ob['comparator']} {ob['threshold']} "
              f"{ob['threshold_unit'] or ''}")
        print("-" * 74)

        if not handler:
            print(f"  no handler for check_field '{ob['check_field']}' - skipped\n")
            log("execution", "agent", f"obligation #{ob['id']}",
                "SKIPPED", f"no handler for {ob['check_field']}", ob["id"])
            continue

        try:
            results = handler(ob, conn)
        except Exception as e:
            print(f"  ERROR: {e}\n")
            log("execution", "agent", f"obligation #{ob['id']}", "ERROR",
                str(e)[:300], ob["id"])
            continue

        breaches = [r for r in results if not r["passed"]]
        for r in results:
            mark = "BREACH " if not r["passed"] else "   pass"
            print(f"  {mark}  {r['scheme_name'][:42]:44s} {r['detail']}")

        for b in breaches:
            conn.execute(
                """INSERT INTO breaches
                   (obligation_id, fund_id, scheme_name, observed, threshold,
                    comparator, unit, severity, citation, detected_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (ob["id"], b["fund_id"], b["scheme_name"], b["observed"],
                 ob["threshold"], ob["comparator"], ob["threshold_unit"],
                 ob["severity"], ob["citation"],
                 datetime.now().isoformat(timespec="seconds")))
            conn.commit()

        total_breaches += len(breaches)
        log("execution", "agent",
            f"obligation #{ob['id']} | {ob['category']}",
            f"tested {len(results)} funds, {len(breaches)} breach(es)",
            "; ".join(f"{b['scheme_name']}: {b['detail']}" for b in breaches)
            or "all compliant",
            ob["id"])
        print()

    conn.close()
    print("=" * 74)
    print(f"{total_breaches} breach(es) detected and recorded.")
    print("Every rule execution is written to audit_log.")


if __name__ == "__main__":
    run()