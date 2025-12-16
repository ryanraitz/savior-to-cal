#!/usr/bin/env python3
from pathlib import Path
import sys, math
from playwright.sync_api import sync_playwright

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 export.py /path/to/latest.html")
        raise SystemExit(2)

    in_html = Path(sys.argv[1]).resolve()
    if not in_html.exists():
        raise FileNotFoundError(f"Input HTML not found: {in_html}")

    out_png = in_html.with_suffix(".png")
    out_pdf = in_html.with_suffix(".pdf")

    # Design canvas (must match .page CSS)
    DESIGN_W = 1620
    DESIGN_H = 1620

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # Make the viewport larger than the design so we never trigger fit-down scaling.
        # device_scale_factor only affects screenshot pixel density; CSS px stay the same.
        page = browser.new_page(
            viewport={"width": 2000, "height": 2000},
            device_scale_factor=2
        )

        # Add ?export=1 so template.html can disable fit-scaling (see template patch below).
        url = in_html.as_uri()
        url = url + ("&" if "?" in url else "?") + "export=1"

        page.goto(url, wait_until="networkidle")

        # Give the page a beat for charts/fonts and any JS layout to settle.
        page.wait_for_timeout(300)

        # If your template defines fitToViewport(), this makes sure it runs once more.
        page.evaluate("() => { if (typeof fitToViewport === 'function') fitToViewport(); }")
        page.wait_for_timeout(150)

        el = page.locator("#page").first
        if el.count() == 0:
            el = page.locator(".page").first

        box = el.bounding_box()
        if not box:
            raise RuntimeError("Could not measure .page bounding box")

        # Round outward to avoid “right side shaved” issues from subpixels
        x = math.floor(box["x"])
        y = math.floor(box["y"])
        w = math.ceil(box["width"])
        h = math.ceil(box["height"])

        # Force exact expected canvas size when possible (more deterministic)
        # If measured size is slightly off due to rounding, lock to design size.
        if abs(w - DESIGN_W) <= 4:
            w = DESIGN_W
        if abs(h - DESIGN_H) <= 4:
            h = DESIGN_H

        # Ensure viewport is big enough
        page.set_viewport_size({"width": max(w + 40, 900), "height": max(h + 40, 700)})
        page.wait_for_timeout(100)

        # Re-measure after viewport adjust (optional but safer)
        box2 = el.bounding_box()
        if box2:
            x = math.floor(box2["x"])
            y = math.floor(box2["y"])
            w2 = math.ceil(box2["width"])
            h2 = math.ceil(box2["height"])
            if abs(w2 - DESIGN_W) <= 4: w2 = DESIGN_W
            if abs(h2 - DESIGN_H) <= 4: h2 = DESIGN_H
            w, h = w2, h2

        # PNG: exact clip (add a tiny safety expansion)
        safety = 2
        page.screenshot(
            path=str(out_png),
            clip={"x": x, "y": y, "width": w + safety, "height": h + safety}
        )

        # PDF: exact size in CSS pixels (NOT A4)
        page.pdf(
            path=str(out_pdf),
            print_background=True,
            width=f"{w}px",
            height=f"{h}px",
            margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
            prefer_css_page_size=True,
        )

        browser.close()

    print(f"[export] wrote: {out_png}")
    print(f"[export] wrote: {out_pdf}")

if __name__ == "__main__":
    main()
