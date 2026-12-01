"""
Phase 19 renderers: print-ready HTML (also used for PDF through headless Chrome/Edge) and CSV of every table.
Formatting only: values, classes, citations and calculations come from the stored, validated document.
"""
import csv
import html
import io
import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict, Optional

CLASS_STYLE = {"REPORTED": ("R", "#1d4ed8"), "DERIVED": ("D", "#047857"), "MANAGEMENT_EXPLANATION": ("M", "#7c3aed"),
               "ANALYST_INTERPRETATION": ("A", "#b45309"), "UNVERIFIED": ("U", "#b91c1c"), "UNAVAILABLE": ("–", "#6b7280"),
               "COMPARABILITY_LIMITATION": ("C", "#9a3412"), "DEFINITION": ("Def", "#374151"), "DATABASE_COUNT": ("N", "#047857"), "STRUCTURE": ("", "#111827")}


def _e(x) -> str:
    return html.escape("" if x is None else str(x))


def fmt_value(x: Dict[str, Any]) -> str:
    v = x.get("v")
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        unit = x.get("unit") or ""
        d = 0 if (isinstance(v, int) or float(v).is_integer()) and "%" not in unit and unit not in ("bps",) else (1 if unit in ("%",) else 2)
        if unit == "bps":
            d = 0
        s = f"{v:,.{d}f}"
        return s
    return _e(v)


def _cell_html(x: Any) -> str:
    if not isinstance(x, dict) or "cls" not in x:
        return f"<td>{_e(x)}</td>"
    tag, color = CLASS_STYLE.get(x["cls"], ("", "#111827"))
    bits = [f"<span class='v'>{fmt_value(x)}</span>"]
    if tag and x["cls"] not in ("STRUCTURE",):
        bits.append(f"<sup class='cls' style='color:{color}' title='{_e(x['cls'])}'>{tag}</sup>")
    if x.get("cite"):
        bits.append(f"<sup class='ref'>{_e(x['cite'])}</sup>")
    if x.get("calc"):
        bits.append(f"<sup class='ref'>{_e(x['calc'])}</sup>")
    if x.get("note") and x["v"] is None:
        bits.append(f"<div class='note'>{_e(x['note'])}</div>")
    num = isinstance(x.get("v"), (int, float))
    return f"<td class='{'num' if num else ''}'>{''.join(bits)}</td>"


CSS = """
@page { size: A4; margin: 18mm 14mm 18mm 14mm;
  @bottom-left { content: "FoodIQ · __RID__ · v__VER__"; font: 8pt Arial, sans-serif; color: #6b7280; }
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 8pt Arial, sans-serif; color: #6b7280; } }
body { font: 10pt/1.45 'Segoe UI', Arial, sans-serif; color: #111827; max-width: 190mm; margin: 0 auto; padding: 8mm 0; }
h1 { font-size: 17pt; margin: 0 0 2mm; } h2 { font-size: 12.5pt; margin: 7mm 0 2mm; border-bottom: 1px solid #d1d5db; padding-bottom: 1mm; page-break-after: avoid; }
h3 { font-size: 10.5pt; margin: 4mm 0 1.5mm; }
.meta { color: #374151; font-size: 8.8pt; } .meta td { padding: 0.4mm 3mm 0.4mm 0; }
.status { display: inline-block; padding: 1mm 3mm; border-radius: 2mm; font-weight: 600; font-size: 9pt; }
.ok { background: #dcfce7; color: #166534; } .bad { background: #fee2e2; color: #991b1b; } .warn { background: #fef3c7; color: #92400e; }
table.t { border-collapse: collapse; width: 100%; font-size: 8.6pt; margin: 1mm 0 2mm; page-break-inside: auto; }
table.t th { background: #f3f4f6; text-align: left; border-bottom: 1px solid #9ca3af; padding: 1mm 1.5mm; }
table.t td { border-bottom: 1px solid #e5e7eb; padding: 0.9mm 1.5mm; vertical-align: top; } table.t tr { page-break-inside: avoid; }
td.num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
sup.cls { font-weight: 700; font-size: 6.5pt; margin-left: 0.5mm; } sup.ref { color: #6b7280; font-size: 6.5pt; margin-left: 0.5mm; }
.note { color: #6b7280; font-size: 7.4pt; white-space: normal; text-align: left; } .tnote { color: #6b7280; font-size: 8pt; }
p.s { margin: 1mm 0; } .lab { font-size: 7.5pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.02em; margin-right: 1.5mm; }
blockquote { margin: 1mm 0 1mm 3mm; padding-left: 3mm; border-left: 2px solid #c4b5fd; }
.small { font-size: 8pt; color: #374151; } .legend span { margin-right: 4mm; white-space: nowrap; }
@media screen { body { padding: 10mm; } }
"""


def to_html(rec: Dict[str, Any]) -> str:
    d = rec["document"]
    val = rec["validation"]
    ok = val["status"] == "VERIFIED"
    data_state = rec.get("data_status", "CURRENT")
    out = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{_e(d['title'])}</title>",
           f"<style>{CSS.replace('__RID__', _e(rec['report_id'])).replace('__VER__', str(rec['version']))}</style></head><body>",
           f"<h1>{_e(d['title'])}</h1>",
           "<table class='meta'>"
           f"<tr><td>Report</td><td>{_e(rec['report_id'])} · version {rec['version']} · {_e(d['report_type'].replace('_', ' ').title())}</td></tr>"
           f"<tr><td>Generated</td><td>{_e(rec['generated_at'])} UTC by {_e(rec['actor'])}</td></tr>"
           f"<tr><td>Parameters</td><td>{_e(', '.join(f'{k}={v}' for k, v in d['params'].items() if v not in (None, [], '')) or 'none')}</td></tr>"
           f"<tr><td>Versions</td><td>calculations {_e(d['calc_version'])} · template {_e(d['template_version'])} · comparability rules {_e(rec['rule_set_version'])}</td></tr>"
           f"<tr><td>Data snapshot</td><td>{_e(rec['data_fingerprint'][:16])}… over {len(d['observation_ids'])} observations</td></tr>"
           f"<tr><td>Validation</td><td><span class='status {'ok' if ok else 'bad'}'>{_e(val['status'].replace('_', ' '))}</span> "
           f"{sum(c['passed'] for c in val['checks'])} of {len(val['checks'])} checks passed</td></tr></table>"]
    if data_state != "CURRENT":
        out.append("<p><span class='status warn'>SOURCE DATA CHANGED SINCE GENERATION</span> Observations used by this report have changed. "
                   "This report reflects the data at generation time; regenerate it for current data.</p>")
    out.append("<p class='small legend'><b>Labels:</b> " + " ".join(
        f"<span><sup class='cls' style='color:{CLASS_STYLE[k][1]}'>{CLASS_STYLE[k][0]}</sup> {_e(v)}</span>"
        for k, v in d["information_classes"].items() if CLASS_STYLE.get(k, ("",))[0]) + ". [n] = source citation, CALC-n = calculation.</p>")
    out.append("<h2>Methodology</h2>" + "".join(f"<p class='s'>{_e(m)}</p>" for m in d["methodology"]))
    for s in d["sections"]:
        out.append(f"<h2>{_e(s['title'])}</h2>")
        if s.get("intro"):
            out.append(f"<p class='s'>{_e(s['intro'])}</p>")
        for b in s["blocks"]:
            if b["kind"] == "statement":
                tag, color = CLASS_STYLE.get(b["cls"], ("", "#111827"))
                lab = f"<span class='lab' style='color:{color}'>{_e(b['cls'].replace('_', ' ').lower())}</span>" if b["cls"] not in ("STRUCTURE",) else ""
                refs = "".join(f"<sup class='ref'>{_e(r)}</sup>" for r in b["cites"] + [c for c in b.get("calcs", []) if c.startswith("CALC")])
                body = _e(b["text"])
                out.append(f"<blockquote>{lab}{body}{refs}</blockquote>" if b.get("quoted") else f"<p class='s'>{lab}{body}{refs}</p>")
            elif b["kind"] == "table":
                out.append(f"<h3>{_e(b['title'])}</h3><table class='t'><thead><tr>" + "".join(f"<th>{_e(c)}</th>" for c in b["columns"]) + "</tr></thead><tbody>")
                for r in b["rows"]:
                    out.append("<tr>" + "".join(_cell_html(x) for x in r) + "</tr>")
                out.append("</tbody></table>" + (f"<div class='tnote'>{_e(b['note'])}</div>" if b.get("note") else ""))
    if d["calculations"]:
        out.append("<h2>Calculation appendix</h2><table class='t'><thead><tr><th>ID</th><th>Calculation</th><th>Formula</th><th>Inputs</th><th>Output</th></tr></thead><tbody>")
        for k in d["calculations"]:
            ins = "<br>".join(f"{_e(n)} = {_e(i['value'])} {_e(i.get('unit') or '')} · {_e(i.get('contract_id') or '')} {_e(i.get('period') or '')}"
                              + (f" · {_e(i['observation_id'])}" if i.get("observation_id") else "") for n, i in k["inputs"].items())
            out.append(f"<tr><td>{_e(k['calc_id'])}</td><td>{_e(k['label'])}</td><td><code>{_e(k['formula'])}</code><div class='note'>{_e(k['rounding'])}</div></td>"
                       f"<td class='small'>{ins}</td><td class='num'>{_e(k['output'])} {_e(k['unit'])}</td></tr>")
        out.append("</tbody></table>")
    out.append("<h2>Sources</h2><table class='t'><thead><tr><th>Ref</th><th>Document</th><th>Company</th><th>Period</th><th>PDF page</th><th>Observations / excerpt</th></tr></thead><tbody>")
    for c in d["citations"]:
        out.append(f"<tr><td>{_e(c['ref'])}</td><td>{_e(c.get('file_name') or c['page_id'])}</td><td>{_e(c.get('company'))}</td><td>{_e(c.get('period'))}</td>"
                   f"<td class='num'>{_e(c.get('physical_page'))}</td><td class='small'>{_e(', '.join(c['observation_ids']))}"
                   + (f"<br>“{_e(c['excerpt'][:300])}”" if c.get("excerpt") else "") + "</td></tr>")
    out.append("</tbody></table>")
    out.append("<h2>Validation</h2><table class='t'><thead><tr><th>Check</th><th>Result</th><th>Detail</th></tr></thead><tbody>" +
               "".join(f"<tr><td>{_e(c['rule'])}</td><td>{'pass' if c['passed'] else 'FAIL'}</td><td class='small'>{_e(c['detail'])} {_e('; '.join(map(str, c['items'][:5])))}</td></tr>"
                       for c in val["checks"]) + "</tbody></table>")
    out.append("<p class='small'>Historical, reported information only. Not investment advice. Generated by FoodIQ from its verified database; "
               "every figure above is traceable through the citation and calculation references.</p></body></html>")
    return "".join(out)


def to_csv(rec: Dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    d = rec["document"]
    w.writerow(["report_id", rec["report_id"], "version", rec["version"], "generated_at", rec["generated_at"], "validation", rec["validation"]["status"]])
    for s in d["sections"]:
        for b in s["blocks"]:
            if b["kind"] != "table":
                continue
            w.writerow([])
            w.writerow([s["title"], b["title"]])
            w.writerow(b["columns"] + ["(value classes / refs)"])
            for r in b["rows"]:
                vals, meta = [], []
                for x in r:
                    if isinstance(x, dict) and "cls" in x:
                        vals.append("" if x["v"] is None else x["v"])
                        meta.append(f"{x['cls']}{':' + x['cite'] if x.get('cite') else ''}{':' + x['calc'] if x.get('calc') else ''}")
                    else:
                        vals.append(x)
                w.writerow(vals + ["; ".join(meta)])
    w.writerow([])
    w.writerow(["Calculations"])
    w.writerow(["calc_id", "label", "formula", "inputs", "output", "unit"])
    for k in d["calculations"]:
        w.writerow([k["calc_id"], k["label"], k["formula"], "; ".join(f"{n}={i['value']} ({i.get('contract_id')} {i.get('period')} {i.get('observation_id') or ''})" for n, i in k["inputs"].items()), k["output"], k["unit"]])
    w.writerow([])
    w.writerow(["Sources"])
    w.writerow(["ref", "page_id", "document", "company", "period", "physical_page"])
    for c in d["citations"]:
        w.writerow([c["ref"], c["page_id"], c.get("file_name"), c.get("company"), c.get("period"), c.get("physical_page")])
    return buf.getvalue()


def _browser() -> Optional[str]:
    env = os.getenv("FOODIQ_PDF_BROWSER")
    cands = [env] if env else []
    cands += [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", "/opt/pw-browsers/chromium", shutil.which("chromium") or "",
              shutil.which("chromium-browser") or "", shutil.which("google-chrome") or ""]
    return next((c for c in cands if c and os.path.exists(c)), None)


def to_pdf(html_text: str, out_path: str) -> str:
    """Print the HTML to PDF with headless Chrome/Edge. Raises if no browser is available (the HTML stays the source of truth)."""
    exe = _browser()
    if not exe:
        raise RuntimeError("No Chrome/Chromium/Edge found for PDF output; set FOODIQ_PDF_BROWSER or use the HTML export.")
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "report.html")
        with open(src, "w", encoding="utf-8") as f:
            f.write(html_text)
        cmd = [exe, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run", "--no-pdf-header-footer",
               f"--user-data-dir={os.path.join(tmp, 'profile')}", f"--print-to-pdf={os.path.abspath(out_path)}", "file:///" + src.replace("\\", "/")]
        subprocess.run(cmd, capture_output=True, timeout=90)
    if not os.path.exists(out_path) or os.path.getsize(out_path) < 1000:
        raise RuntimeError("PDF rendering failed")
    return out_path
