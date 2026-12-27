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

--details checks the folder of per-bill detail files (data/details/HB1008.json:
action history, referrals, text versions, amendments, roll calls, documents).
A missing folder is fine: it only appears once the sync has written one. A
detail file that describes another version of a bill than the list is only a
warning, because the site doesn't show it until the two agree.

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
KNOWN_CATEGORIES = {"Taxes & Economy", "Business", "Crime & Safety", "Government", "Education",
                    "Healthcare", "Tech & Energy"}  # keep in step with CATEGORIES in scripts/fetch_bills.py
UNCATEGORIZED = "Uncategorized"  # only while a summary is pending
REQUIRED_TEXT_FIELDS = ("bill_id", "title", "status", "category")
OPTIONAL_TEXT_FIELDS = (
    "what_it_does", "supporters_argue", "critics_argue", "fiscal_note", "change_hash",
    "status_raw", "summary_status", "stale_since", "stale_reason", "last_action", "last_action_chamber",
    "summary_input_hash",
)
STALE_REASONS = {"failed", "rate_limited", "deferred", "absent"}  # written by scripts/fetch_bills.py (A10)
SUMMARY_STATUSES = {"pending"}
SUMMARY_MAX_LENGTH = 800  # characters in each summary field; scripts/fetch_bills.py refuses longer answers (A14)
ACTION_CHAMBERS = {"House", "Senate"}  # last_action_chamber, from the bill's LegiScan history
ACTION_MAX_LENGTH = 300  # keep in step with scripts/fetch_bills.py
SUMMARY_BASES = {"title_description", "bill_text"}


# An emergency clause can specify a later date (filed SB6, section 3).
# Check generated copy only. The official title and history must stay verbatim.
_EFFECT = r"(?:takes? effect|(?:go(?:es)?|comes?|enters?) into (?:effect|force)|effective(?: date)?|starts?|begins?)"
_AT_ONCE = r"(?:immediately|right away|at once|without delay|(?:up)?on (?:its )?(?:approval|passage|enactment|signing))"
_IMMEDIATE_START = re.compile(
    rf"\b(?:{_EFFECT} {_AT_ONCE}|immediately (?:be |become )?{_EFFECT}"
    rf"|(?:enact|implement)(?:s|ed|ing)?(?: \w+){{0,4}} {_AT_ONCE}"
    r"|immediately (?:enact|implement)(?:s|ed)?|immediate (?:effect|enactment|implementation))\b",
    re.IGNORECASE,
)


def unsupported_timing_field(bill):
    """Find a common immediate-start claim that the summary cannot substantiate (B09)."""
    for field in ("what_it_does", "supporters_argue", "critics_argue", "plain_title", "plain_english_title"):
        value = bill.get(field)
        if isinstance(value, str) and _IMMEDIATE_START.search(re.sub(r"[\s,-]+", " ", value)):
            return field
    return None


def provenance_problems(bill):
    """What is wrong with how a summary says it was made (roadmap A05); every field is optional."""
    problems = []
    basis, text_id = bill.get("summary_basis"), bill.get("summary_text_id")
    if basis is not None and basis not in SUMMARY_BASES:
        problems.append(f"summary_basis {basis!r} must be one of {sorted(SUMMARY_BASES)}")
    if text_id is not None and (isinstance(text_id, bool) or not isinstance(text_id, int) or text_id <= 0 or basis != "bill_text"):
        problems.append("summary_text_id must be a positive whole number, on a summary written from the bill's text")
    reader = bill.get("summary_reader")
    if reader is not None and (isinstance(reader, bool) or not isinstance(reader, int) or reader <= 0 or basis != "title_description"):
        problems.append("summary_reader must be a positive whole number, on a summary written from the title and description")
    model = bill.get("summary_model")
    if model is not None and not (isinstance(model, str) and re.fullmatch(r"[a-z0-9][a-z0-9.\-]{0,63}", model)):
        problems.append(f"summary_model {model!r} is not a model name")
    prompt = bill.get("summary_prompt")
    if prompt is not None and not (isinstance(prompt, str) and re.fullmatch(r"[0-9a-f]{8}", prompt)):
        problems.append(f"summary_prompt {prompt!r} must be 8 lowercase hex characters")
    generated = bill.get("summary_generated")
    if generated is not None and not is_iso_date(generated):
        problems.append(f"summary_generated {generated!r} is not a YYYY-MM-DD date")
    return problems
# Keep these in step with SPONSOR_TYPES, NAME_MAX_LENGTH and DETAIL_VERSION in scripts/fetch_bills.py.
SPONSOR_TYPES = {"primary", "cosponsor", "joint", "sponsor"}
NAME_MAX_LENGTH = 160
DETAIL_VERSIONS = (1, 2, 3)  # older files stay valid until the sync fetches them again
DETAIL_LISTS = ("history", "referrals", "texts", "amendments", "votes", "supplements")
DETAIL_MAX_BYTES = 512 * 1024
VOTE_COUNTS = ("yea", "nay", "not_voting", "absent", "total")
SESSION_YEAR = 2027  # the regular session this site follows: fetch_bills.SESSION_YEAR (a test keeps them equal)
# A check time this far ahead of the checking clock is believed; further ahead, the clock is broken (roadmap L12).
# check_freshness.py uses the same tolerance, and app.js its own CLOCK_SKEW_MS of the same length.
CLOCK_SKEW = datetime.timedelta(minutes=15)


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


def is_count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def tally_over_total(vote):
    """True when a roll call's counts add up to more than its total, so they can't all be right (roadmap H09)."""
    if not isinstance(vote, dict) or not is_count(vote.get("total")):
        return False
    return sum(vote[key] for key in VOTE_COUNTS[:-1] if is_count(vote.get(key))) > vote["total"]


def is_positive_id(value):
    return is_count(value) and value > 0


def is_short_text(value, limit):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= limit


def committee_problems(committee):
    """What is wrong with one committee object ({id, name, chamber}, plus a date in a referral)."""
    if not isinstance(committee, dict):
        return ["must be an object"]
    problems = []
    if "name" in committee and not is_short_text(committee["name"], NAME_MAX_LENGTH):
        problems.append(f"name must be text of at most {NAME_MAX_LENGTH} characters")
    if "id" in committee and not is_positive_id(committee["id"]):
        problems.append("id must be a positive whole number")
    if "name" not in committee and "id" not in committee:
        problems.append("needs a name or an id")
    if committee.get("chamber") is not None and committee["chamber"] not in ACTION_CHAMBERS:
        problems.append(f"chamber {committee['chamber']!r} must be 'House' or 'Senate'")
    return problems


def sponsor_ref_problems(refs, sponsors):
    """What is wrong with sponsor_refs: sponsors with LegiScan's IDs and roles (roadmap H02)."""
    if not isinstance(refs, list):
        return ["sponsor_refs must be a list"]
    problems = []
    for index, ref in enumerate(refs):
        where = f"sponsor_refs[{index}]"
        if not isinstance(ref, dict) or not is_short_text(ref.get("name"), 120):
            problems.append(f"{where} needs a name of at most 120 characters")
            continue
        if "id" in ref and not is_positive_id(ref["id"]):
            problems.append(f"{where}: id must be a positive whole number")
        if ref.get("type") not in SPONSOR_TYPES:
            problems.append(f"{where}: type {ref.get('type')!r} must be one of {', '.join(sorted(SPONSOR_TYPES))}")
        for key, limit in (("party", 3), ("district", 12)):
            if key in ref and not is_short_text(ref[key], limit):
                problems.append(f"{where}: {key} must be text of at most {limit} characters")
        if "committee" in ref and ref["committee"] is not True:
            problems.append(f"{where}: committee must be true when present")
    if not problems and isinstance(sponsors, list) and [ref["name"] for ref in refs] != sponsors:
        problems.append("sponsor_refs names don't match 'sponsors'")
    return problems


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
        if bill.get("sponsor_refs") is not None:
            errors.extend(f"{where}: {problem}" for problem in sponsor_ref_problems(bill["sponsor_refs"], sponsors))
        # The committee the bill is waiting in (roadmap G01): an object, or null for
        # "none now". A record without the key predates it: "not known yet".
        if bill.get("committee") is not None:
            errors.extend(f"{where}: committee {problem}" for problem in committee_problems(bill["committee"]))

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
        errors.extend(f"{where}: {problem}" for problem in provenance_problems(bill))
        errors.extend(f"{where}: {field} is longer than {SUMMARY_MAX_LENGTH} characters"
                      for field in ("what_it_does", "supporters_argue", "critics_argue")
                      if isinstance(bill.get(field), str) and len(bill[field]) > SUMMARY_MAX_LENGTH)
        # Only the bill's own text can support a start date (B09). Summaries too old to record how they were
        # made get a warning: the bot rewrites them, and the data isn't edited by hand.
        timing = None if bill.get("summary_basis") == "bill_text" else unsupported_timing_field(bill)
        if timing:
            (errors if bill.get("summary_prompt") else warnings).append(f"{where}: {timing} makes an unsupported immediate-start claim")
        act = bill.get("act_number")  # roadmap C08, from the history's "is now Act N" notice
        if act is not None and (isinstance(act, bool) or not isinstance(act, int) or not 0 < act < 10000):
            errors.append(f"{where}: act_number {act!r} must be a whole number from 1 to 9999")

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
        hold = bill.get("summary_hold")
        if hold is not None and (hold != "text_versions" or summary_status != "pending"):
            errors.append(f"{where}: summary_hold must be 'text_versions' on a pending summary, or absent")
        if hold:
            warnings.append(f"{where}: summary on hold until LegiScan's text versions can be put in order")
        elif summary_status == "pending":
            warnings.append(f"{where}: summary pending (it will be retried on the next sync)")
        elif not str(bill.get("what_it_does") or "").strip():
            warnings.append(f"{where}: has no summary yet")
        if bill.get("stale_since") is not None and not is_iso_datetime(bill.get("stale_since")):
            errors.append(f"{where}: stale_since {bill.get('stale_since')!r} is not a UTC timestamp")
        elif bill.get("stale_since"):
            reason = f" ({bill['stale_reason']})" if bill.get("stale_reason") else ""
            warnings.append(f"{where}: could not be refreshed since {bill['stale_since']}{reason}")
        if bill.get("stale_reason") is not None and (bill["stale_reason"] not in STALE_REASONS or not bill.get("stale_since")):
            errors.append(f"{where}: stale_reason {bill['stale_reason']!r} must be one of {sorted(STALE_REASONS)}, with stale_since")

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


def validate_meta(meta, bills=None, now=None):
    """Return (errors, warnings) for data/meta.json. Does no I/O: `now`, when given, is the clock to check last_checked against."""
    errors, warnings = [], []
    if not isinstance(meta, dict):
        return ["meta.json must be a JSON object"], warnings
    for field in ("last_checked", "last_changed"):
        if not is_iso_datetime(meta.get(field)):
            errors.append(f"meta.json: '{field}' must be a UTC timestamp like 2026-12-17T06:17:43Z")
    if is_iso_datetime(meta.get("last_checked")) and is_iso_datetime(meta.get("last_changed")) \
            and meta["last_changed"] > meta["last_checked"]:
        errors.append("meta.json: last_changed is later than last_checked")
    if now is not None and is_iso_datetime(meta.get("last_checked")) \
            and datetime.datetime.fromisoformat(meta["last_checked"][:-1] + "+00:00") > now + CLOCK_SKEW:
        errors.append(f"meta.json: last_checked {meta['last_checked']} is in the future, so its clock can't be trusted")
    cadence = meta.get("cadence_hours")
    if not isinstance(cadence, (int, float)) or isinstance(cadence, bool) or cadence <= 0:
        errors.append("meta.json: 'cadence_hours' must be a positive number")
    count = meta.get("bill_count")
    if isinstance(bills, list) and count != len(bills):
        errors.append(f"meta.json: bill_count {count!r} does not match the {len(bills)} bills in the data file")
    stale = meta.get("stale_records")  # the site counts the records themselves, so the two must agree (A10)
    marked = sum(1 for bill in bills if isinstance(bill, dict) and bill.get("stale_since")) if isinstance(bills, list) else stale
    if stale is not None and stale != marked:
        errors.append(f"meta.json: stale_records {stale!r} does not match the {marked} bills marked stale_since")
    pending = meta.get("pending_summaries")  # recomputable from the list too, so the two must agree (L12)
    waiting = sum(1 for bill in bills if isinstance(bill, dict) and bill.get("summary_status") == "pending") if isinstance(bills, list) else pending
    if pending is not None and pending != waiting:
        errors.append(f"meta.json: pending_summaries {pending!r} does not match the {waiting} bills with a pending summary")
    for field in ("never_fetched", "deferred_to_next_run", "details_missing"):
        if meta.get(field) is not None and not is_count(meta[field]):
            errors.append(f"meta.json: {field} {meta[field]!r} must be a whole number of bills")
    session = meta.get("session")
    if not (isinstance(session, dict) and is_positive_id(session.get("id")) and is_short_text(session.get("name"), 200)
            and type(session.get("year")) is int and session["year"] == SESSION_YEAR):
        errors.append(f"meta.json: session must be the {SESSION_YEAR} regular session, with a positive id, a name and year {SESSION_YEAR}")
    elif any(key in session and not isinstance(session[key], bool) for key in ("prefile", "sine_die")):
        errors.append("meta.json: session prefile and sine_die must be true or false")
    return errors, warnings


def detail_entry_problems(field, entry):
    """What is wrong with one entry of a detail file's list (history, votes, texts...)."""
    if not isinstance(entry, dict):
        return ["must be an object"]
    problems = []
    date = entry.get("date")
    if field in ("history", "votes") and not is_iso_date(date):
        problems.append("needs a YYYY-MM-DD date")
    elif field not in ("history", "votes") and date is not None and not is_iso_date(date):
        problems.append(f"date {date!r} is not a YYYY-MM-DD date")
    if field != "referrals" and entry.get("chamber") is not None and entry["chamber"] not in ACTION_CHAMBERS:
        problems.append(f"chamber {entry['chamber']!r} must be 'House' or 'Senate'")
    if "url" in entry and not is_allowed_url(entry["url"]):
        problems.append("url must be an https link to arkleg.state.ar.us or legiscan.com")
    if field in ("amendments", "votes", "supplements") and "id" in entry and not is_positive_id(entry["id"]):
        problems.append("id must be a positive whole number")
    if field == "history":
        if not is_short_text(entry.get("action"), ACTION_MAX_LENGTH):
            problems.append(f"needs an action of at most {ACTION_MAX_LENGTH} characters")
    elif field == "referrals":
        problems.extend(committee_problems(entry))
    elif field == "votes":
        if not is_short_text(entry.get("description"), 200):
            problems.append("needs a description of at most 200 characters")
        problems.extend(f"{key} must be a whole number" for key in VOTE_COUNTS if key in entry and not is_count(entry[key]))
        if "passed" in entry and not isinstance(entry["passed"], bool):
            problems.append("passed must be true or false")
    else:  # texts, amendments, supplements
        labels = [key for key in ("type", "title", "description") if key in entry]
        if field == "texts" and not labels and not entry.keys() & {"date", "doc_id", "url"}:
            problems.append("needs a type, a date, a doc_id or a url")  # an unlabeled version stays visible (A12)
        elif field != "texts" and not labels:
            problems.append("needs a type or a title")
        problems.extend(f"{key} must be text of at most 200 characters" for key in labels if not is_short_text(entry[key], 200))
        if "adopted" in entry and not isinstance(entry["adopted"], bool):
            problems.append("adopted must be true or false")
        if "doc_id" in entry and not (is_count(entry["doc_id"]) and entry["doc_id"] > 0):
            problems.append("doc_id must be a positive whole number")
        if "text_hash" in entry and not (isinstance(entry["text_hash"], str) and re.fullmatch(r"[0-9a-f]{32}", entry["text_hash"])):
            problems.append("text_hash must be 32 lowercase hex digits")
    return problems


def validate_details(details, bills=None):
    """(errors, warnings) for the bill detail files, given as {file name without .json: parsed JSON}."""
    errors, warnings = [], []
    records = None
    if isinstance(bills, list):
        records = {bill.get("bill_id"): bill for bill in bills if isinstance(bill, dict)}
    for name, detail in sorted(details.items()):
        where = f"details/{name}.json"
        if not BILL_ID.match(name):
            errors.append(f"{where}: the file name is not a bill number like HB1008")
            continue
        if not isinstance(detail, dict):
            errors.append(f"{where}: must be a JSON object")
            continue
        if detail.get("bill_id") != name:
            errors.append(f"{where}: bill_id {detail.get('bill_id')!r} doesn't match the file name")
        if detail.get("version") not in DETAIL_VERSIONS:
            warnings.append(f"{where}: version {detail.get('version')!r}; this checker knows versions {DETAIL_VERSIONS}")
        if detail.get("change_hash") is not None and not isinstance(detail["change_hash"], str):
            errors.append(f"{where}: change_hash must be a string")
        if detail.get("fetched") is not None and not is_iso_datetime(detail["fetched"]):
            errors.append(f"{where}: fetched {detail['fetched']!r} is not a UTC timestamp")
        for field in DETAIL_LISTS:
            entries = detail.get(field, [])
            if not isinstance(entries, list):
                errors.append(f"{where}: '{field}' must be a list")
                continue
            for index, entry in enumerate(entries):
                errors.extend(f"{where}: {field}[{index}] {problem}" for problem in detail_entry_problems(field, entry))
                if field == "votes" and tally_over_total(entry):  # LegiScan's numbers, so a warning: the site shows no tally for it
                    warnings.append(f"{where}: votes[{index}] counts add up to more than its total of {entry['total']}")
        # What the file leaves out, by list (roadmap C11): absent in older files, which promise nothing either way.
        omitted = detail.get("omitted", {})
        if not (isinstance(omitted, dict) and all(
                field in DETAIL_LISTS and isinstance(counts, dict) and counts
                and all(reason in ("older", "unreadable") and is_positive_id(count) for reason, count in counts.items())
                for field, counts in omitted.items())):
            errors.append(f"{where}: omitted must give lists such as 'history' counts of older and unreadable rows, "
                          "like {\"history\": {\"older\": 2}}")
        # The newest text version (roadmap A02): one of the listed texts, or null when they can't be put in order.
        latest = detail.get("latest_text")
        if latest is not None and (not isinstance(detail.get("texts"), list) or latest not in detail["texts"]):
            errors.append(f"{where}: latest_text must be one of the listed texts or null")
        if records is not None:
            record = records.get(name)
            if record is None:
                warnings.append(f"{where}: there is no {name} in the data file")
            elif record.get("change_hash") != detail.get("change_hash"):
                warnings.append(f"{where}: describes another version of {name} than the list (change_hash differs); "
                                "the site won't show it until they match")
    return errors, warnings


def load_details(directory):
    """({file name without .json: parsed JSON}, errors) for a folder of detail files. No folder: nothing."""
    folder = Path(directory)
    details, errors = {}, []
    if not folder.is_dir():
        return details, errors
    for path in sorted(folder.glob("*.json")):
        if path.stat().st_size > DETAIL_MAX_BYTES:
            errors.append(f"details/{path.name}: larger than {DETAIL_MAX_BYTES // 1024} KB")
            continue
        try:
            details[path.stem] = json.loads(path.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            errors.append(f"details/{path.name}: not valid JSON ({exc})")
    return details, errors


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
    parser.add_argument("--details", help="data/details, the folder of per-bill detail files")
    args = parser.parse_args(argv)

    bills = load_json(args.path)
    previous = load_json(args.previous) if args.previous else None
    errors, warnings = validate(bills, previous)
    if args.meta:
        meta_errors, meta_warnings = validate_meta(load_json(args.meta), bills, now=datetime.datetime.now(datetime.timezone.utc))
        errors += meta_errors
        warnings += meta_warnings
    detail_count = 0
    if args.details:
        details, load_errors = load_details(args.details)
        detail_errors, detail_warnings = validate_details(details, bills)
        errors += load_errors + detail_errors
        warnings += detail_warnings
        detail_count = len(details)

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
    details_note = f", {detail_count} detail files" if args.details else ""
    print(f"OK: {count} bills in {args.path}{details_note} ({len(warnings)} warning(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
