#!/usr/bin/env python3
"""Screenshot the web build into docs/images/main.png (README image).

Run after `flutter build web --release` in app/:
    pip install playwright && playwright install chromium
    python packaging/screenshot_readme.py
CI (.github/workflows/screenshot.yml) runs this and commits the image.
"""
import functools
import http.server
import pathlib
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "app/build/web"
OUT = ROOT / "docs/images/main.png"

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WEB)
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1000},
                            device_scale_factor=1)
    page.goto(f"http://127.0.0.1:{port}/?example=1")
    page.wait_for_timeout(6000)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT))
    browser.close()
server.shutdown()
print(OUT)
