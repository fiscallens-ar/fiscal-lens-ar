#!/usr/bin/env python3
"""Run tests/ui-tests.html in a headless browser and report the results.

    python tests/run_browser_tests.py

This serves the repository on a free local port and opens the test page in
headless Chrome, Chromium or Edge. It prints every check and exits with code 1
if any check fails or the page never finishes. To use a particular browser,
set BROWSER=/path/to/browser. Standard library only.

The site's data/ is served from tests/fixtures/data, a frozen copy, so the
bot's updates can't change what the interaction checks start from (roadmap
L09). Its meta.json reads as checked an hour before the run, so it never looks
out of date. The files the bot last wrote stay under /published/, for the
checks that must hold for any valid data. Refresh the copy on purpose, when a
check needs something it lacks.

To open the page yourself, run `python tests/run_browser_tests.py --serve` and
visit the address it prints.
"""
import functools
import html
import http.server
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = "/tests/fixtures"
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
    checked = ""  # when the frozen meta.json says the data was checked; one value for the whole run
    released = threading.Event()  # set by /release: /slow/ lets go of the list it holds

    def translate_path(self, path):
        if path.startswith("/published/"):
            return super().translate_path(path[len("/published"):])
        if path.startswith("/data/"):
            return super().translate_path(FIXTURE + path)
        return super().translate_path(path)

    def do_GET(self):
        # /without/<script>/...: the site with that one script missing, as a blocker or a failed download leaves it (L11).
        blocked = re.match(r"/without/([\w.-]+\.js)(/[^?]*)", self.path)
        if blocked:
            if blocked.group(2).rsplit("/", 1)[-1] == blocked.group(1):
                return self.send_error(404)
            self.path = self.path[len(f"/without/{blocked.group(1)}"):]
        # /pause?ms=N: answers after N real milliseconds (at most 1000). Virtual time stands still while a request is
        # out, so a test can let layout and ResizeObservers, which run in real time, catch up with its timers (J13).
        if self.path.startswith("/pause?ms="):
            time.sleep(min(int(self.path[len("/pause?ms="):] or 0), 1000) / 1000)
            self.send_response(204)
            self.end_headers()
            return
        # /fiscal-lens-ar/...: the site in a folder, as GitHub Pages serves it, so links must keep the folder (K13).
        if self.path.startswith("/fiscal-lens-ar/"):
            self.path = self.path[len("/fiscal-lens-ar"):]
        # /release: lets go of the list that /slow/ is holding.
        if self.path == "/release":
            self.released.set()
            self.send_response(204)
            self.end_headers()
            return
        # /slow/...: the same site with its list held back until a test fetches /release (10 seconds at most), as on a
        # slow connection (L11).
        if self.path.startswith("/slow/"):
            self.path = self.path[len("/slow"):]
            if self.path.split("?", 1)[0] == "/data/bills.json":
                self.released.wait(10)
                self.released.clear()
        if self.path.split("?", 1)[0] != "/data/meta.json":
            return super().do_GET()
        meta = json.loads(Path(self.translate_path(self.path)).read_text(encoding="utf-8"))
        meta["last_checked"] = meta["last_changed"] = self.checked
        body = json.dumps(meta).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    QuietHandler.checked = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/tests/ui-tests.html"
    if "--serve" in sys.argv[1:]:
        print(f"Serving the tests at {url} (Ctrl+C stops it).")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    threading.Thread(target=server.serve_forever, daemon=True).start()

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
