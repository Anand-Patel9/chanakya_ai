"""
Chanakya AI - Agent 1
B3: EXTRACTION - regulatory text -> structured, machine-actionable obligations.

This is the core of the SEBI problem statement: the regulatory framework
exists as unstructured human-readable text, while operational compliance
systems need structured rules. This module is that bridge.

Only runs on circulars that B2 (applicability) marked as applying to us.

Run:
    python extract.py           # all applicable circulars
    python extract.py 2         # just circular id 2
"""

import sys
import json
import textwrap
from db import get_conn, log
from bedrock import ask_json

TEXT_LIMIT = 40000   # the four working circulars fit comfortably

SYSTEM = """You are a compliance analyst at an Indian Asset Management Company.

You convert SEBI circular text into structured, machine-actionable compliance
obligations. Accuracy matters more than completeness: it is better to extract
five obligations correctly than fifteen sloppily.

Rules you must follow:
- Extract only obligations that bind an AMC or its mutual fund schemes.
- Quote the clause/paragraph number from the circular as the citation. Never
  invent a citation. If you cannot find one, use "not stated".
- If an obligation carries a number (a percentage, a rupee amount, a number of
  days, a count), capture that number separately so software can test it.
- Do not restate the same obligation twice in different words."""

PROMPT = """Extract the compliance obligations this circular places on an
Asset Management Company.

--- CIRCULAR TEXT ---
{text}
--- END ---

Return a JSON object with a single key "obligations" whose value is an array.
Extract at most 8 obligations - the most operationally significant ones.

Each obligation object must have exactly these keys:
{{
  "category": "short label, e.g. TER / NFO Deployment / Borrowing / Categorization",
  "obligation_text": "one clear sentence stating what the AMC must do",
  "type": "numeric" if it contains a testable number, otherwise "procedural",
  "threshold": the number itself as a plain number, or null if not numeric,
  "threshold_unit": "percent" | "days" | "INR_crore" | "count" | null,
  "comparator": "<=" | ">=" | "==" | "<" | ">" | null,
  "applies_to": "which schemes/entities, e.g. 'all equity schemes', 'all AMCs'",
  "citation": "clause or paragraph number from this circular",
  "deadline": "any date or timeline stated, else null",
  "severity": "high" | "medium" | "low"
}}

Set severity high if breach risks penalty or investor harm, medium for
reporting/disclosure duties, low for administrative matters."""


def extract_from_circular(cid, filename, raw_text):
    text = (raw_text or "")[:TEXT_LIMIT]
    if len(text) < 200:
        print(f"  [SKIP] {filename}: too little text")
        return []

    prompt = PROMPT.format(text=text)

    try:
        result, _ = ask_json(prompt, system=SYSTEM, max_tokens=8000)
    except Exception as e:
        log("extraction", "agent", filename, "ERROR", str(e)[:300], cid)
        print(f"  [ERROR] {filename}: {e}")
        return []

    obligations = result.get("obligations", [])
    if not isinstance(obligations, list):
        print(f"  [ERROR] {filename}: unexpected shape")
        return []

    conn = get_conn()
    stored = []
    for ob in obligations:
        try:
            cur = conn.execute(
                """INSERT INTO obligations
                   (circular_id, category, obligation_text, type, threshold,
                    threshold_unit, comparator, entity_type, citation,
                    deadline, severity, status)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,'pending_review')""",
                (cid,
                 ob.get("category"),
                 ob.get("obligation_text"),
                 ob.get("type"),
                 ob.get("threshold"),
                 ob.get("threshold_unit"),
                 ob.get("comparator"),
                 ob.get("applies_to"),
                 ob.get("citation"),
                 ob.get("deadline"),
                 ob.get("severity", "medium")),
            )
            conn.commit()
            ob["_id"] = cur.lastrowid
            stored.append(ob)
        except Exception as e:
            print(f"     [warn] could not store one obligation: {e}")
    conn.close()

    log("extraction", "agent", filename,
        f"extracted {len(stored)} obligations",
        json.dumps([o.get("category") for o in stored])[:400], cid)

    print(f"  [OK] {filename}: {len(stored)} obligations extracted")
    for ob in stored:
        t = ob.get("type", "?")
        thr = ob.get("threshold")
        unit = ob.get("threshold_unit") or ""
        comp = ob.get("comparator") or ""
        num = f"  [{comp} {thr} {unit}]".rstrip() if thr is not None else ""
        print(f"     #{ob['_id']} ({t}, {ob.get('severity')}){num}")
        for line in textwrap.wrap(ob.get("obligation_text", ""), 72):
            print(f"        {line}")
        print(f"        cite: {ob.get('citation')}   applies to: {ob.get('applies_to')}")
    print()
    return stored


def run(only_id=None):
    conn = get_conn()

    # Which circulars did the applicability agent approve?
    if only_id:
        rows = conn.execute(
            "SELECT id, filename, raw_text FROM circulars WHERE id=?",
            (only_id,)).fetchall()
    else:
        approved = conn.execute(
            """SELECT DISTINCT ref_id FROM audit_log
               WHERE stage='applicability' AND decision LIKE 'applies=True%'"""
        ).fetchall()
        ids = [r["ref_id"] for r in approved if r["ref_id"]]
        if not ids:
            print("No applicable circulars found. Run: python applicability.py")
            conn.close()
            return
        qmarks = ",".join("?" * len(ids))
        rows = conn.execute(
            f"SELECT id, filename, raw_text FROM circulars WHERE id IN ({qmarks})",
            ids).fetchall()

    conn.close()

    print(f"Extracting obligations from {len(rows)} circular(s)\n")
    total = 0
    for r in rows:
        got = extract_from_circular(r["id"], r["filename"], r["raw_text"])
        total += len(got)

    print("-" * 70)
    print(f"{total} obligations extracted, all with status 'pending_review'.")
    print("Nothing executes until a human approves it (python review.py).")


if __name__ == "__main__":
    only = int(sys.argv[1]) if len(sys.argv) > 1 else None
    run(only)