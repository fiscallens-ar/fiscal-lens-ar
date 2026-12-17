# Data, caching and usage events

This file covers how bill data gets from LegiScan to a reader's screen, and what the page does when any step fails. It also covers the five usage events and how they protect privacy.

```
LegiScan ─> scripts/fetch_bills.py ─> scripts/validate_bills.py ─> git commit ─> GitHub Pages ─> browser
            (GitHub Actions, every 6 h)  (blocks bad data)          data/bills.json             (keeps a saved
                                                                    data/meta.json               copy for 14 days)
```

**The one rule behind all of it:** readers never call LegiScan or the AI model. They download two static files, so a link shared widely costs the API nothing, and the site can't run out of quota.

## 1. Server side: the sync

`.github/workflows/update_bills.yml` runs `scripts/fetch_bills.py` at minute 17 of every sixth hour. That's 4 runs a day; minute 17 is used because GitHub drops scheduled runs at the top of the hour when it is busy. It can also be started by hand from the Actions tab. Only one sync runs at a time.

### Keeping LegiScan requests low (rate limiting)

| Step | Requests | Rule |
|---|---|---|
| Find the 2027 regular session | 1 | If no session matches, or more than one could, nothing is written. |
| Master list of bills | 1 | If it is empty or malformed, nothing is written. |
| Details for one bill | 1 per bill | **Only when the bill's `change_hash` or last action date changed.** At most `MAX_DETAIL_CALLS` per run (default 150). Bills over the budget keep their old record and old hash, so the next run picks them up. |
| Bill text | 0 by default | Only with `FETCH_BILL_TEXT=1`. |

- **A run where no bill changed costs 2 requests.** The worst case is 152, plus bill text if that option is on.
- **Retries:** timeouts, HTTP 429 and 5xx responses are retried up to 3 times, with growing waits.
- **Rate limited:** if LegiScan still answers 429 (rate limited), no more detail calls are made in that run. The remaining bills wait for the next run.
- **One bill failing doesn't sink the run.** That bill keeps its last good record, gets marked with `stale_since`, and is retried next run.

### AI summaries

- The model (Gemini) is asked for a category, a two-sentence summary and possible arguments. It is not asked about fiscal impact, because it is never given fiscal data.
- A failed summary is published as `summary_status: "pending"` with empty text, not filler, and is retried on the next run even if the bill didn't change.
- At most `MAX_SUMMARY_CALLS` summaries are written per run (default 150).

### The publishing gate

- `scripts/validate_bills.py` checks the new `data/bills.json`, and `data/meta.json` with `--meta`, before anything is committed.
- It also compares against the last published file with `--previous`. A run that would lose already-published bills fails.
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
- `last_changed` moves only when `bills.json` changed.
- **Known cost:** since `last_checked` changes every run, the workflow makes a small bot commit about 4 times a day even when nothing else changed ("chore: record AR bill check (no bill changes)"). The alternative is to deploy Pages from the workflow (GitHub Actions as the Pages source) and stop committing `meta.json`. That is a repository settings change, so it is left for the owner to decide.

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
- The only other thing saved is the theme choice (`fiscalscan-theme`).
- The About page (`about.html`) lists both keys, shows what is saved on the device, and has a button that clears it.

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

Every bill view shows the official arkleg.state.ar.us link, "Copy link" and "Data checked … ".

## 3. Usage events (privacy-first)

`analytics.js` defines exactly five events. Each carries a few short labels, never what a person typed.

| Event | When | Fields |
|---|---|---|
| `bill_opened` | A bill view opens | `bill_id`, `category`, `source` (`list`, `link` or `nav`) |
| `calc_used` | The calculator changed. Recorded once after a 1.2 s pause, or when the view closes. | `bill_id`, `calculator`, `field` (which input, not its value) |
| `link_copied` | "Copy link" worked | `bill_id`, `category` |
| `source_clicked` | An official link was opened | `bill_id`, `kind` (`bill_page` or `bill_text`) |
| `feedback_sent` | A problem report was posted or copied | `bill_id`, `kind`, `method` (`github` or `copy`) |

**Never sent:** search text, wages, hours, report text, or anything else a person typed.

**Guards built into the code:**
- **Fixed names.** An unknown event name is refused, so a typo can't create a sixth metric.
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
| localStorage is full, blocked or cleared | No saved copy: the page works, just without the offline fallback. |
| An analytics script is blocked | Nothing. Events stay in memory only. |
| Clipboard access is blocked | "Copy link" says to copy the address bar instead, and no event is recorded. |

## 5. Tests

- `python -m unittest discover -s tests`:
  - `test_fetch_bills.py`: session matching, status codes, pending summaries and their retry, `last_checked` and `last_changed`, a bad master list, one bill failing (`stale_since`), 429 handling, the call budget, and that errors never include the API key.
  - `test_validate_bills.py`: the publishing gate.
  - `test_roadmap.py`: the roadmap tracker.
- `python tests/run_browser_tests.py`: the loading states, saved-copy fallback, overlapping loads, freshness notices, deep links, empty states and every event above. It also checks that a full visit only contacts the hosts the privacy notice lists, and saves only the two listed keys.
