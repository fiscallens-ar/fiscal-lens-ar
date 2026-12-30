# FiscalLens AR

A free, independent site that makes 2027 Arkansas General Assembly bills easier to search and understand.

Live site: https://fiscallens-ar.github.io/fiscal-lens-ar/

## What readers can do

- **Search in everyday words.** Every word typed has to appear as a whole word, in any order, so "rent" never finds "apprentices"; "quoted words" have to appear together. "Bill", "bills" and "about" are skipped when other words are typed, so "minimum wage bill" works. Bill numbers work however they're typed ("H.B. 1008", "hb1008"). Three kinds of looser match are labelled above the list: another form of a word ("wages" finds "wage"), a longer word that the last word typed starts ("minim" finds "minimum"), and a short, reviewed list of other names for exactly the same thing (ARHOME, HOA, "guns" for "firearm", "kids" for "children" and a few more), in either form of the word, for bills that use the other name. "Show exact words only" turns all three off. A bill with a short title can also be found by a few words its official text uses, such as "CPI" for HB 1014: the note above the list links the section and page that say them, and the words stop counting once the bill has a new text.
- **Filter and sort** by topic, status, chamber (House or Senate), type (bills or resolutions), the committee a bill is waiting in now, and bills with a calculator, by newest action or by bill number. A long list shows 48 bills at a time, with "Show more" and "Show all".
- **See a sponsor's bills.** Each sponsor in a bill view shows their role, party and district, and links to every bill they sponsor in FiscalLens, with "Lead sponsor only". Two members with the same name stay apart.
- **Keep or share a list.** Filters and sort stay in the address, so a reload or a bookmark keeps them. "Copy link to this list" adds the search too.
- **Save bills on this device**, with no account and nothing sent. A saved bill that moved since it was saved says so.
- **Download the list as a spreadsheet file (CSV)**, with official links and when the data was checked.
- **Read a bill:** a plain-English summary, where some bills' sentences link the section and page that say them; for HB 1014, HB 1018, SB 9 and SB 11, a note under it that goes through the text on one question point by point (indexing, a definition, conflicting dates, who pays), quoting the text and linking each point's section; who gains and who pays, where FiscalLens has checked; the official record (type, sponsors, status, latest action and the committee it's in now, each explained, and a citation to copy that names the version and its official text); and its history: the actions by date (with a note when LegiScan's record holds more than FiscalLens keeps), recorded votes, versions of the text, amendments and filed documents. A "Jump to" list moves through the parts. Previous and Next (or the ← and → keys) page through the list, and the browser's Back and Forward buttons work as expected. Printing gives a short brief with the official link.
- **Learn how it works:** `guide.html` covers the 2027 session, how a bill moves, the kinds of measures, a glossary of Arkansas legislative terms and plain meanings of a few words in tax bills.
- **Teach with it:** `classroom.html` is a printable exercise. Students check a claim against HB 1006 and HB 1007, two bills that share a name, find who acts next and cite a provision. Its answer key is dated and folded away until a teacher opens it.

## How it works

```
LegiScan API ──> scripts/fetch_bills.py ──> Gemini (AI summary) ──> data/bills.json ──> GitHub Pages ──> browser
                 (GitHub Actions, every 6 h)                       data/meta.json            (keeps a saved copy
                                                                   data/details/             of the list for
                                                                   (validated before commit)  14 days)
```

- **No backend, no database.** `data/bills.json` is the data store, and git history is its backup and audit trail. Each bill's history is in its own small file, `data/details/HB1008.json`, which the page loads only when that bill is opened. A file keeps a list's newest entries (400 actions, 120 roll calls) and counts what it leaves out, older entries or ones LegiScan sent without a date, and the bill's page then says so and links the official record.
- **Front end:** `index.html` + `app.js` + `styles.css`, plus `interactions.js` (the four small motions) and `analytics.js` (seven privacy-first usage events, not sent anywhere yet). Plain HTML, CSS and JavaScript, with no build step. `about.html` explains where the information comes from and what the site stores and sends. `guide.html` explains how Arkansas bills work. `404.html` is the page GitHub Pages shows for a missing address; `favicon.svg` and `og-image.png` are the tab icon and the link-preview image. `fonts/` holds the three typefaces (Inter, Instrument Serif, JetBrains Mono), with their SIL Open Font License texts, so no page needs a font service.
- **Design tokens:** colours, corners and icon strokes are CSS variables at the top of `styles.css`. Colours are OKLCH, checked against WCAG AA in both themes; change them there, not in individual rules.
- **Sync:** `.github/workflows/update_bills.yml` runs `scripts/fetch_bills.py`, then `scripts/validate_bills.py`, then `scripts/build_text_index.py`, which writes `data/bills.html`: every bill on one plain page for readers without JavaScript, and `scripts/build_feed.py`, which writes `data/feed.xml`: an Atom feed of filings, new text versions and other actions that needs no account. Then `scripts/build_bill_pages.py` writes a page per bill in `bills/` and a `sitemap.xml`, so search engines and link previews get each bill's title, status and source without JavaScript. `checks.yml` runs `scripts/check_generated.py`, which rebuilds all of these from the committed data in a temporary folder and fails if a committed one has fallen behind, after a template or a review changed, say, naming the generator to rerun. Once a day `scripts/check_coverage.py` compares the list with the Legislature's own lists of each kind of measure and writes `data/coverage.json`, which the main page reports: measures not here yet, missing after 48 hours, or here but not listed there. A search for a number it names says so, with the comparison's time and the official page. It commits only if the new data is valid and no published bill went missing. `data/meta.json` records when the data was last checked, so the page can say how fresh it is. A summary is written again only when what the AI would be asked changes, so a bill's new action doesn't cost an AI call.
- **Official source:** every bill links to its page on arkleg.state.ar.us. LegiScan is a third-party copy of that data. Once a day, `.github/workflows/check_links.yml` runs `scripts/check_links.py`, which checks that a sample of those links, and the legislature links in the site's own pages, still reach the right page for the 2027 session.
- **Publishing:** `.github/workflows/publish.yml` runs the same checks as `checks.yml` (validation, the generated pages, unit and browser tests) on the exact commit about to go live, for your pushes and for the bot's updates, and publishes GitHub Pages only if they pass. It takes over once Settings → Pages → Source is set to **GitHub Actions**; until then Pages publishes straight from `main` and the workflow only runs the checks. To put an earlier version back, run "Publish the site" by hand with that commit's SHA.
- **Missed updates:** every 3 hours `.github/workflows/check_freshness.yml` reads the live site's `data/meta.json`. If the data has gone two update cycles without a successful check, it opens one GitHub issue saying what's affected and how to recover, and closes it once the data updates. To try it, run "Watch for missed data updates" by hand with "Send a test alert" ticked. Both this and the bot run on GitHub Actions, so an outage of Actions itself would silence both.

More detail:
- [docs/DATA-AND-ANALYTICS.md](docs/DATA-AND-ANALYTICS.md): the sync and its LegiScan budget, the saved copy in the browser, every loading and error state, and the usage events.
- [docs/MICRO-INTERACTIONS.md](docs/MICRO-INTERACTIONS.md): how the motions work, their edge cases, and how to reuse them.
- [docs/PERFORMANCE.md](docs/PERFORMANCE.md): how the list stays responsive with 2,000 bills on a slowed phone, and how to measure it.
- [docs/AUDIT-2026-12-15.md](docs/AUDIT-2026-12-15.md): the full technical audit (December 2026).

## Run locally

The page loads `data/bills.json` with `fetch`, so it has to be served over HTTP:

```bash
python -m http.server 8000
```

Then open http://localhost:8000.

## Tests

No packages to install: the tests use only Python's standard library and a browser you already have (Chrome or Edge).

```bash
python scripts/validate_bills.py --details data/details   # is the data safe to publish?
python -m unittest discover -s tests -v                    # unit tests: sync script, validator, roadmap tool
python tests/run_browser_tests.py                          # ~360 checks against the real page in headless Chrome/Edge
```

`python tests/perf_list.py` times the list with 2,000 bills on a slowed phone. It isn't one of the regular checks, because its times depend on the computer; see [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

You can also watch the browser tests run: start the local server above and open http://localhost:8000/tests/ui-tests.html.

`.github/workflows/checks.yml` runs all three on every push to `main` and on pull requests.

## Update bill data by hand

Set `LEGISCAN_API_KEY` and `LLM_API_KEY` in your environment, then run:

```bash
pip install -r requirements.txt
python scripts/fetch_bills.py
python scripts/validate_bills.py --details data/details
```

GitHub Actions does the same thing on a schedule, using repository secrets with those two names. Never put either key in a file in this repository.

To see which summaries the next run would write before it spends any AI calls (after changing the prompt or the model, say), run `python scripts/fetch_bills.py --dry-run` with only `LEGISCAN_API_KEY` set. It reads LegiScan's master list, lists each bill due with the reason, estimates the input tokens, and writes nothing.

## Calculators: accuracy rule

A calculator appears on a bill **only** if that bill is listed in `VERIFIED_CALCULATORS` in `app.js`, along with the exact provision it models. The `calculator_id` field in `data/bills.json` is ignored on purpose.

To add one:
1. Read the bill text.
2. Record the section, the numbers, the effective date and the text version.
3. Write the math as a pure function with the formula in a comment.
4. Add hand-checked cases to `tests/ui-tests.html`.

If the bill is amended, check it against the new text again.

Calculators are educational estimates, not official fiscal projections, and the page says so.

## AI summaries: what they are and aren't

- **Summaries are AI-generated.** They're written from the bill's full text when every page can be read (`scripts/bill_text.py`), and otherwise from its title and short description only. Every summary says which on the page.
- **The "possible arguments" are AI-written** illustrations, not statements by real people or groups.
- **Section links and notes on the text are AI-written too.** Each is pinned to the text version it was read in (`TEXT_SOURCES` in `app.js`) and disappears when the bill has a new text; no person has checked them, and each says so.
- **A person's check is recorded per bill.** Open the site with `?editor=1` (once; `?editor=0` or "Leave editor mode" turns it off). Open each bill the bar offers, check its topic, summary and possible arguments against the official bill page, tick the box under them, then press "Record … on GitHub" and submit the issue it opens. The "Record summary checks" workflow records each ticked bill that still reads as it did when ticked, answers and closes the issue, and republishes the site. From a terminal, `python scripts/record_reviews.py HB1008` (or `--all`) does the same. The site then says the person who runs FiscalLens checked it, and when, until the bot rewrites any of those parts.
- **Fiscal impact isn't checked against official fiscal impact statements yet.**

Fixing these at the source is the next milestone (see the audit, M4).
