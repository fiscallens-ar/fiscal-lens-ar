"""Writes bills/<BILL>.html, one plain page per bill, and sitemap.xml (roadmap K07).

Search engines and link previews read these without running JavaScript: each
page has the bill's own title, description and canonical address, its status,
latest action date and official source, and a link that opens it in FiscalLens
(the ?bill= links keep working). A page holds nothing that changes on every
check, so an unchanged bill writes the same file. The bot runs this after
validation:

    python scripts/build_bill_pages.py
"""

import html
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_text_index import BILL_ID, day_text, official_link, sort_key, status_text  # noqa: E402
from record_reviews import check_of, load as load_reviews, session_of  # noqa: E402

ROOT = Path(".")
SITE = "https://fiscallens-ar.github.io/fiscal-lens-ar/"
CHECK_IT = "Check the official bill page before relying on it."
FROM_TITLE = ("Written by AI from the bill's title and short official description only, not the full bill text, "
              "so it may miss or misstate details.")
AI_NOTE = f"{FROM_TITLE} {CHECK_IT}"
AI_TEXT_NOTE = f"Written by AI from the bill's full text and not reviewed by a person. {CHECK_IT}"
# Why a changed bill's summary isn't current (roadmap K10); app.js gives the same reasons.
PENDING = ("An updated summary is pending: this bill changed after its summary was written. "
           "Until FiscalLens writes it, the official bill page has the current text.")
HELD = ("The summary is on hold: LegiScan lists versions of this bill's text that can't be put in order, so FiscalLens "
        "can't tell which one is current. The official bill page has every version.")
# A check from before checks recorded the bill's version (roadmap K09); app.js says the same.
OLDER_CHECK = ("The person who runs FiscalLens checked this wording on {day}, but that older check didn't record "
               "which version of the bill it was made against.")


def attr(value):
    return html.escape(str(value or ""))


def text(value):
    return html.escape(str(value or ""), quote=False)


def is_day(value):
    try:
        date.fromisoformat(str(value))
        return len(str(value)) == 10
    except ValueError:
        return False


def act_text(bill):
    """", Act 12 of 2027" for an enacted bill (roadmap C08), else ""."""
    act = bill.get("act_number")
    return f", Act {act} of 2027" if isinstance(act, int) and not isinstance(act, bool) and act > 0 else ""


def clip(value, limit):
    """`value`, or as much of it as fits in `limit` characters, cut at a word and ended with "…"."""
    return value if len(value) <= limit else value[:limit].rsplit(" ", 1)[0][:limit - 1].rstrip(" ,;:&") + "…"


def subject(title, limit=90):
    """A short subject for link and search previews (roadmap K14), from the official title, never an AI headline.
    Arkansas titles run "To ...; To ...; And To ...", so it keeps the leading clauses that fit, or cuts the first."""
    clauses = [clause.strip() for clause in title.strip().rstrip(".").split(";")]
    short = clauses[0]
    for clause in clauses[1:]:
        if len(short) + 2 + len(clause) > limit:
            break
        short += "; " + clause
    return clip(short, limit)


def description(bill, shown):
    when = f", last action {day_text(bill['last_action_date'])}" if is_day(bill.get("last_action_date")) else ""
    return clip(f"{shown} in the 2027 Arkansas regular session: {status_text(bill.get('status'))}{act_text(bill)}{when}. {bill.get('title') or ''}".strip(), 300)


def summary_note(bill, review=None, kind=None):
    """The note under the summary; it names a person's check while everything checked is unchanged (roadmap K06, K09)."""
    from_text = bill.get("summary_basis") == "bill_text"
    if not kind:
        return AI_TEXT_NOTE if from_text else AI_NOTE
    made = "Written by AI from the bill's full text." if from_text else FROM_TITLE
    if kind == "wording":
        return f"{made} {OLDER_CHECK.format(day=day_text(review['date']))} {CHECK_IT}"
    return f"{made} The person who runs FiscalLens checked it against the official bill page on {day_text(review['date'])}. {CHECK_IT}"


def page(bill, review=None, kind=None):
    bill_id = bill["bill_id"]
    shown = BILL_ID.sub(r"\1 \2", bill_id)
    title = str(bill.get("title") or shown)
    preview = f"{shown} (Arkansas, 2027): {subject(title)}"  # which bill first, then what it does; the full title is below
    canonical = f"{SITE}bills/{bill_id}.html"
    about = description(bill, shown)
    when = f" · last action {text(day_text(bill['last_action_date']))}" if is_day(bill.get("last_action_date")) else ""
    chamber = f"{bill['last_action_chamber']}: " if bill.get("last_action_chamber") in ("House", "Senate") else ""
    action = (f'\n    <p><strong>Latest action:</strong> {text(chamber)}“{text(bill["last_action"])}”</p>'
              if bill.get("last_action") else "")
    sponsors = [str(name) for name in bill.get("sponsors") or [] if str(name).strip()]
    sponsor_line = f"\n    <p><strong>Sponsors:</strong> {text(', '.join(sponsors))}</p>" if sponsors else ""
    summary = str(bill.get("what_it_does") or "").strip()
    summary_block = (f'\n    <h2>In plain English</h2>\n    <p>{text(summary)}</p>\n    <p class="about-small">{text(summary_note(bill, review, kind))}</p>'
                     if summary else "")
    if summary and bill.get("summary_status") == "pending":
        # Its words describe an earlier version: the reason leads, the old copy is dated history (roadmap K10).
        written = f" written {day_text(bill['summary_generated'])}" if is_day(bill.get("summary_generated")) else ""
        summary_block = (f'\n    <h2>In plain English</h2>\n    <p>{text(HELD if bill.get("summary_hold") else PENDING)}</p>'
                         f'\n    <details>\n      <summary>Earlier summary{text(written)}, from before the bill\'s latest change</summary>'
                         f'\n      <p>{text(summary)}</p>\n      <p class="about-small">{text(summary_note(bill))}</p>\n    </details>')
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{text(preview)} · FiscalLens AR</title>
  <meta name="description" content="{attr(about)}">
  <link rel="canonical" href="{attr(canonical)}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="FiscalLens AR">
  <meta property="og:title" content="{attr(preview)}">
  <meta property="og:description" content="{attr(about)}">
  <meta property="og:url" content="{attr(canonical)}">
  <meta property="og:image" content="{SITE}og-image.png">
  <link rel="icon" href="../favicon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="../apple-touch-icon.png">
  <link rel="stylesheet" href="../styles.css">
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="../" aria-label="AR FiscalLens home">
        <span class="brand-mark">AR</span>
        <span>FiscalLens</span>
      </a>
    </div>
  </header>

  <main id="main-content" class="about-page">
    <p class="section-kicker">2027 regular session</p>
    <h1>{text(shown)}</h1>
    <p class="about-lead">{text(title)}</p>
    <p><strong>Status:</strong> {text(status_text(bill.get("status")))}{text(act_text(bill))}{when}</p>{action}{sponsor_line}{summary_block}
    <p><a class="button-primary" href="../?bill={attr(bill_id)}">Open {text(shown)} in FiscalLens</a></p>
    <p>The record: <a href="{attr(official_link(bill))}">the official bill page on arkleg.state.ar.us</a>.
      Bill data from LegiScan, a copy of that record.</p>
    <p><a href="../data/bills.html">Every bill on one page</a></p>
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


def sitemap(bills):
    rows = [f"  <url><loc>{SITE}{path}</loc></url>" for path in ("", "guide.html", "classroom.html", "about.html", "data/bills.html")]
    for bill in bills:
        lastmod = f"<lastmod>{bill['last_action_date']}</lastmod>" if is_day(bill.get("last_action_date")) else ""
        rows.append(f"  <url><loc>{SITE}bills/{bill['bill_id']}.html</loc>{lastmod}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(rows) + "\n</urlset>\n")


def write(path, content):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(path)  # readers never get a half-written page


def main(root=ROOT):
    data = json.loads((root / "data" / "bills.json").read_text(encoding="utf-8"))
    bills = sorted((bill for bill in data if isinstance(bill, dict) and BILL_ID.match(str(bill.get("bill_id", "")))), key=sort_key)
    folder = root / "bills"
    folder.mkdir(exist_ok=True)
    # A bill never leaves bills.json (the validator refuses that), so no page needs removing.
    reviews, session = load_reviews(root), session_of(root)
    for bill in bills:
        review = reviews.get(bill["bill_id"])
        write(folder / f"{bill['bill_id']}.html", page(bill, review, check_of(bill, review, session)))
    write(root / "sitemap.xml", sitemap(bills))
    print(f"Wrote {len(bills)} bill pages and sitemap.xml.")


if __name__ == "__main__":
    main()
