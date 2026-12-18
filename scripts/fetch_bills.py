#!/usr/bin/env python3
"""Sync data/bills.json (and data/meta.json) from LegiScan, with AI summaries.

    LEGISCAN_API_KEY=... LLM_API_KEY=... python scripts/fetch_bills.py

How this protects the site and the LegiScan quota
--------------------------------------------------
* Readers never call LegiScan. The site only reads the static files this script
  writes, so a news link that sends 50,000 visitors costs LegiScan nothing.
* LegiScan is asked about a bill only when its change_hash moved, and at most
  MAX_DETAIL_CALLS bills per run (default 150). Anything over the budget keeps its
  old record and old hash, so the next run picks it up. Four runs a day stay far
  below LegiScan's free monthly allowance.
* One failed bill never sinks the batch: it keeps its last good record, marked
  with `stale_since`, and is retried next run. Repeated HTTP 429 (rate limited)
  stops further detail calls for this run instead of hammering the API.
* Nothing is written unless the session and its master list look right. An
  empty or malformed master list leaves the published files untouched, and so
  does an ambiguous session match.
* data/meta.json records `last_checked` after every successful run, including
  runs where no bill changed. A failed run never advances it.

AI summaries
------------
The model is asked only for a category, a two-sentence summary and possible
arguments. It is no longer asked for a fiscal note: it was never given fiscal
data, so "No fiscal note filed" was a guess (roadmap D01). A failed summary is
published as `summary_status: "pending"` with empty text instead of canned
filler, and is retried on the next run even if the bill did not change (A04).
"""
import base64
import html
import json
import os
import random
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

LEGISCAN_API_URL = "https://api.legiscan.com/"
GEMINI_API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-3.5-flash-lite:generateContent"
)
DATA_PATH = Path("./data/bills.json")
META_PATH = Path("./data/meta.json")

SESSION_YEAR = 2027
ARKANSAS_STATE_ID = 4  # LegiScan numbers states alphabetically: AL 1, AK 2, AZ 3, AR 4
CADENCE_HOURS = 6  # keep in step with the cron line in .github/workflows/update_bills.yml

CATEGORIES = {
    "Taxes & Economy",
    "Education",
    "Healthcare",
    "Tech & Energy",
    "Business & Law",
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
    """(published status, raw value kept for maintainers or None)."""
    try:
        code = int(raw_status)
    except (TypeError, ValueError):
        code = None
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


def decode_bill_text(legiscan_key, bill):
    texts = bill.get("texts")
    if not isinstance(texts, list) or not texts:
        return ""
    first_doc = texts[0] if isinstance(texts[0], dict) else {}
    doc_id = first_doc.get("doc_id")
    if not doc_id:
        return ""
    try:
        doc_payload = legiscan("getBillText", legiscan_key, id=doc_id)
        doc_obj = get_json_field(doc_payload, "text")
        encoded = doc_obj.get("doc")
        if not encoded:
            return ""
        return base64.b64decode(encoded).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _build_summary_prompt(bill_id, clean_title, clean_description, bill_text_excerpt):
    return f"""You write accurate, nonpartisan legislative summaries.
Generate neutral Arkansas bill metadata grounded only in the supplied text.
Use single quotes (') instead of double quotes (") inside text fields so JSON stays valid.

Bill Number: {bill_id}
Title: {clean_title}
Description: {clean_description}
Bill Text Excerpt: {bill_text_excerpt}

Return strict JSON with exactly these keys:
- category: one of Taxes & Economy, Education, Healthcare, Tech & Energy, Business & Law
- what_it_does: exactly 2 neutral factual sentences. Start with what the bill would do (for example 'Would require ...'), not with 'This bill'.
- supporters_argue: 1-2 neutral sentences summarizing likely or stated support arguments
- critics_argue: 1-2 neutral sentences summarizing likely or stated objections

Do not state dollar amounts, costs or savings, and do not say whether a fiscal impact statement exists: you have not been given that information.
If support or opposition arguments are not supplied, describe general tradeoffs neutrally rather than attributing claims to named groups."""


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


def make_llm_summary(clean_title, clean_description, bill_id, llm_key, bill_text_excerpt=""):
    """Returns {category, what_it_does, supporters_argue, critics_argue}, or None.

    None means "no trustworthy summary this run": the caller publishes a pending
    record instead of invented filler.
    """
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
        result[key] = value.strip()
    category = summary.get("category")
    result["category"] = category if category in CATEGORIES else UNCATEGORIZED
    return result


def official_url(bill):
    state_link = bill.get("state_link")
    if state_link:
        return state_link
    bill_id = str(bill.get("bill_number") or bill.get("number") or "").lower()
    chamber = "Senate" if bill_id.startswith("s") else "House"
    return (
        f"https://arkleg.state.ar.us/Bills/Detail?id={bill_id}&chamber={chamber}"
        f"&ddBienniumSession={SESSION_YEAR}%2F{SESSION_YEAR}R"
    )


def apply_summary(record, summary, previous):
    """Fills the summary fields of `record` from a fresh summary, or marks it pending.

    Pending keeps an earlier real summary (the reader is told an update is due)
    but never invents one. The category of a pending bill stays what it was, or
    "Uncategorized", instead of a default topic that filters would trust.
    """
    if summary:
        record.update(summary)
        record.pop("summary_status", None)
        return record
    earlier = previous if previous and str(previous.get("what_it_does") or "").strip() else None
    for key in SUMMARY_KEYS:
        record[key] = earlier.get(key, "") if earlier else ""
    record["category"] = (previous or {}).get("category") or UNCATEGORIZED
    if record["category"] not in CATEGORIES:
        record["category"] = UNCATEGORIZED
    record["summary_status"] = "pending"
    return record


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


def sync(legiscan_key, llm_key, *, include_text=False, max_detail_calls=DEFAULT_MAX_DETAIL_CALLS,
         max_summary_calls=DEFAULT_MAX_SUMMARY_CALLS, now=None, pause_seconds=4):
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
    entries = [m for key, m in master_list.items() if key != "session" and isinstance(m, dict) and m.get("number")]
    if not entries:
        print("LegiScan returned an empty master list; keeping the published files.")
        return {"written": False, "reason": "empty-master"}

    updated, deferred, failed = [], [], []
    detail_calls = summary_calls = 0
    rate_limited = False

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
            # written before last_action was kept. Costs no extra request.
            previous = with_latest_action(previous, last_action)

        if unchanged and previous.get("summary_status") != "pending":
            updated.append(previous)
            continue

        if unchanged:
            # The bill didn't change but its summary failed last time: retry the
            # summary alone. This costs no LegiScan request.
            if summary_calls >= max_summary_calls:
                updated.append(previous)
                deferred.append(bill_id)
                continue
            summary_calls += 1
            description = html.unescape(str(metadata.get("description") or ""))
            summary = make_llm_summary(previous.get("title") or bill_id, description, bill_id, llm_key)
            updated.append(apply_summary(dict(previous), summary, previous))
            continue

        if rate_limited or detail_calls >= max_detail_calls or summary_calls >= max_summary_calls:
            # Over budget (or LegiScan asked us to slow down): keep the old record
            # and its old change_hash, so the next run tries again.
            if previous:
                updated.append(previous)
            deferred.append(bill_id)
            continue

        if detail_calls or summary_calls:
            time.sleep(pause_seconds)
        detail_calls += 1
        try:
            detail = legiscan("getBill", legiscan_key, id=metadata.get("bill_id"))
        except LegiScanError as exc:
            failed.append(bill_id)
            rate_limited = rate_limited or exc.rate_limited
            print(f"Warning: kept the last good record for {bill_id} ({exc})", file=sys.stderr)
            if previous:
                stale = dict(previous)
                stale["stale_since"] = previous.get("stale_since") or now
                updated.append(stale)
            continue

        bill = get_json_field(detail, "bill")
        clean_title = html.unescape(str(bill.get("title") or metadata.get("title") or bill_id))
        clean_description = html.unescape(str(bill.get("description") or metadata.get("description") or ""))
        excerpt = decode_bill_text(legiscan_key, bill)[:12000] if include_text else ""
        summary_calls += 1
        summary = make_llm_summary(clean_title, clean_description, bill_id, llm_key, excerpt)

        raw_status = bill.get("status") if bill.get("status") is not None else metadata.get("status")
        status_name, status_raw = map_status(raw_status)
        record = {
            "bill_id": bill_id,
            "title": clean_title,
            "status": status_name,
            "sponsors": [
                sponsor.get("name")
                for sponsor in (bill.get("sponsors") or [])
                if isinstance(sponsor, dict) and sponsor.get("name")
            ],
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
        updated.append(apply_summary(record, summary, previous))

    # Bills LegiScan no longer lists stay published; the validator would refuse
    # to drop them anyway, and a short master list is more likely an upstream hiccup.
    listed = {b["bill_id"] for b in updated}
    updated.extend(bill for bill_id, bill in existing_by_id.items() if bill_id not in listed)

    text = serialize(updated)
    old_text = DATA_PATH.read_text(encoding="utf-8") if DATA_PATH.exists() else None
    changed = text != old_text
    if changed:
        atomic_write_text(DATA_PATH, text)

    meta = {
        "last_checked": now,
        "last_changed": now if changed else previous_meta.get("last_changed", now),
        "cadence_hours": CADENCE_HOURS,
        "bill_count": len(updated),
        "pending_summaries": sum(1 for b in updated if b.get("summary_status") == "pending"),
        "stale_records": sum(1 for b in updated if b.get("stale_since")),
        "deferred_to_next_run": len(deferred),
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
        f"Checked {len(entries)} Arkansas bills: {detail_calls} fetched, {summary_calls} summarized, "
        f"{len(failed)} kept from the last good run, {len(deferred)} deferred to the next run"
        f"{' (LegiScan rate limit hit)' if rate_limited else ''}. "
        f"{'bills.json updated' if changed else 'No bill changes'}."
    )
    return {"written": True, "changed": changed, "failed": failed, "deferred": deferred,
            "detail_calls": detail_calls, "summary_calls": summary_calls, "rate_limited": rate_limited}


def main():
    sync(
        required_env("LEGISCAN_API_KEY"),
        required_env("LLM_API_KEY"),
        include_text=os.environ.get("FETCH_BILL_TEXT", "").lower() in {"1", "true", "yes"},
        max_detail_calls=env_int("MAX_DETAIL_CALLS", DEFAULT_MAX_DETAIL_CALLS),
        max_summary_calls=env_int("MAX_SUMMARY_CALLS", DEFAULT_MAX_SUMMARY_CALLS),
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Only the exception type and our own message: never the request URL,
        # which carries the API key.
        print(f"fetch_bills.py failed: {type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(1)
