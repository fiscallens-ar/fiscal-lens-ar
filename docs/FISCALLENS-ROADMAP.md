# FiscalLens AR • 2027 improvement roadmap

**96 tasks across 12 categories** · Planned 16 December 2026 against checkout `6ed3025`. Scope is the Arkansas 96th General Assembly regular session and readers who may never have followed a bill.

[Competitor comparisons and reader feedback](FISCALLENS-RESEARCH.md) · [Tracker instructions](ROADMAP-APP.md) · [Existing audit](AUDIT-2026-12-15.md)

## What to build first

1. **Protect the public record.** Start with A01, A08, E01 and D01. Confirm the right session, say when it was checked, verify the one calculator and remove unverified fiscal claims at the source.
2. **Give a resident an answer they can check.** Trace SB9 from the current program to the proposal with A02, B05 and B01. Replace the baseline or withdraw the explanation if the evidence changes.
3. **Help people follow the session.** Move from action text and dates to committee referrals and confirmed meetings. Favor a direct link to state alerts while testing demand for a weekly edition.

## Reading the estimates

- **#01–#96** is suggested delivery order across categories, considering risk of misleading readers, expressed needs, timing, dependencies and effort. #01–20 focus on trust, #21–42 on session readiness, #43–64 on following bills and #65–96 on expanded coverage. These are sequencing choices, not promised dates. Independent tasks can proceed sooner.
- **D1** small copy or localized UI change. **D2** bounded feature or review. **D3** several components or a new data contract. **D4** complex data integration, subject-matter review or reconciliation. **D5** difficult document processing or several interdependent rules.
- **Tokens** are rough input plus output tokens for a coding assistant to read focused context, implement the scoped change, test and revise once. The five increasing bands are **1–3k**, **3–6k**, **6–12k**, **12–24k**, **24–48k**. Estimates assume prerequisites exist. They exclude recurring AI use per bill, human research, device access, approvals and hosting. A difficult editorial decision can need less code than a routine cross-site change. Large PDF sets or multiple debugging rounds can exceed a band.
- **Needs** lists earlier task IDs. **Complete when** gives a check for the proposed scope. Mark the box only after verifying it. A pilot is complete when the stated pilot passes, not when every measure has been reviewed.
- The checkboxes below are the progress record. The desktop app can sort all categories by rank, difficulty or token budget. Keep IDs stable. Checkmarks do not attest to deployment.

## Choose a work area

Each category has eight tasks. The estimate sums the bands for that category, with no extra allowance for its prerequisites in other categories. The first 20 tasks together span roughly **119k–240k implementation tokens**. The whole list spans **622k–1,251k** if each task is done separately. Use the ranges for planning, not billing.

| Area | Resident question | First two IDs | Estimated tokens |
| --- | --- | --- | --- |
| [A. Bill text and data quality](#a-bill-text-and-data-quality) | Can I trust this version? | A01, A08 | 81–162k |
| [B. Plain-language explanations](#b-plain-language-explanations) | What changes for me? | B05, B01 | 57–114k |
| [C. Bill progress and amendments](#c-bill-progress-and-amendments) | Has it become law? | C04, C01 | 55–111k |
| [D. Public money and fiscal reports](#d-public-money-and-fiscal-reports) | What would the state or my county pay? | D01, D02 | 51–102k |
| [E. Household estimates](#e-household-estimates) | What would this mean for my paycheck? | E01, E02 | 42–84k |
| [F. Search and comparison](#f-search-and-comparison) | Which proposal did I hear about? | F06, F01 | 47–96k |
| [G. Hearings and participation](#g-hearings-and-participation) | When and where can I follow the discussion? | G07, G01 | 48–96k |
| [H. Representatives and votes](#h-representatives-and-votes) | Who sponsored it and how did my member vote? | H01, H02 | 37–75k |
| [I. Following and sharing](#i-following-and-sharing) | What has changed since I last checked? | I05, I01 | 43–87k |
| [J. Accessible reading and learning](#j-accessible-reading-and-learning) | Can I read it on my terms? | J03, J04 | 42–84k |
| [K. Trust and accountability](#k-trust-and-accountability) | Where did this claim come from? | K01, K03 | 32–66k |
| [L. Reliability during session](#l-reliability-during-session) | Will the site keep working during a busy week? | L01, L02 | 87–174k |

**Small tasks to start independently** include C02 (explain prefiling), K01 (link to the project), H01 (find legislators), I05 (existing state notifications), F01 (number variants), F08 (empty results) and K05 (privacy notice). All seven are D1 and estimated at 1–3k each.

## A. Bill text and data quality

- [x] **A01** · #01 · D2 · 3–6k · **Select the 2027 regular session explicitly**
  - The importer takes the first session starting in 2027. Match Arkansas, year and session type before reading any bill IDs.
  - **Complete when** A special session listed first cannot replace the regular session. An ambiguous match leaves the published snapshot intact and reports why.

- [ ] **A02** · #05 · D3 · 6–12k · **Identify the latest official text**
  - Keep the source document ID, version label, issue date, URL and content fingerprint. Resolve ties with authoritative ordering, never array position.
  - **Complete when** Shuffled versions still select the same latest text. Conflicting metadata puts the summary on hold and links to the official record.
  - **Needs** A01

- [ ] **A03** · #18 · D5 · 24–48k · **Read entire measures with edit marks intact**
  - Replace the optional 12,000-character UTF-8 excerpt with format-aware handling of PDF and text. Account for struck, underlined and scanned material.
  - **Complete when** A multi-page fixture includes the last provision, distinguishes removed from added words and flags unreadable pages. Incomplete input cannot earn a full-text label.
  - **Needs** A02

- [x] **A04** · #07 · D3 · 6–12k · **Distinguish a failed summary from a real one**
  - Replace canned explanations and the default Business & Law category on failure with a visible pending state. Retry pending bills independently of their change hash.
  - **Complete when** Simulate one failed response among three bills. The other two publish, the failed bill has its official link and a later run fills it in without a legislative change.

- [ ] **A05** · #17 · D3 · 12–24k · **Track the evidence behind each explanation**
  - Save the input basis, text version, prompt revision, model and generation date. Keep the honest existing title-only label on older records.
  - **Complete when** A detail view distinguishes legacy, full-text and pending records. A changed source cannot silently inherit the previous version’s explanation.
  - **Needs** A02, A04

- [ ] **A06** · #40 · D4 · 12–24k · **Refresh only summaries that need work**
  - Separate changes to votes or sponsors from text revisions. Add a dry run reporting stale IDs, estimated input tokens, quota and batch size before any model call.
  - **Complete when** An action-only change costs zero model calls. A text or prompt change queues a bounded batch and a second run resumes without duplicates.
  - **Needs** A05

- [ ] **A07** · #41 · D4 · 12–24k · **Reconcile coverage with Arkansas records**
  - Compare session-qualified IDs against the state’s filing lists. Count House bills, Senate bills and resolutions independently, with a cutoff time for ordinary feed lag.
  - **Complete when** A missing measure, an extra ID and a delayed record produce different findings. The public coverage note states exclusions and the last comparison time.
  - **Needs** A01

- [x] **A08** · #02 · D2 · 6–12k · **Show the last successful data check**
  - Record successful checks even on no-change runs. Put Arkansas local time and typical six-hour cadence above the list, separately from the last legislative action.
  - **Complete when** A no-change run advances the clock. A failed run leaves it alone. A clock older than two expected cycles prompts readers to verify on the state site.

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

- [ ] **B05** · #13 · D3 · 6–12k · **Link each summary section to the evidence**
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

- [ ] **C05** · #28 · D4 · 6–12k · **Separate passage, enactment and effective dates**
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

- [ ] **C08** · #87 · D3 · 6–12k · **Connect enacted measures to implementation**
  - Link a confirmed act number to its final text and any published agency implementation guidance. Keep the original proposal URL usable.
  - **Complete when** An enacted fixture resolves by both bill and act number. Obsolete proposal language is marked historical, and missing guidance is explicit.
  - **Needs** C05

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

## E. Household estimates

- [ ] **E01** · #03 · D2 · 6–12k · **Record a human review of the wage calculator**
  - Check the HB1008 registry entry against the filed document and applicable baseline. Show review status honestly and suspend the estimate if the review cannot be completed.
  - **Complete when** A dated review records section, version, inputs and independent arithmetic. The published label agrees with the record and never credits AI work to a person.

- [ ] **E02** · #06 · D3 · 6–12k · **Suspend estimates after a text change**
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

- [ ] **E05** · #66 · D2 · 3–6k · **Explain the arithmetic behind each result**
  - Add a worked breakdown from wage difference through hours and weeks to annual gross change. Show why someone above the proposed floor sees zero.
  - **Complete when** A hand-calculated example reconciles all periods and shows rounding. Employer amounts never get added to take-home pay.
  - **Needs** E01

- [ ] **E06** · #68 · D2 · 3–6k · **Let seasonal workers enter weeks worked**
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

## G. Hearings and participation

- [ ] **G01** · #29 · D3 · 6–12k · **Identify the committee that has the bill**
  - Capture active referral, chamber, committee name and official committee link. Allow filtering by current committee separately from historical appearances.
  - **Complete when** A re-referral updates the filter and current contact target while the old referral remains in history. Unknown assignments are explicit.
  - **Needs** C03

- [ ] **G02** · #30 · D3 · 6–12k · **Explain who can act next**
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

- [ ] **G07** · #25 · D2 · 3–6k · **Prepare a first-time committee visitor**
  - Publish a short Arkansas guide to checking agendas, verifying speaking rules, finding accessibility contacts and organizing a factual comment in the visitor’s own words.
  - **Complete when** The guide links to official instructions and includes a neutral checklist for bill ID, section, lived experience and question. No speaking slot is promised.

- [ ] **G08** · #88 · D3 · 6–12k · **Add confirmed meetings to a calendar**
  - Export a calendar item with Arkansas time, source link and a reminder to recheck the agenda. Explain that downloaded copies do not update automatically.
  - **Complete when** A calendar import retains local time across daylight saving changes. Conditional starts and cancelled hearings do not generate misleading timed events.
  - **Needs** G04

## H. Representatives and votes

- [ ] **H01** · #33 · D1 · 1–3k · **Help residents find both legislators**
  - Link directly to official House and Senate district finders. Explain the difference between district and ZIP code without collecting home addresses.
  - **Complete when** Both paths work on a phone, identify the destination agency and let a reader return to the same proposal.

- [ ] **H02** · #47 · D3 · 6–12k · **Distinguish lead sponsors and cosponsors**
  - Store stable legislator IDs, sponsor roles, chamber and district. Link to session-specific official profiles and filter by primary or any sponsor.
  - **Complete when** Two members with similar names remain distinct. SB12 and SB13 with missing sponsor lists show an unavailable-data message and a source link.

- [ ] **H03** · #77 · D2 · 3–6k · **Show a sponsor’s other proposals**
  - Add a concise session record grouped by sponsorship role, topic and progress. Keep measure counts consistent when sponsors change.
  - **Complete when** A profile opens a reproducible list for that member. Withdrawn sponsorships stay out of current counts and corrections are visible.
  - **Needs** H02

- [ ] **H04** · #48 · D4 · 12–24k · **Report what each vote was about**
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

- [ ] **H07** · #78 · D2 · 3–6k · **Build a neutral contact reference**
  - Show the official public contact page for the relevant committee or the reader’s representative. Provide the bill ID, version and section as copyable context.
  - **Complete when** The reader chooses a recipient and writes their own message. No automated send, personal address capture or implied endorsement occurs.
  - **Needs** H01, G01

- [ ] **H08** · #50 · D2 · 3–6k · **Explain gaps in recorded votes**
  - Distinguish a voice vote, a tally without named votes, missing data and a pending vote. Use source language rather than guessing the reason.
  - **Complete when** A meeting with no roll call cannot generate an all-absent list. Each unavailable state names what was checked and when.
  - **Needs** H04

## I. Following and sharing

- [x] **I01** · #54 · D3 · 6–12k · **Save bills privately on this device**
  - Add a session-scoped watchlist with a saved-only view. Explain where it lives, how to clear it and what happens in private browsing.
  - **Complete when** Save two bills, reload and remove one. When storage is blocked, the list works for the tab with a visible warning and requires no signup.

- [ ] **I02** · #55 · D4 · 12–24k · **Show changes since the last visit**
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

- [ ] **I06** · #83 · D3 · 6–12k · **Offer an account-free updates feed**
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

- [ ] **J06** · #90 · D2 · 3–6k · **Create a classroom source-check exercise**
  - Build a printable activity around two similarly named bills. Ask learners to check one claim, identify the next decision maker and cite a provision.
  - **Complete when** A teacher gets a dated answer key and two official links. A student completes the activity without an account or revealing a political position.
  - **Needs** B05, G02

- [ ] **J07** · #81 · D3 · 6–12k · **Check comprehension with new readers**
  - Have five consenting non-specialists use prefiled, amended and enacted examples. Ask what changes, whether it is law, who is affected and how to verify it.
  - **Complete when** Record anonymous task outcomes. Revise any prompt missed by two or more people and retest with new readers. Avoid collecting personal benefit details.
  - **Needs** B01, C05

- [ ] **J08** · #82 · D2 · 6–12k · **Offer a usable no-script route**
  - Extend the existing JavaScript notice with a generated text index and state lookup. Include ID, legal title, last check and official link.
  - **Complete when** With scripting disabled, a reader can locate SB9 and reach the correct session. A missing data file still leaves the state lookup available.
  - **Needs** A08

## K. Trust and accountability

- [ ] **K01** · #11 · D1 · 1–3k · **Make project ownership and code visible**
  - Add a concise About link naming the independent project, funding or conflicts as confirmed by its owner, and the current GitHub repository. Explain the site’s limits.
  - **Complete when** From the footer a reader reaches github.com/fiscallens-ar/fiscal-lens-ar and can distinguish FiscalLens from the legislature.

- [ ] **K02** · #37 · D2 · 3–6k · **Show how a bill becomes a summary**
  - Publish a plain walkthrough from official filing through LegiScan and AI to the site. Explain refresh lag, input limitations, human checks and possible omissions.
  - **Complete when** One worked example ties each displayed section to its source and review status. The explanation agrees with the current importer and labels.

- [ ] **K03** · #12 · D2 · 3–6k · **Let readers report an error from a bill**
  - Provide a correction path carrying bill ID, version and section. Explain public issue visibility, discourage private details and offer a confirmed non-GitHub alternative.
  - **Complete when** Preview a report without submitting. It contains the correct public link and no wage, address, search history or watchlist values.

- [ ] **K04** · #73 · D3 · 12–24k · **Keep corrections through the next sync**
  - Keep reviewed overrides outside bot-generated JSON. Publish a dated explanation of material corrections and link it from the affected bill.
  - **Complete when** A corrected figure survives a no-change run, a new text triggers review and a reader can see what changed without seeing reporter information.
  - **Needs** A02, K03

- [x] **K05** · #38 · D1 · 1–3k · **Publish a short privacy notice**
  - Inventory local storage, Google Fonts, Cloudflare analytics, external links and calculator inputs. Explain what leaves the browser and how to clear saved preferences.
  - **Complete when** Compare the notice to actual network requests and storage on load, search and calculation. Any unsupported privacy claim is removed.

- [ ] **K06** · #74 · D2 · 3–6k · **Show the extent of the review backlog**
  - Summarize how many measures have full-text explanations, title-only summaries, pending work and dated human reviews. Keep counts tied to a snapshot.
  - **Complete when** Basis counts reconcile to the total and independent review counts cannot double it. Clicking a count shows exactly those bills.
  - **Needs** A05

- [ ] **K07** · #75 · D4 · 6–12k · **Make each bill discoverable outside the app**
  - Generate session-specific static pages with canonical links, individual preview text and a sitemap. Preserve existing query-string links and GitHub Pages subpaths.
  - **Complete when** A crawler without JavaScript reads the correct title, status, date and source. Two bills have distinct previews and a legacy link still works.
  - **Needs** A08

- [ ] **K08** · #76 · D2 · 3–6k · **Give readers a reusable citation**
  - Offer a short citation with Arkansas session, bill ID, version, section, date consulted and official URL. Distinguish FiscalLens commentary from primary text.
  - **Complete when** Pasting the citation into plain text identifies the exact document. An unknown version stays labeled and the link still reaches the source.
  - **Needs** B05

## L. Reliability during session

- [x] **L01** · #39 · D4 · 12–24k · **Keep one failed upstream request from blocking the batch**
  - Isolate individual detail failures from whole-session failures. Retain known-good records with visible age and retry transient failures within a fixed limit.
  - **Complete when** A simulated timeout leaves the prior item labeled stale and lets other updates through. An empty or invalid master response cannot overwrite the snapshot.
  - **Needs** A04

- [ ] **L02** · #42 · D2 · 3–6k · **Alert maintainers to silent sync gaps**
  - Check the public last-success timestamp independently of the scheduled job. Include the affected source and recovery instructions in the alert.
  - **Complete when** A missed two-cycle window triggers one test notification. A genuine no-change run clears it. A failed run cannot reset the clock.
  - **Needs** A08

- [ ] **L03** · #60 · D3 · 12–24k · **Require checks before a Pages release**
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

- [ ] **L07** · #94 · D2 · 6–12k · **Check source links without hiding bills**
  - Sample official bill, report and agency URLs on a schedule. Check the final session and measure identity as well as HTTP success.
  - **Complete when** A link returning a generic search page or wrong session is flagged. A temporary timeout prompts a retry and never removes the bill.
  - **Needs** A01

- [ ] **L08** · #95 · D3 · 6–12k · **Make releases reproducible and limit write access**
  - Pin workflow actions and Python dependencies to reviewed revisions, document updates and separate read-only generation from the job that publishes validated files.
  - **Complete when** A clean install reproduces the same dependencies. Generation cannot write to the repository and the publishing step accepts only the expected data artifacts.
