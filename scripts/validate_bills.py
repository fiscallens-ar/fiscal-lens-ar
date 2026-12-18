#!/usr/bin/env python3
"""Check data/bills.json before it is committed or deployed.

    python scripts/validate_bills.py [data/bills.json] [--previous OLD.json] [--meta data/meta.json]

Exit code 0 means the file is safe to publish. Exit code 1 means it is not,
and each problem is printed on its own line. Warnings are printed but do not
fail the check.

--previous is the last published version. Any bill that was in it but is
missing now counts as an error. Bills don't disappear from a legislative
session, so a shorter list means the sync went wrong. Publishing it would
silently delete bills from the site.

--meta checks data/meta.json, the record of the last successful sync, which
the site shows as "Bill data checked ...".

The sync workflow runs this before every bot commit. If it fails, nothing is
committed, the site keeps the last good data, and GitHub emails a failure
notice. Standard library only.
"""
import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

BILL_ID = re.compile(r"^[A-Z]{2,4}[0-9]{1,5}$")  # HB1008, SB10, HJR1001, ...
ALLOWED_URL_HOSTS = {"arkleg.state.ar.us", "www.arkleg.state.ar.us", "legiscan.com"}
# Keep in step with STATUS_MAP and CATEGORIES in scripts/fetch_bills.py.
KNOWN_STATUSES = {"Introduced", "Engrossed", "Enrolled", "Passed", "Vetoed", "Failed"}
UNCONFIRMED_STATUS = "Unconfirmed"  # LegiScan sent a missing or unfamiliar status code
KNOWN_CATEGORIES = {"Taxes & Economy", "Education", "Healthcare", "Tech & Energy", "Business & Law"}
UNCATEGORIZED = "Uncategorized"  # only while a summary is pending
REQUIRED_TEXT_FIELDS = ("bill_id", "title", "status", "category")
OPTIONAL_TEXT_FIELDS = (
    "what_it_does", "supporters_argue", "critics_argue", "fiscal_note", "change_hash",
    "status_raw", "summary_status", "stale_since", "last_action", "last_action_chamber",
)
SUMMARY_STATUSES = {"pending"}
ACTION_CHAMBERS = {"House", "Senate"}  # last_action_chamber, from the bill's LegiScan history
ACTION_MAX_LENGTH = 300  # keep in step with scripts/fetch_bills.py


def is_iso_date(value):
    try:
        datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    return len(value) == 10


def is_allowed_url(value):
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname in ALLOWED_URL_HOSTS


def is_iso_datetime(value):
    """'2026-12-17T06:17:43Z' style UTC timestamps."""
    if not isinstance(value, str) or not value.endswith("Z"):
        return False
    try:
        datetime.datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return False
    return True


def validate(bills, previous=None):
    """Return (errors, warnings), two lists of readable messages. Does no I/O."""
    errors, warnings = [], []
    if not isinstance(bills, list):
        return [f"top level must be a JSON array, not {type(bills).__name__}"], warnings
    if not bills:
        errors.append("the bill list is empty; refusing to publish it")

    seen_ids = set()
    for index, bill in enumerate(bills):
        if not isinstance(bill, dict):
            errors.append(f"record {index}: must be a JSON object")
            continue
        bill_id = bill.get("bill_id")
        where = bill_id if isinstance(bill_id, str) and bill_id else f"record {index}"

        for field in REQUIRED_TEXT_FIELDS:
            value = bill.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{where}: '{field}' must be a non-empty string")
        for field in OPTIONAL_TEXT_FIELDS:
            if bill.get(field) is not None and not isinstance(bill[field], str):
                errors.append(f"{where}: '{field}' must be a string")

        if isinstance(bill_id, str) and bill_id:
            if not BILL_ID.match(bill_id):
                errors.append(f"{where}: bill_id {bill_id!r} does not look like 'HB1008'")
            if bill_id in seen_ids:
                errors.append(f"{where}: duplicate bill_id")
            seen_ids.add(bill_id)

        sponsors = bill.get("sponsors", [])
        if not isinstance(sponsors, list) or not all(isinstance(name, str) for name in sponsors):
            errors.append(f"{where}: 'sponsors' must be a list of names")

        date = bill.get("last_action_date")
        if date not in (None, "") and not is_iso_date(date):
            errors.append(f"{where}: last_action_date {date!r} is not a YYYY-MM-DD date")
        action = bill.get("last_action")
        if isinstance(action, str) and len(action) > ACTION_MAX_LENGTH:
            errors.append(f"{where}: last_action is longer than {ACTION_MAX_LENGTH} characters")
        chamber = bill.get("last_action_chamber")
        if chamber is not None and chamber not in ACTION_CHAMBERS:
            errors.append(f"{where}: last_action_chamber {chamber!r} must be 'House' or 'Senate'")
        elif chamber is not None and not action:
            errors.append(f"{where}: last_action_chamber is set but last_action is missing")

        url = bill.get("official_url")
        if not is_allowed_url(url):
            errors.append(
                f"{where}: official_url {url!r} must be an https link to "
                "arkleg.state.ar.us or legiscan.com"
            )

        # Unusual but harmless values: report them, but don't block the update.
        # Blocking here would leave the whole site stale over one odd label.
        status = bill.get("status")
        if status == UNCONFIRMED_STATUS:
            warnings.append(f"{where}: status unconfirmed (LegiScan sent {bill.get('status_raw') or 'nothing'!r})")
        elif isinstance(status, str) and status and status not in KNOWN_STATUSES:
            warnings.append(f"{where}: unfamiliar status {status!r}")
        category = bill.get("category")
        if isinstance(category, str) and category and category not in KNOWN_CATEGORIES | {UNCATEGORIZED}:
            warnings.append(f"{where}: unfamiliar category {category!r}")
        summary_status = bill.get("summary_status")
        if summary_status is not None and summary_status not in SUMMARY_STATUSES:
            errors.append(f"{where}: summary_status {summary_status!r} must be 'pending' or absent")
        if summary_status == "pending":
            warnings.append(f"{where}: summary pending (it will be retried on the next sync)")
        elif not str(bill.get("what_it_does") or "").strip():
            warnings.append(f"{where}: has no summary yet")
        if bill.get("stale_since") is not None and not is_iso_datetime(bill.get("stale_since")):
            errors.append(f"{where}: stale_since {bill.get('stale_since')!r} is not a UTC timestamp")
        elif bill.get("stale_since"):
            warnings.append(f"{where}: could not be refreshed since {bill['stale_since']}")

    if previous is not None:
        if not isinstance(previous, list):
            warnings.append("previous version is not a list; skipped the missing-bill check")
        else:
            previous_ids = {
                item.get("bill_id") for item in previous if isinstance(item, dict) and item.get("bill_id")
            }
            missing = sorted(previous_ids - seen_ids)
            if missing:
                shown = ", ".join(missing[:20]) + (" ..." if len(missing) > 20 else "")
                errors.append(
                    f"{len(missing)} bill(s) in the last published version are missing now: {shown}"
                )
    return errors, warnings


def validate_meta(meta, bills=None):
    """Return (errors, warnings) for data/meta.json. Does no I/O."""
    errors, warnings = [], []
    if not isinstance(meta, dict):
        return ["meta.json must be a JSON object"], warnings
    for field in ("last_checked", "last_changed"):
        if not is_iso_datetime(meta.get(field)):
            errors.append(f"meta.json: '{field}' must be a UTC timestamp like 2026-12-17T06:17:43Z")
    if is_iso_datetime(meta.get("last_checked")) and is_iso_datetime(meta.get("last_changed")) \
            and meta["last_changed"] > meta["last_checked"]:
        errors.append("meta.json: last_changed is later than last_checked")
    cadence = meta.get("cadence_hours")
    if not isinstance(cadence, (int, float)) or isinstance(cadence, bool) or cadence <= 0:
        errors.append("meta.json: 'cadence_hours' must be a positive number")
    count = meta.get("bill_count")
    if isinstance(bills, list) and count != len(bills):
        errors.append(f"meta.json: bill_count {count!r} does not match the {len(bills)} bills in the data file")
    return errors, warnings


def load_json(path):
    try:
        # utf-8-sig also accepts a byte-order mark (Notepad and PowerShell add one),
        # which browsers ignore when they load the file.
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SystemExit(f"error: {path} does not exist")
    except json.JSONDecodeError as exc:
        print(f"error: {path} is not valid JSON ({exc})")
        raise SystemExit(1)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate bills.json before publishing.")
    parser.add_argument("path", nargs="?", default="data/bills.json")
    parser.add_argument("--previous", help="last published bills.json, to catch lost bills")
    parser.add_argument("--meta", help="data/meta.json, the record of the last successful sync")
    args = parser.parse_args(argv)

    bills = load_json(args.path)
    previous = load_json(args.previous) if args.previous else None
    errors, warnings = validate(bills, previous)
    if args.meta:
        meta_errors, meta_warnings = validate_meta(load_json(args.meta), bills)
        errors += meta_errors
        warnings += meta_warnings

    # In GitHub Actions, these prefixes show up as annotations on the run page.
    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"
    for message in warnings:
        print(f"::warning::{message}" if in_actions else f"warning: {message}")
    for message in errors:
        print(f"::error::{message}" if in_actions else f"error: {message}")

    count = len(bills) if isinstance(bills, list) else 0
    if errors:
        print(f"FAILED: {len(errors)} error(s) in {args.path}; it must not be published.")
        return 1
    print(f"OK: {count} bills in {args.path} ({len(warnings)} warning(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
