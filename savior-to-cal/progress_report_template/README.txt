Progress Report Template (dietSoftware-ready)

This folder is designed to live at:
~/Library/dietSoftware/progress_report_template/

What you edit:
- template.html  : layout
- styles.css     : pixel-perfect styling
- charts.js      : SVG chart rendering
- report.json    : data contract (human-readable)
- report-data.js : runtime data source (auto-generated)

Fast local preview:
  cd ~/Library/dietSoftware/progress_report_template
  ./serve.sh
  open http://localhost:8787/template.html

One-command build + export (preferred):
  cd ~/Library/dietSoftware/progress_report_template
  python3 build_report.py

Exports:
  exports/report.pdf (A4, background enabled)
  exports/report.png

Playwright install (once):
  pip3 install playwright
  python3 -m playwright install chromium
