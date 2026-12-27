#!/usr/bin/env python3
"""Sync data/bills.json, data/meta.json and data/details/ from LegiScan, with AI summaries.

    LEGISCAN_API_KEY=... LLM_API_KEY=... python scripts/fetch_bills.py

How this protects the site and the LegiScan quota
--------------------------------------------------
* Readers never call LegiScan. The site only reads the static files this script
  writes, so a news link that sends 50,000 visitors costs LegiScan nothing.
* LegiScan is asked about a bill only when its change_hash moved (or, once, to
  add its details file), and at most MAX_DETAIL_CALLS bills per run (default
  150). Anything over the budget keeps its old record and old hash, so the next
  run picks it up. Four runs a day stay far below LegiScan's free monthly allowance.
* One failed bill never sinks the batch: it keeps its last good record, marked
  with `stale_since` and `stale_reason`, and is retried next run. So does a
  bill whose getBill answer is about another bill, session or revision, or
  links to another session: it is refused before any summary or file is
  written (roadmap A09). Repeated HTTP 429 (rate limited) stops further detail
  calls for this run instead of hammering the API.
* Every record a run couldn't refresh says so (roadmap A10): a changed bill
  left for the next run (budget or rate limit) and a bill LegiScan stops
  listing are marked like a failed one. `stale_since` is when it first missed
  a refresh, never reset by later misses. A bill the master list confirms
  unchanged is not stale, and neither is a pending summary. New bills not
  fetched yet are counted in meta.json's `never_fetched`.
* Nothing is written unless the session and its master list look right. An
  empty or malformed master list leaves the published files untouched, and so
  do an ambiguous session match and a master list for another session or with
  a bill number or LegiScan ID listed twice.
* data/meta.json records `last_checked` after every successful run, including
  runs where no bill changed. A failed run never advances it.

AI summaries
------------
The model is asked only for a category, a two-sentence summary and possible
arguments. It is no longer asked for a fiscal note: it was never given fiscal
data, so "No fiscal note filed" was a guess (roadmap D01). A failed summary is
published as `summary_status: "pending"` with empty text instead of canned
filler, and is retried on the next run even if the bill did not change (A04).

A summary is written again only when what the model would be given changes.
Each record keeps `summary_input_hash`, a fingerprint of the exact prompt and
model. When a bill moves (a referral, a vote) but its title and description
are the same, the earlier summary is kept and no AI call is made. If the run's
summary budget is used up, the bill's facts are still published, with the
summary marked pending and retried next run without another LegiScan request.

A summary written with an earlier prompt or another model, or too old to say,
is rewritten with what is left of the run's summary budget, after changed
bills; the rest wait for the next run, still showing their earlier summary
(roadmap A06). `--dry-run` lists the summaries the next run would write, with
an estimate of their input tokens, from the master list alone: no getBill, no
model call, nothing written.

With FETCH_BILL_TEXT=1, which the workflow sets, the model also reads the
bill's whole latest text (roadmap A03). scripts/bill_text.py checks that the
document is the version named and reads every page, keeping added and removed
wording apart, or refuses. A refused text is never sent in part: that summary
is written from the title and description and labeled so. Each text costs one
LegiScan request, counted in MAX_DETAIL_CALLS. The record notes which reader
refused it (`summary_reader`). When bill_text.READER_REVISION rises, the text
is tried again; while it still can't be read, the summary is kept and no model
call is made.

    LEGISCAN_API_KEY=... python scripts/fetch_bills.py --dry-run

Bill details (data/details/<BILL>.json)
---------------------------------------
LegiScan's getBill answer already holds each bill's full action history,
committee referrals, text versions, amendments, roll-call totals and filed
documents. Each text version keeps LegiScan's document ID and fingerprint, and
the file names the latest one, or null when the versions can't be put in order;
then the summary is held until they can (roadmap A02). They are kept in one small file per bill, which the site loads only
when someone opens that bill, so data/bills.json stays small as the session
grows. Each file carries the bill's change_hash: the site shows it only when
it matches the list, so an old list never sits beside newer details.
data/bills.json gets the short facts the list needs: the committee the bill is
waiting in (`committee`) and its sponsors with LegiScan's IDs and roles
(`sponsor_refs`). A bill published before these files existed gets its file
from whatever is left of the run's LegiScan budget, after changed bills, with
no AI call (roadmaps C03, G01, H02).
"""
import hashlib
import html
import json
import os
import random
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlunparse

import requests

import bill_text

LEGISCAN_API_URL = "https://api.legiscan.com/"
GEMINI_API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-3.5-flash-lite:generateContent"
)
DATA_PATH = Path("./data/bills.json")
META_PATH = Path("./data/meta.json")
DETAILS_DIR = Path("./data/details")
DETAIL_VERSION = 3  # raise it when a detail file gains fields: older files are then fetched again (3: omitted, row ids)

SESSION_YEAR = 2027
ARKANSAS_STATE_ID = 4  # LegiScan numbers states alphabetically: AL 1, AK 2, AZ 3, AR 4
CADENCE_HOURS = 6  # keep in step with the cron line in .github/workflows/update_bills.yml

CATEGORIES = {
    "Taxes & Economy",
    "Business",
    "Crime & Safety",
    "Government",
    "Education",
    "Healthcare",
    "Tech & Energy",
}
UNCATEGORIZED = "Uncategorized"  # only while a summary is pending

# LegiScan's six bill statuses. Anything else (0, a missing value, a code added
# later) is published as "Unconfirmed" with the raw value kept, never silently
# turned into "Introduced" (roadmap C04).
STATUS_MAP = {
    1: "Introduced",
    2: "Engrossed",
    3: "Enrolled",
    4: "Passed",
    5: "Vetoed",
    6: "Failed",
}
UNCONFIRMED_STATUS = "Unconfirmed"

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
SUMMARY_KEYS = ("what_it_does", "supporters_argue", "critics_argue")
# How a summary was made (roadmap A05): its input, the text version read, the model, the prompt and the day.
PROVENANCE_KEYS = ("summary_basis", "summary_text_id", "summary_reader", "summary_model", "summary_prompt", "summary_generated")
DEFAULT_MAX_DETAIL_CALLS = 150
DEFAULT_MAX_SUMMARY_CALLS = 150


class LegiScanError(RuntimeError):
    """A LegiScan request failed. The message never contains the API key."""

    def __init__(self, message, *, rate_limited=False):
        super().__init__(message)
        self.rate_limited = rate_limited


class SessionError(RuntimeError):
    """The 2027 regular session could not be identified safely."""


def required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def env_int(name, default):
    try:
        return max(0, int(os.environ.get(name, default)))
    except ValueError:
        return default


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def backoff_seconds(attempt):
    """2s, 4s, 8s ... capped at 30s, plus up to 1s of jitter so retries don't align."""
    return min(30, 2 ** attempt) + random.uniform(0, 1)


def legiscan(op, key, attempts=3, **params):
    """Calls one LegiScan operation, retrying timeouts, 429 and 5xx responses.

    Errors are re-raised as LegiScanError with a message that leaves out the
    request URL: requests puts the full URL, API key included, in its messages.
    """
    for attempt in range(1, attempts + 1):
        problem, rate_limited = None, False
        try:
            response = requests.get(
                LEGISCAN_API_URL,
                params={"key": key, "op": op, **params},
                timeout=30,
            )
            if response.status_code in RETRYABLE_STATUS_CODES:
                problem, rate_limited = f"HTTP {response.status_code}", response.status_code == 429
            elif response.status_code >= 400:
                raise LegiScanError(f"LegiScan {op} failed with HTTP {response.status_code}")
            else:
                payload = response.json()
        except LegiScanError:
            raise
        except requests.RequestException as exc:
            problem = type(exc).__name__
        except ValueError:
            problem = "a response that is not JSON"

        if problem is None:
            if not isinstance(payload, dict):
                raise LegiScanError(f"LegiScan {op} returned an unexpected response")
            if payload.get("status") == "ERROR":
                alert = payload.get("alert") or {}
                message = alert.get("message") if isinstance(alert, dict) else str(alert)
                raise LegiScanError(f"LegiScan {op} error: {message or 'unknown'}")
            return payload

        if attempt == attempts:
            raise LegiScanError(
                f"LegiScan {op} failed after {attempts} attempts ({problem})",
                rate_limited=rate_limited,
            )
        wait_s = backoff_seconds(attempt)
        print(f"LegiScan {op}: {problem}; retrying in {wait_s:.0f}s ({attempt}/{attempts})", file=sys.stderr)
        time.sleep(wait_s)
    raise AssertionError("unreachable")


def get_json_field(payload, field):
    value = payload.get(field) if isinstance(payload, dict) else None
    return value if isinstance(value, dict) else {}


def select_regular_session(sessions, year=SESSION_YEAR):
    """Returns the one Arkansas regular session that starts in `year`, or None.

    A special or extraordinary session is never chosen, even when LegiScan lists
    it first. More than one regular candidate raises SessionError, so the run
    stops and the published snapshot stays as it was (roadmap A01).
    """
    candidates = []
    for session in sessions:
        if not isinstance(session, dict):
            continue
        if str(session.get("year_start") or "") != str(year):
            continue
        state_id = session.get("state_id")
        if state_id not in (None, ARKANSAS_STATE_ID, str(ARKANSAS_STATE_ID)):
            continue
        name = f"{session.get('session_name') or ''} {session.get('session_title') or ''}".lower()
        try:
            special = int(session.get("special") or 0)
        except (TypeError, ValueError):
            special = 1  # unreadable flag: don't guess that it is the regular session
        if special or "special" in name or "extraordinary" in name or "fiscal" in name:
            continue
        candidates.append(session)

    if not candidates:
        return None
    if len(candidates) > 1:
        names = ", ".join(str(s.get("session_name") or s.get("session_id")) for s in candidates)
        raise SessionError(f"more than one {year} regular session matched ({names}); not guessing")
    return candidates[0]


def map_status(raw_status):
    """(published status, raw value kept for maintainers or None).

    Only a whole code counts: 4.9 isn't "Passed", and true isn't 1 (roadmap C09).
    """
    text = raw_status.strip() if isinstance(raw_status, str) else ""
    code = raw_status if type(raw_status) is int else int(text) if re.fullmatch(r"[0-9]{1,2}", text) else None
    if code in STATUS_MAP:
        return STATUS_MAP[code], None
    return UNCONFIRMED_STATUS, "missing" if raw_status in (None, "") else str(raw_status)


ACTION_MAX_LENGTH = 300  # keep in step with scripts/validate_bills.py
ACTION_CHAMBERS = {"H": "House", "S": "Senate"}


def clean_action(value):
    """The official wording of an action, tidied for display (roadmap C01).

    Entities are decoded and runs of spaces collapsed; nothing is reworded. The
    site adds its own plain-English line beside it and always keeps this text.
    """
    return " ".join(html.unescape(str(value or "")).split())[:ACTION_MAX_LENGTH]


def action_chamber(bill, last_action, last_action_date):
    """'House' or 'Senate' where the latest action happened, or None if unsure.

    Taken only from a history entry with the same date and the same wording as
    the master list's latest action, so it always describes that action.
    """
    if not last_action:
        return None
    history = bill.get("history") if isinstance(bill.get("history"), list) else []
    for event in reversed(history):
        if not isinstance(event, dict):
            continue
        if str(event.get("date") or "")[:10] == last_action_date and clean_action(event.get("action")) == last_action:
            return ACTION_CHAMBERS.get(str(event.get("chamber") or "").strip().upper())
    return None


def with_latest_action(record, last_action):
    """A kept record with the master list's latest action added (it fills in older records).

    The chamber stays only while the wording is unchanged, since it described that wording.
    """
    if not last_action or record.get("last_action") == last_action:
        return record
    record = dict(record)
    record["last_action"] = last_action
    record.pop("last_action_chamber", None)
    return record


# --- Bill details (roadmaps C03, G01, H02) ---------------------------------
# Everything below reads LegiScan's getBill answer defensively: a field can be
# missing, an empty list where an object was expected ("committee": []), or a
# date of "0000-00-00". Anything unreadable is left out, never guessed.
SAFE_BILL_ID = re.compile(r"^[A-Z]{2,4}[0-9]{1,5}$")  # keep in step with BILL_ID in validate_bills.py
OFFICIAL_LINK_HOSTS = {"arkleg.state.ar.us", "www.arkleg.state.ar.us", "legiscan.com"}  # and ALLOWED_URL_HOSTS
NAME_MAX_LENGTH = 160
URL_MAX_LENGTH = 500
SPONSOR_TYPES = {0: "sponsor", 1: "primary", 2: "cosponsor", 3: "joint"}  # LegiScan's sponsor_type_id
DETAIL_LIMITS = {"history": 400, "referrals": 60, "texts": 60, "amendments": 120, "votes": 120, "supplements": 60}
ROW_IDS = {"amendments": "amendment_id", "votes": "roll_call_id", "supplements": "supplement_id"}  # LegiScan's own (C11)


def clean_text(value, limit=NAME_MAX_LENGTH):
    """Entities decoded, spaces collapsed, cut to `limit` characters. Never reworded."""
    return " ".join(html.unescape(str(value or "")).split())[:limit]


def iso_day(value):
    """'2027-01-12' from a LegiScan date, or None for a missing or impossible one ('0000-00-00')."""
    text = str(value or "")[:10]
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return None
    return text


def chamber_of(value):
    return ACTION_CHAMBERS.get(str(value or "").strip().upper())


def whole_number(value):
    """A non-negative whole number, or None. A fraction is None, never rounded down (roadmap H09)."""
    if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def flag(value):
    """LegiScan's documented 0/1 flag (passed, adopted) as False or True. Anything else, such as
    null, true, 2, "yes" or 0.5, is unknown: None, never a guess either way (roadmap H09)."""
    if type(value) is int or isinstance(value, str):
        return {"0": False, "1": True}.get(str(value).strip())
    return None


def official_link(entry):
    """An https link to the legislature (preferred) or to LegiScan, or None.

    LegiScan gives each document both: `state_link` (the legislature's own copy)
    and `url` (its page). Any other host, scheme or a malformed address is dropped.
    """
    for key in ("state_link", "url"):
        raw = str(entry.get(key) or "").strip()
        if not raw or len(raw) > URL_MAX_LENGTH:
            continue
        try:
            parsed = urlparse(raw)
            host = (parsed.hostname or "").lower()
        except ValueError:
            continue
        if parsed.scheme in ("http", "https") and host in OFFICIAL_LINK_HOSTS:
            # Both hosts serve https; the address is rebuilt without any user name or port.
            return urlunparse(parsed._replace(scheme="https", netloc=host))
    return None


def listed(bill, field):
    value = bill.get(field)
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def history_entries(bill):
    """Every readable action, oldest first. Same-day actions keep LegiScan's order (the sort is stable)."""
    entries = []
    for event in listed(bill, "history"):
        date, action = iso_day(event.get("date")), clean_action(event.get("action"))
        if not date or not action:
            continue
        entry = {"date": date, "action": action}
        chamber = chamber_of(event.get("chamber"))
        if chamber:
            entry["chamber"] = chamber
        entries.append(entry)
    entries.sort(key=lambda entry: entry["date"])
    return entries


def committee_entry(raw):
    """{id, name, chamber} for one LegiScan committee object, or None without a name."""
    if not isinstance(raw, dict):
        return None
    name = clean_text(raw.get("name"))
    if not name:
        return None
    entry = {}
    committee_id = whole_number(raw.get("committee_id"))
    if committee_id:
        entry["id"] = committee_id
    entry["name"] = name
    chamber = chamber_of(raw.get("chamber"))
    if chamber:
        entry["chamber"] = chamber
    return entry


def referral_entries(bill):
    """Every committee the bill was sent to, oldest first (old referrals stay after a re-referral)."""
    entries = []
    for item in listed(bill, "referrals"):
        entry = committee_entry(item)
        if not entry:
            continue
        date = iso_day(item.get("date"))
        entries.append({"date": date, **entry} if date else entry)
    entries.sort(key=lambda entry: entry.get("date", ""))
    return entries


def current_committee(bill):
    """The committee LegiScan says the bill is waiting in, None if it says none, or {id} if unnamed.

    `pending_committee_id` decides when LegiScan sends it: 0 means the bill isn't
    in a committee now (never referred, or reported out). Its name comes from
    `committee` or, after a re-referral, from the matching referral. A committee
    that can't be named is kept as {"id": ...} so the site can say so.
    """
    named = committee_entry(bill.get("committee"))
    if "pending_committee_id" not in bill:
        return named
    pending_id = whole_number(bill.get("pending_committee_id"))
    if not pending_id:
        return None
    for candidate in ([named] if named else []) + referral_entries(bill)[::-1]:
        if candidate.get("id") == pending_id:
            return {key: candidate[key] for key in ("id", "name", "chamber") if key in candidate}
    return {"id": pending_id}


def sponsor_entries(bill):
    """Sponsors in LegiScan's order, each with its stable LegiScan ID and role when given (roadmap H02)."""
    entries = []
    for sponsor in listed(bill, "sponsors"):
        name = clean_text(sponsor.get("name"), 120)
        if not name:
            continue
        entry = {}
        people_id = whole_number(sponsor.get("people_id"))
        if people_id:
            entry["id"] = people_id
        entry["name"] = name
        entry["type"] = SPONSOR_TYPES.get(whole_number(sponsor.get("sponsor_type_id")), "sponsor")
        party = clean_text(sponsor.get("party"), 3)
        if party:
            entry["party"] = party
        district = clean_text(sponsor.get("district"), 12)
        if district:
            entry["district"] = district
        if whole_number(sponsor.get("committee_sponsor")):
            entry["committee"] = True
        entries.append(entry)
    return entries


def document_entries(bill, field, label_keys):
    """Text versions, amendments or filed documents: date, labels, chamber, adoption, link.

    Every one, untrimmed: the latest text is chosen from all of them, and a
    details file keeps the newest DETAIL_LIMITS of each (roadmap A12).
    """
    entries = []
    for item in listed(bill, field):
        entry = {}
        date = iso_day(item.get("date"))
        if date:
            entry["date"] = date
        for key in label_keys:
            text = clean_text(item.get(key), 200)
            if text:
                entry[key] = text
        chamber = chamber_of(item.get("chamber"))
        if chamber:
            entry["chamber"] = chamber
        if flag(item.get("adopted")) is not None:  # unknown stays absent, never "not adopted"
            entry["adopted"] = flag(item.get("adopted"))
        link = official_link(item)
        if link:
            entry["url"] = link
        if field == "texts":
            # Which document this version is, and a fingerprint of its file (roadmap A02).
            doc_id = whole_number(item.get("doc_id"))
            if doc_id:
                entry["doc_id"] = doc_id
            text_hash = str(item.get("text_hash") or "").lower()
            if re.fullmatch(r"[0-9a-f]{32}", text_hash):
                entry["text_hash"] = text_hash
        elif whole_number(item.get(ROW_IDS.get(field))):
            entry["id"] = whole_number(item.get(ROW_IDS[field]))
        # An unlabeled text version stays, shown as unlabeled: it may be the newest (A12).
        if any(key in entry for key in label_keys) or (field == "texts" and entry.keys() & {"date", "doc_id", "url"}):
            entries.append(entry)
    entries.sort(key=lambda entry: (entry.get("date", ""), entry.get("doc_id", 0)))
    return entries


def latest_text(texts):
    """The newest text version, or None when the record can't prove which it is (roadmap A02, A12).

    Read from every version listed, labeled or not, never by list position, so
    the same versions in any order give the same answer. Only a later issue date
    puts one version after another: LegiScan doesn't promise that its document
    IDs run in order, so two different versions on the newest day are a tie.
    So is an undated version, or one ID on two different documents. Identical
    duplicates count once.
    """
    if not texts or any("date" not in text for text in texts):
        return None
    unique = []
    for text in texts:
        if text not in unique:
            unique.append(text)
    ids = [text["doc_id"] for text in unique if "doc_id" in text]
    if len(ids) != len(set(ids)):
        return None
    newest = max(text["date"] for text in unique)
    candidates = [text for text in unique if text["date"] == newest]
    return candidates[0] if len(candidates) == 1 else None


def hold_for_text_versions(record, previous, texts):
    """Holds the summary while the text versions can't be put in order (roadmap A02).

    The earlier summary stays, marked pending, and the AI isn't asked again until
    the record says which version is the latest. Returns whether it held.
    """
    if not texts or latest_text(texts) is not None:
        return False
    apply_summary(record, None, previous)
    record["summary_hold"] = "text_versions"
    return True


def vote_entries(bill):
    """Roll calls as LegiScan reports them: what the vote was on, the totals and its result.

    Each keeps its own description and result. Nothing here turns a passed
    amendment vote into a claim that the bill passed (roadmap H04), and nothing
    works a result out from the counts: counts that don't add up are kept as
    reported for the validator to flag (roadmap H09).
    """
    entries = []
    for vote in listed(bill, "votes"):
        date, description = iso_day(vote.get("date")), clean_text(vote.get("desc"), 200)
        if not date or not description:
            continue
        entry = {"date": date, "description": description}
        chamber = chamber_of(vote.get("chamber"))
        if chamber:
            entry["chamber"] = chamber
        for source, key in (("yea", "yea"), ("nay", "nay"), ("nv", "not_voting"), ("absent", "absent"), ("total", "total")):
            count = whole_number(vote.get(source))
            if count is not None:
                entry[key] = count
        if flag(vote.get("passed")) is not None:
            entry["passed"] = flag(vote.get("passed"))
        link = official_link(vote)
        if link:
            entry["url"] = link
        if whole_number(vote.get("roll_call_id")):
            entry["id"] = whole_number(vote.get("roll_call_id"))
        entries.append(entry)
    entries.sort(key=lambda entry: entry["date"])
    return entries


def omissions(bill, rows):
    """{list: {"older": n, "unreadable": n}}: what a detail file leaves out of LegiScan's record (roadmap C11).

    "older" rows fall past DETAIL_LIMITS, which keeps the newest; "unreadable" ones came without what the page
    needs, such as an action's date. Empty when nothing is left out. A file from before this field (version 2
    and older) says nothing either way, so the page promises nothing for it.
    """
    omitted = {}
    for field, entries in rows.items():
        sent = bill.get(field)
        counts = {"older": len(entries) - DETAIL_LIMITS[field], "unreadable": (len(sent) if isinstance(sent, list) else 0) - len(entries)}
        counts = {reason: count for reason, count in counts.items() if count > 0}
        if counts:
            omitted[field] = counts
    return omitted


def bill_details(bill_id, bill, change_hash, fetched):
    """The contents of data/details/<bill_id>.json: each list's newest DETAIL_LIMITS rows, and what that leaves out."""
    rows = {
        "history": history_entries(bill),
        "referrals": referral_entries(bill),
        "texts": document_entries(bill, "texts", ("type",)),
        "amendments": document_entries(bill, "amendments", ("title", "description")),
        "votes": vote_entries(bill),
        "supplements": document_entries(bill, "supplements", ("type", "title")),
    }
    kept = {field: entries[-DETAIL_LIMITS[field]:] for field, entries in rows.items()}
    return {
        "version": DETAIL_VERSION,
        "bill_id": bill_id,
        "change_hash": change_hash,
        "fetched": fetched,
        "history": kept["history"],
        "referrals": kept["referrals"],
        "texts": kept["texts"],
        "latest_text": latest_text(rows["texts"]),  # from every version, not only the ones kept (A12)
        "amendments": kept["amendments"],
        "votes": kept["votes"],
        "supplements": kept["supplements"],
        "omitted": omissions(bill, rows),
    }


def detail_path(bill_id):
    return DETAILS_DIR / f"{bill_id}.json"


def write_details(bill_id, details):
    """Writes a bill's detail file if its contents changed. Returns whether it wrote."""
    if not SAFE_BILL_ID.match(str(bill_id)):
        return False
    path = detail_path(bill_id)
    text = json.dumps(details, indent=2) + "\n"
    try:
        if path.read_text(encoding="utf-8") == text:
            return False
    except (FileNotFoundError, OSError, UnicodeDecodeError):
        pass
    atomic_write_text(path, text)
    return True


def needs_details(record):
    """True for a record whose detail file is missing, out of date or about another version of the bill."""
    bill_id = str(record.get("bill_id") or "")
    if not SAFE_BILL_ID.match(bill_id):
        return False
    if "sponsor_refs" not in record or "committee" not in record:
        return True
    try:
        details = json.loads(detail_path(bill_id).read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, ValueError):
        return True
    return not isinstance(details, dict) or details.get("version") != DETAIL_VERSION \
        or details.get("change_hash") != record.get("change_hash")


def read_bill_text(legiscan_key, latest, provider_bill_id, bill_id):
    """The whole text of the latest version, or "" when it can't be read in full (roadmap A03).

    The summary is then written from the title and description, and says so. A
    failed request raises LegiScanError instead, so the caller can try again later.
    """
    if not latest or not latest.get("doc_id"):
        return ""
    document = get_json_field(legiscan("getBillText", legiscan_key, id=latest["doc_id"]), "text")
    try:
        return bill_text.read_document(document, latest, provider_bill_id)
    except Exception as exc:  # one unreadable document never stops the batch
        reason = exc if isinstance(exc, bill_text.IncompleteText) else type(exc).__name__
        print(f"Warning: {bill_id} is summarized from its title and description; its text can't be read in full ({reason})",
              file=sys.stderr)
        return ""


def stored_latest_text(record):
    """The latest text version named in the bill's details file, while that file is about this version of the bill."""
    if not SAFE_BILL_ID.match(str(record.get("bill_id") or "")):
        return None
    try:
        details = json.loads(detail_path(record["bill_id"]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(details, dict) or details.get("change_hash") != record.get("change_hash"):
        return None
    latest = details.get("latest_text")
    return latest if isinstance(latest, dict) else None


def _build_summary_prompt(bill_id, clean_title, clean_description, bill_text_excerpt):
    source = ("Bill text, the whole latest version. [added]...[/added] marks wording the bill would add to the law and "
              f"[deleted]...[/deleted] wording it would remove:\n{bill_text_excerpt}") if bill_text_excerpt else \
        "Bill text: not available. Work from the title and description alone, and don't guess at details they leave out."
    return f"""You explain Arkansas bills to residents who have never read one. Be accurate and nonpartisan.
Use only the information below. Use single quotes (') instead of double quotes (") inside text fields so JSON stays valid.

Bill number: {bill_id}
Official title: {clean_title}
Official description: {clean_description}
{source}

Return strict JSON with exactly these keys:
- category: the one topic that fits best.
  Taxes & Economy: taxes, tax breaks, state funds and the budget, wages, the wider economy.
  Business: businesses, licenses, insurance, farming, alcohol, workplace rules.
  Crime & Safety: crimes and penalties, courts, police, prisons, guns, public safety.
  Government: elections and voting, state agencies and officials, public property, the state constitution.
  Education: schools, colleges, students, teachers.
  Healthcare: health care, Medicaid, health insurance coverage, public health.
  Tech & Energy: technology, data, utilities, energy, the environment.
- what_it_does: exactly 2 short sentences in plain words. The first, under 20 words, starts with 'Would' and says what would change in practice and for whom, without repeating the official title. The second gives the most useful specific detail, such as who is affected, an amount or a start date.
- supporters_argue: 1-2 neutral sentences on likely or stated arguments for it.
- critics_argue: 1-2 neutral sentences on likely or stated objections.

Rules:
- State a date, amount or rate only as the bill writes it. Never estimate costs or savings, and don't say whether a fiscal impact statement exists.
- An emergency clause alone doesn't say when a bill takes effect. Give a start date only if the bill states one.
- Don't mention what you weren't given: no 'the excerpt', 'the text provided' or 'not detailed'.
- No legal citations, abbreviations or jargon.
- If arguments for or against aren't stated, describe the general tradeoffs neutrally; don't attribute claims to named groups."""


SUMMARY_MODEL = GEMINI_API_URL.rsplit("/", 1)[1].split(":", 1)[0]  # "gemini-3.5-flash-lite"
PROMPT_REVISION = hashlib.sha256(_build_summary_prompt("", "", "", "").encode("utf-8")).hexdigest()[:8]  # changes with the wording


def summary_provenance(excerpt, text_id, now):
    """The provenance fields for a summary written now: from the text excerpt if there was one, else the title and description."""
    made = {"summary_basis": "bill_text" if excerpt else "title_description", "summary_model": SUMMARY_MODEL,
            "summary_prompt": PROMPT_REVISION, "summary_generated": str(now)[:10]}
    if excerpt and text_id:
        made["summary_text_id"] = text_id
    elif text_id:
        made["summary_reader"] = bill_text.READER_REVISION  # this reader refused that text; a newer one tries again
    return made


def summary_input_hash(bill_id, clean_title, clean_description, bill_text_excerpt=""):
    """A fingerprint of exactly what the model would be sent: the prompt and the model.

    The same fingerprint means the same question, so the earlier answer is kept
    instead of paying for it again. A new title, description, text excerpt,
    prompt wording or model gives a new fingerprint and a new summary.
    """
    prompt = _build_summary_prompt(bill_id, clean_title, clean_description, bill_text_excerpt)
    return hashlib.sha256(f"{GEMINI_API_URL}\n{prompt}".encode("utf-8")).hexdigest()[:16]


def reusable_summary(previous, input_hash):
    """The earlier summary fields if they were written from the same input, else None."""
    if not previous or previous.get("summary_input_hash") != input_hash or previous.get("summary_status") == "pending":
        return None
    if not all(str(previous.get(key) or "").strip() for key in SUMMARY_KEYS):
        return None
    return {key: previous[key] for key in (*SUMMARY_KEYS, "category", *PROVENANCE_KEYS) if key in previous}


def outdated_summary(record, include_text=False):
    """Why a published summary should be written again, or "" when it is current.

    That is one not written with this prompt and model, including older ones
    that don't say, or, while bill text is being read, one written from the
    title because an earlier reader refused the text. A full-text summary is
    rewritten only while bill text is being read.
    """
    if record.get("summary_status") == "pending" or (record.get("summary_basis") == "bill_text" and not include_text):
        return ""
    if (record.get("summary_prompt"), record.get("summary_model")) != (PROMPT_REVISION, SUMMARY_MODEL):
        return "written with an earlier prompt or model"
    if include_text and record.get("summary_basis") == "title_description" \
            and record.get("summary_reader", 1) != bill_text.READER_REVISION:  # records from before the field: reader 1
        return "its text may be readable now"
    return ""


def _call_gemini_with_retry(prompt, llm_key, bill_id, max_attempts=4):
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "required": ["category", *SUMMARY_KEYS],
                "properties": {
                    "category": {"type": "STRING", "enum": sorted(CATEGORIES)},
                    "what_it_does": {"type": "STRING"},
                    "supporters_argue": {"type": "STRING"},
                    "critics_argue": {"type": "STRING"},
                },
            },
        },
    }
    headers = {
        "x-goog-api-key": llm_key,
        "Content-Type": "application/json",
    }

    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.post(GEMINI_API_URL, headers=headers, json=body, timeout=45)
            if response.status_code in RETRYABLE_STATUS_CODES and attempt < max_attempts:
                wait_s = backoff_seconds(attempt)
                print(
                    f"Retryable HTTP {response.status_code} for {bill_id} "
                    f"(attempt {attempt}/{max_attempts}); sleeping {wait_s:.0f}s...",
                    file=sys.stderr,
                )
                time.sleep(wait_s)
                continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            if attempt == max_attempts:
                raise
            wait_s = backoff_seconds(attempt)
            print(f"Request error for {bill_id} ({type(exc).__name__}); sleeping {wait_s:.0f}s...", file=sys.stderr)
            time.sleep(wait_s)

    raise RuntimeError("Exhausted Gemini retries")


def _extract_summary_dict(payload):
    if not isinstance(payload, dict):
        raise ValueError("Invalid Gemini payload")
    candidates = payload.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    raw_text = str((parts[0].get("text") if parts else "") or "").strip()

    if raw_text.startswith("```"):
        lines = raw_text.splitlines()[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw_text = "\n".join(lines).strip()

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        start, end = raw_text.find("{"), raw_text.rfind("}")
        if start == -1 or end <= start:
            raise
        repaired = (
            raw_text[start : end + 1]
            .replace("“", "'")
            .replace("”", "'")
            .replace("‘", "'")
            .replace("’", "'")
        )
        parsed = json.loads(repaired)

    if not isinstance(parsed, dict):
        raise ValueError("Summary JSON is not an object")
    return parsed


DOLLARS = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)(?:\s*(thousand|million|billion)\b)?", re.IGNORECASE)
DOLLAR_SCALE = {"thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9}


def dollar_amounts(text):
    """The dollar figures written in numerals in `text`, as numbers, so "$2 million" and "$2,000,000" agree."""
    return {Decimal(number.replace(",", "")) * DOLLAR_SCALE.get(scale.lower(), 1) for number, scale in DOLLARS.findall(text)}


def unsupported_amount(summary, sources):
    """The first summary field giving a dollar figure that the model's sources don't (roadmap A14), or None.

    shortcut: only figures written in numerals are compared ("two million dollars" isn't); add worded
    amounts if a summary is ever caught stating one the bill doesn't.
    """
    known = dollar_amounts(sources)
    return next((key for key in SUMMARY_KEYS if dollar_amounts(summary[key]) - known), None)


def make_llm_summary(clean_title, clean_description, bill_id, llm_key, bill_text_excerpt=""):
    """Returns {category, what_it_does, supporters_argue, critics_argue}, or None.

    None means "no trustworthy summary this run": the caller publishes a pending
    record instead of invented filler.
    """
    from validate_bills import SUMMARY_MAX_LENGTH, unsupported_timing_field

    prompt = _build_summary_prompt(bill_id, clean_title, clean_description, bill_text_excerpt)
    try:
        summary = _extract_summary_dict(_call_gemini_with_retry(prompt, llm_key, bill_id))
    except Exception as exc:
        print(f"Warning: no summary for {bill_id} this run ({type(exc).__name__}); marked pending", file=sys.stderr)
        return None

    result = {}
    for key in SUMMARY_KEYS:
        value = summary.get(key)
        if not isinstance(value, str) or not value.strip():
            print(f"Warning: summary for {bill_id} had no {key}; marked pending", file=sys.stderr)
            return None
        if len(value.strip()) > SUMMARY_MAX_LENGTH:
            print(f"Warning: summary for {bill_id} had a {key} over {SUMMARY_MAX_LENGTH} characters; marked pending", file=sys.stderr)
            return None
        result[key] = value.strip()
    category = summary.get("category")
    if category is not None and not isinstance(category, str):  # CATEGORIES is a set: a list would stop the whole run (A14)
        print(f"Warning: summary for {bill_id} had a category that isn't text; marked pending", file=sys.stderr)
        return None
    invented = unsupported_amount(result, f"{clean_title}\n{clean_description}\n{bill_text_excerpt}")
    if invented:
        print(f"Warning: {bill_id} {invented} gave a dollar figure its sources don't. Discarding summary.", file=sys.stderr)
        return None
    # Only the bill's own text can support a start date, so the check covers title-only summaries (B09).
    timing = None if bill_text_excerpt else unsupported_timing_field(result)
    if timing:
        print(f"Warning: {bill_id} {timing} made an unsupported immediate-start claim. Discarding summary.", file=sys.stderr)
        return None
    result["category"] = category if category in CATEGORIES else UNCATEGORIZED
    return result


def official_url(bill):
    """The legislature's page for the bill: LegiScan's state_link when it is a usable https
    address there (an http one is upgraded), otherwise the page built from the bill number."""
    state_link = official_link({"state_link": bill.get("state_link")})
    if state_link:
        return state_link
    bill_id = str(bill.get("bill_number") or bill.get("number") or "").lower()
    chamber = "Senate" if bill_id.startswith("s") else "House"
    return (
        f"https://arkleg.state.ar.us/Bills/Detail?id={bill_id}&chamber={chamber}"
        f"&ddBienniumSession={SESSION_YEAR}%2F{SESSION_YEAR}R"
    )


def matching_bill(payload, metadata, session_id):
    """getBill's bill when it is the master list entry's bill, in this session and revision (roadmap A09).

    Anything else raises LegiScanError, so the caller keeps its last good record
    and nothing from the answer reaches a summary or a file.
    """
    bill = get_json_field(payload, "bill")
    number = str(metadata.get("number") or "")
    period = f"{SESSION_YEAR}/{SESSION_YEAR}R"
    # shortcut: only the legislature's link format (?id=...&ddBienniumSession=...) is read; check a legiscan.com path too if state_link ever holds one.
    link = parse_qs(urlparse(str(bill.get("state_link") or "")).query)
    for part, wrong in (
        ("LegiScan ID", str(bill.get("bill_id")) != str(metadata.get("bill_id"))),
        ("bill number", bill.get("bill_number") != number),
        ("session", str(bill.get("session_id")) != str(session_id)),
        ("revision", bill.get("change_hash") != metadata.get("change_hash")),
        ("state link", link.get("id", [number])[0].upper() != number.upper()
         or link.get("ddBienniumSession", [period])[0] != period),
    ):
        if wrong:
            raise LegiScanError(f"getBill answered with another {part} than the master list")
    return bill


ACT_NOTICE = re.compile(r"\b([A-Z]{1,4})\s*0*(\d{1,5}) is now act (\d{1,4})\b", re.IGNORECASE)  # "Notification that HB1001 is now Act 12"


def act_number(bill_id, bill):
    """The act number from the history's "is now Act N" notices that name this measure (roadmap C08, C09), or None.

    The whole measure must match: HB1 isn't HB10. A notice naming another
    measure stays only in the raw history, and notices that disagree name no
    act, since the order of the history proves nothing.
    """
    want = re.fullmatch(r"([A-Z]+)(\d+)", str(bill_id))
    numbers = {int(act) for entry in listed(bill, "history")
               for kind, number, act in ACT_NOTICE.findall(str(entry.get("action") or ""))
               if want and (kind.upper(), int(number)) == (want.group(1), int(want.group(2))) and int(act) > 0}
    return numbers.pop() if len(numbers) == 1 else None


def build_record(bill_id, bill, metadata, previous, change_hash, last_action, last_action_date):
    """The bills.json record for one bill from LegiScan's getBill answer, before its summary.

    `committee` is always present in a record built here: the committee's
    {id, name, chamber}, {id} when LegiScan doesn't name it, or None when the
    bill isn't waiting in a committee. A record without the key predates this.
    """
    raw_status = bill.get("status") if bill.get("status") is not None else metadata.get("status")
    status_name, status_raw = map_status(raw_status)
    sponsors = sponsor_entries(bill)
    record = {
        "bill_id": bill_id,
        "title": html.unescape(str(bill.get("title") or metadata.get("title") or bill_id)),
        "status": status_name,
        "sponsors": [sponsor["name"] for sponsor in sponsors],
        "last_action_date": last_action_date,
        "official_url": official_url({**bill, "number": bill_id}),
        "calculator_id": previous.get("calculator_id") if previous else None,
        "change_hash": change_hash,
    }
    if last_action:
        record["last_action"] = last_action
        chamber = action_chamber(bill, last_action, last_action_date)
        if chamber:
            record["last_action_chamber"] = chamber
    if status_raw is not None:
        record["status_raw"] = status_raw
    record["committee"] = current_committee(bill)
    record["sponsor_refs"] = sponsors
    act = act_number(bill_id, bill)
    if act:
        record["act_number"] = act
    return record


def apply_summary(record, summary, previous):
    """Fills the summary fields of `record` from a fresh summary, or marks it pending.

    Pending keeps an earlier real summary (the reader is told an update is due)
    but never invents one. The category of a pending bill stays what it was, or
    "Uncategorized", instead of a default topic that filters would trust.
    """
    for key in PROVENANCE_KEYS:  # never left over from another summary
        record.pop(key, None)
    if summary:
        record.update(summary)
        record.pop("summary_status", None)
        return record
    earlier = previous if previous and str(previous.get("what_it_does") or "").strip() else None
    for key in SUMMARY_KEYS:
        record[key] = earlier.get(key, "") if earlier else ""
    for key in PROVENANCE_KEYS:  # the summary still shown keeps its own provenance
        if earlier and key in earlier:
            record[key] = earlier[key]
    record["category"] = (previous or {}).get("category") or UNCATEGORIZED
    if record["category"] not in CATEGORIES:
        record["category"] = UNCATEGORIZED
    record["summary_status"] = "pending"
    return record


def kept_stale(record, reason, now):
    """The last good record, kept, marked with when it first missed a refresh and why (roadmaps L01, A10).

    reason is the latest one: failed, rate_limited, deferred (over the run's budget) or absent (not on
    the master list). The first time is kept across runs, so a record's age is never reset by a miss.
    """
    return {**record, "stale_since": record.get("stale_since") or now, "stale_reason": reason}


def migrate_record(record):
    """Upgrades a record written by an older version of this script.

    fiscal_note was always written by the model without fiscal data, so every
    stored value (mostly "No fiscal note filed") is dropped. The site already
    shows a missing note as "not checked yet" (roadmap D01).
    """
    record = dict(record)
    record.pop("fiscal_note", None)
    return record


def serialize(bills):
    return json.dumps(sorted(bills, key=lambda item: item["bill_id"]), indent=2) + "\n"


def atomic_write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, newline="\n") as temp:
        temp.write(text)
        temp_path = temp.name
    os.replace(temp_path, path)


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default


def plan_summaries(entries, existing_by_id, *, max_detail_calls, max_summary_calls, include_text=False):
    """The summaries the next run would write, in its order, read from the master list alone (roadmap A06).

    The master list repeats getBill's title and description, so no getBill, no
    model call and nothing written. With FETCH_BILL_TEXT a changed bill's text
    can't be compared this way, so it counts only if its title or description did.
    """
    due, later, fetches = [], [], 0
    for metadata in entries:
        bill_id = metadata["number"]
        previous = existing_by_id.get(bill_id)
        description = html.unescape(str(metadata.get("description") or ""))
        if previous and previous.get("change_hash") == metadata.get("change_hash") \
                and previous.get("last_action_date") == (metadata.get("last_action_date") or "")[:10]:
            title = previous.get("title") or bill_id
            if previous.get("summary_status") == "pending" and not previous.get("summary_hold"):
                due.append((bill_id, "its summary is pending", title, description))
            elif reason := outdated_summary(previous, include_text):
                later.append((bill_id, reason, title, description))
            continue
        fetches += 1
        title = html.unescape(str(metadata.get("title") or bill_id))
        if fetches > max_detail_calls or reusable_summary(previous, summary_input_hash(bill_id, title, description)):
            continue  # deferred to a later run, or its summary is kept
        due.append((bill_id, "new bill" if not previous
                    else "its summary is pending" if previous.get("summary_status") == "pending"
                    else "no fingerprint of its earlier summary" if not previous.get("summary_input_hash")
                    else outdated_summary(previous, include_text) or "new title or description", title, description))
    queue = due + later  # refreshes get only what changed bills leave of the budget
    batch, waiting = queue[:max_summary_calls], queue[max_summary_calls:]
    tokens = sum(-(-len(_build_summary_prompt(bill_id, title, description, "")) // 4) for bill_id, _, title, description in batch)
    for bill_id, reason, *_ in queue:
        print(f"  {bill_id}: {reason}")
    print(f"Dry run: {len(queue)} summaries due. The next run would write {len(batch)} (MAX_SUMMARY_CALLS is "
          f"{max_summary_calls}), about {tokens:,} input tokens at 4 characters a token, and leave {len(waiting)} "
          f"for later runs. No getBill, no model call, nothing written.")
    if include_text:
        print("FETCH_BILL_TEXT is on: each summary also sends the bill's whole text, which this estimate leaves out.")
    return {"written": False, "reason": "dry-run", "due": [item[0] for item in queue],
            "batch": [item[0] for item in batch], "waiting": [item[0] for item in waiting], "tokens": tokens}


def sync(legiscan_key, llm_key, *, include_text=False, max_detail_calls=DEFAULT_MAX_DETAIL_CALLS,
         max_summary_calls=DEFAULT_MAX_SUMMARY_CALLS, now=None, pause_seconds=4, dry_run=False):
    """One sync run. Returns a dict describing what happened (used by the tests)."""
    now = now or utc_now()
    existing = read_json(DATA_PATH, [])
    existing_by_id = {bill["bill_id"]: migrate_record(bill) for bill in existing if isinstance(bill, dict) and bill.get("bill_id")}
    previous_meta = read_json(META_PATH, {})

    sessions_payload = legiscan("getSessionList", legiscan_key, state="AR")
    raw_sessions = sessions_payload.get("sessions") or []
    sessions = list(raw_sessions.values()) if isinstance(raw_sessions, dict) else list(raw_sessions)
    session = select_regular_session(sessions)
    if not session:
        print(f"The {SESSION_YEAR} Arkansas regular session is not in LegiScan yet; keeping the published files.")
        return {"written": False, "reason": "no-session"}

    master = legiscan("getMasterList", legiscan_key, id=session.get("session_id"))
    master_list = master.get("masterlist")
    if not isinstance(master_list, dict):
        raise LegiScanError("LegiScan did not return a master list; keeping the published files")
    # The manual's example list has no session entry; when there is one it must name this session (A09).
    listed_session = master_list.get("session", {"session_id": session.get("session_id")})
    if not isinstance(listed_session, dict) or str(listed_session.get("session_id")) != str(session.get("session_id")):
        raise LegiScanError("LegiScan's master list is not for the selected session; keeping the published files")
    entries = [m for key, m in master_list.items() if key != "session" and isinstance(m, dict) and m.get("number")]
    if not entries:
        print("LegiScan returned an empty master list; keeping the published files.")
        return {"written": False, "reason": "empty-master"}
    for field in ("number", "bill_id"):  # one bad entry makes the whole list untrustworthy (A09)
        values = [str(m.get(field)) for m in entries]
        if len(set(values)) < len(values):
            raise LegiScanError(f"LegiScan's master list repeats a bill {field}; keeping the published files")
    if dry_run:
        return plan_summaries(entries, existing_by_id, max_detail_calls=max_detail_calls,
                              max_summary_calls=max_summary_calls, include_text=include_text)

    updated, deferred, failed, summary_waiting = [], [], [], []
    backfill = []  # (position in `updated`, master list entry): unchanged bills still without details
    refresh = []  # the same, for unchanged bills whose summary came from an earlier prompt or model
    detail_calls = summary_calls = reused = backfilled = details_written = refreshed = 0
    rate_limited = False

    def summarize(record, previous, title, description, excerpt="", text_id=None):
        """Keeps the earlier summary if its input is unchanged; otherwise asks the model, budget allowing."""
        nonlocal summary_calls, reused
        input_hash = summary_input_hash(record["bill_id"], title, description, excerpt)
        summary = reusable_summary(previous, input_hash)
        if summary:
            reused += 1
        elif summary_calls < max_summary_calls:
            summary_calls += 1
            summary = make_llm_summary(title, description, record["bill_id"], llm_key, excerpt)
            if summary:
                summary = {**summary, **summary_provenance(excerpt, text_id, now)}
        else:
            summary_waiting.append(record["bill_id"])  # published as pending, retried next run
        record = apply_summary(record, summary, previous)
        if summary:
            record["summary_input_hash"] = input_hash
        return record

    def save_details(bill_id, bill, change_hash):
        nonlocal details_written
        if write_details(bill_id, bill_details(bill_id, bill, change_hash, now)):
            details_written += 1

    for metadata in entries:
        bill_id = metadata.get("number")
        change_hash = metadata.get("change_hash")
        last_action_date = (metadata.get("last_action_date") or "")[:10]
        last_action = clean_action(metadata.get("last_action"))
        previous = existing_by_id.get(bill_id)
        unchanged = bool(previous) and previous.get("change_hash") == change_hash \
            and previous.get("last_action_date") == last_action_date
        if unchanged:
            # Same bill, same date: the master list's wording fills in records
            # written before last_action was kept. Costs no extra request. The
            # master list confirms the record, so it is no longer stale (A10).
            previous = {key: value for key, value in with_latest_action(previous, last_action).items()
                        if key not in ("stale_since", "stale_reason")}
            if previous.get("summary_status") == "pending" and not previous.get("summary_hold") and not needs_details(previous):
                # The bill didn't change but its summary failed last time: retry the
                # summary alone. This costs no LegiScan request. A held summary
                # waits for the bill to change instead, and one about to be
                # backfilled waits for that backfill, which may hold it (A11).
                description = html.unescape(str(metadata.get("description") or ""))
                previous = summarize(dict(previous), previous, previous.get("title") or bill_id, description)
            updated.append(previous)
            if outdated_summary(previous, include_text):
                refresh.append((len(updated) - 1, metadata))
            if needs_details(previous):
                backfill.append((len(updated) - 1, metadata))
            continue

        if rate_limited or detail_calls >= max_detail_calls:
            # Over budget (or LegiScan asked us to slow down): keep the old record
            # and its old change_hash, so the next run tries again.
            if previous:
                updated.append(kept_stale(previous, "rate_limited" if rate_limited else "deferred", now))
            deferred.append(bill_id)
            continue

        if detail_calls or summary_calls:
            time.sleep(pause_seconds)
        detail_calls += 1
        try:
            bill = matching_bill(legiscan("getBill", legiscan_key, id=metadata.get("bill_id")), metadata, session.get("session_id"))
        except LegiScanError as exc:
            failed.append(bill_id)
            rate_limited = rate_limited or exc.rate_limited
            print(f"Warning: kept the last good record for {bill_id} ({exc})", file=sys.stderr)
            if previous:
                updated.append(kept_stale(previous, "rate_limited" if exc.rate_limited else "failed", now))
            continue

        record = build_record(bill_id, bill, metadata, previous, change_hash, last_action, last_action_date)
        description = html.unescape(str(bill.get("description") or metadata.get("description") or ""))
        texts = document_entries(bill, "texts", ("type",))
        if not hold_for_text_versions(record, previous, texts):
            latest, excerpt = latest_text(texts), ""
            if include_text and latest and not rate_limited and detail_calls < max_detail_calls:
                detail_calls += 1
                try:
                    excerpt = read_bill_text(legiscan_key, latest, metadata.get("bill_id"), bill_id)
                except LegiScanError as exc:
                    rate_limited = rate_limited or exc.rate_limited
                    print(f"Warning: {bill_id} is summarized from its title and description this run ({exc})", file=sys.stderr)
            record = summarize(record, previous, record["title"], description, excerpt, (latest or {}).get("doc_id"))
        updated.append(record)
        save_details(bill_id, bill, change_hash)

    # Bills published before detail files existed get theirs from what is left of
    # this run's LegiScan budget, changed bills having gone first. Their facts are
    # refreshed from the same answer and their summaries kept: no AI call.
    for position, metadata in backfill:
        if rate_limited or detail_calls >= max_detail_calls:
            break  # the rest wait for the next run
        current = updated[position]
        bill_id = current["bill_id"]
        if detail_calls or summary_calls:
            time.sleep(pause_seconds)
        detail_calls += 1
        try:
            bill = matching_bill(legiscan("getBill", legiscan_key, id=metadata.get("bill_id")), metadata, session.get("session_id"))
        except LegiScanError as exc:
            rate_limited = rate_limited or exc.rate_limited
            print(f"Warning: couldn't fetch the details of {bill_id} this run ({exc})", file=sys.stderr)
            continue
        record = build_record(
            bill_id, bill, metadata, current, current.get("change_hash"),
            clean_action(metadata.get("last_action")) or current.get("last_action") or "",
            current.get("last_action_date") or "",
        )
        for key in (*SUMMARY_KEYS, "category", "summary_status", "summary_input_hash", *PROVENANCE_KEYS):
            if key in current:
                record[key] = current[key]
        hold_for_text_versions(record, current, document_entries(bill, "texts", ("type",)))
        updated[position] = record
        save_details(bill_id, bill, record["change_hash"])
        backfilled += 1

    # Pending summaries of the bills queued for backfill are retried only now, on
    # the record the backfill left, so a summary it held costs no call (A11).
    for position, metadata in backfill:
        current = updated[position]
        if current.get("summary_status") == "pending" and not current.get("summary_hold"):
            description = html.unescape(str(metadata.get("description") or ""))
            updated[position] = summarize(dict(current), current, current.get("title") or current["bill_id"], description)

    # Summaries from an earlier prompt or model are rewritten with what is left of
    # the summary budget. One that fails or doesn't fit keeps its earlier summary,
    # not marked pending, since the bill didn't change; the next run tries again.
    for position, metadata in refresh:
        if summary_calls >= max_summary_calls:
            break
        current = updated[position]
        if not outdated_summary(current, include_text):
            continue  # held or settled since it was queued, by its backfill (A11)
        title = current.get("title") or current["bill_id"]
        description = html.unescape(str(metadata.get("description") or ""))
        latest = stored_latest_text(current) if include_text else None
        if latest and (rate_limited or detail_calls >= max_detail_calls):
            continue  # rewritten from its text by a later run, not from its title now
        if detail_calls or summary_calls:
            time.sleep(pause_seconds)
        excerpt = ""
        if latest:
            detail_calls += 1
            try:
                excerpt = read_bill_text(legiscan_key, latest, metadata.get("bill_id"), current["bill_id"])
            except LegiScanError as exc:
                rate_limited = rate_limited or exc.rate_limited
                print(f"Warning: kept the earlier summary of {current['bill_id']} until its text can be fetched ({exc})",
                      file=sys.stderr)
                continue
        if not excerpt and (current.get("summary_prompt"), current.get("summary_model")) == (PROMPT_REVISION, SUMMARY_MODEL):
            # Queued only for a newer reader, and the text still can't be read: the model would get the same question.
            updated[position] = {**current, "summary_reader": bill_text.READER_REVISION}
            continue
        summary_calls += 1
        summary = make_llm_summary(title, description, current["bill_id"], llm_key, excerpt)
        if summary:
            text_id = (latest or {}).get("doc_id")
            record = apply_summary(dict(current), {**summary, **summary_provenance(excerpt, text_id, now)}, current)
            record["summary_input_hash"] = summary_input_hash(current["bill_id"], title, description, excerpt)
            updated[position] = record
            refreshed += 1

    # Bills LegiScan no longer lists stay published; the validator would refuse
    # to drop them anyway, and a short master list is more likely an upstream hiccup.
    known = {b["bill_id"] for b in updated}
    absent = [kept_stale(bill, "absent", now) for bill_id, bill in existing_by_id.items() if bill_id not in known]
    updated.extend(absent)
    never_fetched = sorted(bill_id for bill_id in set(deferred) | set(failed) if bill_id not in existing_by_id)

    text = serialize(updated)
    old_text = DATA_PATH.read_text(encoding="utf-8") if DATA_PATH.exists() else None
    changed = text != old_text
    if changed:
        atomic_write_text(DATA_PATH, text)

    waiting = sorted(set(deferred) | set(summary_waiting))
    details_missing = sum(1 for b in updated if needs_details(b))
    meta = {
        "last_checked": now,
        "last_changed": now if changed or details_written else previous_meta.get("last_changed", now),
        "cadence_hours": CADENCE_HOURS,
        "bill_count": len(updated),
        "pending_summaries": sum(1 for b in updated if b.get("summary_status") == "pending"),
        "stale_records": sum(1 for b in updated if b.get("stale_since")),
        "never_fetched": len(never_fetched),
        "deferred_to_next_run": len(waiting),
        "details_missing": details_missing,
        "session": {
            "id": session.get("session_id"),
            "name": session.get("session_name") or session.get("session_title") or "",
            "year": SESSION_YEAR,
            "prefile": bool(session.get("prefile")),
            "sine_die": bool(session.get("sine_die")),
        },
    }
    atomic_write_text(META_PATH, json.dumps(meta, indent=2) + "\n")

    print(
        f"Checked {len(entries)} Arkansas bills: {detail_calls} fetched from LegiScan "
        f"({backfilled} only to add their details), {summary_calls} summarized"
        f"{f' ({refreshed} of them rewritten for a new prompt or model)' if refreshed else ''}, "
        f"{reused} summaries kept because their input didn't change, "
        f"{len(failed)} kept from the last good run, {len(deferred)} deferred to the next run"
        f"{f', {len(never_fetched)} new bills not fetched yet' if never_fetched else ''}"
        f"{f', {len(absent)} no longer listed by LegiScan' if absent else ''}"
        f"{f', {len(summary_waiting)} summaries waiting for the next run' if summary_waiting else ''}"
        f"{f', {details_missing} still without a details file' if details_missing else ''}"
        f"{' (LegiScan rate limit hit)' if rate_limited else ''}. "
        f"{'bills.json updated' if changed else 'No bill changes'}"
        f"{f'; {details_written} details files written' if details_written else ''}."
    )
    return {"written": True, "changed": changed, "failed": failed, "deferred": deferred,
            "detail_calls": detail_calls, "summary_calls": summary_calls, "rate_limited": rate_limited,
            "reused": reused, "backfilled": backfilled, "summary_waiting": summary_waiting, "refreshed": refreshed,
            "details_written": details_written, "details_missing": details_missing,
            "absent": [bill["bill_id"] for bill in absent], "never_fetched": never_fetched}


def main():
    dry_run = "--dry-run" in sys.argv[1:]
    sync(
        required_env("LEGISCAN_API_KEY"),
        None if dry_run else required_env("LLM_API_KEY"),
        include_text=os.environ.get("FETCH_BILL_TEXT", "").lower() in {"1", "true", "yes"},
        max_detail_calls=env_int("MAX_DETAIL_CALLS", DEFAULT_MAX_DETAIL_CALLS),
        max_summary_calls=env_int("MAX_SUMMARY_CALLS", DEFAULT_MAX_SUMMARY_CALLS),
        dry_run=dry_run,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Only the exception type and our own message: never the request URL,
        # which carries the API key.
        print(f"fetch_bills.py failed: {type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(1)
