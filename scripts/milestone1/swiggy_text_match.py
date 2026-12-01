"""Milestone 1: check every Swiggy observation against the extracted text of its cited page.

Read-only. Writes data/source_evidence/swiggy_text_match.csv with one row per observation:
MATCHED_TEXT when a formatted variant of the value appears on the cited page, otherwise NOT_IN_TEXT
(which then needs a visual check of the rendered page, because many Swiggy figures sit in charts).
"""
import csv
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from backend.app.registry.sources import page_text  # noqa: E402


def variants(v):
    out = set()
    if v is None:
        return out
    for d in (0, 1, 2):
        s = f"{v:.{d}f}"
        if float(s) == round(v, d) and abs(float(s) - v) < 1e-9:
            out.add(s)
            ip, _, fp = s.partition(".")
            neg = ip.startswith("-")
            ip = ip.lstrip("-")
            # Indian grouping
            if len(ip) > 3:
                head, tail = ip[:-3], ip[-3:]
                head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
                ind = head + "," + tail
                out.add(("-" if neg else "") + ind + ("." + fp if fp else ""))
                out.add(f"{abs(v):,.{d}f}")
            if neg:
                out.add(f"({ip}{'.' + fp if fp else ''})")
                out.add(ip + ("." + fp if fp else ""))
    return out


def main():
    con = sqlite3.connect(os.path.join(ROOT, "data", "foodiq.db"))
    rows = con.execute("""SELECT observation_id, segment_id, metric_id, fiscal_quarter, value, unit, source_page_id,
                                 observation_type, validation_status FROM metric_observations
                          WHERE company_id='SWIGGY' ORDER BY source_page_id, metric_id""").fetchall()
    out = []
    for r in rows:
        oid, seg, met, q, v, unit, pid, otype, vs = r
        txt = page_text(pid) or ""
        norm = txt.replace("−", "-")
        hit = None
        for s in sorted(variants(v), key=len, reverse=True):
            if re.search(r"(?<![\d.,])" + re.escape(s) + r"(?![\d])", norm):
                hit = s
                break
        out.append(dict(observation_id=oid, segment_id=seg, metric_id=met, quarter=q, value=v, unit=unit,
                        source_page_id=pid, observation_type=otype, validation_status=vs,
                        text_check="MATCHED_TEXT" if hit else ("NO_PAGE_TEXT" if not txt else "NOT_IN_TEXT"),
                        matched_as=hit or ""))
    fp = os.path.join(ROOT, "data", "source_evidence", "swiggy_text_match.csv")
    with open(fp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    from collections import Counter
    print(Counter(o["text_check"] for o in out))
    print(Counter(o["source_page_id"] for o in out if o["text_check"] != "MATCHED_TEXT").most_common())


if __name__ == "__main__":
    main()
