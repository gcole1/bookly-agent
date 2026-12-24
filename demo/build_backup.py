"""Build demo/offline-demo.html: the real UI (static/index.html) with the recorded demo inlined.

One self-contained file: double-click it, no Python, no model, no network needed (fonts fall back
to system fonts offline).   python -m demo.record_demo && python -m demo.build_backup
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "static" / "index.html").read_text()
data = (ROOT / "demo" / "demo_data.js").read_text()
fake = (ROOT / "demo" / "fake_server.js").read_text()
marker = "<script>\nconst $ ="
assert marker in html, "UI script marker not found"
html = html.replace(marker, f"<script>\n{data}</script>\n<script>\n{fake}</script>\n{marker}", 1)
html = html.replace("<title>", "<title>Backup demo · ", 1)
(ROOT / "demo" / "offline-demo.html").write_text(html)
print("wrote demo/offline-demo.html", len(html) // 1024, "KB")
