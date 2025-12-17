#!/usr/bin/env python3
"""
build_report.py (dietGo / progress_report_template)

What it does:
- Reads ../reports/report.json (written by your GUI)
- Injects {{TOKENS}} and window.REPORT_DATA into template.html
- (Optional) Tightens bar-chart paired spacing at build time
- Writes: ../reports/output/latest.html
- Calls export.py to render latest.png / latest.pdf via Playwright
"""

from __future__ import annotations

import json
import re
import sys
import subprocess
from pathlib import Path


# --- Paths (relative to this file) ---
SCRIPT_DIR = Path(__file__).resolve().parent          # .../dietGo/progress_report_template
BASE_DIR = SCRIPT_DIR.parent                          # .../dietGo
REPORTS_DIR = BASE_DIR / "reports"
REPORT_JSON_DEFAULT = REPORTS_DIR / "report.json"

TEMPLATE_HTML = SCRIPT_DIR / "template.html"
EXPORT_PY = SCRIPT_DIR / "export.py"

OUTPUT_DIR = REPORTS_DIR / "output"
LATEST_HTML = OUTPUT_DIR / "latest.html"


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing report.json at: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _inject_tokens(html: str, tokens: dict) -> str:
    """Replace {{TOKEN}} occurrences using the tokens dict."""
    if not tokens:
        return html
    for k, v in tokens.items():
        html = html.replace(f"{{{{{k}}}}}", "" if v is None else str(v))
    return html


def _inject_report_data(html: str, report_data: dict) -> str:
    """Replace the template's window.REPORT_DATA block with the JSON payload."""
    payload = json.dumps(report_data, ensure_ascii=False)

    # Common form in your template:
    #   window.REPORT_DATA = window.REPORT_DATA || { ... };
    pattern = r"window\.REPORT_DATA\s*=\s*window\.REPORT_DATA\s*\|\|\s*\{.*?\}\s*;\s*"
    new_html, n = re.subn(pattern, f"window.REPORT_DATA = {payload};\n", html, flags=re.S)

    if n == 0:
        # Fallback: any direct assignment:
        #   window.REPORT_DATA = { ... };
        pattern2 = r"window\.REPORT_DATA\s*=\s*\{.*?\}\s*;\s*"
        new_html, n2 = re.subn(pattern2, f"window.REPORT_DATA = {payload};\n", html, flags=re.S)
        if n2 == 0:
            raise RuntimeError("Could not find a window.REPORT_DATA block to replace in template.html")

    return new_html


def _tighten_bar_pairs_in_html(html: str, pair_gap_px: int = 3, group_gap_px: int = 6, bar_width_px: int = 16) -> str:
    """Post-process generated HTML to tighten bar-pair + between-category spacing in renderBars()."""

    # Tighten spacing INSIDE each metric pair (prev vs curr)
    html = html.replace('barsRow.style.gap = "8px";', f'barsRow.style.gap = "{pair_gap_px}px";')
    html = html.replace('barsRow.style.gap = "3px";', f'barsRow.style.gap = "{pair_gap_px}px";')

    # Tighten spacing BETWEEN metric groups (Weight vs Bodyfat %, etc.)
    html = html.replace('host.style.gap = "14px";', f'host.style.gap = "{group_gap_px}px";')
    html = html.replace('host.style.gap = "6px";', f'host.style.gap = "{group_gap_px}px";')

    # Ensure gap governs spacing (space-between forces wide separation)
    html = html.replace('host.style.justifyContent = "space-between";', 'host.style.justifyContent = "flex-start";')

    # Slightly widen bars so tighter gaps still look strong
    html = html.replace('bar.style.width = "14px";', f'bar.style.width = "{bar_width_px}px";')
    html = html.replace('bar.style.width = "16px";', f'bar.style.width = "{bar_width_px}px";')

    return html


def main() -> None:
    # Allow CLI override:
    #   python3 build_report.py /path/to/report.json
    report_json = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else REPORT_JSON_DEFAULT

    if not TEMPLATE_HTML.exists():
        raise FileNotFoundError(f"Missing template.html at: {TEMPLATE_HTML}")

    data = _read_json(report_json)
    tokens = data.get("tokens", {}) or {}

    # We inject the FULL report json so your front-end has access to everything
    report_data = data

    # ------------------------------------------------------------
    # FORCE donut (macros) colors: Green / Yellow / Pink
    # charts.js uses it.color for donut strokes, so we enforce here.
    # ------------------------------------------------------------
    macros = report_data.get("macros")
    if isinstance(macros, list):
        for m in macros:
            key = (m.get("key") or "").strip().lower()

            if key == "protein":
                m["color"] = "#4CAF50"   # emerald green
            elif key in ("carbs", "carb", "carbohydrates"):
                m["color"] = "#F4C430"   # athletic gold
            elif key in ("fat", "fats"):
                m["color"] = "#E57373"   # muted coral
            

    html = TEMPLATE_HTML.read_text(encoding="utf-8")
    html = _inject_tokens(html, tokens)
    html = _inject_report_data(html, report_data)

    
    # ------------------------------------------------------------
    # ALSO write report-data.js so basehtml can always load data
    # ------------------------------------------------------------
    def _num_from_token(v):
        if v is None:
            return 0.0
        m = re.search(r'-?\d+(?:\.\d+)?', str(v))
        return float(m.group(0)) if m else 0.0

    tokens_local = report_data.get("tokens", {}) or {}

    # Guarantee macro grams for Dietary Changes bars
    bar = report_data.get("bar", {}) if isinstance(report_data.get("bar"), dict) else {}
    prev_bar = report_data.get("prev_bar", {}) if isinstance(report_data.get("prev_bar"), dict) else {}

    bar.setdefault("protein_g", _num_from_token(tokens_local.get("ROW_1_VALUE")))
    bar.setdefault("carbs_g",   _num_from_token(tokens_local.get("ROW_2_VALUE")))
    bar.setdefault("fat_g",     _num_from_token(tokens_local.get("ROW_3_VALUE")))

    prev_bar.setdefault("protein_g", _num_from_token(tokens_local.get("ROW_1_MID")))
    prev_bar.setdefault("carbs_g",   _num_from_token(tokens_local.get("ROW_2_MID")))
    prev_bar.setdefault("fat_g",     _num_from_token(tokens_local.get("ROW_3_MID")))

    report_data["bar"] = bar
    report_data["prev_bar"] = prev_bar

    # Normalize macros so front-end can rely on label + color
    macros = report_data.get("macros")
    if isinstance(macros, list):
        norm = []
        for m in macros[:3]:
            if not isinstance(m, dict):
                continue
            norm.append({
                "label": m.get("label") or m.get("key") or m.get("name") or "",
                "key": m.get("key") or m.get("label") or m.get("name") or "",
                "value": m.get("value", 0),
                "color": m.get("color", ""),
            })
        report_data["macros"] = norm

    report_data_js = OUTPUT_DIR / "report-data.js"
    report_data_js.write_text(
        "window.REPORT_DATA = " + json.dumps(report_data, ensure_ascii=False) + ";\n",
        encoding="utf-8"
    )
    print(f"[build_report] wrote: {report_data_js}")
# Keep your spacing tweaks at build time (affects HTML + PNG + PDF)
    html = _tighten_bar_pairs_in_html(html, pair_gap_px=3, group_gap_px=6, bar_width_px=16)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LATEST_HTML.write_text(html, encoding="utf-8")
    print(f"[build_report] wrote: {LATEST_HTML}")

    # Export (PNG/PDF) next to latest.html
    if EXPORT_PY.exists():
        subprocess.run([sys.executable, str(EXPORT_PY), str(LATEST_HTML)], check=True)
    else:
        print(f"[build_report] export.py not found at {EXPORT_PY} (skipping export)")


if __name__ == "__main__":
    main()
