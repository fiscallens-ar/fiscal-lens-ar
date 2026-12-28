# Data, caching and usage events

This file covers how bill data gets from LegiScan to a reader's screen, and what the page does when any step fails. It also covers the five usage events and how they protect privacy.

```
LegiScan ─> scripts/fetch_bills.py ─> scripts/validate_bills.py ─> git commit ─> GitHub Pages ─> browser
            (GitHub Actions, every 6 h)  (blocks bad data)          data/bills.json             (keeps a saved
                                                                    data/meta.json               copy for 14 days)
                                                                    data/details/
```

**The one rule behind all of it:** readers never call LegiScan or the AI model. They download static files (the list, the time it was checked, and one small file for each bill they open), so a link shared widely costs the API nothing, and the site can't run out of quota.

## 1. Server side: the sync

`.github/workflows/update_bills.yml` runs `scripts/fetch_bills.py` at minute 17 of every sixth hour. That's 4 runs a day; minute 17 is used because GitHub drops scheduled runs at the top of the hour when it is busy. It can also be started by hand from the Actions tab. Only one sync runs at a time.

### Keeping LegiScan requests low (rate limiting)

| Step | Requests | Rule |
|---|---|---|
| Find the 2027 regular session | 1 | If no session matches, or more than one could, nothing is written. |
| Master list of bills | 1 | If it is empty or malformed, nothing is written. |
| Details for one bill | 1 per bill | **Only when the bill's `change_hash` or last action date changed.** At most `MAX_DETAIL_CALLS` per run (default 150). Bills over the budget keep their old record and old hash, so the next run picks them up. The same answer also writes the bill's details file (below), at no extra cost. |
| Details for a bill published before details files existed | 1 per bill | Only from what is left of the same `MAX_DETAIL_CALLS` budget after the changed bills, so the worst case doesn't grow. Its summary is kept: no AI call. |
| Bill text | 1 per summary written | `FETCH_BILL_TEXT=1`, which the workflow sets. Counted in the same `MAX_DETAIL_CALLS` budget. A summary waiting to be rewritten for a new prompt waits for a run with budget left, instead of being rewritten from its title alone. |

- **A run where no bill changed costs 2 requests.** The worst case is 152. Until every published bill has its details file, a run also spends what is left of its budget adding them; with 46 bills, the first run does it all.
- **Retries:** timeouts, HTTP 429 and 5xx responses are retried up to 3 times, with growing waits.
- **Rate limited:** if LegiScan still answers 429 (rate limited), no more detail calls are made in that run. The remaining bills wait for the next run.
- **One bill failing doesn't sink the run.** That bill keeps its last good record, gets marked with `stale_since`, and is retried next run.

### AI summaries

- The model (Gemini) is asked for a category, a two-sentence summary and possible arguments. It is not asked about fiscal impact, because it is never given fiscal data.
- A failed summary is published as `summary_status: "pending"` with empty text, not filler, and is retried on the next run even if the bill didn't change.
- **A summary is held** (`summary_hold: "text_versions"`, with `summary_status: "pending"`) when LegiScan's text versions can't be put in order. The earlier summary stays, the bill view says why, and no AI call is made until the bill changes and its versions agree.
- At most `MAX_SUMMARY_CALLS` summaries are written per run (default 150).
- **A summary written with an earlier prompt or another model is rewritten** (going by `summary_prompt` and `summary_model`) with whatever is left of that budget after changed bills. The rest keep their earlier summary, not marked pending since the bill didn't change, and the next run picks up where this one stopped. A rewrite that fails is tried again the same way. Summaries from before the prompt and model were recorded are left alone, and full-text summaries wait for their bill to change. `python scripts/fetch_bills.py --dry-run` lists what the next run would write and why, with an estimate of the input tokens, without asking for any bill, calling the model or writing anything.
- **A summary is kept, not rewritten, when the model would be asked exactly the same thing.** `summary_input_hash` is a fingerprint of the prompt (bill number, title, description and any text excerpt) and the model. A bill that moved (a new action, say) but kept its title and description keeps its summary, so a busy session doesn't spend an AI call on every action. A new title, description, prompt or model writes a new one. Records written before this field existed have no fingerprint, so they're summarized again the next time they change, as they always were.
- **How each summary was made** is saved with it: `summary_basis` (`bill_text` or `title_description`), `summary_text_id` (the LegiScan text version it read, only with `bill_text`), `summary_model`, `summary_prompt` (the first 8 hex characters of a SHA-256 of the prompt template, so a prompt change shows) and `summary_generated` (the date it was written). A pending record keeps the provenance of the summary it still shows, and the bill view says an update is pending. Records written before these fields existed have none, and the bill view says it wasn't recorded rather than guessing.

### The latest action (`last_action`, `last_action_chamber`)

- `last_action` is the official wording of the bill's most recent action, taken from the master list, so it costs no extra request. HTML entities are decoded and spaces collapsed. Nothing is reworded, and it's capped at 300 characters.
- Bills that didn't change keep their record, but get `last_action` filled in from the master list. That's how records written before this field existed catch up.
- `last_action_chamber` (`House` or `Senate`) is set only when the bill's history, fetched with its details, has an entry with the same date and the same wording. If the wording later changes without a details call, the chamber is dropped instead of being left to describe a different action.
- The page adds a short plain-English line only for actions it recognizes with certainty ("Sent to a committee: Revenue & Taxation."), and always shows the official wording too. Anything else is shown exactly as written.
- The validator rejects an action over 300 characters, a chamber other than House or Senate, and a chamber without an action.

### The act number (`act_number`)

- Set only when the bill's history, fetched with its details, has a notice like "Notification that HB1001 is now Act 12" (the latest one wins). Nothing else makes a bill an act: not its status, not the time since it went to the governor.
- The page finds the bill when someone searches "Act 12", marks its plain-English summary as describing the proposal, and links the enacted ("Chaptered") text when the history has it. Agency guidance on carrying out an act isn't tracked, and the page says so.
- The validator accepts a whole number from 1 to 9999, or no field at all.

### The committee and the sponsors (`committee`, `sponsor_refs`)

Both come from the bill's details, so they cost no extra request, and both are absent until a bill's details have been fetched once (the page then says "not recorded yet").

- `committee` is where LegiScan says the bill is waiting now, decided by its `pending_committee_id`:
  - `{"id": 601, "name": "JUDICIARY", "chamber": "Senate"}`: in that committee. After a re-referral, the name comes from the matching referral, so the newest committee wins and the old one stays in the history.
  - `null`: not in a committee now (never referred, or reported out).
  - `{"id": 603}`: in a committee LegiScan didn't name. The page says so instead of guessing.
- `sponsor_refs` lists the sponsors in LegiScan's order, each with LegiScan's stable person ID, so two members with the same name stay apart: `{"id": 9001, "name": "J. Smith", "type": "primary", "party": "R", "district": "HD-012"}`. `type` is `primary` (lead), `cosponsor`, `joint` or `sponsor`; `committee: true` marks a committee as sponsor. The older `sponsors` list of names stays, and the validator checks that the two agree.

### Each bill's details (`data/details/HB1008.json`)

The same LegiScan answer that refreshes a bill's record also writes its details file, which the bill view's History section reads. A reader downloads it only when they open that bill.

```json
{ "version": 3, "bill_id": "HB1008", "change_hash": "…", "fetched": "2026-12-17T18:00:00Z",
  "history": [{ "date": "2026-11-20", "action": "Filed", "chamber": "House" }],
  "referrals": [], "texts": [{ "date": "2026-11-20", "type": "Introduced", "doc_id": 3101, "text_hash": "…", "url": "…" }],
  "latest_text": { "date": "2026-11-20", "type": "Introduced", "doc_id": 3101, "text_hash": "…", "url": "…" },
  "amendments": [], "votes": [], "supplements": [], "omitted": {} }
```

- **What's in it:** every readable action, oldest first, keeping LegiScan's order within a day, up to the limits below; every committee referral; the versions of the bill text; amendments; roll calls with their totals and reported result; and other filed documents, such as fiscal notes.
- **The latest text** is chosen by issue date, then LegiScan's document ID, never by its place in the list. Each version keeps its `doc_id` and `text_hash` (LegiScan's fingerprint of the file). `latest_text` is `null` when the versions can't be put in order (an undated version, a same-day tie without IDs, or one ID on two documents); the bill view then names no latest version and links the official page. Version 1 files have no `latest_text` and stay valid until they're fetched again.
- **Nothing is reworded.** Actions keep their official wording. A vote keeps its own description ("Third reading and final passage", or an amendment), so a passed amendment vote is never shown as the bill passing.
- **Links** are kept only if they are https links to arkleg.state.ar.us or legiscan.com.
- **Size limits:** at most 400 actions, 120 votes, 120 amendments and 60 each of referrals, texts and documents, keeping the newest. The validator refuses a file over 512 KB; a file at every limit with realistic wording is far below that (a 400-action, 120-vote test record is about 68 KB).
- **What's left out (roadmap C11):** `omitted` counts, by list, the older rows past a limit (`older`) and the rows LegiScan sent that couldn't be read, such as an action without a date (`unreadable`): `{"history": {"older": 1, "unreadable": 1}}`, or `{}` when nothing is left out. The bill view then says, above the history, which parts are incomplete, with the totals and the fetch date, and links the official bill page. A file from before version 3 has no `omitted` and the page makes no promise either way.
- **LegiScan's own IDs:** each vote, amendment and filed document keeps LegiScan's ID for it as `id` (its `roll_call_id`, `amendment_id` or `supplement_id`), as text versions keep `doc_id`.
- **When it's written:** only when its contents change, so an unchanged bill makes no commit. `change_hash` and `fetched` say which version of the bill it describes and when it was fetched.
- **Catching up:** a bill whose file is missing, describes an older `change_hash`, or has an older `version` is fetched again from the budget left over after changed bills (the second row of the table above). Raising `DETAIL_VERSION` in `fetch_bills.py` refetches every file once, for a new field.
- **Committed together:** the workflow commits `data/bills.json` and `data/details/` in the same commit, so the site never has a list without the matching files.
- **If the list and a file disagree** (a different `change_hash`), the page doesn't show that file's history. It offers "Load the latest list" and the official link instead.

### The publishing gate

- `scripts/validate_bills.py` checks the new `data/bills.json`, and `data/meta.json` with `--meta`, before anything is committed.
- It also compares against the last published file with `--previous`. A run that would lose already-published bills fails.
- With `--details data/details` it checks every details file: a bill number as its name and its `bill_id`, dates, chambers, links, sizes and vote counts. A missing folder is fine. A file that describes another version of a bill than the list is only a warning, because the page won't show it until they agree.
- When validation fails, nothing is committed, the site keeps the last good data, and GitHub emails a failure notice.

### `data/meta.json`

```json
{
  "last_checked": "2026-12-17T00:03:34Z",
  "last_changed": "2026-12-17T00:03:34Z",
  "cadence_hours": 6,
  "bill_count": 40
}
```

- `last_checked` moves after **every successful run**, even when no bill changed. A failed run never moves it. This is what lets the page say "Data checked Dec 16, 6:03 PM CST" truthfully.
- `last_changed` moves only when `bills.json` or a details file changed.
- The counters (`pending_summaries`, `stale_records`, `deferred_to_next_run`, `details_missing`) say what the next run still has to do. `details_missing` counts bills still waiting for an up-to-date details file.
- **Known cost:** since `last_checked` changes every run, the workflow makes a small bot commit about 4 times a day even when nothing else changed ("chore: record AR bill check (no bill changes)"). The alternative is to deploy Pages from the workflow (GitHub Actions as the Pages source) and stop committing `meta.json`. That is a repository settings change, so it is left for the owner to decide.

### `data/reviews.json`

```json
{
  "version": 1,
  "summaries": {
    "HB1008": { "date": "2026-12-21", "fingerprint": "l4phbu" }
  }
}
```

- A person writes it, never the bot: after checking a bill's topic, summary and possible arguments against the official bill page, tick it in the site's editor mode (`?editor=1`) and submit the GitHub issue it opens, which `.github/workflows/record_checks.yml` records with `scripts/record_checks.py`; or run `python scripts/record_reviews.py HB1008` (or `--all`; `--date` defaults to today). Only issues from people with write access to the repository count, and a bill whose summary changed after it was ticked isn't recorded.
- `fingerprint` is taken from those four parts as they read then (`fingerprint()` in `app.js`; the script computes the same value). The bill view, the about page's count and `bills/<BILL>.html` say a person checked the bill only while it still reads exactly that way, so a summary the bot rewrites shows as unchecked until someone checks it again and reruns the script.
- A missing or unreadable file, or an entry without a valid day and fingerprint, marks nothing as checked.

## 2. Browser side: cache first, never a blank screen

`loadBills()` in `app.js` runs on page load and when someone presses "Try again".

1. **A fresh saved copy?** If the device saved the list less than 5 minutes ago (`SNAPSHOT_REUSE_MS`), it shows that copy at once and makes no request. Reloading, or coming back from the About page, is instant.
2. **Otherwise, fetch.** It downloads `data/bills.json` and `data/meta.json` together, with `cache: "no-store"`.
   - The six placeholder cards stay on screen meanwhile.
   - After 15 seconds the request is cancelled (`AbortController`).
   - `meta.json` is optional: if it's missing, the page just can't say when the data was checked.
3. **Overlapping loads.** Each load gets a number, and starting a new load cancels the old request. A response that arrives after a newer load started is ignored (`sequence !== loadSequence`), so an old list can never overwrite a newer one.
4. **Success.** The list is shown, and saved on the device as `fiscallens-snapshot-v1` with the time it was saved.
5. **Failure, with a saved copy up to 14 days old.** The saved copy is shown with a notice: "The latest list didn't load (the network request failed), so this is a copy saved on this device on Dec 17, 5:27 PM CST." The notice has a "Try again" button.
6. **Failure, with no usable saved copy.** An error box explains what went wrong in plain words and what to do next, with a "Try again" button. If the failure was during a retry, focus stays on the button.

**Storage rules:** the saved copy contains public bill data only, never searches or calculator numbers.
- It is not saved at all if it would exceed 2,000,000 characters. A truncated copy would be worse than none.
- A copy dated in the future, or older than 14 days, is ignored.
- If storage is full or blocked, the site works without a saved copy.
- The only other things saved are the theme choice (`fiscalscan-theme`) and the reader's saved bills (`fiscallens-saved-v1`, below).
- The About page (`about.html`) lists all three keys, shows what is saved on the device, and has a button that clears it.

### Saved bills (`fiscallens-saved-v1`)

```json
{ "session": "2027R", "bills": { "HB1008": { "savedAt": 1797000000000, "status": "Introduced", "lastActionDate": "2026-11-20" } } }
```

- Saved bills stay on the device. They're never sent anywhere, never put in a link, and need no account.
- Each entry keeps the bill's status and last action date from when it was saved, or last marked as seen. A later list where either moved shows "New activity" on the card and "New since you saved…" in the bill view, until the reader chooses "Mark as seen". Only the official status and dates count as movement, never a rewritten summary.
- A list belongs to one session (`2027R`): in 2029, HB1004 will be a different bill.
- If storage is blocked, saving still works until the tab closes, and the page says so next to the Save button and above the Saved list.
- Another tab's changes are picked up through the `storage` event, so two open tabs never disagree.

### The list in the address

The list's settings are mirrored into the address as they change (`history.replaceState`, so no extra history entries). A reload or a bookmark keeps them.

| Parameter | Values |
|---|---|
| `topic` | `taxes-economy`, `education`, `healthcare`, `tech-energy`, `business-law` |
| `status` | a status in the data, in lower case (`introduced`, `engrossed`…) |
| `chamber` | `house`, `senate` |
| `type` | `bills`, `resolutions` |
| `committee` | the LegiScan ID of the committee a bill is waiting in now (`601`); the menu lists only committees that hold a bill |
| `sponsor` | a sponsor's LegiScan person ID (`9001`): every bill that member sponsors, in any role |
| `lead` | `1`: with `sponsor`, only the bills they lead (lead sponsor, LegiScan's `primary`) |
| `tools` | `calculator` |
| `summary` | `text` (written from the full bill text), `title` (from the title and short description only), `pending` (none yet, or an update is due). Every bill is exactly one of the three, and the about page counts them from the same list, each count linking here. `reviewed`: the bills a person has checked, as they read now (see `data/reviews.json`), also counted on the about page, at most once per bill |
| `sort` | `bill` (newest action is the default) |
| `exact` | `1`: exact words only: no other forms of a word, longer words or other names (a bill's listed text words still count, whole) |
| `q` | the search text, only in links made with "Copy link to this list"; read once on arrival, then removed from the address |
| `bill` | the open bill |

- Unknown or misspelled values are ignored rather than guessed, and are tidied out of the address.
- The search text is never written to the address bar on its own; it goes into a link only when the reader asks for one. Saved bills and calculator numbers are never in any link.
- **History:** a bill opened from the list gets its own history entry, so Back closes it and returns to the same list, scroll position and card, and Forward reopens it. Previous and Next replace that entry instead of adding more.

### Download as CSV

"Download CSV" saves the bills shown, in the order shown, as `fiscallens-ar-bills-YYYY-MM-DD.csv` (the Arkansas date of the data check).

- Columns: session, bill, official title, plain-English headline (marked as AI-written), status, latest action, its chamber and date, the committee it's in now ("None now", "Not named by LegiScan" or "Not recorded yet" when that's the case), topic, sponsors, official bill page, FiscalLens page, and when the data was checked (UTC).
- It always has every bill the list matches, even when only the first 48 cards are drawn.
- UTF-8 with a byte-order mark, so spreadsheet apps read accents and curly quotes correctly. Every cell is quoted.
- A cell that starts like a formula (`=`, `+`, `-`, `@`, tab or return) gets a leading apostrophe, so a spreadsheet shows it as text instead of running it.
- No searches, saved bills or calculator values go in.

### A bill's history

The bill view's History section loads `data/details/<bill>.json` when the bill opens (`cache: "no-cache"`, so the browser checks for a newer file).

- **Kept in memory only**, never in localStorage, and forgotten when a new list arrives. A failed request isn't remembered, so "Try again" really tries again.
- **Shown:** the five most recent dates, with "Show N earlier dates" for the rest; recorded votes; versions of the text; amendments; other documents; and a line saying it's LegiScan's copy of the official record, when it was fetched, and that the official bill page is the record. Printing shows every date.
- **An answer for a bill that's no longer open is dropped**, so paging quickly with Previous and Next can't show one bill's history under another.

### Long lists

The list draws 48 cards at a time, with "Show 48 more" and "Show all" below them; the count, the CSV and the empty state always use the full list. See [PERFORMANCE.md](PERFORMANCE.md) for how this was measured with 2,000 bills on a slowed phone, and how to check it again.

### What the reader sees in each state

| State | On screen |
|---|---|
| Loading | Six placeholder cards (`aria-busy`), "Loading bills…" |
| Loaded | The list, plus "Data checked … · usually every 6 hours" |
| Data older than 2 update cycles (12 h) | The list, plus: "This list may be out of date: bill data was last checked 23 hours ago… check its official page on arkleg.state.ar.us." |
| Network failed, saved copy exists | The saved list, plus the dated notice and "Try again" |
| Network failed, no saved copy | Error box with the reason and "Try again" |
| A search or filter matches nothing | Why nothing matched, and the smallest way out: "Show all topics", "Clear all", or a link to search arkleg.state.ar.us |
| A bill number FiscalLens doesn't have (`HB 9999`) | "Look up HB 9999 on arkleg.state.ar.us" and "Report HB 9999 as missing" |
| `?bill=` link | The bill view opens straight away, with placeholders until the data arrives |
| `?bill=` for a bill that doesn't exist | The bill view closes; a notice says no bill matches |
| History not in FiscalLens yet (no details file) | "The full history of HB 1008 isn't in FiscalLens yet. It's added at the next data update." and the official link |
| History with rows left out (`omitted`) | Above it: "This history isn't complete. LegiScan's record, as fetched …, has more than FiscalLens keeps", then each part, such as "Actions: 400 here of the 402 in LegiScan's record. Left out: …", and the official link |
| History didn't load | The reason, "Try again" and the official link |
| History from a different update than the list | "Load the latest list" and the official link, instead of a history that might not match |

Every bill view shows the official arkleg.state.ar.us link, "Copy link", "Save bill", "Print" and "Data checked … ". Its official record ends with a citation to copy (roadmap K08): the session, the bill, the latest version with LegiScan's document number, that version's text and the official page, and the day it was consulted. It holds none of FiscalLens's own words, and copying it records no event. "Copy link" gives the bill's own page, `bills/<BILL>.html` (roadmap K13): its title and link preview name the bill, it reads without JavaScript, and its first link opens the bill here with `?bill=`. The `?bill=` address itself still opens the bill directly, and it's the link a report or a printout carries. Printing hides the page's controls and adds the official link, this page's link and the data's check time, on a white page in either theme.

## 3. Usage events (privacy-first)

`analytics.js` defines exactly seven events. Each carries a few short labels, never what a person typed.

| Event | When | Fields |
|---|---|---|
| `bill_opened` | A bill view opens | `bill_id`, `category`, `source` (`list`, `link`, `nav`, or `history` for the browser's Back or Forward) |
| `calc_used` | The calculator changed. Recorded once after a 1.2 s pause, or when the view closes. | `bill_id`, `calculator`, `field` (which input, not its value) |
| `link_copied` | "Copy link" worked | `bill_id`, `category` |
| `source_clicked` | An official link was opened | `bill_id`, `kind` (`bill_page` or `bill_text`) |
| `report_draft_opened` | A problem report opened as a prefilled GitHub issue or email. Whether it was then sent can't be seen, so this counts drafts, not reports. | `bill_id`, `kind`, `method` (`github` or `email`) |
| `report_copied` | A problem report's text was copied | `bill_id`, `kind` |
| `report_copy_failed` | Copying it failed, and the button asked the reader to select the text | `bill_id`, `kind` |

**Never sent:** search text, wages, hours, report text, or anything else a person typed.

**Guards built into the code:**
- **Fixed names.** An unknown event name is refused, so a typo can't create a new metric.
- **Fixed fields.** Unknown fields are dropped, and values are cut to 64 characters.
- **Do Not Track and Global Privacy Control.** With either on, nothing is handed to a provider.
- **Providers can't break the page.** A provider that is blocked, missing or throws an error is ignored silently.

**Where events go today: nowhere.**
- Cloudflare Web Analytics is on the page, but it only counts page views and has no custom events.
- `track()` hands events to Umami (`umami.track`) or Plausible (`plausible`) if either script is on the page. Neither is.
- Each call is still kept in memory (`FiscalLensAnalytics.recent`, the last 50 events, gone on reload) and fired as a `fiscallens:track` event on `window`. That lets anyone check in DevTools exactly what would be sent. Nothing leaves the browser for either.

**To start receiving events (needs an account, so it's the owner's decision):**
1. Choose Umami (self-hosted or Umami Cloud) or Plausible. Both work without cookies.
2. Add that provider's script tag to `index.html`, next to the Cloudflare one.
3. Add the provider's host to the "What leaves your browser" list in `about.html`. Change "No service is set up to receive them, so none are sent today" to say where events go.
4. Add the host to the allowed list in the browser test "this whole visit … only contacted the hosts the privacy notice lists". That test fails otherwise, on purpose.
5. Check in DevTools that `FiscalLensAnalytics.recent` matches what the provider receives.

## 4. Failure modes at a glance

| What fails | What happens |
|---|---|
| LegiScan down or rate limited | The run retries, then stops early. The site keeps the last good data, and the "out of date" notice appears once the data is 12 h old. |
| The AI model fails for some bills | Those bills show "Summary pending" and are retried next run. |
| The sync writes bad data | Validation fails, nothing is committed, and GitHub emails the owner. |
| A scheduled run is skipped by GitHub | `last_checked` stops moving; after 12 h readers see the "out of date" notice. |
| The reader goes offline or the request hangs | After 15 s at most: the saved copy with a dated notice, or a clear error with "Try again". |
| `meta.json` is missing or malformed | The list still loads. The "Data checked" line above the list is hidden, bill views say the check time isn't recorded yet, and no staleness notice can be shown. |
| localStorage is full, blocked or cleared | No saved copy: the page works, just without the offline fallback. Saved bills last until the tab closes, and the page says so. |
| A bill's details file is missing, broken or out of step | That bill's History section says so and links to the official history; everything else on the page works. The sync adds or refetches the file from its spare budget. |
| An analytics script is blocked | Nothing. Events stay in memory only. |
| Clipboard access is blocked | "Copy link" says to copy the address bar instead, and no event is recorded. The bill reference, the citation and a report say to select the text and copy it; only the report records that, as `report_copy_failed`. |

## 5. Tests

- `python -m unittest discover -s tests`:
  - `test_fetch_bills.py`: session matching, status codes, pending summaries and their retry, `last_checked` and `last_changed`, a bad master list, one bill failing (`stale_since`), 429 handling, the call budget, the latest action and its chamber, details files (history order, re-referrals, votes, links, backfill and its budget), the current committee, sponsors with IDs, summary reuse, and that errors never include the API key.
  - `test_validate_bills.py`: the publishing gate, including the latest-action fields, committees, sponsors and details files.
  - `test_roadmap.py`: the roadmap tracker.
- `python tests/run_browser_tests.py`: the loading states, saved-copy fallback, overlapping loads, freshness notices, deep links, empty states and every event above. It also covers the chamber, type and committee filters, sponsor lists (including two members with the same name), each bill's history in every state, search aliases, the list in the address, Back and Forward, saved bills (including blocked storage), the CSV download, the latest-action lines, the session banner, resolutions, the "Jump to" list, the guide, and a 2,000-bill list (batches, Show more, keyboard reach, a save far down the list). It checks that a full visit only contacts the hosts the privacy notice lists, and saves only the three listed keys.
- `python tests/perf_list.py`: times 30 filter changes with 2,000 bills on a slowed phone (see [PERFORMANCE.md](PERFORMANCE.md)). Not part of the regular checks, because its times depend on the computer.
