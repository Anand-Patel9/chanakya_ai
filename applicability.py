"""
Chanakya AI - Agent 1
B2: APPLICABILITY DECISION  <- the first genuinely agentic step.

The agent reads a circular and decides FOR ITSELF whether it creates any
obligation for an AMC / mutual fund. Circulars about InvITs, OBPPs,
commodity derivatives etc. should be correctly rejected.

This is what separates an agent from a pipeline: a pipeline processes
everything it is handed. An agent decides what deserves processing.

Run:
    python applicability.py            # all ingested circulars
    python applicability.py 3          # just circular id 3
"""

import sys
import textwrap
from db import get_conn, log
from bedrock import ask_json

# Chanakya's own intermediary category. Stated explicitly because the SEBI
# problem statement asks solutions to specify the intermediary category worked with.
OUR_CATEGORY = "Asset Management Company (Mutual Fund)"

SYSTEM = """You are a compliance analyst at an Indian Asset Management Company
(a SEBI-registered mutual fund house).

SEBI regulates many different intermediary categories: stockbrokers, depositories,
asset management companies, registrar and transfer agents, investment advisers,
InvITs, REITs, AIFs, online bond platform providers, clearing corporations,
merchant bankers and others.

Your job is to read a SEBI circular and decide whether it creates any obligation
for an ASSET MANAGEMENT COMPANY running mutual fund schemes.

Be strict and honest. Many circulars are addressed to other intermediary
categories entirely and create NO obligation for an AMC. Saying "does not apply"
is a correct and valuable answer - do not stretch to find relevance.

Only answer true if the circular imposes a duty on AMCs, mutual funds, or their
schemes."""

PROMPT = """Read this SEBI circular and decide whether it applies to us.

Our intermediary category: {our_category}

--- CIRCULAR TEXT (first {n} characters) ---
{text}
--- END ---

Return JSON with exactly these keys:
{{
  "applies": true or false,
  "intermediary_category": "the category this circular primarily addresses",
  "confidence": a number between 0 and 1,
  "reasoning": "two sentences maximum explaining your decision",
  "affected_areas": ["list of AMC functions touched, empty if applies is false"]
}}"""

# Circulars can be long; the opening pages carry addressee and subject.
TEXT_LIMIT = 12000


def assess_circular(cid, filename, title, raw_text):
    text = (raw_text or "")[:TEXT_LIMIT]
    prompt = PROMPT.format(our_category=OUR_CATEGORY, n=TEXT_LIMIT, text=text)

    try:
        result, _ = ask_json(prompt, system=SYSTEM, max_tokens=800)
    except Exception as e:
        log("applicability", "agent", filename, "ERROR", str(e)[:300], cid)
        print(f"  [ERROR] {filename}: {e}")
        return None

    applies = bool(result.get("applies"))
    conf = result.get("confidence", 0)
    cat = result.get("intermediary_category", "unknown")
    why = result.get("reasoning", "")

    log("applicability", "agent",
        f"{filename} | {title[:60]}",
        f"applies={applies} (category: {cat}, confidence: {conf})",
        why, cid)

    verdict = "APPLIES" if applies else "does not apply"
    mark = ">>" if applies else "  "
    print(f"{mark} [{verdict}] {filename}")
    print(f"     addressed to : {cat}")
    print(f"     confidence   : {conf}")
    for line in textwrap.wrap(why, 78):
        print(f"     {line}")
    if applies and result.get("affected_areas"):
        print(f"     affected     : {', '.join(result['affected_areas'])}")
    print()

    return result


def run(only_id=None):
    conn = get_conn()
    q = "SELECT id, filename, title, raw_text FROM circulars"
    params = ()
    if only_id:
        q += " WHERE id=?"
        params = (only_id,)
    rows = conn.execute(q, params).fetchall()
    conn.close()

    if not rows:
        print("No circulars in database. Run: python ingest.py")
        return

    print(f"Assessing {len(rows)} circular(s) against: {OUR_CATEGORY}\n")

    applied = []
    for r in rows:
        res = assess_circular(r["id"], r["filename"], r["title"] or "", r["raw_text"])
        if res and res.get("applies"):
            applied.append(r["id"])

    print("-" * 70)
    print(f"{len(applied)} of {len(rows)} circulars create AMC obligations.")
    print(f"Circular IDs to extract from: {applied}")
    print("\nEvery decision above is written to audit_log.")
    return applied


if __name__ == "__main__":
    only = int(sys.argv[1]) if len(sys.argv) > 1 else None
    run(only)