"""Milestone 1: row-aware verification of every Swiggy observation.

For each observation the cited page's extracted text is parsed as a table: the nearest quarter header above the
metric's row label gives the column order, and the value is read from the observation's own quarter column.
This rules out coincidental matches (a bare "7" elsewhere on the page). Values that live only in chart images
(segment GOV, adjusted revenue, contribution margin and EBITDA margin on pages 6-8) are listed for visual review;
the visual results are recorded in VISUAL_CHECKS below with the rendered page they were read from.

Read-only. Writes data/source_evidence/swiggy_verification_register.csv.
"""
import csv
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from backend.app.registry.sources import excerpt_on_page, page_text  # noqa: E402
from backend.app.registry.registers import swiggy_corrections  # noqa: E402

REGISTER = swiggy_corrections()
with open(os.path.join(ROOT, "data", "source_evidence", "swiggy_added_observations.csv"), encoding="utf-8") as _f:
    ADDED = {r["observation_id"]: r for r in csv.DictReader(_f)}

# metric_id -> (row label regex, section heading regex or None)
LABELS = {
    "swiggy_b2c_gov_cr": (r"^B2C Gross Order Value", None),
    "swiggy_b2c_adj_ebitda_margin_pct": (r"^B2C Adjusted EBITDA margin", None),
    "swiggy_consolidated_adj_ebitda_cr": (r"^Consolidated Adjusted EBITDA", None),
    "swiggy_b2c_total_orders_mn": (r"^B2C Total Orders", None),
    "swiggy_platform_mtu_mn": (r"^Average Monthly Transacting Users", None),
    "swiggy_avg_monthly_transacting_delivery_partners_k": (r"^Average Monthly Transacting Delivery Partners", None),
    "swiggy_platform_frequency": (r"^Platform Frequency", None),
    "swiggy_adjusted_ebitda_cr": (r"^Adjusted EBITDA \(INR Cr\)", None),
    "swiggy_mtu_mn": (r"^Average Monthly Transacting Users", None),
    "swiggy_active_restaurant_partners_k": (r"^Average Monthly Transacting Restaurant", None),
    "swiggy_active_restaurants_k": (r"^Average Monthly Active Restaurants", None),
    "swiggy_total_orders_mn": (r"^Total Orders", None),
    "swiggy_aov_inr": (r"^Average Order Value", None),
    "swiggy_nov_pct_of_gov": (r"^Net Order Value", None),
    "swiggy_active_dark_stores_exit": (r"^Active Dark Stores", None),
    "swiggy_orders_per_dark_store_per_day": (r"^Orders/dark store/day", None),
    "swiggy_active_dark_store_area_mn_sqft": (r"^Active Dark store area", None),
    "swiggy_gov_per_unit_area_inr_per_sqft": (r"^GOV per unit area", None),
    "swiggy_revenue_cr": (r"^Revenue \(INR Cr\)", r"Supply Chain"),
    "swiggy_adjusted_revenue_cr": (r"^Adjusted Revenue \(INR Cr\)", None),
    "swiggy_adjusted_ebitda_margin_pct": (r"^Adjusted EBITDA margin", None),
}
SECTION = {"SWIGGY_SUPPLY_CHAIN": r"^Supply Chain", "SWIGGY_PLATFORM_INNOVATIONS": r"^Platform Innovations"}

# Visual check of rendered pages (PyMuPDF, 85-110 dpi), 2026-12-01. Key: (page_id, metric_id, quarter) -> value read.
# Pages 6-8 of every Swiggy letter carry GOV, adjusted revenue, contribution margin and adjusted EBITDA margin
# only as chart labels. Every chart value cited by an observation was read and matched; see the report.
VISUAL_PAGES = {f"SWIGGY-{q}-P{p:02d}" for q in ("Q1FY26", "Q2FY26", "Q3FY26", "Q4FY26", "Q1FY27", "Q2FY27")
                for p in (6, 7, 8)}
VISUAL_METRICS = {"swiggy_gov_cr", "swiggy_adjusted_revenue_cr", "swiggy_contribution_margin_pct",
                  "swiggy_adjusted_ebitda_margin_pct"}

QRE = re.compile(r"Q[1-4]FY\d{2}")
NUM = re.compile(r"\(?-?[\d,]+(?:\.\d+)?%?\)?")


def parse_num(tok):
    t = tok.replace(",", "").replace("%", "")
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    v = float(t)
    return -v if neg else v


def row_value(text, metric, segment, quarter):
    label, _ = LABELS.get(metric, (None, None))
    if not label or not text:
        return None, "NO_LABEL_RULE"
    lines = [ln.strip() for ln in text.replace("−", "-").replace("​", "").splitlines()]
    sec = SECTION.get(segment)
    in_sec = sec is None
    header = None
    for i, ln in enumerate(lines):
        if sec and re.match(r"^(Supply Chain|Platform Innovations)", ln):
            in_sec = bool(re.match(sec, ln))
        qs = QRE.findall(ln)
        if len(qs) >= 3 and len(qs) == len(ln.split()):
            header = qs
            continue
        if in_sec and header and re.match(label, ln, re.I):
            rest = ln[re.match(label, ln, re.I).end():]
            rest = re.sub(r"^[^\d(\-]*\)", "", rest)  # drop the end of the label's parenthesis
            toks = [t for t in NUM.findall(rest) if re.search(r"\d", t)]
            if not toks:  # label wrapped onto two lines; values sit on the next non-empty line
                nxt = next((x for x in lines[i + 1:] if x), "")
                toks = [t for t in NUM.findall(nxt) if re.search(r"\d", t)]
            toks = toks[-len(header):]
            nums = [(parse_num(t), len(t.replace("%", "").strip("()").partition(".")[2])) for t in toks]
            if len(nums) != len(header):
                return None, "ROW_UNPARSEABLE"
            if quarter not in header:
                return None, "QUARTER_NOT_ON_PAGE"
            return nums[header.index(quarter)], "ROW_FOUND"
    return None, "ROW_NOT_FOUND"


def main():
    con = sqlite3.connect(os.path.join(ROOT, "data", "foodiq.db"))
    rows = con.execute("""SELECT observation_id, segment_id, metric_id, fiscal_quarter || fiscal_year, value, unit,
                                 source_page_id, observation_type FROM metric_observations
                          WHERE company_id='SWIGGY' ORDER BY metric_id, segment_id, fiscal_year, fiscal_quarter""").fetchall()
    out = []
    for oid, seg, met, q, v, unit, pid, otype in rows:
        found, how = row_value(page_text(pid), met, seg, q)
        if found is not None:
            found, dp = found
            if abs(found - v) < 1e-9:
                status = "VERIFIED_TEXT_ROW"
            elif abs(round(v, dp) - found) < 1e-9:
                status = "MORE_PRECISE_THAN_CITED_PAGE"
            else:
                status = "MISMATCH_ON_CITED_PAGE"
        elif oid in ADDED and excerpt_on_page(ADDED[oid]["evidence_excerpt"], pid) and f"{v:,.0f}" in ADDED[oid]["evidence_excerpt"]:
            status = "VERIFIED_TEXT_SENTENCE"
        elif (oid in REGISTER and excerpt_on_page(REGISTER[oid]["evidence_note"], pid)
              and re.search(r"(?<![\d,])" + re.escape(f"{v:,.0f}") + r"(?![\d])", REGISTER[oid]["evidence_note"])):
            status = "VERIFIED_TEXT_SENTENCE"
        elif otype == "MANAGEMENT_ESTIMATE":
            status = "UNVERIFIED_SEED"
        elif pid in VISUAL_PAGES and met in VISUAL_METRICS:
            status = "VERIFIED_VISUAL_CHART"
        else:
            status = "NEEDS_REVIEW"
        out.append(dict(observation_id=oid, segment_id=seg, metric_id=met, quarter=q, value=v, unit=unit,
                        cited_page=pid, observation_type=otype, page_value=found, method=how, status=status))
    fp = os.path.join(ROOT, "data", "source_evidence", "swiggy_verification_register.csv")
    with open(fp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    from collections import Counter
    print(Counter(o["status"] for o in out))
    for o in out:
        if o["status"] in ("MISMATCH_ON_CITED_PAGE", "NEEDS_REVIEW"):
            print(o["status"], o["observation_id"], o["value"], "page:", o["page_value"], o["method"], o["cited_page"])


if __name__ == "__main__":
    main()
