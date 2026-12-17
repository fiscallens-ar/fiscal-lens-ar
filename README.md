# FiscalLens AR

A free, independent site that makes 2027 Arkansas General Assembly bills easier to search and understand.

Live site: https://fiscallens-ar.github.io/fiscal-lens-ar/

## How it works

```
LegiScan API ──> scripts/fetch_bills.py ──> Gemini (AI summary) ──> data/bills.json ──> GitHub Pages ──> browser
                 (GitHub Actions, every 6 h)                       data/meta.json            (keeps a saved copy
                                                                   (validated before commit)  for 14 days)
```

- **No backend, no database.** `data/bills.json` is the data store, and git history is its backup and audit trail.
- **Front end:** `index.html` + `app.js` + `styles.css`, plus `interactions.js` (the four small motions) and `analytics.js` (five privacy-first usage events, not sent anywhere yet). Plain HTML, CSS and JavaScript, with no build step. `about.html` explains where the information comes from and what the site stores and sends. `404.html` is the page GitHub Pages shows for a missing address; `favicon.svg` and `og-image.png` are the tab icon and the link-preview image.
- **Design tokens:** colours, corners and icon strokes are CSS variables at the top of `styles.css`. Colours are OKLCH, checked against WCAG AA in both themes; change them there, not in individual rules.
- **Sync:** `.github/workflows/update_bills.yml` runs `scripts/fetch_bills.py`, then `scripts/validate_bills.py`. It commits only if the new data is valid and no published bill went missing. `data/meta.json` records when the data was last checked, so the page can say how fresh it is.
- **Official source:** every bill links to its page on arkleg.state.ar.us. LegiScan is a third-party copy of that data.

More detail:
- [docs/DATA-AND-ANALYTICS.md](docs/DATA-AND-ANALYTICS.md): the sync and its LegiScan budget, the saved copy in the browser, every loading and error state, and the usage events.
- [docs/MICRO-INTERACTIONS.md](docs/MICRO-INTERACTIONS.md): how the motions work, their edge cases, and how to reuse them.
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
python scripts/validate_bills.py               # is data/bills.json safe to publish?
python -m unittest discover -s tests -v        # unit tests: sync script, validator, roadmap tool
python tests/run_browser_tests.py              # ~220 checks against the real page in headless Chrome/Edge
```

You can also watch the browser tests run: start the local server above and open http://localhost:8000/tests/ui-tests.html.

`.github/workflows/checks.yml` runs all three on every push to `main` and on pull requests.

## Update bill data by hand

Set `LEGISCAN_API_KEY` and `LLM_API_KEY` in your environment, then run:

```bash
pip install -r requirements.txt
python scripts/fetch_bills.py
python scripts/validate_bills.py
```

GitHub Actions does the same thing on a schedule, using repository secrets with those two names. Never put either key in a file in this repository.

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

- **Summaries are AI-generated.** At the moment they're written from the bill's title and short description only, not the full bill text, and every summary says so on the page.
- **The "possible arguments" are AI-written** illustrations, not statements by real people or groups.
- **Fiscal impact isn't checked against official fiscal impact statements yet.**

Fixing these at the source is the next milestone (see the audit, M4).
