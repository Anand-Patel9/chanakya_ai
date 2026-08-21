"""
Chanakya AI - Agent 1
B4: ROUTING DECISION  <- the second agentic step.

Extraction gives us obligations. This step decides what to DO with each one.
Three destinations:

  executable  -> can be tested automatically against portfolio data now
  task        -> procedural duty; becomes a work item for a named owner
  review      -> ambiguous or needs interpretation; a human must decide

A pipeline would push everything down one path. An agent routes based on
what it actually found - and records why.

Run:
    python route.py
"""

import textwrap
from db import get_conn, log
from bedrock import ask_json

SYSTEM = """You are a compliance systems analyst at an Indian Asset Management
Company. You decide how each extracted regulatory obligation should be handled
by a compliance system.

You are deciding routing, not correctness. Be conservative: if automated testing
would require data or judgement the system does not have, route to human review
rather than pretending it can be automated.

The system currently holds this fund data and nothing else:
  funds:    scheme_name, category (Equity/Debt/Hybrid), sub_category
            (Large Cap/Mid Cap/Value/Contra/Index), aum_crore, ter_pct, nav,
            nfo_allotment_date, days_since_allotment, deployment_pct,
            nfo_open_days
  holdings: fund_id, stock_name, sector, weight_pct, market_value

Note: days_since_allotment and deployment_pct together let you test NFO
deployment-timeline obligations. nfo_open_days lets you test NFO period limits.
holdings.stock_name across two fund_ids lets you compute portfolio overlap.

If an obligation cannot be tested using ONLY those fields, it is not executable."""

PROMPT = """Route this compliance obligation.

Obligation : {text}
Category   : {category}
Type       : {type}
Threshold  : {comparator} {threshold} {unit}
Applies to : {applies_to}
Citation   : {citation}

Available data:
  funds:    scheme_name, category, sub_category, aum_crore, ter_pct, nav,
            days_since_allotment, deployment_pct, nfo_open_days
  holdings: fund_id, stock_name, sector, weight_pct, market_value

Return JSON with exactly these keys:
{{
  "route": "executable" | "task" | "review",
  "check_field": "which field to test (ter_pct, weight_pct, aum_crore) or null",
  "check_scope": "fund" | "sector" | "holding" | null,
  "reasoning": "one or two sentences on why this route",
  "suggested_owner": "who should own this if routed to task, else null"
}}"""


def route_obligation(ob):
    prompt = PROMPT.format(
        text=ob["obligation_text"],
        category=ob["category"],
        type=ob["type"],
        comparator=ob["comparator"] or "",
        threshold=ob["threshold"] if ob["threshold"] is not None else "none",
        unit=ob["threshold_unit"] or "",
        applies_to=ob["entity_type"] or "",
        citation=ob["citation"] or "",
    )

    try:
        result, _ = ask_json(prompt, system=SYSTEM, max_tokens=600)
    except Exception as e:
        log("routing", "agent", f"obligation #{ob['id']}", "ERROR",
            str(e)[:300], ob["id"])
        print(f"  [ERROR] obligation #{ob['id']}: {e}")
        return None

    route = result.get("route", "review")
    why = result.get("reasoning", "")

    conn = get_conn()
    conn.execute(
        "UPDATE obligations SET type=?, check_field=?, check_scope=? WHERE id=?",
        (route_to_type(route), result.get("check_field"),
         result.get("check_scope"), ob["id"]))
    conn.commit()
    conn.close()

    log("routing", "agent",
        f"obligation #{ob['id']} | {ob['category']}",
        f"route={route} (field: {result.get('check_field')}, scope: {result.get('check_scope')})",
        why, ob["id"])

    symbol = {"executable": ">>", "task": " ~", "review": " ?"}.get(route, "  ")
    print(f"{symbol} [{route.upper():10s}] #{ob['id']}  {ob['category']}")
    for line in textwrap.wrap(ob["obligation_text"], 70):
        print(f"        {line}")
    if route == "executable":
        print(f"        test: {result.get('check_field')} on {result.get('check_scope')}")
    if route == "task":
        print(f"        owner: {result.get('suggested_owner')}")
    for line in textwrap.wrap(why, 70):
        print(f"        why: {line}" if line == textwrap.wrap(why, 70)[0] else f"             {line}")
    print()

    return result


def route_to_type(route):
    """Keep the obligations.type column meaningful after routing."""
    return {"executable": "numeric", "task": "procedural",
            "review": "ambiguous"}.get(route, "ambiguous")


def run():
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM obligations ORDER BY id").fetchall()
    conn.close()

    if not rows:
        print("No obligations found. Run: python extract.py")
        return

    print(f"Routing {len(rows)} obligation(s)\n")
    counts = {"executable": 0, "task": 0, "review": 0}
    for ob in rows:
        res = route_obligation(ob)
        if res:
            counts[res.get("route", "review")] = counts.get(res.get("route", "review"), 0) + 1

    print("-" * 70)
    print(f"  executable (auto-testable) : {counts['executable']}")
    print(f"  task (procedural work item): {counts['task']}")
    print(f"  review (needs a human)     : {counts['review']}")
    print("\nRouting decisions and reasoning written to audit_log.")


if __name__ == "__main__":
    run()