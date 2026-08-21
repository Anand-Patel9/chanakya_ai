"""
Chanakya AI - Agent 1
B5: HUMAN REVIEW GATE.

No extracted obligation executes until a compliance officer approves it.

This is a deliberate design choice, not a missing feature. An agent that
commits regulatory interpretations with no human confirmation is a liability
in a regulated context. The agent does the work; a human owns the decision.
Both are recorded in the audit trail with the actor named.

Run:
    python review.py             # interactive review
    python review.py --status    # just show current status
    python review.py --approve-all   # bulk approve (demo convenience)
"""

import sys
import textwrap
from db import get_conn, log


def show_status():
    conn = get_conn()
    rows = conn.execute(
        """SELECT status, COUNT(*) n FROM obligations GROUP BY status"""
    ).fetchall()
    total = conn.execute("SELECT COUNT(*) FROM obligations").fetchone()[0]
    conn.close()

    print(f"\n{total} obligations in the register:")
    for r in rows:
        print(f"   {r['status']:16s} {r['n']}")
    print()


def print_obligation(ob):
    print("=" * 74)
    print(f"Obligation #{ob['id']}   [{ob['category']}]   severity: {ob['severity']}")
    print("-" * 74)
    for line in textwrap.wrap(ob["obligation_text"] or "", 72):
        print(f"  {line}")
    print()
    if ob["threshold"] is not None:
        print(f"  test      : {ob['comparator']} {ob['threshold']} {ob['threshold_unit'] or ''}")
    print(f"  type      : {ob['type']}")
    print(f"  applies to: {ob['entity_type']}")
    print(f"  citation  : {ob['citation']}")
    if ob["deadline"]:
        print(f"  deadline  : {ob['deadline']}")
    print()


def interactive():
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM obligations WHERE status='pending_review' ORDER BY id"
    ).fetchall()
    conn.close()

    if not rows:
        print("Nothing pending review.")
        show_status()
        return

    print(f"\n{len(rows)} obligation(s) awaiting compliance officer approval.")
    print("For each: [a]pprove  [r]eject  [s]kip  [q]uit\n")

    for ob in rows:
        print_obligation(ob)
        choice = input("  a/r/s/q > ").strip().lower()

        if choice == "q":
            break
        if choice == "s":
            print("  skipped\n")
            continue

        if choice == "a":
            new_status, decision = "approved", "APPROVED for execution"
        elif choice == "r":
            new_status, decision = "rejected", "REJECTED - not applicable / misextracted"
        else:
            print("  unrecognised, skipping\n")
            continue

        note = input("  note (optional) > ").strip()

        conn = get_conn()
        conn.execute("UPDATE obligations SET status=? WHERE id=?",
                     (new_status, ob["id"]))
        conn.commit()
        conn.close()

        log("human_review", "human",
            f"obligation #{ob['id']} | {ob['category']}",
            decision, note or "no note provided", ob["id"])

        print(f"  -> {new_status}\n")

    show_status()


def approve_all():
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, category FROM obligations WHERE status='pending_review'"
    ).fetchall()
    for ob in rows:
        conn.execute("UPDATE obligations SET status='approved' WHERE id=?", (ob["id"],))
    conn.commit()
    conn.close()

    for ob in rows:
        log("human_review", "human",
            f"obligation #{ob['id']} | {ob['category']}",
            "APPROVED for execution",
            "bulk approval by compliance officer", ob["id"])

    print(f"Approved {len(rows)} obligations.")
    show_status()


if __name__ == "__main__":
    if "--status" in sys.argv:
        show_status()
    elif "--approve-all" in sys.argv:
        approve_all()
    else:
        interactive()