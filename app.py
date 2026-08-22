"""
Chanakya AI - Agent 1
Compliance & Reporting Dashboard

Run:
    streamlit run app.py
"""

import os
import pandas as pd
import streamlit as st
from db import get_conn

st.set_page_config(page_title="Chanakya AI — Compliance Agent",
                   page_icon="⚖", layout="wide")

# ---------------------------------------------------------------- styling
st.markdown("""
<style>
  .block-container {padding-top: 2rem;}
  .stMetric {background: #12161c; padding: 0.9rem 1rem; border-radius: 8px;
             border: 1px solid #253040;}
  .pill {display:inline-block; padding:2px 9px; border-radius:11px;
         font-size:0.72rem; font-weight:600; letter-spacing:0.3px;}
  .p-red   {background:#4a1620; color:#ff9aa8;}
  .p-amber {background:#4a3410; color:#ffc971;}
  .p-green {background:#12331f; color:#7fe0a0;}
  .p-blue  {background:#132c45; color:#8fc7ff;}
  .p-grey  {background:#252a31; color:#a8b3c0;}
  .card {background:#12161c; border:1px solid #253040; border-radius:9px;
         padding:0.9rem 1.1rem; margin-bottom:0.7rem;}
  .cite {font-family:monospace; font-size:0.78rem; color:#7f8c9b;}
</style>""", unsafe_allow_html=True)


def q(sql, params=()):
    conn = get_conn()
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def pill(text, kind="grey"):
    return f'<span class="pill p-{kind}">{text}</span>'


SEV = {"high": "red", "medium": "amber", "low": "blue"}
ESC = {"immediate": "red", "monthly": "amber", "monitor": "blue"}

# ---------------------------------------------------------------- header
st.title("Chanakya AI — Agentic Compliance")
st.caption("From regulatory text to operational action  ·  "
           "Intermediary category: Asset Management Company (Mutual Fund)  ·  "
           "Corpus: SEBI circulars & Master Circular for Mutual Funds")

circ = q("SELECT * FROM circulars")
obl = q("SELECT * FROM obligations")
brc = q("SELECT * FROM breaches")
tsk = q("SELECT * FROM tasks")
log = q("SELECT * FROM audit_log ORDER BY id DESC")
fnd = q("SELECT * FROM funds")

applied = len(log[(log.stage == "applicability") &
                  (log.decision.str.startswith("applies=True", na=False))]) if len(log) else 0

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Circulars ingested", len(circ))
c2.metric("Applicable to AMC", applied)
c3.metric("Obligations extracted", len(obl))
c4.metric("Breaches detected", len(brc))
c5.metric("Audit entries", len(log))

st.divider()

tabs = st.tabs(["Breaches", "Obligation register", "Agent decisions",
                "Task register", "Fund data", "Memo"])

# ---------------------------------------------------------------- breaches
with tabs[0]:
    lc1, lc2 = st.columns([3, 1])
    with lc1:
        st.caption("The agent decides which circulars create an AMC obligation "
                   "before extracting anything. Run it live below.")
    with lc2:
        live = st.button("Re-run applicability", use_container_width=True)

    if live:
        from applicability import assess_circular
        st.markdown("##### Live agent run — Claude Sonnet 5 on Bedrock")
        bar = st.progress(0.0)
        slot = st.container()
        rows = q("SELECT id, filename, title, raw_text FROM circulars ORDER BY id")
        for i, (_, c) in enumerate(rows.iterrows()):
            with slot:
                with st.spinner(f"Reading {c.filename} ..."):
                    try:
                        res = assess_circular(c.id, c.filename, c.title or "", c.raw_text)
                    except Exception as e:
                        st.error(f"{c.filename}: {e}")
                        res = None
                if res:
                    ap = bool(res.get("applies"))
                    st.markdown(f"""<div class="card">
{pill('APPLIES' if ap else 'DOES NOT APPLY', 'green' if ap else 'grey')}
<span class="cite"> {c.filename}</span>
<p style="margin:.4rem 0 .2rem 0"><b>{(c.title or '')[:110]}</b></p>
<p style="margin:0; color:#8fc7ff">addressed to: {res.get('intermediary_category','')}
&nbsp;·&nbsp; confidence {res.get('confidence','')}</p>
<p style="margin:.3rem 0 0 0; color:#9fb0c0; font-size:.87rem">{res.get('reasoning','')}</p>
</div>""", unsafe_allow_html=True)
            bar.progress((i + 1) / max(len(rows), 1))
        st.success("Decisions written to audit_log.")
        st.divider()

    if brc.empty:
        st.info("No breaches recorded. Run `python execute.py`.")
    else:
        st.subheader(f"{len(brc)} breach(es) detected")
        for _, b in brc.iterrows():
            ob = obl[obl.id == b.obligation_id]
            text = ob.iloc[0].obligation_text if not ob.empty else ""
            cat = ob.iloc[0].category if not ob.empty else ""

            # where did this rule come from?
            src_title, src_file = "", ""
            if not ob.empty and pd.notna(ob.iloc[0].circular_id):
                cc = circ[circ.id == ob.iloc[0].circular_id]
                if not cc.empty:
                    src_title = (cc.iloc[0].title or "")[:110]
                    src_file = cc.iloc[0].filename

            esc = log[(log.stage == "escalation") & (log.ref_id == b.id)]
            level = "not triaged"
            why = ""
            if not esc.empty:
                d = esc.iloc[0].decision
                level = d.split("escalation=")[-1].split(" ")[0] if "escalation=" in d else d
                why = esc.iloc[0].reasoning

            st.markdown(f"""<div class="card">
<b style="font-size:1.05rem">{b.scheme_name}</b> &nbsp;
{pill(level.upper(), ESC.get(level, 'grey'))}
{pill(str(b.severity).upper(), SEV.get(b.severity, 'grey'))}
<br><span style="color:#9fb0c0">{cat}</span>
<p style="margin:.55rem 0 .35rem 0">{text}</p>
<div style="background:#0d1117; border-left:3px solid #3d5a80; padding:.4rem .7rem;
     margin:.5rem 0; border-radius:0 5px 5px 0;">
<span style="color:#7f8c9b; font-size:.75rem">EXTRACTED FROM</span><br>
<span style="color:#8fc7ff; font-size:.83rem">{src_title}</span>
<span class="cite"> &nbsp;({src_file})</span>
</div>
<span class="cite">citation {b.citation}</span>
&nbsp;·&nbsp; limit <b>{b.comparator} {b.threshold} {b.unit or ''}</b>
&nbsp;·&nbsp; observed <b style="color:#ff9aa8">{b.observed} {b.unit or ''}</b>
<p style="margin:.5rem 0 0 0; color:#9fb0c0; font-size:.87rem">{why}</p>
</div>""", unsafe_allow_html=True)

# ---------------------------------------------------------- obligations
with tabs[1]:
    if obl.empty:
        st.info("No obligations. Run `python extract.py`.")
    else:
        a, r = (obl.status == "approved").sum(), (obl.status == "rejected").sum()
        st.subheader(f"{len(obl)} obligations  ·  {a} approved  ·  {r} rejected")
        st.caption("Rejections are extraction errors caught by the compliance "
                   "officer at the human review gate.")

        show = obl.copy()
        show["limit"] = show.apply(
            lambda x: f"{x.comparator or ''} {x.threshold} {x.threshold_unit or ''}".strip()
            if pd.notna(x.threshold) else "—", axis=1)
        st.dataframe(
            show[["id", "category", "obligation_text", "type", "limit",
                  "citation", "severity", "status"]],
            use_container_width=True, hide_index=True,
            column_config={
                "id": st.column_config.NumberColumn("#", width="small"),
                "obligation_text": st.column_config.TextColumn("Obligation", width="large"),
            })

# ------------------------------------------------------- agent decisions
with tabs[2]:
    if log.empty:
        st.info("No audit entries yet.")
    else:
        st.subheader("Audit trail — every decision, agent and human")
        stages = ["all"] + sorted(log.stage.dropna().unique().tolist())
        default = stages.index("applicability") if "applicability" in stages else 0
        pick = st.selectbox("Filter by stage", stages, index=default)
        view = log if pick == "all" else log[log.stage == pick]

        for _, e in view.head(80).iterrows():
            actor_pill = pill(e.actor.upper(), "green" if e.actor == "human" else "blue")
            st.markdown(f"""<div class="card">
{actor_pill} {pill(e.stage, 'grey')}
<span class="cite" style="float:right">{e.timestamp}</span>
<p style="margin:.45rem 0 .2rem 0"><b>{e.input_summary}</b></p>
<p style="margin:0; color:#8fc7ff">{e.decision}</p>
<p style="margin:.3rem 0 0 0; color:#9fb0c0; font-size:.86rem">{e.reasoning or ''}</p>
</div>""", unsafe_allow_html=True)

# ---------------------------------------------------------- task register
with tabs[3]:
    if tsk.empty:
        st.info("No tasks. Run `python tasks.py`.")
    else:
        st.subheader(f"{len(tsk)} compliance work items")
        st.caption("Obligations that cannot be tested against portfolio data "
                   "become owned, dated work items — not ignored.")
        by_owner = tsk.groupby("owner").size().sort_values(ascending=False)
        st.bar_chart(by_owner)
        st.dataframe(tsk[["id", "owner", "due_date", "description", "status"]],
                     use_container_width=True, hide_index=True,
                     column_config={
                         "description": st.column_config.TextColumn("Task", width="large")})

# ------------------------------------------------------------- fund data
with tabs[4]:
    st.subheader("Synthetic AMC portfolio")
    st.caption("Faker-generated. No real investor or fund data is used.")
    st.dataframe(fnd[["scheme_name", "sub_category", "aum_crore", "ter_pct",
                      "days_since_allotment", "deployment_pct", "nfo_open_days"]],
                 use_container_width=True, hide_index=True)
    pick = st.selectbox("Holdings for", fnd.scheme_name.tolist())
    fid = int(fnd[fnd.scheme_name == pick].iloc[0].id)
    h = q("SELECT stock_name, sector, weight_pct, market_value "
          "FROM holdings WHERE fund_id=? ORDER BY weight_pct DESC", (fid,))
    st.dataframe(h, use_container_width=True, hide_index=True)

# ------------------------------------------------------------------ memo
with tabs[5]:
    if not os.path.isdir("memos") or not os.listdir("memos"):
        st.info("No memo generated. Run `python memo.py`.")
    else:
        files = sorted(os.listdir("memos"), reverse=True)
        f = st.selectbox("Memo", files)
        path = os.path.join("memos", f)
        text = open(path, encoding="utf-8").read()
        st.download_button("Download memo", text, file_name=f)
        st.warning("DRAFT — requires Compliance Officer sign-off before issue.")
        st.markdown(text)

st.divider()
st.caption("Claude Sonnet 5 on Amazon Bedrock (ap-south-1, Mumbai) · "
           "Synthetic fund data · Circular ingestion is manual in this build")