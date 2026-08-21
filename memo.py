"""
Chanakya AI - Agent 1
C4: COMPLIANCE MEMO GENERATION.

Takes the breaches actually detected by execute.py and drafts the internal
compliance memo a CCO would put before the Investment Committee or Trustees.

Everything in the memo comes from real records: real obligations extracted
from real circulars, real citations, real observed values from the fund data.
The model writes the prose; it does not invent the facts.

Run:
    python memo.py                 # memo covering all detected breaches
    python memo.py --breach 1      # memo for a single breach
"""

import sys
import os
from datetime import date
from db import get_conn, log
from bedrock import ask

OUTPUT_DIR = "memos"

SYSTEM = """You are the Chief Compliance Officer of an Indian Asset Management
Company drafting an internal compliance memorandum for the Investment Committee
and Trustees.

House style:
- Sober, factual, and specific. No marketing language, no hedging filler.
- Every assertion traceable to the data supplied. Invent nothing - no dates,
  no figures, no regulation numbers that were not given to you.
- Cite the clause reference supplied for each breach.
- State remediation in concrete terms with an owner.
- This is an internal document, not a filing to SEBI.

Structure:
  1. Purpose
  2. Summary of breaches detected
  3. Detail for each breach (obligation, source, observed position, exposure)
  4. Proposed remediation
  5. Recommendation to the Committee

Keep it under 700 words."""


def build_context(conn, breach_ids=None):
    q = "SELECT * FROM breaches"
    params = ()
    if breach_ids:
        q += f" WHERE id IN ({','.join('?'*len(breach_ids))})"
        params = tuple(breach_ids)
    breaches = conn.execute(q + " ORDER BY id", params).fetchall()

    blocks = []
    for br in breaches:
        ob = conn.execute("SELECT * FROM obligations WHERE id=?",
                          (br["obligation_id"],)).fetchone()
        circ = None
        if ob:
            circ = conn.execute("SELECT filename, title FROM circulars WHERE id=?",
                                (ob["circular_id"],)).fetchone()

        # the escalation agent's triage, if it has run
        esc = conn.execute(
            """SELECT decision, reasoning FROM audit_log
               WHERE stage='escalation' AND ref_id=? ORDER BY id DESC LIMIT 1""",
            (br["id"],)).fetchone()

        blocks.append(f"""
BREACH {br['id']}
  Scheme            : {br['scheme_name']}
  Obligation        : {ob['obligation_text'] if ob else 'n/a'}
  Regulatory source : {circ['title'] if circ else 'n/a'}
  Clause citation   : {br['citation']}
  Limit             : {br['comparator']} {br['threshold']} {br['unit'] or ''}
  Observed          : {br['observed']} {br['unit'] or ''}
  Severity          : {br['severity']}
  Triage            : {esc['decision'] if esc else 'not yet triaged'}
  Triage reasoning  : {esc['reasoning'] if esc else 'n/a'}
""")
    return breaches, "\n".join(blocks)


def generate(breach_ids=None):
    conn = get_conn()
    breaches, context = build_context(conn, breach_ids)

    if not breaches:
        print("No breaches to report. Run: python execute.py")
        conn.close()
        return

    n_funds = conn.execute("SELECT COUNT(*) FROM funds").fetchone()[0]
    n_obl = conn.execute(
        "SELECT COUNT(*) FROM obligations WHERE status='approved'").fetchone()[0]
    conn.close()

    prompt = f"""Draft the compliance memorandum.

Date: {date.today().strftime('%d %B %Y')}
Prepared by: Chanakya AI Compliance Agent, reviewed by the Compliance Officer

Scope of this review:
  {n_obl} approved regulatory obligations tested against {n_funds} schemes
  {len(breaches)} breach(es) detected

Detected breaches:
{context}

Draft the memorandum now. Use only the facts above."""

    print(f"Drafting memo covering {len(breaches)} breach(es)...\n")
    text = ask(prompt, system=SYSTEM, max_tokens=2500)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    fname = os.path.join(
        OUTPUT_DIR, f"compliance_memo_{date.today().isoformat()}.md")
    with open(fname, "w", encoding="utf-8") as f:
        f.write(text)

    log("memo_generation", "agent",
        f"{len(breaches)} breaches",
        f"memo drafted: {fname}",
        "Generated from detected breach records; awaiting CCO sign-off",
        None)

    print("=" * 74)
    print(text)
    print("=" * 74)
    print(f"\nSaved to {fname}")
    print("Status: DRAFT - requires Compliance Officer sign-off before issue.")


if __name__ == "__main__":
    ids = None
    if "--breach" in sys.argv:
        i = sys.argv.index("--breach")
        ids = [int(sys.argv[i + 1])]
    generate(ids)