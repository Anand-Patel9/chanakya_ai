"""
Chanakya AI - Agent 1
C2: SEVERITY ESCALATION  <- the third agentic step.

A detected breach is not automatically an emergency. This step decides what
each breach actually warrants: immediate escalation to the Chief Compliance
Officer, inclusion in the monthly compliance pack, or a monitoring note.

The decision considers how far past the limit the breach sits, what the
regulator's own severity signal is, and what remediation is realistically
available - not just a fixed severity label copied from extraction.

Run:
    python escalate.py
"""

import textwrap
from db import get_conn, log
from bedrock import ask_json

SYSTEM = """You are the Chief Compliance Officer's deputy at an Indian Asset
Management Company. You triage detected regulatory breaches.

Escalation levels:
  immediate  - notify the CCO and Trustees now; regulatory exposure is live and
               the breach either continues to worsen or already attracts penalty
  monthly    - include in the monthly compliance pack with a remediation plan;
               real but contained, with a clear path to cure
  monitor    - log and watch; marginal, self-correcting, or not yet actionable

Judge the actual exposure. A breach that is 1% over a limit and trending back
into compliance is not the same as one that is 40% over and static. Consider
whether investors are being harmed right now, whether the breach is ongoing or
historical, and whether SEBI would treat it as a reportable event.

Do not inflate everything to immediate - that destroys the value of triage."""

PROMPT = """Triage this detected compliance breach.

Obligation : {text}
Citation   : {citation}
Regulator severity signal : {severity}

Limit     : {comparator} {threshold} {unit}
Observed  : {observed} {unit}
Scheme    : {scheme}
Detail    : {detail}

Return JSON with exactly these keys:
{{
  "escalation": "immediate" | "monthly" | "monitor",
  "exposure": "one sentence on the actual regulatory/investor exposure",
  "remediation": "the concrete next action the AMC should take",
  "notify": ["roles to inform, e.g. Chief Compliance Officer, Trustees, Fund Manager"],
  "reasoning": "one or two sentences on why this escalation level"
}}"""


def triage(br, ob):
    detail = (f"observed {br['observed']} against limit {br['threshold']}, "
              f"breach margin {abs(br['observed'] - br['threshold']):.1f} {br['unit'] or ''}")

    prompt = PROMPT.format(
        text=ob["obligation_text"],
        citation=br["citation"],
        severity=br["severity"],
        comparator=br["comparator"] or "<=",
        threshold=br["threshold"],
        unit=br["unit"] or "",
        observed=br["observed"],
        scheme=br["scheme_name"],
        detail=detail,
    )

    try:
        result, _ = ask_json(prompt, system=SYSTEM, max_tokens=700)
    except Exception as e:
        log("escalation", "agent", f"breach #{br['id']}", "ERROR", str(e)[:300], br["id"])
        print(f"  [ERROR] breach #{br['id']}: {e}")
        return None

    level = result.get("escalation", "monthly")
    notify = ", ".join(result.get("notify", [])) or "Compliance team"

    log("escalation", "agent",
        f"breach #{br['id']} | {br['scheme_name']}",
        f"escalation={level} (notify: {notify})",
        result.get("reasoning", ""), br["id"])

    mark = {"immediate": "!!", "monthly": " *", "monitor": "  "}.get(level, "  ")
    print(f"{mark} [{level.upper():9s}] {br['scheme_name'][:44]}")
    print(f"      {ob['category']}  |  citation {br['citation']}")
    print(f"      observed {br['observed']} vs limit {br['threshold']} {br['unit'] or ''}")
    for line in textwrap.wrap("exposure: " + result.get("exposure", ""), 68):
        print(f"      {line}")
    for line in textwrap.wrap("action: " + result.get("remediation", ""), 68):
        print(f"      {line}")
    print(f"      notify: {notify}")
    print()

    return result


def run():
    conn = get_conn()
    breaches = conn.execute("SELECT * FROM breaches ORDER BY id").fetchall()

    if not breaches:
        print("No breaches recorded. Run: python execute.py")
        conn.close()
        return

    print(f"Triaging {len(breaches)} detected breach(es)\n")

    counts = {"immediate": 0, "monthly": 0, "monitor": 0}
    for br in breaches:
        ob = conn.execute("SELECT * FROM obligations WHERE id=?",
                          (br["obligation_id"],)).fetchone()
        if not ob:
            continue
        res = triage(br, ob)
        if res:
            lvl = res.get("escalation", "monthly")
            counts[lvl] = counts.get(lvl, 0) + 1

    conn.close()
    print("-" * 70)
    print(f"  immediate (notify CCO now)      : {counts['immediate']}")
    print(f"  monthly   (compliance pack)     : {counts['monthly']}")
    print(f"  monitor   (log and watch)       : {counts['monitor']}")
    print("\nEscalation decisions and reasoning written to audit_log.")


if __name__ == "__main__":
    run()