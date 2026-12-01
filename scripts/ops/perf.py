"""
Measure response times of FoodIQ's main operations against a running server (Productisation 5.1).

  FOODIQ_URL=http://127.0.0.1:8001 FOODIQ_USER=... FOODIQ_PASSWORD=... python scripts/ops/perf.py [runs]

Reports median and 95th percentile per operation. Use a test copy of the database: it generates reports.
"""
import json
import os
import statistics
import sys
import time

import httpx

BASE = os.getenv("FOODIQ_URL", "http://127.0.0.1:8001")
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 10

OPS = [
    ("Application page (HTML)", "GET", "/", None),
    ("Executive overview data", "GET", "/api/v1/analytics/overview-summary?quarter=Q2FY27&currency=INR", None),
    ("Metric registry search", "GET", "/api/v1/registry/metrics?search=gov", None),
    ("Metric contract detail", "GET", "/api/v1/registry/metrics/ETERNAL.QC.ADJ_REVENUE", None),
    ("Observation lineage", "GET", "/api/v1/evidence/observations/OBS-SWIGGY-Q2FY27-SWIGGY_QUICK_COMMERCE-gov_cr-v1", None),
    ("Source PDF (4.6 MB)", "GET", "/api/v1/evidence/documents/ETERNAL-Q1FY26/pdf", None),
    ("Historical series", "GET", "/api/v1/historical/series/SWIGGY.QC.GOV", None),
    ("Comparability evaluation", "POST", "/api/v1/workbench/evaluate",
     {"contract_a": "ETERNAL.QC.DARK_STORES", "period_a": "Q2FY27", "contract_b": "SWIGGY.QC.DARK_STORES", "period_b": "Q2FY27"}),
    ("Claim register list", "GET", "/api/v1/claims", None),
    ("Report: company performance", "POST", "/api/v1/research-reports", {"report_type": "COMPANY_PERFORMANCE", "params": {"company": "SWIGGY", "period": "Q2FY27"}}),
    ("Report: data quality", "POST", "/api/v1/research-reports", {"report_type": "DATA_QUALITY", "params": {}}),
]


def main():
    c = httpx.Client(base_url=BASE, timeout=120, headers={"X-FoodIQ-CSRF": "1"})
    r = c.post("/api/v1/auth/login", json={"username": os.environ["FOODIQ_USER"], "password": os.environ["FOODIQ_PASSWORD"]})
    r.raise_for_status()
    results = []
    last_report = None
    for name, method, path, body in OPS:
        times, status = [], None
        for _ in range(RUNS):
            t = time.perf_counter()
            resp = c.request(method, path, json=body)
            times.append((time.perf_counter() - t) * 1000)
            status = resp.status_code
            if "research-reports" in path and resp.status_code == 200:
                last_report = resp.json()["data"]["report_id"]
        times.sort()
        results.append({"operation": name, "status": status, "median_ms": round(statistics.median(times), 1),
                        "p95_ms": round(times[min(len(times) - 1, int(len(times) * 0.95))], 1)})
    if last_report:
        t = time.perf_counter()
        resp = c.get(f"/api/v1/research-reports/{last_report}/export/pdf")
        results.append({"operation": "Report PDF export (first render)", "status": resp.status_code,
                        "median_ms": round((time.perf_counter() - t) * 1000, 1), "p95_ms": None})
    print(json.dumps({"base": BASE, "runs": RUNS, "results": results}, indent=1))


if __name__ == "__main__":
    main()
