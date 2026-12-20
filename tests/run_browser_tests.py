#!/usr/bin/env python3
"""Run tests/ui-tests.html in a headless browser and report the results.

    python tests/run_browser_tests.py

This serves the repository on a free local port and opens the test page in
headless Chrome, Chromium or Edge. It prints every check and exits with code 1
if any check fails or the page never finishes. To use a particular browser,
set BROWSER=/path/to/browser. Standard library only.

You can also open the page yourself: run `python -m http.server 8000` in the
repository root, then visit http://localhost:8000/tests/ui-tests.html.
"""
import functools
import html
import http.server
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BROWSER_CANDIDATES = [
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "microsoft-edge",
    "msedge",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]


def find_browser():
    if os.environ.get("BROWSER"):
        return os.environ["BROWSER"]
    for candidate in BROWSER_CANDIDATES:
        found = shutil.which(candidate) or (candidate if os.path.isfile(candidate) else None)
        if found:
            return found
    sys.exit("No Chrome, Chromium or Edge found. Set BROWSER=/path/to/browser.")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/tests/ui-tests.html"

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        command = [
            find_browser(),
            "--headless=new",
            "--disable-gpu",
            f"--user-data-dir={profile}",
            "--window-size=1000,1000",
            # Runs page timers in "virtual time" so the tests finish fast and reliably.
            "--virtual-time-budget=120000",  # a full run needs under 20 s; failed waits need the rest
            "--dump-dom",
            url,
        ]
        if platform.system() == "Linux":
            command.insert(1, "--no-sandbox")  # needed on GitHub's Ubuntu runners
        result = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240
        )
    server.shutdown()

    log = re.search(r'<pre id="log">([\s\S]*?)</pre>', result.stdout)
    summary = re.search(r'<p id="summary" data-status="(\w+)">([\s\S]*?)</p>', result.stdout)
    if log:
        text = html.unescape(log.group(1))
        print(text)
        if os.environ.get("GITHUB_ACTIONS") == "true":  # failures as annotations, readable without a login
            for line in text.splitlines():
                if line.startswith("FAIL "):
                    print(f"::error title=Browser test failed::{line[5:]}")
    if not summary or summary.group(1) == "running":
        print("The test page never finished. Browser output:")
        print(result.stderr[-2000:])
        return 1
    print(html.unescape(summary.group(2)))
    return 0 if summary.group(1) == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
