#!/usr/bin/env python3
"""
build_report.py — Windows/macOS safe (relative paths)

Fixes:
- _num_from_token is defined at TOP LEVEL (no NameError)
- No hardcoded ~/Library/... paths (fixes FileNotFoundError on Windows)
- Always writes reports/output/report-data.js from reports/report.json
- Writes reports/output/latest.html from progress_report_template/template.html
- Injects tokens into HTML and injects a safe inline REPORT_DATA fallback
- Ensures latest.html loads ./report-data.js before any chart JS

Assumed project structure (relative to this file):
  <PROJECT_ROOT>/
    reports/report.json
    reports/output/
    progress_report_template/
      build_report.py   <-- this file
      template.html
      export.py
"""

from __future__ import annotations

import json
import re
import sys
import subprocess
from pathlib import Path


# -----------------------------
# Helpers (TOP LEVEL)
# -----------------------------
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")

def _num_from_token(v) -> float:
    if v is None:
        return 0.0
    m = _NUM_RE.search(str(v))
    return float(m.group(0)) if m else 0.0

def _inject_tokens(html: str, tokens: dict) -> str:
    # Simple {{TOKEN}} replacement
    for k, v in (tokens or {}).items():
        html = html.replace("{{" + str(k) + "}}", str(v))
    return html

def _ensure_report_data_loader(html: str) -> str:
    loader = '<script src="./report-data.js"></script>'
    if loader in html:
        return html
    # Insert in <head> if possible; otherwise prepend
    if "<head" in html.lower():
        # insert right after first <head...>
        return re.sub(r"(<head[^>]*>)", r"\1\n" + loader, html, count=1, flags=re.I)
    return loader + "\n" + html


def main() -> None:
    script_dir = Path(__file__).resolve().parent                 # .../progress_report_template
    base_dir = script_dir.parent                                 # project root
    reports_dir = base_dir / "reports"
    output_dir = reports_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    report_json = reports_dir / "report.json"
    template_html = script_dir / "template.html"
    export_py = script_dir / "export.py"
    latest_html = output_dir / "latest.html"
    report_data_js = output_dir / "report-data.js"

    if not report_json.exists():
        raise FileNotFoundError(f"Missing report.json at: {report_json}")
    if not template_html.exists():
        raise FileNotFoundError(f"Missing template.html at: {template_html}")

    report_data = json.loads(report_json.read_text(encoding="utf-8"))
    tokens = report_data.get("tokens", {}) or {}

    # ------------------------------------------------------------
    # Guarantee macro grams for Dietary Changes bars (bar / prev_bar)
    # Derived from tokens ROW_#_MID / ROW_#_VALUE (strings like "150 g")
    # ------------------------------------------------------------
    report_data["bar"] = {
        "protein_g": _num_from_token(tokens.get("ROW_1_VALUE")),
        "carbs_g":   _num_from_token(tokens.get("ROW_2_VALUE")),
        "fat_g":     _num_from_token(tokens.get("ROW_3_VALUE")),
    }
    report_data["prev_bar"] = {
        "protein_g": _num_from_token(tokens.get("ROW_1_MID")),
        "carbs_g":   _num_from_token(tokens.get("ROW_2_MID")),
        "fat_g":     _num_from_token(tokens.get("ROW_3_MID")),
    }


    # ------------------------------------------------------------
    # FORCE donut (macros) colors + ensure label exists
    # ------------------------------------------------------------
    macros = report_data.get("macros")
    if isinstance(macros, list):
        for m in macros:
            if not isinstance(m, dict):
                continue
            key = (m.get("key") or m.get("label") or "").strip().lower()

            if key == "protein":
                m["color"] = "#4CAF50"
            elif key in ("carbs", "carb", "carbohydrates"):
                m["color"] = "#F4C430"
            elif key in ("fat", "fats"):
                m["color"] = "#E57373"

            if "label" not in m and "key" in m:
                m["label"] = m.get("key")

    # ------------------------------------------------------------
    # ENRICH macros with Prev/New grams for Dietary Changes bars
    # tokens hold grams as strings like "150 g"
    # ------------------------------------------------------------
    p_prev = _num_from_token(tokens.get("ROW_1_MID"))
    p_new  = _num_from_token(tokens.get("ROW_1_VALUE"))
    c_prev = _num_from_token(tokens.get("ROW_2_MID"))
    c_new  = _num_from_token(tokens.get("ROW_2_VALUE"))
    f_prev = _num_from_token(tokens.get("ROW_3_MID"))
    f_new  = _num_from_token(tokens.get("ROW_3_VALUE"))

    if isinstance(macros, list):
        for m in macros:
            if not isinstance(m, dict):
                continue
            k = (m.get("key") or m.get("label") or "").strip().lower()
            if k == "protein":
                m["prev_g"] = p_prev
                m["new_g"]  = p_new
            elif k in ("carbs", "carb", "carbohydrates"):
                m["prev_g"] = c_prev
                m["new_g"]  = c_new
            elif k in ("fat", "fats"):
                m["prev_g"] = f_prev
                m["new_g"]  = f_new

    # ------------------------------------------------------------
    # Write report-data.js (source of truth for browser)
    # ------------------------------------------------------------
    report_data_js.write_text(
        "window.REPORT_DATA = " + json.dumps(report_data, ensure_ascii=False) + ";\n",
        encoding="utf-8"
    )
    print("[build_report] wrote:", report_data_js)

    # ------------------------------------------------------------
    # Build latest.html
    # ------------------------------------------------------------
    html = template_html.read_text(encoding="utf-8")
    html = _ensure_report_data_loader(html)
    html = _inject_tokens(html, tokens)

    # Inline fallback (won't overwrite external if it loaded)
    inline = "<script>window.REPORT_DATA = window.REPORT_DATA || " + json.dumps(report_data, ensure_ascii=False) + ";</script>"
    if "</body>" in html.lower():
        html = re.sub(r"</body>", inline + "\n</body>", html, count=1, flags=re.I)
    else:
        html += "\n" + inline + "\n"

    latest_html.write_text(html, encoding="utf-8")
    print("[build_report] wrote:", latest_html)

    # ------------------------------------------------------------
    # Optional export step (kept compatible with your pipeline)
    # ------------------------------------------------------------
    if export_py.exists():
        try:
            subprocess.run([sys.executable, str(export_py), str(latest_html)], check=True)
        except Exception as e:
            print("[build_report] export.py failed (continuing):", e)


if __name__ == "__main__":
    main()
