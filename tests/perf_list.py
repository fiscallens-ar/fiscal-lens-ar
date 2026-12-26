#!/usr/bin/env python3
"""Time how quickly the bill list answers with 2,000 bills on a slowed phone (roadmap L05).

    python tests/perf_list.py [--rate 4] [--rounds 3] [--count 2000] [--root PATH]

Serves the site with a made-up list of 2,000 bills (copies of the real records
under new numbers, each with a committee and sponsors), then opens it in headless
Edge or Chrome as a phone: a 390x844 screen, and the processor slowed 4 times
through the DevTools protocol (Lighthouse's usual mobile setting). It makes 30
filter changes with real key presses, about a quarter second apart, as a person
would: typing and deleting search words, and stepping through the topic chips and
the status, committee, chamber and sort menus. The browser's Event Timing API times
each one from the key press to the next paint, waiting time included.

The goal: 95% of the 30 (that is, 29) paint within 200 ms. The script prints every
round's slowest changes and whether it met the goal. --root times another copy of
the site, such as an older version checked out elsewhere, for comparison.

Standard library only (it speaks the DevTools protocol itself). It isn't one of the
regular checks: the times depend on the computer it runs on. BROWSER=/path picks
the browser, as for run_browser_tests.py.
"""
import argparse
import base64
import functools
import http.server
import json
import math
import os
import random
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_browser_tests import find_browser  # noqa: E402  (same browser search)

GOAL_MS = 200
STATUSES = ("Introduced", "Engrossed", "Enrolled", "Passed", "Failed", "Vetoed")
COMMITTEES = [
    ("House", "Revenue and Taxation"), ("House", "Education"), ("House", "Judiciary"),
    ("House", "Public Health, Welfare and Labor"), ("House", "Agriculture, Forestry and Economic Development"),
    ("House", "State Agencies and Governmental Affairs"), ("House", "Public Transportation"),
    ("House", "City, County and Local Affairs"), ("House", "Insurance and Commerce"), ("House", "Aging, Children and Youth"),
    ("Senate", "Revenue and Taxation"), ("Senate", "Education"), ("Senate", "Judiciary"),
    ("Senate", "Public Health, Welfare and Labor"), ("Senate", "Agriculture, Forestry and Economic Development"),
    ("Senate", "State Agencies and Governmental Affairs"), ("Senate", "Transportation, Technology and Legislative Affairs"),
    ("Senate", "City, County and Local Affairs"), ("Senate", "Insurance and Commerce"), ("Senate", "Children and Youth"),
]


def synthetic_bills(root, count):
    """`count` records shaped like the real ones: new numbers, unique titles, spread-out dates."""
    real = json.loads((root / "data" / "bills.json").read_text(encoding="utf-8"))
    rng = random.Random(2027)
    members = [{"id": 30000 + n, "name": f"Member {n}", "party": "R" if n % 4 else "D",
                "district": f"{'HD' if n < 100 else 'SD'}-{(n % 100) + 1:03d}"} for n in range(135)]
    bills = []
    for i in range(count):
        record = dict(real[i % len(real)])
        prefix = ("HB", "SB", "HJR", "SR")[0 if i % 10 < 6 else 1 if i % 10 < 9 else 2 if i % 20 == 9 else 3]
        record["bill_id"] = f"{prefix}{1000 + i}"
        record["title"] = f"{record.get('title', 'A bill')} (Number {i})"
        record["official_url"] = ""
        record["change_hash"] = f"{i:032x}"
        record["last_action_date"] = f"2027-0{1 + rng.randrange(4)}-{1 + rng.randrange(28):02d}"
        record["status"] = rng.choices(STATUSES, weights=(60, 15, 5, 12, 6, 2))[0]
        chamber, name = COMMITTEES[rng.randrange(len(COMMITTEES))]
        record["committee"] = None if rng.random() < 0.2 else {"id": 900 + COMMITTEES.index((chamber, name)), "name": name, "chamber": chamber}
        sponsors = rng.sample(members, 1 + rng.randrange(4))
        refs = [{**member, "type": "primary" if n == 0 else "cosponsor"} for n, member in enumerate(sponsors)]
        record["sponsor_refs"] = refs
        record["sponsors"] = [ref["name"] for ref in refs]
        bills.append(record)
    return bills


def make_handler(root, served):
    """`served` maps a path ("/data/bills.json") to the bytes to send in place of the file."""
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

        def log_message(self, *args):
            pass

        def do_GET(self):
            body = served.get(self.path.split("?", 1)[0])
            if body is not None:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

    return Handler


class QuietServer(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)  # a browser dropping a connection is normal


class DevTools:
    """Just enough of a WebSocket client for the DevTools protocol (RFC 6455, client side)."""

    def __init__(self, ws_url):
        host_port, path = ws_url.removeprefix("ws://").split("/", 1)
        host, port = host_port.rsplit(":", 1)
        self.sock = socket.create_connection((host, int(port)), timeout=120)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host_port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("the browser closed the DevTools connection")
            response += chunk
        head, self.buffer = response.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError(f"DevTools refused the connection: {head.decode(errors='replace')}")
        self.next_id = 0

    def _take(self, size):
        while len(self.buffer) < size:
            chunk = self.sock.recv(1 << 16)
            if not chunk:
                raise RuntimeError("the browser closed the DevTools connection")
            self.buffer += chunk
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data

    def _send_frame(self, opcode, payload):
        size = len(payload)
        if size < 126:
            header = struct.pack(">BB", 0x80 | opcode, 0x80 | size)
        elif size < 1 << 16:
            header = struct.pack(">BBH", 0x80 | opcode, 0x80 | 126, size)
        else:
            header = struct.pack(">BBQ", 0x80 | opcode, 0x80 | 127, size)
        mask = os.urandom(4)
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        self.sock.sendall(header + mask + masked)

    def _read_message(self):
        parts = []
        while True:
            first, second = self._take(2)
            size = second & 0x7F
            if size == 126:
                size = struct.unpack(">H", self._take(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self._take(8))[0]
            mask = self._take(4) if second & 0x80 else None
            payload = self._take(size)
            if mask:
                payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
            opcode = first & 0x0F
            if opcode == 0x8:
                raise RuntimeError("the browser closed the DevTools connection")
            if opcode == 0x9:  # ping
                self._send_frame(0xA, payload)
                continue
            parts.append(payload)
            if first & 0x80:
                return b"".join(parts).decode("utf-8")

    def send(self, method, **params):
        self.next_id += 1
        message_id = self.next_id
        self._send_frame(0x1, json.dumps({"id": message_id, "method": method, "params": params}).encode())
        while True:
            message = json.loads(self._read_message())
            if message.get("id") == message_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})

    def evaluate(self, expression):
        result = self.send("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise RuntimeError(f"page error: {result['exceptionDetails']}")
        return result["result"].get("value")

    def wait_for(self, expression, timeout=120):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.evaluate(expression):
                return
            time.sleep(0.2)
        raise RuntimeError(f"timed out waiting for {expression}")


KEYS = {
    "Backspace": ("Backspace", 8), "ArrowDown": ("ArrowDown", 40), "ArrowUp": ("ArrowUp", 38),
    "ArrowRight": ("ArrowRight", 39), "Home": ("Home", 36),
}


def press(devtools, key):
    """One real key press (keyDown with its text, then keyUp), as the keyboard sends it."""
    if key in KEYS:
        code, vk = KEYS[key]
        down = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
    else:
        vk = ord(key.upper())
        down = {"key": key, "code": f"Key{key.upper()}", "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk,
                "text": key, "unmodifiedText": key}
    devtools.send("Input.dispatchKeyEvent", type="keyDown", **down)
    devtools.send("Input.dispatchKeyEvent", type="keyUp", **{k: v for k, v in down.items() if k not in ("text", "unmodifiedText")})


def interactions():
    """The 30 filter changes: (element to focus first, or None to stay, key)."""
    steps = []
    for word in ("tax", "school"):
        steps.append(("#search", word[0]))
        steps += [(None, letter) for letter in word[1:]]
        steps += [(None, "Backspace")] * len(word)
    steps += [("#category-filters .pill.active", "ArrowRight"), (None, "ArrowRight"), (None, "ArrowRight"), (None, "Home")]
    for menu in ("#status-filter", "#committee-filter", "#chamber-filter", "#sort-filter"):
        steps += [(menu, "ArrowDown"), (None, "ArrowUp")]
    assert len(steps) == 30, len(steps)
    return steps


def run_round(devtools, url, count, rate):
    devtools.send("Emulation.setCPUThrottlingRate", rate=1)
    devtools.send("Page.navigate", url=url)
    # "2,000 bills found" (older versions wrote "2000"): the whole list has arrived.
    devtools.wait_for(f"(document.querySelector('#results-count')?.textContent || '').replace(/,/g, '') === '{count} bills found'")
    devtools.send("Emulation.setCPUThrottlingRate", rate=rate)
    time.sleep(1.0)
    devtools.evaluate("""(() => {
        window.__timings = [];
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            if (entry.interactionId) window.__timings.push({ start: entry.startTime, duration: entry.duration, name: entry.name });
          }
        }).observe({ type: "event", durationThreshold: 16 });
        return true;
      })()""")
    starts = []
    skipping = False
    for focus, key in interactions():
        if focus:
            skipping = not devtools.evaluate(f"!!document.querySelector({json.dumps(focus)})")
        if skipping:
            starts.append(None)
            continue
        if focus:
            if focus != "#search":
                devtools.evaluate("(() => { const toggle = document.querySelector('#filter-toggle');"
                                  " if (getComputedStyle(toggle).display !== 'none' && toggle.getAttribute('aria-expanded') !== 'true') toggle.click(); return true; })()")
                time.sleep(0.6)
            devtools.evaluate(f"document.querySelector({json.dumps(focus)}).focus(), true")
            time.sleep(0.4)
        starts.append(devtools.evaluate("performance.now()"))
        press(devtools, key)
        time.sleep(0.25)
    time.sleep(2.0)
    timings = devtools.evaluate("window.__timings")
    devtools.send("Emulation.setCPUThrottlingRate", rate=1)
    results = []
    for index, start in enumerate(starts):
        if start is None:
            results.append(None)  # skipped: this version has no such control
            continue
        end = next((later for later in starts[index + 1:] if later is not None), math.inf)
        durations = [entry["duration"] for entry in timings if start <= entry["start"] < end]
        results.append(max(durations) if durations else 0)  # 0: under 16 ms, too quick to be reported
    return results


def describe(results):
    results = [value for value in results if value is not None]
    ordered = sorted(results)
    p95 = ordered[math.ceil(0.95 * len(ordered)) - 1]
    within = sum(1 for value in results if value <= GOAL_MS)
    shown = ", ".join("<16" if value == 0 else f"{value:.0f}" for value in sorted(results, reverse=True)[:5])
    return within, p95, shown


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--rate", type=float, default=4, help="CPU slowdown factor (default 4)")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--count", type=int, default=2000, help="number of bills (default 2000)")
    parser.add_argument("--root", type=Path, default=ROOT, help="the copy of the site to serve")
    parser.add_argument("--verbose", action="store_true", help="print every change's time")
    args = parser.parse_args()

    # meta.json's bill_count must match the list, or the page refuses it (roadmap L10).
    meta = json.loads((ROOT / "data" / "meta.json").read_text(encoding="utf-8"))
    served = {"/data/bills.json": json.dumps(synthetic_bills(ROOT, args.count)).encode(),
              "/data/meta.json": json.dumps({**meta, "bill_count": args.count}).encode()}
    server = QuietServer(("127.0.0.1", 0), make_handler(args.root.resolve(), served))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/index.html"

    profile = tempfile.mkdtemp(prefix="fiscallens-perf-")
    browser = subprocess.Popen(
        [find_browser(), "--headless=new", f"--user-data-dir={profile}", "--remote-debugging-port=0",
         "--no-first-run", "--no-default-browser-check", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        port_file = Path(profile) / "DevToolsActivePort"
        for _ in range(150):
            if port_file.exists() and port_file.read_text().strip():
                break
            time.sleep(0.1)
        port = int(port_file.read_text().split()[0])
        targets = json.load(urlopen(f"http://127.0.0.1:{port}/json/list"))
        devtools = DevTools(next(target for target in targets if target["type"] == "page")["webSocketDebuggerUrl"])
        devtools.send("Page.enable")
        devtools.send("Emulation.setFocusEmulationEnabled", enabled=True)
        devtools.send("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=3, mobile=True)
        version = json.load(urlopen(f"http://127.0.0.1:{port}/json/version")).get("Browser", "unknown browser")
        print(f"{version}, 390x844 phone screen, CPU slowed {args.rate:g}x, {args.count:,} bills, site: {args.root.resolve()}")
        passed_all = True
        for number in range(1, args.rounds + 1):
            results = run_round(devtools, url, args.count, args.rate)
            within, p95, slowest = describe(results)
            done = sum(1 for value in results if value is not None)
            met = within >= math.ceil(0.95 * done)
            passed_all &= met
            skipped = f" ({len(results) - done} skipped: no such control)" if done < len(results) else ""
            print(f"Round {number}: {within} of {done} changes painted within {GOAL_MS} ms{skipped}; 95th percentile {p95:.0f} ms;"
                  f" slowest {slowest} ms. {'Goal met.' if met else 'Goal missed.'}")
            if args.verbose:
                for (focus, key), value in zip(interactions(), results):
                    shown = "skip" if value is None else "<16" if value == 0 else f"{value:.0f}"
                    print(f"  {key:>10} {shown:>4} ms{f'  (on {focus})' if focus else ''}")
        return 0 if passed_all else 1
    finally:
        browser.terminate()
        try:
            browser.wait(timeout=10)
        except subprocess.TimeoutExpired:
            browser.kill()
        server.shutdown()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
