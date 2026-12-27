# Performance: a long list on a slow phone

The 2027 session will file well over a thousand bills. This file records how the list was measured with 2,000, what changed to keep it responsive, and how to check it again. It covers roadmap task L05. The last section, on fonts, covers L14.

**The goal (L05):** on a recorded, slowed-down device profile with 2,000 bills, at least 95% of 30 filter changes (29 of them) paint within 200 ms, and keyboard users can still reach the last result.

## How to measure

```bash
python tests/perf_list.py              # 3 rounds, 2,000 bills, CPU slowed 4x
python tests/perf_list.py --verbose    # also print every change's time
python tests/perf_list.py --root PATH  # time another copy of the site, such as an older commit
```

Standard library only, plus the Chrome or Edge you already have, as for the browser tests. It isn't one of the regular checks, because the times depend on the computer.

**What it does:**

1. It serves the site with a made-up list of 2,000 bills. These are the real records copied under new numbers, each given different dates, a status, a committee and sponsors.
2. It opens the list in headless Edge or Chrome as a phone: a 390×844 screen at 3× pixel density, with the processor slowed 4× through the DevTools protocol (Lighthouse's usual mobile setting).
3. It makes 30 filter changes with real key presses, about a quarter of a second apart, as a person would:
   - typing "tax" and deleting it, then "school" and deleting it (18 key presses);
   - moving along the topic chips with → → → and Home (4);
   - ↓ then ↑ on each of the status, committee, chamber and sort menus (8).
4. The browser's Event Timing API times each change from the key press to the next paint, waiting time included. That's the same measure as Interaction to Next Paint (INP). Times come in steps of 8 ms.

## Results

Measured December 18, 2026: Edge 159 on Windows 11, AMD Ryzen 5 3600X, slowed 4×, 2,000 bills, 30 changes per round.

| Version | Within 200 ms | 95th percentile | Slowest |
|---|---|---|---|
| Before (main at `1498489`) | 0 of 28 in each of 2 rounds (it has no committee menu, so 2 changes were skipped) | 5,664–5,824 ms | 6,616–7,448 ms |
| After (this change) | 29, 30 and 30 of 30 | 88–120 ms | 232 ms (one change in the first round, while the page warmed up); otherwise 104 ms |

An earlier run of the same version had 30 of 30 in all three rounds, with a 95th percentile of 88–136 ms and a slowest change of 144 ms. Slowed 6×, it had 27 and 30 of 30 (95th percentile 224 and 144 ms).

**Before**, every key press rebuilt all 2,000 cards, and every date on a card created a new date formatter. A change took 5 to 7 seconds on the slowed phone.

## What changed

1. **The list draws 48 cards at a time.** Under the last card: "Showing 48 of 2,000 bills", a "Show 48 more" button and "Show all 2,000". The count above the list, the CSV and the empty state always use the full filtered list, not just what's drawn.
2. **Keyboard users can reach the last result.**
   - "Show more" moves focus to the first new card.
   - Previous and Next in the bill view page through the whole filtered list, not only the cards drawn. When the bill view closes on a bill further down than what's drawn (after Next, a link or Back), more cards are drawn, so focus returns to its card.
   - "Show all" draws everything.
3. **Cards are kept, not rebuilt.** Each bill's card is built once and reused while nothing on it changes. A redraw moves existing cards into place instead of replacing them, so saving a bill far down the list redraws only that card, and the page doesn't move.
4. **Dates are formatted once.** One shared date formatter, and each date is formatted only the first time it's seen. Creating formatters for every card had been the largest single cost.
5. **Cards far off screen skip layout and paint.** From the 13th card on, `content-visibility: auto` lets the browser skip a card until it scrolls near. Such a card still counts for find-in-page, screen readers and keyboard focus.
   - Until a card is drawn, it holds a typical card's height, measured with the real list: about 282px in two or three columns and 248px in one. `contain-intrinsic-block-size` sets the height inside the padding and border, so the values in `styles.css` are 240px and 216px.
   - The first twelve cards are always drawn in full, so the top of a fresh list is never an estimate.

## Re-check when

- **The card design changes.** Measure real card heights again and update the two values in `styles.css`. A browser test fails if a card that isn't drawn yet differs from a typical card by more than 30px, and another compares the loading placeholders.
- **A filter or sort option is added.** Add it to `interactions()` in `tests/perf_list.py`, keeping 30 changes in total.
- **Rendering changes**, such as what a card shows or how the list is drawn. Run `python tests/perf_list.py` before and after (`--root` times the older copy) and add the numbers here.

## Fonts: reading without a font service (L14)

Until December 27, 2026, every page asked Google Fonts for its typefaces: first a stylesheet from fonts.googleapis.com, which holds back the first paint, then the font files from fonts.gstatic.com. Now the same files (Google Fonts' Latin and Latin Extended files of Inter, Instrument Serif and JetBrains Mono, downloaded December 27, 2026) are in `fonts/` with their licenses, and `styles.css` names them. A browser fetches a file only when a page uses its characters. While a file loads, or if it fails, the text shows in the reader's own fonts (`font-display: swap`).

**How it was measured:** Edge 159 through the DevTools protocol, with the cache off and the site served from this computer. The font requests were answered at once, held back 3 seconds, or blocked. "First text" is the first contentful paint.

| Page | Fonts | First text before | First text after |
|---|---|---|---|
| The list | answered at once | 412 ms | 164 ms |
| | held back 3 s | 3,220 ms | 136 ms |
| | blocked | 188 ms | 192 ms |
| A bill page (HB 1008) | answered at once | 244 ms | 88 ms |
| | held back 3 s | 3,228 ms | 108 ms |
| | blocked | 72 ms | 76 ms |

- **Requests:** the list made 4 font requests (100 KB) to two Google hosts, and now makes 3 (99 KB) to this site. A bill page made 3 (69 KB) and now makes 2 (68 KB). No page loads a stylesheet from another site.
- **Why not the system's fonts:** they would save those 68–99 KB on a first visit, but change how every page looks. The site's own files keep the typography for the same bytes, and a browser keeps them after the first visit.
- **Checked in Edge:** every filter is the same size, to 0.01 px, as with Google's copies, at four widths, two text sizes and both themes. §, accented names and Latin Extended letters (José Peña, Müller, Łukasz, ő, ğ) come from the site's fonts in all four faces. Tabular figures still line up.

**Re-check when** a typeface or weight changes, or the bills start using letters outside Latin and Latin Extended, such as Greek or Vietnamese. Until such a file is added, those letters show in the reader's own fonts. The browser tests check that every file `styles.css` names is a WOFF2 file on this site, and that About links each license.
