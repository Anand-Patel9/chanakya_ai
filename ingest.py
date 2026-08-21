"""
Chanakya AI - Agent 1
A4: PDF -> text -> circulars table.

Drop SEBI circular PDFs into ./circulars/ then run:
    python ingest.py

Deliberately manual ingestion for the sprint. A scheduled poller against
SEBI's circular feed is straightforward but is NOT the hard problem -
the hard problem is everything that happens after the text arrives.
"""

import os
from datetime import datetime
import pdfplumber
from db import get_conn, init_db, log

CIRCULAR_DIR = "circulars"


def extract_text(path):
    """Return all text from a PDF. Returns '' if the PDF is image-only."""
    chunks = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                chunks.append(t)
    return "\n".join(chunks)


def guess_title(text, filename):
    """First substantial line is usually close enough to a title."""
    for line in text.split("\n"):
        line = line.strip()
        if len(line) > 25 and not line.lower().startswith("page"):
            return line[:200]
    return filename


def ingest_all():
    init_db()
    if not os.path.isdir(CIRCULAR_DIR):
        os.makedirs(CIRCULAR_DIR)
        print(f"Created {CIRCULAR_DIR}/ - put SEBI PDFs in it and re-run.")
        return

    pdfs = [f for f in os.listdir(CIRCULAR_DIR) if f.lower().endswith(".pdf")]
    if not pdfs:
        print(f"No PDFs found in {CIRCULAR_DIR}/")
        return

    conn = get_conn()
    conn.execute("DELETE FROM circulars")
    conn.commit()

    for fn in sorted(pdfs):
        path = os.path.join(CIRCULAR_DIR, fn)
        try:
            text = extract_text(path)
        except Exception as e:
            print(f"  [FAIL] {fn}: {e}")
            continue

        if len(text.strip()) < 100:
            print(f"  [SKIP] {fn}: little/no text - likely a scanned PDF (needs OCR)")
            continue

        title = guess_title(text, fn)
        cur = conn.execute(
            """INSERT INTO circulars (filename, title, circular_date, raw_text, ingested_at)
               VALUES (?,?,?,?,?)""",
            (fn, title, None, text, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        cid = cur.lastrowid

        log("ingest", "agent", fn, f"extracted {len(text)} chars",
            f"pdfplumber text extraction, {title[:80]}", cid)

        print(f"  [OK]   {fn}  ({len(text)} chars)")
        print(f"         title: {title[:90]}")
        print(f"         head : {text[:300].replace(chr(10), ' ')}...")
        print()

    n = conn.execute("SELECT COUNT(*) FROM circulars").fetchone()[0]
    conn.close()
    print(f"Ingested {n} circulars into chanakya.db")


if __name__ == "__main__":
    ingest_all()