#!/usr/bin/env python3
"""Records that a person checked bills' AI-written parts against the official bill page (roadmap K06, K09).

    python scripts/record_reviews.py HB1008 SB2      # or --all; --date 2026-12-21 (default: today)

The person who runs FiscalLens can instead tick bills in the site's editor mode (open it with ?editor=1):
scripts/record_checks.py then records them from a GitHub issue, with no terminal.

Writes data/reviews.json: for each bill, the day and a fingerprint of what the
person checked against. That covers the session, the text version and the input
the summary was written from, the title, and the topic, summary and possible
arguments as they read now. The site says "checked by a person" only while all
of that is unchanged, so a rewritten summary, a new text version or a changed
title loses the mark until someone checks it again. A bill whose summary is
missing, pending or held can't be recorded, nor a day before its summary was
written. It then rebuilds bills/*.html, whose notes say the same. Run it only
for bills a person has actually read.

Checks recorded before 23 December 2026 fingerprint the wording alone. They are
kept as they are and shown as an older check of the wording, never as a current
one. reviews.js applies the same rules on the site, and
tests/fixtures/review_cases.json holds the cases both must agree on.
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(".")
REVIEWED_FIELDS = ("category", "what_it_does", "supporters_argue", "critics_argue")
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def fingerprint(text):
    """FNV-1a over UTF-16 code units in base 36: the same value as fingerprint() in reviews.js."""
    value = str(text or "").strip()
    if not value:
        return ""
    encoded = value.encode("utf-16-le")
    number = 0x811C9DC5
    for i in range(0, len(encoded), 2):
        number = ((number ^ int.from_bytes(encoded[i:i + 2], "little")) * 0x01000193) & 0xFFFFFFFF
    out = ""
    while True:
        number, digit = divmod(number, 36)
        out = DIGITS[digit] + out
        if not number:
            return out


def wording(bill):
    return "\n".join(str(bill.get(field) or "") for field in REVIEWED_FIELDS)


def reviewed_fingerprint(bill):
    """What an older check recorded: the wording alone."""
    return fingerprint(wording(bill))


def evidence(bill, session):
    """Everything a check covers: the session, the text version and input the summary was written from, the title and the wording."""
    text_id = bill.get("summary_text_id")
    return fingerprint("\n".join([str(session), "" if text_id is None else str(text_id), str(bill.get("summary_input_hash") or ""),
                                  str(bill.get("title") or ""), wording(bill)]))


def unchecked_reason(bill, session=None, with_evidence=True):
    """Why a check of this bill can't stand now, or "" when it can."""
    if not str(bill.get("what_it_does") or "").strip():
        return "no summary"
    if bill.get("summary_status") == "pending":
        return "its summary is waiting to be rewritten"
    if bill.get("summary_hold"):
        return "its summary is held until its text versions are clear"
    if with_evidence and not bill.get("summary_input_hash"):
        return "no record of what its summary was written from"
    if with_evidence and session in (None, ""):
        return "no session in data/meta.json"
    return ""


def load(root=ROOT):
    """The recorded reviews by bill ID; none when the file is missing or unreadable."""
    try:
        data = json.loads((root / "data" / "reviews.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    reviews = data.get("summaries") if isinstance(data, dict) else None
    return reviews if isinstance(reviews, dict) else {}


def save(reviews, root=ROOT):
    """Writes data/reviews.json with these reviews by bill ID."""
    out = {"version": 2, "summaries": dict(sorted(reviews.items()))}
    (root / "data" / "reviews.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")


def session_of(root=ROOT):
    """The session ID in data/meta.json, or None."""
    try:
        meta = json.loads((root / "data" / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    session = meta.get("session") if isinstance(meta, dict) else None
    value = session.get("id") if isinstance(session, dict) else None
    return None if value in (None, "") else value


def is_day(value):
    try:
        return date.fromisoformat(str(value)).isoformat() == value
    except ValueError:
        return False


def check_of(bill, review, session):
    """"current" for a check of exactly this, "wording" for an older check of the wording alone that still matches, else None."""
    if not isinstance(review, dict) or not is_day(review.get("date")):
        return None
    if review.get("evidence"):
        return "current" if not unchecked_reason(bill, session) and review["evidence"] == evidence(bill, session) else None
    if review.get("fingerprint") and not unchecked_reason(bill, with_evidence=False):
        return "wording" if review["fingerprint"] == reviewed_fingerprint(bill) else None
    return None


def main(argv, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bills", nargs="*", help="bill IDs, such as HB1008")
    parser.add_argument("--all", action="store_true", help="every bill whose summary can be checked now")
    parser.add_argument("--date", default=date.today().isoformat(), type=lambda value: date.fromisoformat(value).isoformat())
    args = parser.parse_args(argv)
    by_id = {bill["bill_id"]: bill for bill in json.loads((root / "data" / "bills.json").read_text(encoding="utf-8"))
             if isinstance(bill, dict) and bill.get("bill_id")}
    session = session_of(root)

    def reason(bill_id):
        bill = by_id.get(bill_id)
        if bill is None:
            return "not in data/bills.json"
        written = bill.get("summary_generated")
        if is_day(written) and args.date < written:
            return f"its summary was written on {written}, after {args.date}"
        return unchecked_reason(bill, session)

    if args.all:
        wanted = [bill_id for bill_id in by_id if not reason(bill_id)]
        for bill_id in by_id:
            if reason(bill_id) and str(by_id[bill_id].get("what_it_does") or "").strip():
                print(f"Skipped {bill_id}: {reason(bill_id)}.")
    else:
        wanted = args.bills
        problems = [f"{bill_id} ({reason(bill_id)})" for bill_id in wanted if reason(bill_id)]
        if problems:
            parser.error(f"can't record a check for {'; '.join(problems)}")
    if not wanted:
        parser.error("name bills or pass --all" if not args.all else "no bill can be checked now")
    reviews = load(root)
    for bill_id in wanted:
        reviews[bill_id] = {"date": args.date, "evidence": evidence(by_id[bill_id], session)}
    save(reviews, root)
    print(f"Recorded {len(wanted)} reviews dated {args.date} in data/reviews.json.")
    import build_bill_pages  # here, not at the top: it imports this module

    build_bill_pages.main(root)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
