# FiscalLens AR • 2027 improvement roadmap

**150 tasks across 12 categories** · Original 96 planned 16 December 2026 against checkout `6ed3025`. Expanded 21 December 2026 against `c6beb79` and 27 December 2026 against `45a4951`. Scope is the Arkansas 96th General Assembly regular session and readers who may never have followed a bill.

[Competitor comparisons and reader feedback](FISCALLENS-RESEARCH.md) · [Tracker instructions](ROADMAP-APP.md) · [Existing audit](AUDIT-2026-12-15.md)

## What to build first

1. **Protect the public record.** Start with A01, A08, E01 and D01. Confirm the right session, say when it was checked, verify the one calculator and remove unverified fiscal claims at the source.
2. **Give a resident an answer they can check.** Trace SB9 from the current program to the proposal with A02, B05 and B01. Replace the baseline or withdraw the explanation if the evidence changes.
3. **Help people follow the session.** Move from action text and dates to committee referrals and confirmed meetings. Favor a direct link to state alerts while testing demand for a weekly edition.

## 21 December audit and next work

**Start here for the new work.** The original sequence and checkboxes remain in place. Ranks #97–#143 order this second pass without moving earlier assignments. A new P0 can run immediately. Search the tracker for a priority or ID and check **Needs** before starting. A missing Needs line means the work can start independently.

| Order within this pass | Work to start | Why it matters |
| --- | --- | --- |
| P0 · 6 | L09 → B09, A09, A10, K09 → K10 | Let legitimate corrections ship. Remove an incorrect effective date, prevent another bill’s record from being published and keep obsolete copy from sounding verified. |
| P1 · 29 | A11–A14, C09–C10, H09, K11–K12, L10–L12, I09–I10 | Check evidence, versions, counts, privacy and recovery before depending on them. Include E02 from the first pass before extending calculator coverage. |
| P1 · continued | E09–E11, F09–F12, J09–J11, B10–B11, D09–D10 | Make answers findable, operable and reproducible. Use A03 for marked text and B05 for provision links. Keep official sources available when interpretation is uncertain. |
| P2 · 10 | C11, E12, F13, I11, J12–J14, K13, L13–L14 | Improve long histories, reading, sharing, private storage and maintenance. |
| P3 · 2 | K14, K15 | Refine public previews and the meaning of local measurements. |

**Evidence and estimates.** The priority and size at the start of each new description are searchable. P0 means a critical trust or release problem, P1 a high-impact barrier to the core task, P2 a meaningful usability or maintenance gain and P3 a refinement. XS means a tiny edit, S a contained change, M a moderate assignment and L a bounded integration. Split anything larger. D and token estimates retain their original meaning. “Observed” describes the checkout or a rendered path. “Fixture” describes a reproduced failure with synthetic inputs. “Risk”, “Opportunity” and “Preventive” identify reasoned improvements without claiming a live incident. File references use the audited revision.

**What was checked.** The 50 measures were filed, with one draft each and no recorded votes, referrals, amendments or supplements. All 50 used older title-based summaries and had matching copy reviews. None had a v2 document fingerprint. The state comparison in data/coverage.json listed SB14 and SB15 as delayed. These are dated observations, not a live count. Edge 159 at 1366×845, 768×1024 and 375×667 opened all 50 generated pages and all 50 dialogs plus the index, plain list, About, guide and nested 404. Narrow, large-text, no-script, print, keyboard, blocked-resource and axe checks supplemented this pass. The 2,000-record performance test met L05 in all three rounds. Local tests used synthetic data for later stages. Device and screen-reader reviews, production administration, model calls and audience analytics were outside this run.

**Execution checks.** For each change run `python scripts/validate_bills.py --meta data/meta.json --details data/details`, `python -m unittest discover -s tests` and `python tests/run_browser_tests.py` in addition to its specific cases. Serve the static project over HTTP. Exercise both the root and GitHub Pages subpath for URL changes. Regenerate affected outputs from source in a disposable copy before comparing them. Test source outages with fixtures, never by sending a real report. Use the [provider reference](https://api.legiscan.com/dl/LegiScan_API_User_Manual.pdf) and dated state records. If evidence is missing, show the gap. Only a person can supply a new human review.

**Existing work to reuse.** A03 already covers whole-document extraction. F05 and C07 consume that work. E02 already calls for version-based suspension, and E08 needs separate evidence for all three proposals. SB9’s baseline belongs to B01, annual state fiscal tables to D04 and the county transfer to D05. F06 still calls for sponsors on similar-title cards. H02, L03, L04 and L06 have partial implementations or external checks. Keep their current status until their own criteria pass. Physical phones, NVDA and VoiceOver, bilingual review and participant research stay with E04, J03, J05 and J07.

## 27 December reader red-team

**A resident's first visit, on a phone.** A fresh browser at 390×844 opened the list, ran everyday searches, opened HB1008 and read every page. Only problems FiscalLens can fix itself, without new data, accounts, spending or reviewers, became tasks. Ranks #144–#148 follow the second pass.

| Order within this pass | Work to start | Why it matters |
| --- | --- | --- |
| P1 · 3 | F14 → F15, F16 | `HOA`, `guns`, `kids` and `minimum wage bill` found nothing although bills about those things exist. |
| P2 · 1 | F17 | The first-screen calculator shortcut didn't say what it works out. |
| P3 · 1 | I12 | A phone's home-screen bookmark showed a screenshot instead of the brand mark. |
| P2 · 2 | J15, J16 | A voice-control user couldn't say the logo link's name, and in forced colours the search box showed no focus. |

**Second pass, 29 December.** Screen-reader names (axe 4.14 on the list and a bill in both themes, the guide, the classroom exercise and About), keyboard focus, 200% text at 390px, forced colours and a slow connection. Text at 200%, the keyboard path, dark mode and the loading state held up. Two small fixes became J15 and J16, ranks #149–#150.

**Left out on purpose.** Search names that would take a side or change the meaning, such as `school vouchers` for Educational Freedom Accounts, `weed`, `police` and `pension`. A bill's headline that repeats a short summary, which is a layout choice for the owner. A 404 seen only on a local test server, which GitHub Pages replaces with 404.html.

## Reading the estimates

- **#01–#96** is suggested delivery order across categories, considering risk of misleading readers, expressed needs, timing, dependencies and effort. #01–20 focus on trust, #21–42 on session readiness, #43–64 on following bills and #65–96 on expanded coverage. These are sequencing choices, not promised dates. Independent tasks can proceed sooner.
- **D1** small copy or localized UI change. **D2** bounded feature or review. **D3** several components or a new data contract. **D4** complex data integration, subject-matter review or reconciliation. **D5** difficult document processing or several interdependent rules.
- **Tokens** are rough input plus output tokens for a coding assistant to read focused context, implement the scoped change, test and revise once. The five increasing bands are **1–3k**, **3–6k**, **6–12k**, **12–24k**, **24–48k**. Estimates assume prerequisites exist. They exclude recurring AI use per bill, human research, device access, approvals and hosting. A difficult editorial decision can need less code than a routine cross-site change. Large PDF sets or multiple debugging rounds can exceed a band.
- **Needs** lists earlier task IDs. **Complete when** gives a check for the proposed scope. Mark the box only after verifying it. A pilot is complete when the stated pilot passes, not when every measure has been reviewed.
- The checkboxes below are the progress record. The desktop app can sort all categories by rank, difficulty or token budget. Keep IDs stable. Checkmarks do not attest to deployment.

## Choose a work area

Each category started with eight tasks. The totals below include the audit additions. The estimate sums the bands for that category, with no extra allowance for its prerequisites in other categories. The first 20 tasks together span roughly **119k–240k implementation tokens**. The whole list spans **916k–1,839k** if each task is done separately. Use the ranges for planning, not billing.

| Area | Resident question | First two IDs | Estimated tokens |
| --- | --- | --- | --- |
| [A. Bill text and data quality](#a-bill-text-and-data-quality) | Can I trust this version? | A01, A08 | 141–282k |
| [B. Plain-language explanations](#b-plain-language-explanations) | What changes for me? | B05, B01 | 75–150k |
| [C. Bill progress and amendments](#c-bill-progress-and-amendments) | Has it become law? | C04, C01 | 73–147k |
| [D. Public money and fiscal reports](#d-public-money-and-fiscal-reports) | What would the state or my county pay? | D01, D02 | 63–126k |
| [E. Household estimates](#e-household-estimates) | What would this mean for my paycheck? | E01, E02 | 60–120k |
| [F. Search and comparison](#f-search-and-comparison) | Which proposal did I hear about? | F06, F01 | 79–162k |
| [G. Hearings and participation](#g-hearings-and-participation) | When and where can I follow the discussion? | G07, G01 | 51–102k |
| [H. Representatives and votes](#h-representatives-and-votes) | Who sponsored it and how did my member vote? | H01, H02 | 43–87k |
| [I. Following and sharing](#i-following-and-sharing) | What has changed since I last checked? | I05, I01 | 62–126k |
| [J. Accessible reading and learning](#j-accessible-reading-and-learning) | Can I read it on my terms? | J03, J04 | 74–150k |
| [K. Trust and accountability](#k-trust-and-accountability) | Where did this claim come from? | K01, K03 | 77–156k |
| [L. Reliability during session](#l-reliability-during-session) | Will the site keep working during a busy week? | L01, L02 | 129–258k |

**Small tasks to start independently** include C02 (explain prefiling), K01 (link to the project), H01 (find legislators), I05 (existing state notifications), F01 (number variants), F08 (empty results) and K05 (privacy notice). All seven are D1 and estimated at 1–3k each.

## A. Bill text and data quality

- [x] **A01** · #01 · D2 · 3–6k · **Select the 2027 regular session explicitly**
  - The importer takes the first session starting in 2027. Match Arkansas, year and session type before reading any bill IDs.
  - **Complete when** A special session listed first cannot replace the regular session. An ambiguous match leaves the published snapshot intact and reports why.

- [x] **A02** · #05 · D3 · 6–12k · **Identify the latest official text**
  - Keep the source document ID, version label, issue date, URL and content fingerprint. Resolve ties with authoritative ordering, never array position.
  - **Complete when** Shuffled versions still select the same latest text. Conflicting metadata puts the summary on hold and links to the official record.
  - **Needs** A01

- [x] **A03** · #18 · D5 · 24–48k · **Read entire measures with edit marks intact**
  - Replace the optional 12,000-character UTF-8 excerpt with format-aware handling of PDF and text. Account for struck, underlined and scanned material.
  - **Complete when** A multi-page fixture includes the last provision, distinguishes removed from added words and flags unreadable pages. Incomplete input cannot earn a full-text label.
  - **Needs** A02

- [x] **A04** · #07 · D3 · 6–12k · **Distinguish a failed summary from a real one**
  - Replace canned explanations and the default Business & Law category on failure with a visible pending state. Retry pending bills independently of their change hash.
  - **Complete when** Simulate one failed response among three bills. The other two publish, the failed bill has its official link and a later run fills it in without a legislative change.

- [x] **A05** · #17 · D3 · 12–24k · **Track the evidence behind each explanation**
  - Save the input basis, text version, prompt revision, model and generation date. Keep the honest existing title-only label on older records.
  - **Complete when** A detail view distinguishes legacy, full-text and pending records. A changed source cannot silently inherit the previous version’s explanation.
  - **Needs** A02, A04

- [x] **A06** · #40 · D4 · 12–24k · **Refresh only summaries that need work**
  - Separate changes to votes or sponsors from text revisions. Add a dry run reporting stale IDs, estimated input tokens, quota and batch size before any model call.
  - **Complete when** An action-only change costs zero model calls. A text or prompt change queues a bounded batch and a second run resumes without duplicates.
  - **Needs** A05

- [x] **A07** · #41 · D4 · 12–24k · **Reconcile coverage with Arkansas records**
  - Compare session-qualified IDs against the state’s filing lists. Count House bills, Senate bills and resolutions independently, with a cutoff time for ordinary feed lag.
  - **Complete when** A missing measure, an extra ID and a delayed record produce different findings. The public coverage note states exclusions and the last comparison time.
  - **Needs** A01

- [x] **A08** · #02 · D2 · 6–12k · **Show the last successful data check**
  - Record successful checks even on no-change runs. Put Arkansas local time and typical six-hour cadence above the list, separately from the last legislative action.
  - **Complete when** A no-change run advances the clock. A failed run leaves it alone. A clock older than two expected cycles prompts readers to verify on the state site.

- [x] **A09** · #99 · D4 · 12–24k · **Reject mismatched provider records before writing**
  - **P0 · L** · Fixture at scripts/fetch_bills.py:962–1090. An HB2 reply with another session and link was accepted under HB1. Compare master session, unique numbers and provider IDs, getBill identity, revision and state URL on both update and backfill. Reject a bad master as a unit. Isolate individual conflicts before model use or file writes.
  - **Complete when** FakeLegiScan tests swap bills, return a blank object, duplicate an ID, change a hash mid-run and return a 2025 link. No mixed records or model calls for bad inputs. A good sibling updates, retained data is flagged and recovery clears the flag.
  - **Needs** A01

- [x] **A10** · #102 · D4 · 12–24k · **Account for every missed record on a successful check**
  - **P0 · L** · Fixture at scripts/fetch_bills.py:1029–1035,1110–1140. A partial master and zero budget advanced the clock with zero stale records. Persist first missed time and reason for absent, rate-limited and deferred changed bills. Count never-fetched IDs separately. In app.js:535 distinguish source check time from record age. Keep the last good files.
  - **Complete when** Run a two-bill fixture with one missing, then zero budget, repeated misses and recovery. No vanished bill or reset age. Counts reconcile with validator and visible notices. Unchanged confirmed bills and pending AI work alone do not count as stale.
  - **Needs** L01

- [x] **A11** · #103 · D3 · 6–12k · **Recheck summary eligibility after backfill**
  - **P1 · M** · Fixture at scripts/fetch_bills.py:1023–26,1085–1108. An outdated summary queued for refresh can acquire a version hold during detail backfill and still call the model. Evaluate the final record again before consuming quota, including retries. Keep pending and hold flags consistent.
  - **Complete when** Unit test an old prompt plus a v1 backfill with a same-day tie. Zero calls for the held item, a valid sibling still gets its slot and the validator accepts the batch. Resolve versions and confirm one successful retry.
  - **Needs** A06

- [x] **A12** · #104 · D4 · 12–24k · **Make missing or ambiguous versions visible before selection**
  - **P1 · L** · Risk at scripts/fetch_bills.py:457–510. Filtering unlabeled entries, trimming to 60 and using the highest same-day doc_id can conceal uncertainty. The [provider field guide](https://api.legiscan.com/dl/LegiScan_API_User_Manual.pdf#page=36) identifies documents without promising chronological IDs. Resolve against the untrimmed set using verified order or hold. Keep missing labels explicit.
  - **Complete when** Permutation tests cover an undated 61st version, missing type, identical duplicates and conflicting equal-day IDs. No unproven winner reaches the prompt or current-version link. Update the existing tie test to describe the evidence required.
  - **Needs** A02

- [x] **A13** · #105 · D4 · 12–24k · **Verify each state list page before claiming coverage**
  - **P1 · L** · Fixture at scripts/check_coverage.py:61–87 and app.js:514. A wrong-session page or repeated first page passes parsing. Check final URL, kind, session evidence, page number and consistent totals. Treat an exhausted cap or broken pagination as unavailable. Publish the checked kinds and keep the original successful timestamp.
  - **Complete when** Mock redirects, page 1 twice, an overstated total, a valid empty kind and a cap overrun. Only complete traversals advance checked. On first outage, stale comparison or malformed coverage.json no all-covered claim appears. Verify delayed and missing clocks survive.
  - **Needs** A07

- [x] **A14** · #131 · D3 · 6–12k · **Isolate malformed model responses before publication**
  - **P1 · M** · Risk at scripts/fetch_bills.py:729–784. A list-valued category raises during set membership outside the guarded call. Nonempty oversized prose and prohibited dollar claims can reach the batch despite prompt rules. Validate the returned fields at intake and coordinate limits with validate_bills.py. Never log raw prompts or credentials.
  - **Complete when** Mock an array category, missing key, whitespace, overlong answer, invented fiscal figure and valid sibling. Only the affected answer becomes pending. A later valid retry succeeds. Test a legitimate numeric bill ID so ordinary references survive.
  - **Needs** A04

## B. Plain-language explanations

- [ ] **B01** · #14 · D4 · 6–12k · **Show current rules beside the proposal**
  - Pilot a reviewed Before / If adopted comparison for SB9. Source the baseline from dated agency or code material and the change from the exact proposal. Expand ARHOME on first use.
  - **Complete when** A reader can identify what exists today, the proposed change and a source for each. If the baseline cannot be checked, the comparison says so.
  - **Needs** A02

- [ ] **B02** · #20 · D3 · 6–12k · **Lead with one concrete sentence**
  - Replace title fragments with a sentence naming the actor, proposed action and object. Use conditional wording for pending bills and avoid slogans from short titles.
  - **Complete when** Blind review of ten cards identifies the action in at least eight without opening the legal title. Unsupported cards use the official title.
  - **Needs** A03, A05

- [ ] **B03** · #21 · D4 · 12–24k · **Describe who is covered and excluded**
  - Add a short affected-groups section. Separate direct obligations from indirect effects and avoid guessing who qualifies from a headline.
  - **Complete when** A reviewed school measure and a health measure each name the covered group, a boundary or uncertainty, and the relevant section.
  - **Needs** A03, A05

- [ ] **B04** · #22 · D4 · 6–12k · **Show when each provision would start**
  - Extract proposed dates, phase-ins and conditions separately from filing dates. Distinguish an explicit date from a date requiring further interpretation.
  - **Complete when** Test a multi-year change, a conditional start and a measure without a clear date. No pending measure reads as already in force.
  - **Needs** A03, A05

- [x] **B05** · #13 · D3 · 6–12k · **Link each summary section to the evidence**
  - Provide a document version, section number and page reference beside each explanation. Keep the existing official overview link for procedural details.
  - **Complete when** On two bills a reader can get to the right passage in one click or use printed page and section labels if PDF page anchors fail.
  - **Needs** A02

- [x] **B06** · #15 · D2 · 3–6k · **Explain Arkansas legislative terms in place**
  - Write a short, sourced glossary for terms such as engrossed, referred, fiscal impact, appropriation and emergency clause. Explain HB, SB and HJR on first encounter.
  - **Complete when** At least twelve definitions are reachable by keyboard and touch. No definition implies a particular bill must pass or take effect.

- [ ] **B07** · #63 · D4 · 6–12k · **Replace speculative arguments with documented context**
  - Separate attributed statements from neutral questions the text leaves open. Use speaker, date and record links for identifiable positions, with a published selection rule.
  - **Complete when** A bill with one documented view shows one. A bill with none shows a clear gap and factual questions, without generating an opposing quote.

- [ ] **B08** · #19 · D3 · 12–24k · **Build a repeatable summary accuracy review**
  - Create a small set of 12 manually checked bills covering tax indexing, similar titles, an amendment and a resolution. Record required facts and prohibited inferences.
  - **Complete when** A candidate summary that invents a rate change for HB1014 fails. Keep the reviewer’s dated results and rerun the set after prompt changes.

- [x] **B09** · #98 · D3 · 6–12k · **Withdraw unsupported immediate-start claims**
  - **P0 · M** · Observed in data/bills.json:1393 and bills/SB6.html. The summary infers immediate enactment from an emergency clause. [Filed SB6 §3, p. 3](https://arkleg.state.ar.us/Home/FTPDocument?path=/Bills/2027R/Public/SB6.pdf#page=3) specifies July 1, 2027. Remove that inference from title-based copy, also checking HB1040. Guard model intake and validation against recurrence. Leave B04 to extract actual dates and never transfer a review to rewritten words.
  - **Complete when** Search, dialog, print, CSV and regenerated pages no longer repeat unsupported timing. Run an unchanged sync and a model retry with an immediate-effect claim, plus a legitimate emergency-title control. Confirm no invented date or new human credit.
  - **Needs** L09

- [x] **B10** · #120 · D3 · 6–12k · **Explain definitions that change the scope of a proposal**
  - **P1 · M** · Opportunity in HB1018. The broad school-food summary omits how the proposal defines the term. Link its definition, parent-provided food exception and conditions to [§1, pp. 1–2](https://arkleg.state.ar.us/Home/FTPDocument?path=/Bills/2027R/Public/HB1018.pdf#page=2). Use a bill-specific note and one sourced boundary example, separate from the procedural glossary.
  - **Complete when** Show the definition, a case outside the rule and an unresolved case without classifying brands. Browser and fixture checks reach the provision from the term, retain the legal wording and withdraw the note on a version change.
  - **Needs** B05

- [x] **B11** · #121 · D3 · 6–12k · **Expose conflicting dates for the same transition**
  - **P1 · M** · Opportunity in [SB9 §2, p. 2](https://arkleg.state.ar.us/Home/FTPDocument?path=/Bills/2027R/Public/SB9.pdf#page=2). Subsections (a)–(c) use different years for termination, transfer and waiver language. Attach a provision-by-provision discrepancy note to the summary and print brief. Quote dates with their own events and flag what cannot be resolved from the text.
  - **Complete when** A reader can locate the 2027 termination, January 2028 transfer and December 2028 wording separately. Fixture tests keep the discrepancy through reordering and retire it on amendment. No prediction about individual benefits or assumption of a drafting error.
  - **Needs** B05

## C. Bill progress and amendments

- [x] **C01** · #09 · D2 · 3–6k · **Put the latest action in words**
  - Place the official action and its chamber next to the card date. Add a short translation for common actions so two Introduced measures can be distinguished.
  - **Complete when** A referral and a filing on the same day read differently. An unfamiliar action keeps its original wording.

- [x] **C02** · #10 · D1 · 1–3k · **Explain prefiling and session dates**
  - Expand the 96th GA label. Link to the 2027 session calendar and explain why filings from late 2026 are present. Use a session-aware message.
  - **Complete when** Fixtures before opening, during session and after adjournment show appropriate language and the official date source.

- [x] **C03** · #26 · D3 · 6–12k · **Build a chronological action history**
  - Keep reported action order within each date, chamber, associated vote or document and original text. Make corrections traceable.
  - **Complete when** A measure moving between chambers retains both referrals and same-day events. The latest entry agrees with the card.
  - **Needs** C01

- [x] **C04** · #08 · D2 · 3–6k · **Stop treating unknown statuses as introduced**
  - Add an explicit unconfirmed state across the importer, validator, filters and badge. Retain the raw value for maintainers.
  - **Complete when** Missing and new upstream codes stay distinguishable from a genuine introduction. The list remains searchable and the anomaly is reported.

- [x] **C05** · #28 · D4 · 6–12k · **Separate passage, enactment and effective dates**
  - Use verified Arkansas event mappings to describe a chamber vote, final passage, delivery, governor action and effective date. Do not infer enactment from time elapsed.
  - **Complete when** Test a bill passed by one chamber, a veto, a confirmed act and a later start date. Each answers whether the change is law yet, or says what is unknown.
  - **Needs** C03, C04

- [x] **C06** · #27 · D3 · 6–12k · **Give resolutions their own path**
  - Classify measures by type and purpose before showing next steps. Explain proposed constitutional amendments using Arkansas sources relevant to referrals.
  - **Complete when** HJR1001 does not inherit ordinary bill-signing language. An unrelated resolution does not acquire a ballot date merely from its prefix.
  - **Needs** C04

- [ ] **C07** · #64 · D5 · 24–48k · **Show exactly what an amendment changed**
  - Compare successive text versions by section, with clear labels for proposed versus adopted edits. Offer a short reviewed explanation of substantive changes.
  - **Complete when** A renumbered section, a deleted threshold and an amendment filed but not adopted are distinguished. Both source versions remain accessible.
  - **Needs** A03, C03

- [x] **C08** · #87 · D3 · 6–12k · **Connect enacted measures to implementation**
  - Link a confirmed act number to its final text and any published agency implementation guidance. Keep the original proposal URL usable.
  - **Complete when** An enacted fixture resolves by both bill and act number. Obsolete proposal language is marked historical, and missing guidance is explicit.
  - **Needs** C05

- [x] **C09** · #108 · D3 · 6–12k · **Require an exact measure before declaring enactment**
  - **P1 · M** · Fixture at scripts/fetch_bills.py:243,804 and app.js:1759,2296. A fractional status 4.9 maps to Passed and a notice naming HB2 can assign its act to HB1. Parse codes strictly, match the whole measure number and reconcile dated events. Preserve ambiguous notices as raw history.
  - **Complete when** Unit and browser cases cover HB1 versus HB10, shuffled history, conflicting act numbers, a withdrawn override motion and malformed codes. Badge, law row, act search, CSV and generated page agree. Never infer enactment solely from a substring.
  - **Needs** C04, C08

- [x] **C10** · #110 · D3 · 6–12k · **Use one matched history for every bill action**
  - **P1 · M** · Observed with mismatched SB9 details at app.js:2132,2412,2464. History rejects a different change_hash but the contact draft still names its amended version. Centralize the ID and revision check before exposing details to contact, law, reporting, saved changes and version links.
  - **Complete when** Inject conflicting responses before and after a bill switch, reopen the cached view and inspect copied text. No mismatched date, version or act escapes. A matching retry restores all valid fields and preserves a draft.
  - **Needs** C03, A02

- [x] **C11** · #132 · D3 · 6–12k · **Disclose omissions from long legislative histories**
  - **P2 · M** · Risk at scripts/fetch_bills.py:306,365–379,457–554. Caps and malformed entries silently drop earlier activity while README promises every action. Preserve available provider identifiers and counts of omitted rows by kind in detail files. Surface a dated partial-history note and the complete record link.
  - **Complete when** Generate 401 actions, 121 votes and a missing-date item. The newest valid event stays visible, totals reconcile and the reader sees which parts are incomplete. A legacy file with unknown coverage makes no completeness promise. Check size limits and lazy loading.
  - **Needs** C03

## D. Public money and fiscal reports

- [x] **D01** · #04 · D2 · 3–6k · **Remove fiscal guesses from generated data**
  - Stop requesting a fiscal note from the language model. Migrate old placeholders to an explicit unchecked state, preserving the current reader caveat.
  - **Complete when** An old No fiscal note filed string and new unchecked data both display as unchecked. Model output cannot certify that no report exists.

- [ ] **D02** · #23 · D4 · 12–24k · **Find official fiscal impact statements**
  - Check whether the provider supplies Arkansas supplements. Where it does not, use verified state links or reviewed entries keyed by session and measure.
  - **Complete when** Demonstrate an attached report, a successful search with no document found and an unavailable source. Record a date, issuing office and source for each found item.
  - **Needs** D01

- [ ] **D03** · #24 · D3 · 6–12k · **Match a fiscal report to its bill version**
  - Compare report references with the current text. Keep earlier reports in history, including cases where the report does not identify a version.
  - **Complete when** A post-report amendment produces a prominent older-version or unknown-match warning before any dollar amount.
  - **Needs** D02, A02

- [ ] **D04** · #61 · D4 · 12–24k · **Translate fiscal tables into annual effects**
  - Display signed revenue and spending changes by fiscal year with units, fund, agency and table/page source. Keep one-time and recurring amounts separate.
  - **Complete when** Two years, a decrease, an explicit zero and an unquantified amount survive a manual tie-out to the published table.
  - **Needs** D03

- [ ] **D05** · #70 · D4 · 6–12k · **Explain effects on local government**
  - Identify whether a change affects state, county, city or school finances. Use SB6 as a research case for distinguishing a transfer from additional statewide revenue.
  - **Complete when** A worked example reconciles both sides of a transfer without double counting. A missing county breakdown stays unknown.
  - **Needs** D04

- [ ] **D06** · #71 · D3 · 6–12k · **Separate spending authority from actual spending**
  - Give appropriation measures a short explainer showing authorized ceiling, funding source, period and any documented conditions. Avoid presenting a ceiling as expenditure.
  - **Complete when** A reviewed appropriation and a general policy bill render different fields. Actual expenditure is shown only with a separate source.
  - **Needs** A03

- [ ] **D07** · #62 · D2 · 3–6k · **Explain uncertainty in estimates**
  - Surface report assumptions, ranges and unavailable inputs. Define terms like indeterminate and distinguish them from a finding of no fiscal impact.
  - **Complete when** Readers see a range as a range. An unquantified cost never appears as zero or as a precise household bill.
  - **Needs** D02

- [ ] **D08** · #72 · D2 · 3–6k · **Find bills with fiscal evidence**
  - Add a filter for official report available, unchecked, earlier version and checked without a report. Show date and coverage counts with the filter.
  - **Complete when** Each sample state returns the correct IDs. A failed lookup cannot enter the checked-without-report group.
  - **Needs** D03

- [x] **D09** · #122 · D3 · 6–12k · **Explain private utility cost shifts without predicting bills**
  - **P1 · M** · Opportunity in data/bills.json SB11 and app.js soWhat. The summary compresses cost allocation into one general claim. Use [SB11 §2, pp. 2–3](https://arkleg.state.ar.us/Home/FTPDocument?path=/Bills/2027R/Public/SB11.pdf#page=2) to distinguish incremental and embedded cost, who could pay, and discretion over credits. Separate this evidence from state-budget reports.
  - **Complete when** Test the sourced example on a phone and in print. The record distinguishes operator, utility, other customers and regulator, shows what is conditional and offers no household savings figure. A text mismatch suppresses the example.
  - **Needs** B05

- [x] **D10** · #123 · D3 · 6–12k · **Distinguish tax indexing from a change in tax rates**
  - **P1 · M** · Opportunity at about.html:107 and HB1014. Its explanation reports missing details. Walk through [HB1014 §§2–4](https://arkleg.state.ar.us/Home/FTPDocument?path=/Bills/2027R/Public/HB1014.pdf#page=2) with the proposed index, cap, effective tax year and separate treatment of tables and deduction. Link plain definitions of deduction, rate and tax owed from the brief.
  - **Complete when** Trace each assertion to marked language in the filed version. A text-first example distinguishes inflation adjustment from a new rate, explains the no-increase case and gives no personal saving. Check mobile anchors, print and changed-version suppression. Keep HB1014 out of the calculator registry.
  - **Needs** B05

## E. Household estimates

- [x] **E01** · #03 · D2 · 6–12k · **Record a human review of the wage calculator**
  - Check the HB1008 registry entry against the filed document and applicable baseline. Show review status honestly and suspend the estimate if the review cannot be completed.
  - **Complete when** A dated review records section, version, inputs and independent arithmetic. The published label agrees with the record and never credits AI work to a person.

- [x] **E02** · #06 · D3 · 6–12k · **Suspend estimates after a text change**
  - Key calculator eligibility to the reviewed document fingerprint and session in addition to the ID. Explain why a stale estimate is unavailable.
  - **Complete when** An amendment or missing fingerprint hides the tool and removes it from the calculator filter. An action-only change leaves a matching tool available.
  - **Needs** A02

- [x] **E03** · #35 · D2 · 3–6k · **Prevent misleading wage input conversions**
  - Handle decimal commas, excessive precision and out-of-range values explicitly. Recompute on blur from the same displayed inputs used by the formula.
  - **Complete when** Try 12,50 and 12.349, then change focus. Values are clarified or rejected and never silently inflated or inconsistent with the output.

- [ ] **E04** · #36 · D2 · 3–6k · **Test the reported zero result on real phones**
  - Extend the existing tests with iOS and Android keyboard, paste and bill-switch sequences. The historical report does not establish a current failure.
  - **Complete when** Document device and browser results for clearing, partial decimals, pasting currency and returning to the bill. A blank estimate and a real zero remain distinct.
  - **Needs** E03

- [x] **E05** · #66 · D2 · 3–6k · **Explain the arithmetic behind each result**
  - Add a worked breakdown from wage difference through hours and weeks to annual gross change. Show why someone above the proposed floor sees zero.
  - **Complete when** A hand-calculated example reconciles all periods and shows rounding. Employer amounts never get added to take-home pay.
  - **Needs** E01

- [x] **E06** · #68 · D2 · 3–6k · **Let seasonal workers enter weeks worked**
  - Replace the fixed 52-week assumption with an editable, bounded count. Label monthly amounts as annual averages and preserve the current default.
  - **Complete when** At identical wages and hours, 26 weeks halves the annual figure while weekly change stays constant. Invalid weeks show a clear prompt.
  - **Needs** E05

- [ ] **E07** · #67 · D3 · 6–12k · **Explain when the wage estimate may not apply**
  - Provide a reviewed link to the state’s coverage guidance. Flag situations such as tipped work or overtime before a reader relies on a simple gross-pay calculation.
  - **Complete when** A user can select unsure and reach official guidance. Unsupported cases cannot produce an unqualified estimate. No employment details leave the page.
  - **Needs** E01

- [ ] **E08** · #69 · D5 · 12–24k · **Compare the three wage proposals by year**
  - Review HB1008, HB1009 and HB1010 independently. Use one example schedule, with separate effective dates, phase-ins and references for each bill.
  - **Complete when** A hand-checked comparison includes each distinct year. An unreviewed or superseded version loses its calculation without hiding the other bills.
  - **Needs** E02, E05, B04

- [x] **E09** · #111 · D3 · 6–12k · **Validate a whole pasted wage or schedule**
  - **P1 · M** · Observed at app.js:3666–3694,3804–3872. Removing internal spaces and currency signs converts 12 50 to 1250 and 2$0 hours to 20. A 308-digit input produced Infinity on blur. Use field-specific grammar and bounds before rounding. Keep partial typing editable and explain rejected input beside the field.
  - **Complete when** Browser tests paste those strings, malformed grouping, $12.50, 12,50, 12., zero, blank and excessive precision. Invalid entries never produce plausible amounts or nonfinite output through blur, reset and switching. A genuine zero remains visible.
  - **Needs** E03

- [x] **E10** · #112 · D3 · 6–12k · **Round gross changes once per displayed period**
  - **P1 · M** · Observed at app.js:3632–3641,3822–26,3889. At $11.05 and 20.50 hours the exact weekly increase is $80.975 but renders $80.97. Compute in cents and hundredths of hours with rational scaling. Document nearest cent with half cents up for the illustration. Keep the unrounded base for each period.
  - **Complete when** Check $80.98 weekly and $4,210.70 annual, $11.01 at 3.50 hours gives $60.52 monthly and $11.24 at 31.25 gives $467.42 employer at 7.65%. Compare a cent by quarter-hour grid with an independent decimal reference. Preserve the reviewed example.
  - **Needs** E03

- [x] **E11** · #113 · D2 · 3–6k · **Separate the employer tax assumption from the proposal**
  - **P1 · S** · Observed at app.js:3602,3619,3771. The payers line applies 7.65% to each raise. [HB1008 §2](https://arkleg.state.ar.us/Home/FTPDocument?path=/Bills/2027R/Public/HB1008.pdf#page=2) supplies the wage floor. Cite [IRS Topic 751](https://www.irs.gov/taxtopics/tc751) separately with a check date, covered-wage and wage-base limits. Describe future rates as uncertain.
  - **Complete when** Inspect the top example and calculator together. Readers can tell whose cost is shown, why 6.2% plus 1.45% is illustrative and why 2028 could differ. $3,900 gross remains separate from the $298.35 employer illustration. No take-home estimate.
  - **Needs** E01

- [x] **E12** · #133 · D2 · 3–6k · **Keep slider and typed schedules consistent**
  - **P2 · S** · Observed at app.js:3730–3763,3845–3871. $14.99 and 30.5 hours appear as 15 and 31 on ranges. Zero hours appears as 10. Align allowed values or mark preset controls as separate shortcuts. Offer decimal hours input and expose the actual selection to assistive technology.
  - **Complete when** Test zero, fractional, minimum and maximum fields with keyboard, pointer, blur, reset and bill switching. Range text and displayed result never imply different schedules. Keep the E04 physical-device check separate.
  - **Needs** E03

## F. Search and comparison

- [x] **F01** · #43 · D1 · 1–3k · **Recognize common ways to type a bill number**
  - Normalize dots, spaces, case and hyphens in measure IDs while preserving ordinary phrase searches. Rank exact numbers ahead of partial matches.
  - **Complete when** HB1008, HB 1008 and H.B. 1008 lead to the same record. SB 1 does not silently open SB10.

- [x] **F02** · #45 · D3 · 3–6k · **Search in residents’ vocabulary**
  - Build a small reviewed Arkansas synonym list for program names, common abbreviations and everyday terms. Show which synonym produced a match.
  - **Complete when** ARHOME and the expanded program name both surface SB9. A resident can tell when a match comes from an alias and limit to literal results.

- [ ] **F03** · #86 · D3 · 6–12k · **Support more than one topic per measure**
  - Retain a primary category while adding reviewed secondary tags. Define whether multiple selected topics mean any or all.
  - **Complete when** HB1017 is findable under both insurance and health when verified. Overlap never duplicates a result or inflates the total.

- [x] **F04** · #46 · D2 · 3–6k · **Separate chamber and measure type**
  - Offer House, Senate and measure-type filtering alongside existing category controls. Reflect selections in the mobile count and reset action.
  - **Complete when** A House filter includes HJR1001. A bills-only filter excludes it. Reset restores every eligible item on a narrow screen.

- [ ] **F05** · #96 · D5 · 24–48k · **Search the actual proposal text**
  - Generate a separate section index, loaded only when requested. Return a highlighted passage, version and link, with coverage disclosed for missing text.
  - **Complete when** A term present only near the end of a bill finds its section. The normal search loads no full-text files and incomplete coverage is visible.
  - **Needs** A03

- [x] **F06** · #16 · D2 · 3–6k · **Distinguish bills with the same title**
  - Show ID, sponsor and a verified distinguishing detail for title collisions. Start with HB1022 and HB1024. Never infer that one replaces the other.
  - **Complete when** Both bills can be identified in the list and by screen reader. When the substantive difference is unknown the interface says so.

- [ ] **F07** · #65 · D4 · 6–12k · **Compare related proposals side by side**
  - Let readers compare two measures on audience, requirement, dates, status and citations. Use HB1006 and HB1007 to test similar names and distinct provisions.
  - **Complete when** A reader can distinguish purchase conditions from use conditions using linked evidence. Narrow screens keep each comparison row and its two values together.
  - **Needs** B05, B03, B04

- [x] **F08** · #44 · D1 · 1–3k · **Explain why a search found nothing**
  - Identify whether active filters hide matching bills and offer a way to loosen just those filters. Offer the state search when local coverage is insufficient.
  - **Complete when** A query blocked by a topic displays the hidden match count. Restoring results keeps the query intact. A true miss offers an official lookup.

- [x] **F09** · #114 · D3 · 6–12k · **Match words without unrelated substrings**
  - **P1 · M** · Observed at app.js:1281. Rent finds SB9 through current and car insurance finds Medicare. Match complete normalized tokens and quoted phrases in literal mode and in committed word searches. Define labeled inflection or prefix matches for ordinary typing, including wage and wages. Preserve number normalization and aliases.
  - **Complete when** Run both modes with rent, car insurance, NOL, wages, ARHOME, punctuation, H.B. 1008 and an exact phrase. No interior-word false hits. Recheck tests/perf_list.py at 2,000 records and verify sorting and share URLs.
  - **Needs** F02

- [x] **F10** · #115 · D3 · 6–12k · **Show the beginning of newly filtered results**
  - **P1 · M** · Observed at app.js:1241,1411,3413. From 60% down the list, selecting Business & Law leaves SB3 and the footer visible. On committed filtering, sort, mobile Show and search Enter bring the first result or empty explanation below sticky controls. Preserve focus during typing.
  - **Complete when** Repeat at 375×667 and desktop with reset, a shorter list and a miss. The first answer is in view. Saving a bill, incremental typing, opening more results and Back still preserve position. Check reduced motion.
  - **Needs** I04

- [x] **F11** · #124 · D3 · 6–12k · **Find short-title bills by a verified provision**
  - **P1 · M** · Observed at app.js:355. Income tax finds HB1033 alone and CPI finds nothing although HB1014 §§2–3 address both. Add a small versioned list of sourced subject phrases for short-title records and expose the matching passage label. Keep these distinct from aliases and optional full-text search.
  - **Complete when** Browser tests find HB1014 by income tax, CPI and standard deduction, link the cited section and avoid matching a rate cut. A changed source removes its phrases. No full-text payload loads and one bill counts once.
  - **Needs** B05

- [x] **F12** · #125 · D2 · 3–6k · **Route a missing bill number to the known filing**
  - **P1 · S** · Observed at app.js:514,1518. Coverage names SB14 and SB15 as delayed while a search for SB14 returns zero. Reuse a validated coverage entry in empty and partial-number states. Give the exact state link and comparison date without manufacturing a result.
  - **Complete when** Test SB14, SB 14, SB1, delayed, overdue, unavailable and newly arrived fixtures. A local exact hit supersedes yesterday’s gap, a filtered-out hit keeps its filter recovery and similar numbers cannot impersonate a missing ID.
  - **Needs** A07, F08

- [x] **F13** · #137 · D2 · 3–6k · **Give first-time readers a useful starting point**
  - **P2 · S** · Opportunity at index.html topbar and ledger heading. At 320×640 the inactive Sunday Brief is prominent, the guide is below the list and no bill is visible initially. Put a short independent-project and AI scope line with guide, results jump and calculator discovery near search. Use existing filters, keeping stale warnings visible.
  - **Complete when** At 320px keyboard and touch users can reach the first answer directly, identify the session and open the guide. A calculator shortcut follows the available count and disappears at zero. The prelaunch notice remains reachable without suggesting signup.

- [x] **F14** · #144 · D2 · 3–6k · **Find other names in either form of the word**
  - **P1 · S** · Observed 27 December at app.js aliasVariants and the alias loop in renderBills. `HOA` finds nothing: HB1004 says "homeowners associations" and the alias is matched only as "homeowners association". A plural search such as `guns` never reaches a singular alias either. Let alias names and the words they find take the plural or singular forms other searches already take (F09).
  - **Complete when** `HOA` and `HOAs` find HB1004 with the alias note, a plural search reaches its singular alias, and Exact words only still leaves aliases out.
  - **Needs** F02, F09

- [x] **F15** · #145 · D2 · 3–6k · **Add everyday names for exactly the same thing**
  - **P1 · S** · Observed 27 December. `guns` and `kids` found nothing though HB1023 says "firearm" and SB5 "Children's". Add reviewed groups of exact equivalents only: gun and firearm; kids and children; kid and child; food stamps, SNAP and Supplemental Nutrition Assistance Program; drunk driving, DWI and driving while intoxicated; gas tax and motor fuel tax; car tag and license plate; groceries and food and food ingredients; sports betting and sports wagering. A narrower or wider word, such as handgun for gun, stays out.
  - **Complete when** `guns` finds HB1023 but not the handgun bill HB1035 and `kids` finds SB5, each with the alias note, and Exact words only finds neither.
  - **Needs** F14

- [x] **F16** · #146 · D1 · 1–3k · **Don't require the word "bill" in a search**
  - **P1 · S** · Observed 27 December. `minimum wage bill` finds nothing because HB1008–HB1010 never use the word "bill", though every result is one. Leave "bill", "bills" and "about" out of a search that has other words. Alone, they still search.
  - **Complete when** `minimum wage bill` and `bills about "minimum wage"` find HB1008–HB1010 with exact words on or off, and `bill` alone still finds only bills with a word that starts with it.
  - **Needs** F09

- [x] **F17** · #147 · D1 · 1–3k · **Say what the first-screen calculator works out**
  - **P2 · S** · Observed 27 December at 390px. "Show the bill with a calculator" doesn't say what it calculates, so a resident can't tell whether it concerns them. Name the kind while every available calculator is one kind.
  - **Complete when** The shortcut reads "Show the bill with a minimum wage calculator" while HB1008's is the only one, says "a calculator" when kinds differ, and still follows the count and disappears at zero.
  - **Needs** F13

## G. Hearings and participation

- [x] **G01** · #29 · D3 · 6–12k · **Identify the committee that has the bill**
  - Capture active referral, chamber, committee name and official committee link. Allow filtering by current committee separately from historical appearances.
  - **Complete when** A re-referral updates the filter and current contact target while the old referral remains in history. Unknown assignments are explicit.
  - **Needs** C03

- [x] **G02** · #30 · D3 · 6–12k · **Explain who can act next**
  - Map verified procedural states to a short explanation of the decision maker and possible next action. Separate an expected step from a scheduled event.
  - **Complete when** A pending referral, assigned bill and withdrawn measure each give different guidance. An unknown step links to the record without a prediction.
  - **Needs** G01, C06

- [ ] **G03** · #31 · D4 · 12–24k · **Attach confirmed hearings to each bill**
  - Match official committee agendas by session and exact bill ID. Include Arkansas time, room, meeting source, check time and any contingent start wording.
  - **Complete when** A referral alone never creates a hearing. A time listed as after adjournment remains conditional. A reader can verify the agenda before traveling.
  - **Needs** G01

- [ ] **G04** · #32 · D4 · 6–12k · **Handle postponements and cancellations**
  - Keep event identities across revisions and compare successive agendas. Distinguish a removal, an explicit cancellation and a source outage.
  - **Complete when** A room change updates one event. A withdrawn item loses its upcoming label. A failed fetch shows stale information without asserting cancellation.
  - **Needs** G03

- [ ] **G05** · #53 · D3 · 6–12k · **Offer a short upcoming agenda**
  - Group confirmed items by day and committee, with optional topic filters. Separate an empty schedule from unavailable coverage.
  - **Complete when** A Friday-to-Monday test across midnight Central time lists each measure once per meeting, with postponed items flagged.
  - **Needs** G04

- [ ] **G06** · #52 · D2 · 3–6k · **Link to the correct stream or recording**
  - Match the official video directory to the meeting, chamber and date. Show whether the link is a directory, live stream, replay or specific timestamp.
  - **Complete when** A recording from another day cannot appear as today’s stream. Unverified start times never masquerade as a clip of the bill.
  - **Needs** G03

- [x] **G07** · #25 · D2 · 3–6k · **Prepare a first-time committee visitor**
  - Publish a short Arkansas guide to checking agendas, verifying speaking rules, finding accessibility contacts and organizing a factual comment in the visitor’s own words.
  - **Complete when** The guide links to official instructions and includes a neutral checklist for bill ID, section, lived experience and question. No speaking slot is promised.

- [ ] **G08** · #88 · D3 · 6–12k · **Add confirmed meetings to a calendar**
  - Export a calendar item with Arkansas time, source link and a reminder to recheck the agenda. Explain that downloaded copies do not update automatically.
  - **Complete when** A calendar import retains local time across daylight saving changes. Conditional starts and cancelled hearings do not generate misleading timed events.
  - **Needs** G04

- [x] **G09** · #126 · D2 · 3–6k · **Preserve exceptions on the session calendar**
  - **P1 · S** · Observed at app.js:562–615 and guide.html#session. The [Bureau schedule](https://arkleg.state.ar.us/Home/FTPDocument?path=/assembly/2027/Documents/Session_Important_Dates_2027.pdf) qualifies prefiling by election certification and marks specific extendible deadlines. Attach each condition to its date on both surfaces. Avoid inferring actual extensions.
  - **Complete when** Tie each row to its source page and compare the guide and banner in pre-session and in-session fixtures. A starred deadline shows the recess qualification, an unstarred one does not acquire it and November 16 is never stated unconditionally.
  - **Needs** C02

## H. Representatives and votes

- [x] **H01** · #33 · D1 · 1–3k · **Help residents find both legislators**
  - Link directly to official House and Senate district finders. Explain the difference between district and ZIP code without collecting home addresses.
  - **Complete when** Both paths work on a phone, identify the destination agency and let a reader return to the same proposal.

- [ ] **H02** · #47 · D3 · 6–12k · **Distinguish lead sponsors and cosponsors**
  - Store stable legislator IDs, sponsor roles, chamber and district. Link to session-specific official profiles and filter by primary or any sponsor.
  - **Complete when** Two members with similar names remain distinct. SB12 and SB13 with missing sponsor lists show an unavailable-data message and a source link.

- [ ] **H03** · #77 · D2 · 3–6k · **Show a sponsor’s other proposals**
  - Add a concise session record grouped by sponsorship role, topic and progress. Keep measure counts consistent when sponsors change.
  - **Complete when** A profile opens a reproducible list for that member. Withdrawn sponsorships stay out of current counts and corrections are visible.
  - **Needs** H02

- [x] **H04** · #48 · D4 · 12–24k · **Report what each vote was about**
  - Identify chamber, date, motion and result for published votes. Keep amendments, procedural votes and final passage separate.
  - **Complete when** An amendment that passed and a bill that later failed cannot produce a misleading passed badge. Each tally links to the original roll call.
  - **Needs** C03

- [ ] **H05** · #49 · D3 · 6–12k · **Look up a member’s recorded vote**
  - Provide a name or district lookup within each recorded vote. Preserve explicit absences, abstentions, paired votes and unavailable entries where supplied.
  - **Complete when** Yes, no, absent and no record are distinct. A reader can verify the result against the official record for the exact motion.
  - **Needs** H04, H02

- [ ] **H06** · #51 · D3 · 3–6k · **Connect sponsors to public disclosures**
  - Offer a neutral path to Arkansas campaign filings with election cycle, office and name-match guidance. Explain why a contribution alone does not establish motive or benefit.
  - **Complete when** A verified match reaches the intended filing or a reproducible official search. Ambiguous identities give search instructions without attributing a donor.
  - **Needs** H02

- [x] **H07** · #78 · D2 · 3–6k · **Build a neutral contact reference**
  - Show the official public contact page for the relevant committee or the reader’s representative. Provide the bill ID, version and section as copyable context.
  - **Complete when** The reader chooses a recipient and writes their own message. No automated send, personal address capture or implied endorsement occurs.
  - **Needs** H01, G01

- [x] **H08** · #50 · D2 · 3–6k · **Explain gaps in recorded votes**
  - Distinguish a voice vote, a tally without named votes, missing data and a pending vote. Use source language rather than guessing the reason.
  - **Complete when** A meeting with no roll call cannot generate an all-absent list. Each unavailable state names what was checked and when.
  - **Needs** H04

- [x] **H09** · #109 · D3 · 6–12k · **Preserve unknown outcomes and check roll-call arithmetic**
  - **P1 · M** · Fixture at scripts/fetch_bills.py:328,474,540–545, scripts/validate_bills.py:307 and app.js:2551. An unknown outcome becomes false, fractional counts truncate and 9 yes plus 4 no can accompany total 7. Respect documented 0/1 flags, reject fractional counts and distinguish unavailable adoption from rejection. Preserve the record link.
  - **Complete when** Exercise null, boolean, string, 2, fractional, zero and missing values. Impossible totals raise a validation diagnostic and no confident tally is rendered. Partial counts stay partial. Never deduce passage from arithmetic. Test both votes and amendments.
  - **Needs** H04

## I. Following and sharing

- [x] **I01** · #54 · D3 · 6–12k · **Save bills privately on this device**
  - Add a session-scoped watchlist with a saved-only view. Explain where it lives, how to clear it and what happens in private browsing.
  - **Complete when** Save two bills, reload and remove one. When storage is blocked, the list works for the tab with a visible warning and requires no signup.

- [x] **I02** · #55 · D4 · 12–24k · **Show changes since the last visit**
  - Compare saved action, version and hearing IDs locally. Distinguish legislative movement from a rewritten summary and allow an explicit mark-as-read.
  - **Complete when** A second visit identifies only changed items and the reason. A failed sync cannot mark everything as changed or read.
  - **Needs** I01, C03, A02

- [x] **I03** · #56 · D2 · 6–12k · **Keep searches and filters when sharing**
  - Encode public search terms, sort and filters in a copyable URL. Keep private watchlists and calculator inputs out of shared links.
  - **Complete when** Opening the link in a clean browser reproduces the same ordered list against the same data. Unknown options degrade safely.

- [x] **I04** · #57 · D2 · 3–6k · **Make Back return to the list**
  - Extend the existing bill query links with browser history, list scroll and focus restoration. Group previous/next browsing into one visit.
  - **Complete when** Open a result, move to another bill, press Back and then Forward. The first action restores the filtered list and the second reopens the last bill.
  - **Needs** I03

- [x] **I05** · #34 · D1 · 1–3k · **Point readers to existing state notifications**
  - Offer the state’s daily tracking service as an immediate option alongside the unlaunched Sunday Brief. Clearly explain the separate site and account.
  - **Complete when** A reader can find the state tracking login from a bill, carry the ID over and understand that FiscalLens received no email address.

- [x] **I06** · #83 · D3 · 6–12k · **Offer an account-free updates feed**
  - Generate an Atom feed with separate entries for new filings, amended texts and procedural actions. Each item links back to the measure.
  - **Complete when** A feed reader accepts the file. Repeating a sync produces no duplicates, and editing a summary does not create legislative activity.
  - **Needs** C03, A02

- [ ] **I07** · #84 · D3 · 6–12k · **Publish a sourced Sunday Brief pilot**
  - Try an on-site weekly edition before setting up email. Publish selection criteria, coverage window, changes to watch and a dated archive.
  - **Complete when** One issue links every item to a bill and source. A quiet week can contain fewer than five items. No signup is implied.

- [x] **I08** · #85 · D2 · 3–6k · **Export a dated list for offline review**
  - Download the current filtered results as a spreadsheet-friendly CSV including session, status, latest action, source and data date.
  - **Complete when** Rows match visible IDs and order. Commas, quoted titles and spreadsheet formula-like text are handled safely. Private inputs stay out.
  - **Needs** C01, A08

- [x] **I09** · #128 · D3 · 6–12k · **Show what a copied list will include**
  - **P1 · M** · Observed at app.js:3158–3176,3245. Saved with one item copies a public search of all 50 with only a screen-reader caveat. A 207-character query silently loses its ending. Name the public scope visibly, align input and URL limits and expose a selectable link if clipboard access fails.
  - **Complete when** Try a one-item Saved view and a query of 29 repetitions of “health ” followed by zzzz in a clean profile. No private IDs, no silent truncation and no false success. The recipient gets the stated result count for unchanged data.
  - **Needs** I03

- [x] **I10** · #129 · D3 · 6–12k · **Prevent missing or duplicate text events in the feed**
  - **P1 · M** · Fixture at scripts/build_feed.py:59–65,108–118. Index zero is assumed filed, identical document IDs repeat and a matching bill number admits older details. Compare revisions, use explicit version evidence and deduplicate stable text events before slicing the feed.
  - **Complete when** Parse generated Atom for duplicate IDs, a lone amendment, disputed ordering, mismatched details and two real same-day actions. No invented first filing, no dropped confirmed amendment, stable IDs after reordering and no duplicate entries on repeat runs.
  - **Needs** I06, A12

- [x] **I11** · #138 · D3 · 6–12k · **Respect saved-list changes in other tabs**
  - **P2 · M** · Risk at app.js:2889–2932 and about.html storage controls. Each tab rewrites its entire saved map. An older open bill can restore cleared records. Reconcile storage events and re-read before writing. Keep blocked-storage behavior local.
  - **Complete when** Use two tabs to save different bills, remove one, then clear from About. Counts and visible controls converge. A later save cannot resurrect old selections or mark a change read. Simulate denied storage and keep the tab warning.
  - **Needs** I01

- [x] **I12** · #148 · D1 · 1–3k · **Give the site a home-screen icon**
  - **P3 · S** · Observed 27 December. Pages link only favicon.svg, which iPhones don't use for a home-screen bookmark, so saving FiscalLens there shows a screenshot of the page. Add a 180×180 opaque PNG of the same flag diamond and link it from the list, guide, about and 404 pages and every generated bill page.
  - **Complete when** Those pages link apple-touch-icon.png, the file is a 180×180 RGB PNG that shows the flag diamond, and the generated bill pages still match their generator.

## J. Accessible reading and learning

- [x] **J01** · #79 · D2 · 3–6k · **Create a print-friendly bill brief**
  - Add a print layout with a plain summary, official ID, current status, source URLs and data date. Keep calculator values out by default.
  - **Complete when** A two-page sample prints without clipped dialog content, browser controls or dark backgrounds. A paper reader can locate the original bill.
  - **Needs** A08

- [x] **J02** · #80 · D2 · 3–6k · **Make long bills easy to scan**
  - Add a short contents list for longer detail views, linking directly to impact, history and sources. Keep headings meaningful for screen readers.
  - **Complete when** Keyboard and touch users can jump to the source and return to the title. Short records omit empty destinations.

- [ ] **J03** · #58 · D3 · 6–12k · **Test the complete screen-reader journey**
  - Go beyond automated checks with NVDA and VoiceOver. Cover search announcements, mobile filters, previous/next, closing details and error recovery.
  - **Complete when** Log versions and fix observed blockers. Both testers can identify the new bill after navigation, hear the result count and return to their place.

- [x] **J04** · #59 · D2 · 3–6k · **Support large text on narrow screens**
  - Audit 320 CSS pixels, 200% text size, high zoom and a landscape phone with the keyboard open. Fix clipped filters, focused fields and long legal names.
  - **Complete when** The full search-to-source path remains reachable without sideways page scrolling. Sticky controls leave room for the focused content.

- [ ] **J05** · #89 · D4 · 12–24k · **Pilot reviewed Spanish explanations**
  - Translate the guide, controls and three high-interest briefs with a bilingual reviewer. Distinguish translated explanations from authoritative English text.
  - **Complete when** A reader can switch languages without losing the bill. Each translation has a version, language tag and review date and is flagged when the source changes.
  - **Needs** A05

- [x] **J06** · #90 · D2 · 3–6k · **Create a classroom source-check exercise**
  - Build a printable activity around two similarly named bills. Ask learners to check one claim, identify the next decision maker and cite a provision.
  - **Complete when** A teacher gets a dated answer key and two official links. A student completes the activity without an account or revealing a political position.
  - **Needs** B05, G02

- [ ] **J07** · #81 · D3 · 6–12k · **Check comprehension with new readers**
  - Have five consenting non-specialists use prefiled, amended and enacted examples. Ask what changes, whether it is law, who is affected and how to verify it.
  - **Complete when** Record anonymous task outcomes. Revise any prompt missed by two or more people and retest with new readers. Avoid collecting personal benefit details.
  - **Needs** B01, C05

- [x] **J08** · #82 · D2 · 6–12k · **Offer a usable no-script route**
  - Extend the existing JavaScript notice with a generated text index and state lookup. Include ID, legal title, last check and official link.
  - **Complete when** With scripting disabled, a reader can locate SB9 and reach the correct session. A missing data file still leaves the state lookup available.
  - **Needs** A08

- [x] **J09** · #116 · D3 · 6–12k · **Keep mobile filter focus above the sticky footer**
  - **P1 · M** · Observed in Edge at 375×667. Sort at y613 was behind Show starting at y580. Tab then reached links behind the panel. In app.js:1220–44 and styles.css:3318–3456 reserve scroll space and close on focus exit or keep navigation inside with an obvious exit.
  - **Complete when** Tab and Shift+Tab through every control with transitions on and off. Each focused value is visible. Escape restores the trigger, toggling orientation clears obsolete state and hidden page links cannot capture focus underneath.
  - **Needs** J04

- [x] **J10** · #117 · D3 · 6–12k · **Give each result a native, named opener**
  - **P1 · M** · Observed at app.js:1674–1718. Axe flags article with role=button and the page jumps from h1 to h3. Provide a native button with ID and readable headline in a correctly nested heading. Associate status and latest action as description. Keep selectable text and the full pointer target.
  - **Complete when** Run axe on all 50 cards, then use Enter, Space, pointer, selection and Back. Each card has one visible focus stop. HB1022 and HB1024 have distinguishable names. Recheck batching, sizing and keyboard access to the last record.

- [x] **J11** · #118 · D3 · 6–12k · **Restore focus to something the reader can see**
  - **P1 · M** · Observed at app.js:2662–2707. Escape from a direct SB9 link at 390×844 focused a card around y12308 while the page stayed at the top. Use the visible opener when present. For direct and removed results, reveal a valid return target or focus the visible results heading.
  - **Complete when** Check deep link, filtered-out bill, removal in Saved, Next across a batch, Escape, Close and Back. The active element intersects the unobscured viewport, Tab proceeds logically and a normal list visit keeps its original scroll.
  - **Needs** I04

- [x] **J12** · #134 · D2 · 3–6k · **Recover nested missing links without JavaScript**
  - **P2 · S** · Observed at 404.html:8–17,34–45. With scripts disabled, /fiscal-lens-ar/some/missing/link resolves both recovery links to another missing directory. Provide a subpath-safe no-script route to the list, guide and plain index. Keep the noindex directive.
  - **Complete when** Serve the custom 404 at two nested depths under the production path and at the site root. Activate recovery links with scripts off and on. Each reaches a real page and no loop occurs.
  - **Needs** J08

- [x] **J13** · #135 · D3 · 6–12k · **Prevent clipped filters and overlapping large text**
  - **P2 · M** · Observed in styles.css:668–712,3318 onward. The selected measure type clips at desktop widths and the heading overlaps the count at 320px with doubled text. Reflow select labels and heading groups, including the hidden committee field. Keep long contact and report previews readable at keyboard focus.
  - **Complete when** Check 320, 800, 1024 and 1400 CSS pixels, 100% and 200% text, both themes and system fonts. Assert element bounds and readable selected values in addition to page width. At 320×568 keyboard users can reach the ends of both previews.
  - **Needs** J04

- [x] **J14** · #136 · D2 · 3–6k · **Keep private reading state off printed sheets**
  - **P2 · S** · Observed under print media in styles.css:3862–3954. List print retains Saved and Details controls. A changed brief includes Mark as seen. Suppress device-specific badges, unread markers and controls in paper output while retaining official record warnings.
  - **Complete when** Inspect list and detail PDFs for a saved, changed and stale bill. Private state, controls, wage and drafts are absent. Public source, status, check date and stale warning survive. Check a two-page brief for clipping.
  - **Needs** J01, I01

- [x] **J15** · #149 · D1 · 1–3k · **Name the logo link by the words it shows**
  - **P2 · S** · Observed 29 December with axe 4.14 on every page. The logo link shows "AR FiscalLens" but is named "FiscalLens AR home", so a voice-control user who says what they see can't reach it (WCAG 2.5.3, label in name). Start each name with the visible words, on the hand-written pages and in both page generators.
  - **Complete when** Every page's logo link is named "AR FiscalLens home" or "AR FiscalLens, back to the bill list", axe finds no label-content-name-mismatch on the list, a bill, the guide, the exercise and About, and the generated pages still match their generators.

- [x] **J16** · #150 · D1 · 1–3k · **Keep the search box's focus ring in forced colours**
  - **P2 · S** · Observed 29 December with forced colours emulated, as in Windows contrast themes. The search field shows focus only by a box-shadow and a border colour, which forced colours remove, and the field's own outline is off, so a keyboard user can't see they're in it. Every other stop on the list and in a bill keeps an outline. Draw a system-coloured outline around the field in forced colours.
  - **Complete when** With forced colours on, every Tab stop on the list and in an open bill has an outline on itself or a near ancestor, the search box included, and nothing changes without forced colours.

## K. Trust and accountability

- [x] **K01** · #11 · D1 · 1–3k · **Make project ownership and code visible**
  - Add a concise About link naming the independent project, funding or conflicts as confirmed by its owner, and the current GitHub repository. Explain the site’s limits.
  - **Complete when** From the footer a reader reaches github.com/fiscallens-ar/fiscal-lens-ar and can distinguish FiscalLens from the legislature.

- [x] **K02** · #37 · D2 · 3–6k · **Show how a bill becomes a summary**
  - Publish a plain walkthrough from official filing through LegiScan and AI to the site. Explain refresh lag, input limitations, human checks and possible omissions.
  - **Complete when** One worked example ties each displayed section to its source and review status. The explanation agrees with the current importer and labels.

- [x] **K03** · #12 · D2 · 3–6k · **Let readers report an error from a bill**
  - Provide a correction path carrying bill ID, version and section. Explain public issue visibility, discourage private details and offer a confirmed non-GitHub alternative.
  - **Complete when** Preview a report without submitting. It contains the correct public link and no wage, address, search history or watchlist values.

- [ ] **K04** · #73 · D3 · 12–24k · **Keep corrections through the next sync**
  - Keep reviewed overrides outside bot-generated JSON. Publish a dated explanation of material corrections and link it from the affected bill.
  - **Complete when** A corrected figure survives a no-change run, a new text triggers review and a reader can see what changed without seeing reporter information.
  - **Needs** A02, K03

- [x] **K05** · #38 · D1 · 1–3k · **Publish a short privacy notice**
  - Inventory local storage, Google Fonts, Cloudflare analytics, external links and calculator inputs. Explain what leaves the browser and how to clear saved preferences.
  - **Complete when** Compare the notice to actual network requests and storage on load, search and calculation. Any unsupported privacy claim is removed.

- [x] **K06** · #74 · D2 · 3–6k · **Show the extent of the review backlog**
  - Summarize how many measures have full-text explanations, title-only summaries, pending work and dated human reviews. Keep counts tied to a snapshot.
  - **Complete when** Basis counts reconcile to the total and independent review counts cannot double it. Clicking a count shows exactly those bills.
  - **Needs** A05

- [x] **K07** · #75 · D4 · 6–12k · **Make each bill discoverable outside the app**
  - Generate session-specific static pages with canonical links, individual preview text and a sitemap. Preserve existing query-string links and GitHub Pages subpaths.
  - **Complete when** A crawler without JavaScript reads the correct title, status, date and source. Two bills have distinct previews and a legacy link still works.
  - **Needs** A08

- [x] **K08** · #76 · D2 · 3–6k · **Give readers a reusable citation**
  - Offer a short citation with Arkansas session, bill ID, version, section, date consulted and official URL. Distinguish FiscalLens commentary from primary text.
  - **Complete when** Pasting the citation into plain text identifies the exact document. An unknown version stays labeled and the link still reaches the source.
  - **Needs** B05

- [x] **K09** · #100 · D4 · 12–24k · **Bind human checks to the evidence reviewed**
  - **P0 · L** · Fixture at scripts/record_reviews.py:38–85. A revised title or document with identical prose still earns the old check. Bind new checks to session, source version, title and the existing four fields. Share eligibility rules across app.js, about.html and build_bill_pages.py. Preserve old checks as explicitly limited copy reviews. Never backdate or bulk-upgrade them.
  - **Complete when** Run identical Python and browser cases for action only, amended text, changed title, missing evidence, stale, pending and held. Only a current match counts as a current check. Filters, static notes and counts agree. Recording ineligible checks fails with IDs.
  - **Needs** A05, K06

- [x] **K10** · #101 · D4 · 12–24k · **Keep superseded explanations out of current answers**
  - **P0 · L** · Fixture at app.js:345–362, 1690–1715, 1977–2002 and scripts/build_bill_pages.py:80. Retained summary text can still drive headlines, topical hits and a standalone checked paragraph while an update is held. Define one display policy. Lead with official facts and the reason for the delay, move old copy into explicitly dated history or suppress it. Keep record-age warnings separate.
  - **Complete when** Seed a changed bill with an old unique claim, a hold, a stale record and a new pending bill. Inspect list, search, dialog, no-script page, CSV and print. No old claim appears as current, the source remains usable and a successful refresh removes only the applicable warning.
  - **Needs** A04, K09

- [x] **K11** · #107 · D3 · 6–12k · **Resolve review labels on the first opening**
  - **P1 · M** · Observed on /?bill=SB9 at three widths. app.js:489–501 loads all 50 reviews after opening but leaves both labels absent. about.html:320–345 treats failure as zero. Represent loading, unavailable and empty separately. Refresh only matching note nodes and counts. Ignore older requests.
  - **Complete when** Browser tests delay reviews, switch bills, inject 503, summaries=null, empty and valid responses. A direct link agrees with a reopened bill and About. No stale label, console error, reset wage, lost draft, scroll jump or focus change.
  - **Needs** K06

- [x] **K12** · #127 · D2 · 3–6k · **Correct the privacy and reporting walkthrough**
  - **P1 · S** · Observed at about.html:159–245 versus app.js:3328–3380 and analytics.js. About denies an email channel. Explain what opening a GitHub draft, sending mail, copying a query link and exporting Saved disclose. Separate optional custom events from the independent page beacon. Avoid promises about recipient systems.
  - **Complete when** Preview without sending. Inspect mailto, issue URL, clipboard, CSV, requests and storage using synthetic data with opt-out on and off. Text names the sender-address consequence and distinguishes public posts, local drafts and the unlaunched newsletter. No report or wage in event data.
  - **Needs** K03, K05

- [x] **K13** · #139 · D3 · 6–12k · **Share bill-specific previews through canonical pages**
  - **P2 · M** · Observed at app.js:2647 and index.html:18–30. Copy link emits a query with generic home metadata despite dedicated bill pages. Offer a clearly named permanent summary link alongside the direct interactive route. Retain legacy navigation and the GitHub Pages subpath. Keep print and report links unambiguous.
  - **Complete when** Fetch two copied public summary URLs with scripts disabled. Titles, canonical and preview metadata identify different bills. Each opens the matching interactive view in one action. Direct links still work and neither route carries searches or calculator state.
  - **Needs** K07

- [x] **K14** · #142 · D2 · 3–6k · **Make long official titles useful in search previews**
  - **P3 · S** · Opportunity at scripts/build_bill_pages.py:52–56,84–94. Half of 50 titles exceed 140 characters. Put ID, state, session and a concise neutral subject first in preview fields. Preserve full legal titles in the body and avoid unsourced AI headlines.
  - **Complete when** Generate short, long, identical-title and character-escaping fixtures. Each preview opens with distinguishing context and ends at a word boundary without breaking entities. No canonical changes. Inspect generated markup without claiming a ranking improvement.
  - **Needs** K07

- [x] **K15** · #143 · D2 · 3–6k · **Count report actions accurately without adding tracking**
  - **P3 · S** · Observed at analytics.js and app.js report handlers. feedback_sent is triggered by opening a draft or copying text. Distinguish the observable action from delivery in event names, tests and docs/DATA-AND-ANALYTICS.md. Keep providers optional and payloads bounded.
  - **Complete when** With stub providers verify draft, email and copy events make no delivery claim, failed copy is distinct and typed details never enter payloads. Confirm opt-out and missing-provider behavior without configuring a service.
  - **Needs** K03

## L. Reliability during session

- [x] **L01** · #39 · D4 · 12–24k · **Keep one failed upstream request from blocking the batch**
  - Isolate individual detail failures from whole-session failures. Retain known-good records with visible age and retry transient failures within a fixed limit.
  - **Complete when** A simulated timeout leaves the prior item labeled stale and lets other updates through. An empty or invalid master response cannot overwrite the snapshot.
  - **Needs** A04

- [x] **L02** · #42 · D2 · 3–6k · **Alert maintainers to silent sync gaps**
  - Check the public last-success timestamp independently of the scheduled job. Include the affected source and recovery instructions in the alert.
  - **Complete when** A missed two-cycle window triggers one test notification. A genuine no-change run clears it. A failed run cannot reset the clock.
  - **Needs** A08

- [x] **L03** · #60 · D3 · 12–24k · **Require checks before a Pages release**
  - Confirm the live deployment settings with the maintainer. Gate publishing on validation, unit and browser tests for both human and scheduled updates.
  - **Complete when** A deliberately invalid test build cannot deploy. A valid bot-generated update reaches the same gate and a previous good artifact can be restored.

- [ ] **L04** · #91 · D4 · 24–48k · **Keep the first load small as the session grows**
  - Generate a compact search index and fetch detailed histories on demand. Use snapshot identifiers to prevent mixing two different builds.
  - **Complete when** With 2,000 sample records the compressed initial bill index stays below 500 KB. Direct bill links still work and an old index cannot display a newer mismatched detail.

- [x] **L05** · #92 · D3 · 12–24k · **Keep typing responsive with thousands of bills**
  - Cache normalized search fields and render results in accessible batches instead of rebuilding every card per keystroke. Preserve the full filtered count.
  - **Complete when** On a recorded throttled device profile with 2,000 records, 95% of 30 filter interactions paint within 200 ms. Keyboard users can reach the final result.

- [ ] **L06** · #93 · D4 · 12–24k · **Offer the last good list during an outage**
  - Add a bounded local fallback for a previously loaded public snapshot. Label offline results with their age and suppress time-sensitive claims until refreshed.
  - **Complete when** After a successful visit, disconnect and reload. The list is dated, hearings warn readers to verify, and reconnecting restores fresh data. First visits retain the existing retry path.
  - **Needs** A08, L04

- [x] **L07** · #94 · D2 · 6–12k · **Check source links without hiding bills**
  - Sample official bill, report and agency URLs on a schedule. Check the final session and measure identity as well as HTTP success.
  - **Complete when** A link returning a generic search page or wrong session is flagged. A temporary timeout prompts a retry and never removes the bill.
  - **Needs** A01

- [ ] **L08** · #95 · D3 · 6–12k · **Make releases reproducible and limit write access**
  - Pin workflow actions and Python dependencies to reviewed revisions, document updates and separate read-only generation from the job that publishes validated files.
  - **Complete when** A clean install reproduces the same dependencies. Generation cannot write to the repository and the publishing step accepts only the expected data artifacts.

- [x] **L09** · #97 · D4 · 12–24k · **Let valid data updates pass the browser release checks**
  - **P0 · L** · Fixture at tests/ui-tests.html:2325–2363,2497–2525. One valid SB13 rewrite broke four checks because they assume all reviews still match and no provenance exists. Move behavior tests to deterministic data with explicit matching and nonmatching reviews. Use dataset-independent invariants for the real snapshot. Keep the release gate strict.
  - **Complete when** Run tests/run_browser_tests.py on the checkout and isolated copies with new provenance, a stale review, no reviews, pending text and a suspended calculator. No wait depends on legacy data. A deliberately wrong review label still fails. Use no live services.

- [x] **L10** · #106 · D3 · 6–12k · **Validate the list before replacing a usable browser copy**
  - **P1 · M** · Observed with app.js:191–251,300–337. HTTP 200 containing [] overwrote a cached list of 50 and rendered zero results. Validate network and cached candidates for shape, duplicate IDs, usable records and available metadata consistency before committing. Reject a bad pair together and retain the retry path.
  - **Complete when** Mock empty, malformed, duplicate, wrong-count and valid payloads, both warm and cold. Only a valid replacement changes storage. A fallback names its age, first visits see retry and state lookup, and a genuine zero-result search still works.
  - **Needs** A08

- [x] **L11** · #119 · D3 · 6–12k · **Keep a working lookup during partial startup**
  - **P1 · M** · Observed at index.html noscript, app.js:400–434,1168. Blocking app.js leaves skeletons forever. Failed data plus typing gives zero matches. Missing interactions.js breaks topic arrow keys. Show plain index and state lookup in ordinary markup until ready, gate inactive controls and supply keyboard behavior independently of animation.
  - **Complete when** Block each script, return 404 for bills.json and throttle a successful response. First-time readers can always reach a source. Failed loads never announce zero matches. Success or Retry removes redundant fallback content and restores all keyboard controls.
  - **Needs** J08

- [x] **L12** · #130 · D3 · 6–12k · **Detect impossible clocks and misleading metadata**
  - **P1 · M** · Fixture at scripts/check_freshness.py:32–42. A 2040 last_checked passes as fresh. scripts/validate_bills.py:268–285 checks total but omits session and record counters. Validate session and recomputable totals. Give the watcher and app.js a documented skew tolerance and a distinct unknown-time state.
  - **Complete when** With a fixed clock test slight and large future skew, wrong year, invalid cadence, pending and stale count mismatches, valid no-change and recovery. Broken data cannot look fresh or close an alert. Mock the issue API.
  - **Needs** A08, L02

- [x] **L13** · #140 · D3 · 6–12k · **Verify generated files on ordinary changes too**
  - **P2 · M** · Preventive. Current outputs match, but .github/workflows/checks.yml validates JSON without rebuilding generated content. Rebuild static bills, plain index, feed and sitemap in a temporary directory and compare normalized files, IDs and local anchors. Report the generator to rerun. Do not contact the state in CI.
  - **Complete when** A changed review, orphan page, missing sitemap entry or broken internal guide anchor fails a fixture. A clean checkout is deterministic under LF and CRLF. The check leaves the worktree unchanged and runs in the shared checks job.
  - **Needs** K07, I06

- [x] **L14** · #141 · D3 · 6–12k · **Remove the font dependency from first reading**
  - **P2 · M** · Opportunity at index.html:30–33, guide.html, about.html and scripts/build_bill_pages.py. Remote font stylesheets block rendering and add an external request even for one bill. Compare a system fallback with locally hosted licensed subsets. Retain the existing typography where affordable and update About if requests change.
  - **Complete when** Log requests, transfer bytes and first visible text under simulated slow and offline font delivery. No remote CSS is required for reading. Verify both themes, §, accented names, numeric alignment, filter widths and attribution for any bundled fonts.
