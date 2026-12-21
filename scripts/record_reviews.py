#!/usr/bin/env python3
"""Records that a person checked bills' AI-written parts against the official bill page (roadmap K06).

    python scripts/record_reviews.py HB1008 SB2      # or --all; --date 2026-12-21 (default: today)

Writes data/reviews.json: for each bill, the day and a fingerprint of its topic,
summary and possible arguments as they read now. The site says "checked by a
person" only while a bill still reads exactly that way, so a summary the bot
rewrites loses the mark until someone checks it again. Run it only for bills a
person has actually read.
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
    """FNV-1a over UTF-16 code units in base 36: the same value as fingerprint() in app.js."""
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


def reviewed_fingerprint(bill):
    return fingerprint("\n".join(str(bill.get(field) or "") for field in REVIEWED_FIELDS))


def load(root=ROOT):
    """The recorded reviews by bill ID; none when the file is missing or unreadable."""
    try:
        data = json.loads((root / "data" / "reviews.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    reviews = data.get("summaries") if isinstance(data, dict) else None
    return reviews if isinstance(reviews, dict) else {}


def is_day(value):
    try:
        return date.fromisoformat(str(value)).isoformat() == value
    except ValueError:
        return False


def matching(bill, reviews):
    """The bill's review if it has a valid date and the bill still reads exactly as reviewed, else None."""
    review = reviews.get(bill.get("bill_id"))
    if isinstance(review, dict) and is_day(review.get("date")) and review.get("fingerprint") \
            and review.get("fingerprint") == reviewed_fingerprint(bill):
        return review
    return None


def main(argv, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bills", nargs="*", help="bill IDs, such as HB1008")
    parser.add_argument("--all", action="store_true", help="every bill that has a summary")
    parser.add_argument("--date", default=date.today().isoformat(), type=lambda value: date.fromisoformat(value).isoformat())
    args = parser.parse_args(argv)
    by_id = {bill["bill_id"]: bill for bill in json.loads((root / "data" / "bills.json").read_text(encoding="utf-8"))
             if isinstance(bill, dict) and bill.get("bill_id")}
    wanted = [bill_id for bill_id, bill in by_id.items() if str(bill.get("what_it_does") or "").strip()] if args.all else args.bills
    problems = [bill_id for bill_id in wanted if not str(by_id.get(bill_id, {}).get("what_it_does") or "").strip()]
    if problems or not wanted:
        parser.error(f"no summary to record for: {', '.join(problems)}" if problems else "name bills or pass --all")
    reviews = load(root)
    for bill_id in wanted:
        reviews[bill_id] = {"date": args.date, "fingerprint": reviewed_fingerprint(by_id[bill_id])}
    out = {"version": 1, "summaries": dict(sorted(reviews.items()))}
    (root / "data" / "reviews.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Recorded {len(wanted)} reviews dated {args.date} in data/reviews.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
