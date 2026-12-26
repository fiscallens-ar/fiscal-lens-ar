"""Writes data/feed.xml: an Atom feed of bill activity that needs no account (roadmap I06).

Each event in the official record gets its own entry: a bill filed, a new
version of its text, or another action. Entries come only from the detail
files' history and text versions, never from summaries, so rewriting a summary
adds nothing. An entry's ID is built from the event itself, so running this
again on the same data writes the same file. A text version is an event only
when its type says it came after the filing: never because of its place in the
list. One document listed twice is one event, and a details file written for
another revision of the bill adds nothing (roadmap I10). The bot runs it after
validation:

    python scripts/build_feed.py
"""

import hashlib
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_text_index import BILL_ID, day_text, sort_key  # noqa: E402

DATA_DIR = Path("data")
SITE = "https://fiscallens-ar.github.io/fiscal-lens-ar/"
FEED_ID = "tag:fiscallens-ar.github.io,2026:bill-activity"
MAX_ENTRIES = 200  # the newest events; older ones stay on each bill's page
NOT_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # control characters XML 1.0 refuses
# LegiScan's types for the bill as filed; its "Filed" action is that event. Arkansas's prefiled bills read "Draft".
FILED_TYPES = {"Introduced", "Prefiled", "Draft"}


def text(value):
    return escape(NOT_XML.sub("", str(value or "")).strip())


def stamp(day):
    # The record gives days, not times: noon UTC keeps the same day in every US time zone.
    return f"{day}T12:00:00Z"


def events(bill, details):
    """(day, order, kind, key, title, summary) for each event in one bill's record."""
    bill_id = bill["bill_id"]
    shown = BILL_ID.sub(r"\1 \2", bill_id)
    title = str(bill.get("title") or shown).strip()
    title = title if title.endswith((".", "?", "!")) else f"{title}."
    found, seen = [], {}
    for order, item in enumerate(details.get("history") or []):
        if not isinstance(item, dict) or not item.get("date") or not item.get("action"):
            continue
        action, chamber = str(item["action"]), str(item.get("chamber") or "")
        event = f"{item['date']}|{chamber}|{action}"
        seen[event] = seen.get(event, 0) + 1  # the same action twice on one day is two events
        key = "action/" + hashlib.sha256(f"{event}|{seen[event]}".encode()).hexdigest()[:16]
        where = f"{chamber}: " if chamber else ""
        if action.strip().rstrip(".").lower() == "filed":
            found.append((item["date"], order, "filed", key, f"{shown} filed",
                          f"{title} Filed {day_text(item['date'])}{', ' + chamber if chamber else ''}."))
        else:
            found.append((item["date"], order, "action", key, f"{shown} · {where}{action}",
                          f"{title} {day_text(item['date'])}, {where}“{action}”"))
    keys = set()
    for order, item in enumerate(details.get("texts") or [], start=len(found)):
        if not isinstance(item, dict) or not item.get("date") or not isinstance(item.get("type"), str) or item["type"] in FILED_TYPES:
            continue  # the filing, or a version whose type can't say it came later
        identity = item.get("doc_id") or f"{item['date']}|{item['type']}|{item.get('url', '')}"
        key = "text/" + hashlib.sha256(str(identity).encode()).hexdigest()[:16]
        if key in keys:
            continue  # the same document listed twice
        keys.add(key)
        found.append((item["date"], order, "text", key, f"{shown}: new text version ({item['type']})",
                      f"{title} A new version of the bill text: {item['type']}, {day_text(item['date'])}."))
    return found


def entry_xml(bill_id, day, kind, key, title, summary):
    link = f"{SITE}?bill={bill_id}"
    return (f"  <entry>\n"
            f"    <id>{text(f'{FEED_ID}/{bill_id}/{key}')}</id>\n"
            f"    <title>{text(title)}</title>\n"
            f"    <updated>{stamp(day)}</updated>\n"
            f"    <link rel=\"alternate\" type=\"text/html\" href={quoteattr(link)}/>\n"
            f"    <category term=\"{kind}\"/>\n"
            f"    <summary>{text(summary)} From LegiScan's copy of the official record.</summary>\n"
            f"  </entry>\n")


def build(bills, details_by_id):
    rows = []
    for bill in sorted(bills, key=sort_key):
        details = details_by_id.get(bill.get("bill_id"))
        if details:  # a bill without its detail file yet gets entries once the sync writes it
            rows.extend((day, sort_key(bill), order, bill["bill_id"], kind, key, title, summary)
                        for day, order, kind, key, title, summary in events(bill, details))
    rows.sort(key=lambda row: (row[0], row[1], row[2]))  # day, bill, its order in the record
    rows = rows[::-1][:MAX_ENTRIES]  # newest first
    updated = stamp(rows[0][0]) if rows else "1970-01-01T00:00:00Z"  # no events yet
    head = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<feed xmlns="http://www.w3.org/2005/Atom">\n'
        f"  <id>{FEED_ID}</id>\n"
        "  <title>FiscalLens AR: Arkansas bill activity</title>\n"
        "  <subtitle>New filings, new versions of bill text and other actions in the 2027 Arkansas General Assembly, "
        "from LegiScan's copy of the official record.</subtitle>\n"
        f"  <updated>{updated}</updated>\n"
        f'  <link rel="self" type="application/atom+xml" href="{SITE}data/feed.xml"/>\n'
        f'  <link rel="alternate" type="text/html" href="{SITE}"/>\n'
        "  <author><name>FiscalLens AR</name></author>\n"
        "  <rights>Legislative data from LegiScan, under CC BY 4.0.</rights>\n"
    )
    entries = "".join(entry_xml(bill_id, day, kind, key, title, summary)
                      for day, _, _, bill_id, kind, key, title, summary in rows)
    return head + entries + "</feed>\n"


def load_details(folder, bills):
    found = {}
    for bill in bills:
        bill_id = str(bill.get("bill_id", ""))
        path = folder / f"{bill_id}.json"
        if not BILL_ID.match(bill_id) or not path.exists():
            continue
        details = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(details, dict) and details.get("bill_id") == bill_id and details.get("change_hash") == bill.get("change_hash"):
            found[bill_id] = details
    return found


def main(data_dir=DATA_DIR):
    bills = json.loads((data_dir / "bills.json").read_text(encoding="utf-8"))
    feed = build(bills, load_details(data_dir / "details", bills))
    target = data_dir / "feed.xml"
    temporary = target.with_suffix(".xml.tmp")
    temporary.write_text(feed, encoding="utf-8", newline="\n")
    temporary.replace(target)  # feed readers never get a half-written file
    print(f"Wrote {target} ({feed.count('<entry>')} entries).")


if __name__ == "__main__":
    main()
