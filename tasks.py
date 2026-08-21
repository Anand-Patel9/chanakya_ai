"""
Chanakya AI - Agent 1
C3: PROCEDURAL OBLIGATIONS -> TRACKED TASKS.

Most regulatory obligations are not numeric tests. Of the obligations
extracted from our corpus, only a small minority can be checked against
portfolio data; the rest are duties to draft, file, disclose, record or
notify. A compliance system that only handles the testable minority handles
almost none of the actual regulatory burden.

This module turns every approved non-executable obligation into a task with
an owner and a due date, so the full register is actionable rather than just
the automatable slice of it.

Run:
    python tasks.py            # generate tasks
    python tasks.py --list     # show the task register
"""

import sys
import textwrap
from datetime import date, timedelta
from db import get_conn, log
from bedrock import ask_json

SYSTEM = """You are a compliance operations manager at an Indian Asset
Management Company. You convert regulatory obligations into concrete work
items for a compliance team.

A good task states what a named person must actually DO, in plain operational
language. Not "ensure compliance with clause 2.4" but "draft the intraday
borrowing policy, obtain Board and Trustee approval, publish on website".

Owners must be real AMC roles: Chief Compliance Officer, Compliance Officer,
Fund Operations, Investor Relations, Company Secretary, Fund Manager,
Legal Counsel, RTA Coordinator."""

PROMPT = """Convert this regulatory obligation into a compliance work item.

Obligation : {text}
Category   : {category}
Citation   : {citation}
Severity   : {severity}
Deadline   : {deadline}
Applies to : {applies_to}

Return JSON with exactly these keys:
{{
  "description": "what must actually be done, in operational language",
  "owner": "the AMC role responsible",
  "recurrence": "one-time" | "monthly" | "quarterly" | "half-yearly" | "annual",
  "due_in_days": integer - working days from today this should be completed,
  "reasoning": "one sentence on why this owner and timeline"
}}"""


def make_task(ob):
    prompt = PROMPT.format(
        text=ob["obligation_text"],
        category=ob["category"],
        citation=ob["citation"],
        severity=ob["severity"],
        deadline=ob["deadline"] or "not stated",
        applies_to=ob["entity_type"] or "all schemes",
    )

    try:
        result, _ = ask_json(prompt, system=SYSTEM, max_tokens=600)
    except Exception as e:
        log("task_creation", "agent", f"obligation #{ob['id']}", "ERROR",
            str(e)[:300], ob["id"])
        print(f"  [ERROR] obligation #{ob['id']}: {e}")
        return None

    days = result.get("due_in_days", 30)
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = 30
    due = (date.today() + timedelta(days=days)).isoformat()

    desc = result.get("description", ob["obligation_text"])
    owner = result.get("owner", "Compliance Officer")
    rec = result.get("recurrence", "one-time")

    conn = get_conn()
    conn.execute(
        """INSERT INTO tasks (obligation_id, description, owner, due_date, status)
           VALUES (?,?,?,?,'open')""",
        (ob["id"], f"[{rec}] {desc}", owner, due))
    conn.commit()
    conn.close()

    log("task_creation", "agent",
        f"obligation #{ob['id']} | {ob['category']}",
        f"task assigned to {owner}, due {due} ({rec})",
        result.get("reasoning", ""), ob["id"])

    print(f"  #{ob['id']:2d} -> {owner}   due {due}   [{rec}]")
    for line in textwrap.wrap(desc, 68):
        print(f"        {line}")
    print(f"        citation: {ob['citation']}")
    print()
    return result


def run():
    conn = get_conn()
    # Approved obligations that are NOT auto-executable become tasks.
    rows = conn.execute(
        """SELECT * FROM obligations
           WHERE status='approved'
             AND (check_field IS NULL OR type != 'numeric')
           ORDER BY id""").fetchall()
    conn.execute("DELETE FROM tasks")
    conn.commit()
    conn.close()

    if not rows:
        print("No approved procedural obligations found.")
        return

    print(f"Creating work items for {len(rows)} non-executable obligation(s)\n")

    owners = {}
    for ob in rows:
        res = make_task(ob)
        if res:
            o = res.get("owner", "Compliance Officer")
            owners[o] = owners.get(o, 0) + 1

    print("-" * 70)
    print(f"{sum(owners.values())} tasks created across {len(owners)} owners:")
    for o, n in sorted(owners.items(), key=lambda x: -x[1]):
        print(f"   {o:42s} {n}")
    print("\nTask assignments written to audit_log.")


def show_list():
    conn = get_conn()
    rows = conn.execute(
        """SELECT t.id, t.description, t.owner, t.due_date, t.status,
                  o.citation, o.severity
           FROM tasks t LEFT JOIN obligations o ON o.id = t.obligation_id
           ORDER BY t.due_date, t.id""").fetchall()
    conn.close()

    if not rows:
        print("No tasks. Run: python tasks.py")
        return

    print(f"\nCOMPLIANCE TASK REGISTER  ({len(rows)} open items)\n")
    for r in rows:
        print(f"  [{r['due_date']}] {r['owner']}  (sev: {r['severity']}, "
              f"cite: {r['citation']})")
        for line in textwrap.wrap(r["description"], 70):
            print(f"      {line}")
        print()


if __name__ == "__main__":
    if "--list" in sys.argv:
        show_list()
    else:
        run()