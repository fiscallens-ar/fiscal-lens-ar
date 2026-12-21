"""Writes data/bills.html: every bill on one plain page, for readers without JavaScript (roadmap J08).

The page has no scripts. Each bill number links to its official page on
arkleg.state.ar.us, and the legislature's own quick lookup (a plain form) is at
the top for anything filed since the last check. The bot runs this after
data/bills.json and data/meta.json pass validation:

    python scripts/build_text_index.py
"""

import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_bills import is_allowed_url  # noqa: E402

DATA_DIR = Path("data")
BILL_ID = re.compile(r"^([A-Z]+)(\d+)$")


def arkansas_time(moment):
    """A UTC datetime as Arkansas (US Central) time, and "CST" or "CDT"."""
    # shortcut: the US daylight-saving rule (in force since 2007) is written out because Python on
    # Windows has no time zone data for zoneinfo; switch to ZoneInfo("America/Chicago") if the rule changes.
    def sunday_on_or_after(month, day, hour_utc):
        start = datetime(moment.year, month, day, hour_utc, tzinfo=timezone.utc)
        return start + timedelta(days=(6 - start.weekday()) % 7)

    # 2 a.m. local: 08:00 UTC on the second Sunday of March, 07:00 UTC on the first Sunday of November.
    daylight = sunday_on_or_after(3, 8, 8) <= moment < sunday_on_or_after(11, 1, 7)
    return moment + timedelta(hours=-5 if daylight else -6), "CDT" if daylight else "CST"


def checked_text(last_checked):
    try:
        moment = datetime.fromisoformat(str(last_checked).replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return "When this data was last checked isn't recorded yet."
    local, zone = arkansas_time(moment)
    clock = f"{local.hour % 12 or 12}:{local:%M} {'AM' if local.hour < 12 else 'PM'}"
    return f"Data checked {local:%b} {local.day}, {local.year}, {clock} {zone}."


def day_text(value):
    try:
        day = date.fromisoformat(str(value)[:10])
    except ValueError:
        return "date not recorded"
    return f"{day:%b} {day.day}, {day.year}"


def official_link(bill):
    """The bill's arkleg page from the data, or built from its number, as app.js does."""
    if is_allowed_url(bill.get("official_url")):
        return bill["official_url"]
    number = str(bill.get("bill_id", "")).lower()
    chamber = "Senate" if number.startswith("s") else "House"
    return f"https://arkleg.state.ar.us/Bills/Detail?id={number}&chamber={chamber}&ddBienniumSession=2027%2F2027R"


def sort_key(bill):
    match = BILL_ID.match(str(bill.get("bill_id", "")))
    return (match.group(1), int(match.group(2))) if match else (str(bill.get("bill_id", "")), 0)


def status_text(status):
    if str(status or "").strip().lower() == "unconfirmed":
        return "Status unconfirmed"
    return str(status or "Status unknown")


def entry(bill):
    bill_id = str(bill.get("bill_id", ""))
    shown = BILL_ID.sub(r"\1 \2", bill_id)
    attr, text = html.escape, lambda value: html.escape(value, quote=False)
    return (f'      <li id="{attr(bill_id)}"><a href="{attr(official_link(bill))}">{text(shown)}</a> · '
            f'{text(status_text(bill.get("status")))} · last action {text(day_text(bill.get("last_action_date")))}<br>\n'
            f'        {text(str(bill.get("title") or ""))} · <a href="../bills/{attr(bill_id)}.html">Summary on FiscalLens</a></li>')


STATE_LOOKUP = """    <form class="state-lookup" action="https://arkleg.state.ar.us/Bills/Detail" method="get">
      <label for="state-lookup-id">Open a bill on arkleg.state.ar.us by its number, such as SB9</label>
      <input id="state-lookup-id" name="id" required pattern="[A-Za-z]{2,4}[0-9]{1,4}" autocomplete="off" spellcheck="false">
      <input type="hidden" name="ddBienniumSession" value="2027/2027R">
      <button class="button-primary" type="submit">Open</button>
    </form>"""


def build(bills, meta):
    listed = sorted((bill for bill in bills if isinstance(bill, dict) and bill.get("bill_id")), key=sort_key)
    count = f"{len(listed)} bill{'' if len(listed) == 1 else 's'}"
    rows = "\n".join(entry(bill) for bill in listed)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Every bill on one page · FiscalLens AR</title>
  <meta name="description" content="Every 2027 Arkansas bill FiscalLens tracks, with its official title, status and official page, on one page that works without JavaScript.">
  <link rel="icon" href="../favicon.svg" type="image/svg+xml">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="../styles.css">
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="../" aria-label="FiscalLens AR home">
        <span class="brand-mark">AR</span>
        <span>FiscalLens</span>
      </a>
    </div>
  </header>

  <main id="main-content" class="about-page">
    <p class="section-kicker">2027 regular session</p>
    <h1>Every bill on one page</h1>
    <p class="about-lead">
      This page works without JavaScript. Each number links to the bill's official page on arkleg.state.ar.us. To find a
      bill, use your browser's find command and type its number with a space, such as SB 9.
    </p>
    <p>{html.escape(checked_text(meta.get("last_checked")), quote=False)} {count}. A newer bill may not be here yet, but the
      legislature's own lookup has every bill:</p>
{STATE_LOOKUP}
    <ul class="text-index">
{rows}
    </ul>
  </main>

  <footer class="site-footer">
    <p>
      Legislative data provided by
      <a href="https://legiscan.com/">LegiScan</a>
      under
      <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
    </p>
    <p class="footer-about">
      FiscalLens AR is an independent project. It is not part of, or affiliated with, the Arkansas General Assembly or any state agency.
      It's built and run for free by one person, with no ads, no political affiliation and no stake in any bill.
      <a href="../guide.html">How Arkansas bills work</a> ·
      <a href="../about.html">About and privacy</a> ·
      <a href="https://github.com/fiscallens-ar/fiscal-lens-ar">Source code on GitHub</a>
    </p>
  </footer>
</body>
</html>
"""


def main(data_dir=DATA_DIR):
    bills = json.loads((data_dir / "bills.json").read_text(encoding="utf-8"))
    meta_path = data_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    target = data_dir / "bills.html"
    temporary = target.with_suffix(".html.tmp")
    temporary.write_text(build(bills, meta), encoding="utf-8", newline="\n")
    temporary.replace(target)  # readers never get a half-written page
    print(f"Wrote {target} ({len(bills)} bills).")


if __name__ == "__main__":
    main()
