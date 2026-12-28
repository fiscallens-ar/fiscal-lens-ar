// Keep in step with CATEGORIES in scripts/fetch_bills.py.
const categories = ["All", "Taxes & Economy", "Business", "Healthcare", "Education", "Crime & Safety", "Government", "Tech & Energy"];

/** The shared motion helpers (interactions.js) and event tracking (analytics.js). Either may be
 *  missing (a blocked or failed script): the page then works without motion or metrics. */
const motion = window.Interactions || null;
const trackEvent = (name, data) => window.FiscalLensAnalytics?.track(name, data) ?? false;

/* ------------------------------------------------------------------ *
 * State
 * ------------------------------------------------------------------ */
let bills = [];
let visibleBills = [];
let activeCategory = "All";
/** The "Saved" view: only bills saved on this device. A view, not a filter, and never in a link. */
let savedOnly = false;
/** Whether a list is on screen. Until one is, the search, filters and list buttons wait, so nothing announces zero matches (L11). */
let listReady = false;
/** How many bills a copied list link opens: the search and filters, without the Saved view. */
let linkBillCount = 0;
/** The list (listStateKey) that the copy message and link box describe; any change clears them. */
let listShareKey = null;
/** Search exact words only, without other names for the same thing (SEARCH_ALIASES). */
let exactOnly = false;
/** A ?status= from the address, applied once the data says which statuses exist. */
let pendingStatusParam = null;
/** A ?committee= or ?sponsor= from the address, applied once the list has loaded. */
let pendingCommitteeParam = null;
let pendingSponsorParam = null;
/** How many bills each sponsor name appears on, for "see their other bills" (older data, names only). */
let sponsorBillCounts = new Map();
/** Sponsors by LegiScan ID (roadmap H02): id -> { id, name, party, district, committee, count, leadCount }. */
let sponsorIndex = new Map();
/** "Bills sponsored by ...": a LegiScan ID, or null. Lead sponsor only when leadOnly. */
let sponsorFilter = null;
let leadOnly = false;
/** A person's checks of bills' AI-written parts (data/reviews.json): bill ID -> { date, fingerprint }. */
let summaryReviews = new Map();
let reviewState = "loading";
let reviewRequest = 0;
/** Editor mode's ticked checks (EDITOR_KEY), or null outside editor mode; and the bills "Open the next one" has shown. */
let editorMarks = null;
const editorShown = new Set();
/** How many of visibleBills have a card on the page (roadmap L05), and for which list. */
let cardsRendered = 0;
let renderedListKey = "";
/** Bills saved on this device (roadmap I01): bill_id -> { savedAt, status, lastActionDate }. */
let savedBills = new Map();
/** "ok", or "blocked" when the browser refuses storage: saved bills then last for this tab only. */
let savedStorage = "ok";
/** Bills found only through another name for the search (SEARCH_ALIASES): bill_id -> the alias used. */
let aliasMatches = new Map();
/** Bills found only through another form of a word typed (F09): bill_id -> [{ typed, word, prefix }], one per word. */
let formMatches = new Map();
/** Bills found only through words of their official text (F11): bill_id -> the TEXT_SOURCES phrases that found them. */
let textMatches = new Map();
/** Set while a history.back() from closing a bill is on its way (see the History section). */
let historyBackPending = false;
/** data/meta.json: when the sync bot last checked LegiScan successfully. Null if unknown. */
let dataMeta = null;
/** data/coverage.json, the last comparison with the Legislature's own lists (A07), once it reads as valid. */
let coverage = null;
/** Where the current list came from: { kind: "network" | "cache" | "fallback", savedAt, reason }. */
let dataSource = null;

/** Page scroll position saved when the bill modal opens, restored on close. */
let scrollBeforeModal = null;
/** Bill currently shown in the modal (used to return focus to its card). */
let currentModalBillId = null;
/** Whether the open bill came from a card (or Back/Forward to one), not from a link: where closing puts focus. */
let openedFromList = false;
/** Keep the exact copy on screen for late review labels, even if the list refreshes underneath it. */
let displayedBill = null;
/** A ?bill= link waiting for the list to load. Cleared if the visitor closes the placeholder first. */
let pendingDeepLink = null;

/**
 * Calculator inputs live here, not in the DOM, so they survive the modal being
 * rebuilt (Previous/Next, closing and reopening a bill). We store the raw strings
 * the user typed so we never rewrite their text while they are editing.
 * Defaults are real starting values, so a calculator never opens blank or at $0.
 */
const CALCULATOR_DEFAULTS = {
  min_wage: { wage: "11.00", hours: "40", weeks: "52" },
};
const calculatorState = {
  min_wage: { ...CALCULATOR_DEFAULTS.min_wage },
};

/* ------------------------------------------------------------------ *
 * DOM references
 * ------------------------------------------------------------------ */
const grid = document.querySelector("#bill-grid");
const searchInput = document.querySelector("#search");
const searchSlot = document.querySelector(".search-slot");
const searchNote = document.querySelector("#search-note");
const statusFilter = document.querySelector("#status-filter");
const sortFilter = document.querySelector("#sort-filter");
const calculatorFilter = document.querySelector("#calculator-filter");
const summaryFilter = document.querySelector("#summary-filter");
const editorBar = document.querySelector("#editor-bar");
const editorStatus = document.querySelector("#editor-status");
const editorNext = document.querySelector("#editor-next");
const editorRecord = document.querySelector("#editor-record");
const chamberFilter = document.querySelector("#chamber-filter");
const typeFilter = document.querySelector("#type-filter");
const committeeFilter = document.querySelector("#committee-filter");
const committeeField = document.querySelector("#committee-field");
const sponsorNote = document.querySelector("#sponsor-note");
const listMore = document.querySelector("#list-more");
const listMoreStatus = document.querySelector("#list-more-status");
const showMoreButton = document.querySelector("#show-more");
const showAllButton = document.querySelector("#show-all");
const sessionBanner = document.querySelector("#session-banner");
const viewSwitch = document.querySelector("#view-switch");
const viewAllButton = document.querySelector("#view-all");
const viewSavedButton = document.querySelector("#view-saved");
const savedCountBadge = document.querySelector("#saved-count");
const savedNote = document.querySelector("#saved-note");
const copyListLinkButton = document.querySelector("#copy-list-link");
const downloadCsvButton = document.querySelector("#download-csv");
const listStatus = document.querySelector("#list-status");
const listLinkBox = document.querySelector("#list-link-box");
const listLinkField = document.querySelector("#list-link");
const clearSearch = document.querySelector("#clear-search");
const categoryFilters = document.querySelector("#category-filters");
const resultsCount = document.querySelector("#results-count");
const dataFreshness = document.querySelector("#data-freshness");
const dataCoverage = document.querySelector("#data-coverage");
const emptyState = document.querySelector("#empty-state");
const modal = document.querySelector("#bill-modal");
const modalContent = document.querySelector("#modal-content");
const modalShell = modal.querySelector(".modal-shell");
const pageHeading = document.querySelector(".ledger-heading h1");
const loadError = document.querySelector("#load-error");
const loadErrorMessage = document.querySelector("#load-error-message");
const loadErrorDetail = document.querySelector("#load-error-detail");
const retryLoad = document.querySelector("#retry-load");
const startupFallback = document.querySelector("#startup-fallback");
const billNotice = document.querySelector("#bill-notice");
const billNoticeText = document.querySelector("#bill-notice-text");
const dataNotice = document.querySelector("#data-notice");
const dataNoticeText = document.querySelector("#data-notice-text");
const dataNoticeRetry = document.querySelector("#data-notice-retry");

const controlBar = document.querySelector(".control-bar");
const listSection = grid.closest("section");
const calculatorShortcut = document.querySelector("#calculator-shortcut");
const jumpToBills = document.querySelector("#jump-to-bills");
const filterToggle = document.querySelector("#filter-toggle");
const filterCount = document.querySelector("#filter-count");
const filterPanel = document.querySelector("#filter-panel");
const filterReset = document.querySelector("#filter-reset");
const filterDone = document.querySelector("#filter-done");
const filterScrim = document.querySelector("#filter-scrim");
// Phones, plus short screens such as a phone held sideways, where a sticky brand bar
// and a two-row filter bar would cover half the screen. Must match styles.css.
const mobileQuery = window.matchMedia("(max-width: 768px), (max-height: 500px)");

/** Official pages. Bill pages use the same URL as the legislature's own quick search. */
const OFFICIAL_BILL_SEARCH_URL = "https://arkleg.state.ar.us/Bills/Search";
const STATE_TRACKING_URL = "https://arkleg.state.ar.us/Bills/TrackingLogin";
const REPORT_ISSUE_URL = "https://github.com/fiscallens-ar/fiscal-lens-ar/issues/new";
/** The non-GitHub way to send a report (roadmap K03), confirmed by the maintainer on 2026-12-21. */
const REPORT_EMAIL = "ricefarmer1113@gmail.com";
/** Editor mode, for the person who runs FiscalLens (open the site with ?editor=1, ?editor=0 to leave): bill ID -> the
 *  evidence fingerprint of what they ticked as checked. .github/workflows/record_checks.yml records issues with this title. */
const EDITOR_KEY = "fiscallens-editor-v1";
const CHECKS_ISSUE_TITLE = "Record summary checks";
/** Ends the text of a link that opens a new tab: the arrow stays on the line of the
 *  word before it, and screen readers hear "opens in a new tab" instead of the glyph. */
/** A bill number inside a sentence, kept on one line ("HB 1008", never "HB" / "1008"). */
const billRef = (id) => `<span class="bill-ref">${escapeHtml(id)}</span>`;
const NEW_TAB_MARK = '&nbsp;<span aria-hidden="true">↗</span><span class="sr-only"> (opens in a new tab)</span>';

/* ------------------------------------------------------------------ *
 * Data loading
 *
 * The site never calls LegiScan. A scheduled GitHub Action writes static
 * snapshots (data/bills.json and data/meta.json), and every visitor reads those
 * from GitHub Pages, so traffic spikes cost LegiScan nothing.
 *
 * On top of that, the last good snapshot is kept in localStorage:
 *  - reused without a request for 5 minutes (reloads and shared links open instantly);
 *  - shown, dated, if a later request fails, for up to 14 days.
 * Each load can be aborted, and a sequence number drops any response that
 * arrives after a newer load started, so a slow old request never overwrites
 * fresher data.
 * ------------------------------------------------------------------ */
/** A loading failure: a plain-language message for visitors, plus a short technical detail. */
class LoadError extends Error {
  constructor(userMessage, detail) {
    super(detail);
    this.userMessage = userMessage;
  }
}

/**
 * Placeholder cards shown while the list loads, shaped like a real card (top row,
 * two headline lines, two title lines, footer) so the swap doesn't jump. The page
 * ships six of these in index.html for the very first paint. Deliberately NOT
 * `.bill-card`: the tests (and anything else) that count `.bill-card` must only
 * ever see real bills.
 */
const SKELETON_CARD = `
  <div class="skeleton-card" aria-hidden="true">
    <span class="skeleton-row"><span class="skeleton-line skeleton-line--id"></span><span class="skeleton-line skeleton-line--chip"></span></span>
    <span class="skeleton-line skeleton-line--title"></span>
    <span class="skeleton-line skeleton-line--title"></span>
    <span class="skeleton-line skeleton-line--title skeleton-line--short"></span>
    <span class="skeleton-line skeleton-line--text"></span>
    <span class="skeleton-line skeleton-line--text skeleton-line--shorter"></span>
    <span class="skeleton-line skeleton-line--foot"></span>
  </div>`;

const SNAPSHOT_KEY = "fiscallens-snapshot-v1";
const SNAPSHOT_REUSE_MS = 5 * 60 * 1000;
const SNAPSHOT_FALLBACK_MS = 14 * 24 * 60 * 60 * 1000;
const SNAPSHOT_MAX_CHARS = 2_000_000; // well inside every browser's localStorage quota
const LOAD_TIMEOUT_MS = 15000;

let loadAttempts = 0;
let loadSequence = 0;
let loadController = null;

/** The saved snapshot, or null if there is none, it is too old, or storage is blocked. */
function readSnapshot() {
  try {
    const saved = JSON.parse(localStorage.getItem(SNAPSHOT_KEY) || "null");
    if (!saved || typeof saved.savedAt !== "number" || listProblem(saved.bills, saved.meta)) return null;
    const age = Date.now() - saved.savedAt;
    if (age < -60000 || age > SNAPSHOT_FALLBACK_MS) return null; // from the future, or stale beyond use
    return saved;
  } catch {
    return null;
  }
}

function saveSnapshot(data, meta) {
  try {
    const text = JSON.stringify({ savedAt: Date.now(), bills: data, meta });
    if (text.length > SNAPSHOT_MAX_CHARS) {
      localStorage.removeItem(SNAPSHOT_KEY); // too big to keep: better none than a truncated one
      return;
    }
    localStorage.setItem(SNAPSHOT_KEY, text);
  } catch {
    // Storage full or blocked: the site works without the saved copy.
  }
}

/** Why a list and its meta can't stand in for a usable one, or "" when they can (roadmap L10). The network's
 * pair and the saved pair are checked alike, and a bad pair is refused together: nothing is saved or shown from it. */
function listProblem(data, meta) {
  if (!Array.isArray(data)) return "data/bills.json is not a JSON list";
  if (data.length === 0) return "the bill list is empty";
  if (!data.every((bill) => bill && typeof bill === "object" && /^[A-Z]{2,4}\d{1,5}$/.test(String(bill.bill_id)) && typeof bill.title === "string")) {
    return "some of its records can't be read";
  }
  if (new Set(data.map((bill) => bill.bill_id)).size !== data.length) return "it lists a bill twice";
  if (meta && "bill_count" in meta && meta.bill_count !== data.length) return `it has ${data.length} bills, but its record says ${meta.bill_count}`;
  return "";
}

/** Fetches data/bills.json. Every failure becomes a LoadError that says what to do next. */
async function fetchBills(signal) {
  let response;
  try {
    response = await fetch("./data/bills.json", { cache: "no-store", signal });
  } catch (error) {
    if (signal?.aborted && signal.reason?.name === "TimeoutError") {
      throw new LoadError("The bill list is taking too long to arrive. Check your connection, then try again.", "timed out after 15 seconds");
    }
    if (signal?.aborted) throw error; // superseded by a newer load; the caller ignores it
    throw new LoadError(
      navigator.onLine === false
        ? "You seem to be offline. Reconnect, then try again."
        : "The bill list didn't arrive. Check your internet connection, then try again.",
      "the network request failed"
    );
  }
  if (!response.ok) {
    throw new LoadError(
      "The site couldn't send the bill list just now. Wait a minute, then try again.",
      `HTTP ${response.status}`
    );
  }
  let data = null;
  try {
    data = await response.json();
  } catch {
    // Not JSON at all; reported just below.
  }
  if (!Array.isArray(data)) {
    throw new LoadError(
      "The bill list couldn't be read. Try again. If it keeps happening, the problem is on our side, not yours.",
      "data/bills.json is not a JSON list"
    );
  }
  return data;
}

/** data/meta.json is optional: without it the page just can't say when the data was checked. */
async function fetchMeta(signal) {
  try {
    const response = await fetch("./data/meta.json", { cache: "no-store", signal });
    if (!response.ok) return null;
    const meta = await response.json();
    return isUsableMeta(meta) ? meta : null;
  } catch {
    return null;
  }
}

function isUsableMeta(meta) {
  return Boolean(meta && typeof meta === "object" && !Number.isNaN(Date.parse(meta.last_checked)));
}

/**
 * Loads the bill list. `preferCache` (first page load only) reuses a snapshot
 * saved in the last five minutes. Retry and tests always go to the network.
 */
async function loadBills({ preferCache = false } = {}) {
  const sequence = ++loadSequence;
  loadController?.abort();
  const controller = new AbortController();
  loadController = controller;
  loadAttempts += 1;

  if (preferCache) {
    const saved = readSnapshot();
    if (saved && Date.now() - saved.savedAt < SNAPSHOT_REUSE_MS) {
      applySnapshot(saved.bills, saved.meta, { kind: "cache", savedAt: saved.savedAt });
      grid.removeAttribute("aria-busy");
      return;
    }
  }

  if (loadError.hidden) {
    showLoading();
  } else {
    // A retry: keep the message (and the focused button) on screen meanwhile.
    retryLoad.textContent = "Trying again…";
    retryLoad.setAttribute("aria-disabled", "true");
  }

  const timer = setTimeout(() => controller.abort(new DOMException("Timed out", "TimeoutError")), LOAD_TIMEOUT_MS);
  try {
    const [data, meta] = await Promise.all([fetchBills(controller.signal), fetchMeta(controller.signal)]);
    if (sequence !== loadSequence) return; // a newer load owns the page now
    const problem = listProblem(data, meta);
    if (problem) throw new LoadError("The bill list that arrived can't be used. Try again. If it keeps happening, the problem is on our side, not yours.", problem);
    saveSnapshot(data, meta);
    applySnapshot(data, meta, { kind: "network" });
  } catch (error) {
    if (sequence !== loadSequence) return; // superseded: stay quiet
    const saved = readSnapshot();
    if (saved) {
      applySnapshot(saved.bills, saved.meta, {
        kind: "fallback",
        savedAt: saved.savedAt,
        reason: error instanceof LoadError ? error.message : "an unexpected error",
      });
    } else {
      dismissBillSkeleton();
      showLoadError(error);
    }
  } finally {
    clearTimeout(timer);
    if (sequence === loadSequence) {
      grid.removeAttribute("aria-busy");
      retryLoad.textContent = "Try again";
      retryLoad.removeAttribute("aria-disabled");
    }
  }
}

/** Puts a loaded list on screen, from the network or a saved copy. */
function applySnapshot(data, meta, source) {
  renderedListKey = ""; // a newly loaded list starts again from its first batch
  setListReady(true);
  startupFallback.hidden = true; // a list is on screen: the way around it is no longer needed
  // Pre-compute display fields once instead of on every render.
  // `calculator` comes only from VERIFIED_CALCULATORS (never from the data file's
  // calculator_id); see the Calculators section for why.
  bills = data
    .filter((bill) => bill && typeof bill.bill_id === "string" && bill.bill_id)
    .map((bill) => {
      const displayId = formatBillId(bill.bill_id);
      const sponsorsText = Array.isArray(bill.sponsors) ? bill.sponsors.join(" ") : "";
      const measure = measureInfo(bill.bill_id);
      const sponsorRefs = readSponsorRefs(bill.sponsor_refs);
      const committee = readCommittee(bill.committee);
      const calculatorOff = calculatorOffReason(bill, meta?.session?.id);
      const sources = TEXT_SOURCES[bill.bill_id];
      return {
        ...bill,
        displayId,
        headline: getPlainHeadline(bill),
        calculator: calculatorOff ? null : VERIFIED_CALCULATORS[bill.bill_id] ?? null,
        calculatorOff,
        textSources: sources && !textChangedReason(sources, bill, meta?.session?.id) ? sources : null,
        summaryPending: bill.summary_status === "pending",
        summaryHold: bill.summary_hold === "text_versions",
        actNumber: Number.isInteger(bill.act_number) && bill.act_number > 0 ? bill.act_number : null,
        chamber: measure.chamber,
        isBill: measure.isBill,
        isConstitutionalAmendment: isConstitutionalAmendment(bill),
        numberKey: billNumberKey(bill.bill_id),
        sponsorRefs,
        sponsorIds: new Set((sponsorRefs || []).filter((ref) => ref.id).map((ref) => ref.id)),
        leadIds: new Set((sponsorRefs || []).filter((ref) => ref.id && ref.type === "primary").map((ref) => ref.id)),
        // undefined: not recorded yet; null: not in a committee now; else { id, name, chamber }.
        committeeInfo: committee,
        committeeKey: committeeKeyOf(committee),
        // displayId lets "HB 1004" (with a space) match as well as "HB1004". Folded
        // (lower case, no punctuation) so "homeowners association" finds "Homeowners' Associations".
        // A pending summary describes an earlier version of the bill, so it finds nothing (K10).
        haystack: ` ${foldText(`${bill.bill_id} ${displayId} ${bill.title} ${bill.summary_status === "pending" ? "" : bill.what_it_does || ""} ${sponsorsText} ${bill.last_action || ""} ${committee?.name || ""}`)} `,
      };
    });
  linkSameTitleBills(bills);
  sponsorBillCounts = new Map();
  bills.forEach((bill) => (Array.isArray(bill.sponsors) ? bill.sponsors : []).forEach((name) => {
    sponsorBillCounts.set(name, (sponsorBillCounts.get(name) || 0) + 1);
  }));
  sponsorIndex = buildSponsorIndex(bills);
  // A ?sponsor= link waited for the list; an ID nobody in the list has is ignored.
  if (pendingSponsorParam !== null) {
    sponsorFilter = sponsorIndex.has(pendingSponsorParam) ? pendingSponsorParam : null;
    if (sponsorFilter === null) leadOnly = false;
    pendingSponsorParam = null;
  } else if (sponsorFilter !== null && !sponsorIndex.has(sponsorFilter)) {
    sponsorFilter = null;
    leadOnly = false;
  }
  detailCache.clear(); // details are matched to this list's change_hash values
  dataMeta = isUsableMeta(meta) ? meta : null;
  dataSource = source;
  // An older copy kept for an outage doesn't get today's comparison; the published list does, fresh or reused.
  if (source.kind === "fallback") {
    dataCoverage.hidden = true;
    coverage = null;
  } else {
    loadCoverage();
  }
  loadReviews();

  const focusWasOnRetry = document.activeElement === retryLoad;
  const fromPlaceholders = Boolean(grid.querySelector(".skeleton-card"));
  loadError.hidden = true;
  buildFilters();
  renderBills({ handoff: fromPlaceholders });
  renderFreshness();
  renderDataNotice();
  renderSessionBanner();
  // The focused Retry button just disappeared: continue from the page heading instead.
  if (focusWasOnRetry) pageHeading.focus({ preventScroll: true });
  resolveDeepLink();
}

/** See listReady. The CSV button also follows the count once a list is shown (renderBills). */
function setListReady(ready) {
  listReady = ready;
  copyListLinkButton.disabled = downloadCsvButton.disabled = !ready;
}

function showLoading() {
  setListReady(false);
  emptyState.hidden = true;
  loadError.hidden = true;
  searchNote.hidden = true;
  listMore.hidden = true;
  grid.setAttribute("aria-busy", "true");
  resultsCount.textContent = "Loading bills…";
  if (!grid.querySelector(".skeleton-card") || grid.querySelector(".bill-card")) {
    grid.innerHTML = SKELETON_CARD.repeat(6);
  }
}

function showLoadError(error) {
  setListReady(false);
  grid.innerHTML = "";
  emptyState.hidden = true;
  searchNote.hidden = true;
  listMore.hidden = true;
  resultsCount.textContent = "";
  // Un-hide first, then fill in: a live region announces text that changes while it is shown.
  loadError.hidden = false;
  startupFallback.hidden = false; // a first visit still reaches every bill: the plain list and the legislature's lookup
  loadErrorMessage.textContent = error instanceof LoadError
    ? error.userMessage
    : "Something went wrong while showing the bills. Try again.";
  const detail = error instanceof LoadError ? error.message : String(error?.message || error);
  loadErrorDetail.textContent = `Technical detail: ${detail}${loadAttempts > 1 ? ` (attempt ${loadAttempts})` : ""}.`;
}

retryLoad.addEventListener("click", () => {
  if (retryLoad.getAttribute("aria-disabled") === "true") return; // already trying
  loadBills();
});
dataNoticeRetry.addEventListener("click", () => loadBills());

/* Freshness: when the data was last confirmed ------------------------ */
/** How far ahead of this device's clock a check time is still believed (roadmap L12): the same 15 minutes as
 * validate_bills.CLOCK_SKEW. Further ahead, a clock is wrong, here or in the data, and when it was checked is unknown. */
const CLOCK_SKEW_MS = 15 * 60 * 1000;
const UNKNOWN_CHECK_TEXT = "When this data was last checked can't be confirmed: the time it gives is ahead of this device's clock";

/** When the data was last checked, or null when that isn't recorded or can't be believed. */
function checkedAt() {
  const checked = dataMeta ? new Date(dataMeta.last_checked) : null;
  return checked && checked.getTime() - Date.now() <= CLOCK_SKEW_MS ? checked : null;
}

/** A check time too far ahead of this device's clock to believe: the unknown-time state, apart from "not recorded". */
const checkTimeAhead = () => Boolean(dataMeta) && new Date(dataMeta.last_checked).getTime() - Date.now() > CLOCK_SKEW_MS;

/** Hours between syncs; anything but 1 to 48 counts as the usual 6, so a bad value can't stretch "fresh". */
function cadenceHours() {
  const hours = Number(dataMeta?.cadence_hours);
  return hours > 0 && hours <= 48 ? hours : 6;
}

function isDataStale() {
  const checked = checkedAt();
  if (!checked) return false;
  const cadence = cadenceHours();
  return Date.now() - checked.getTime() > cadence * 2 * 60 * 60 * 1000;
}

/** "Dec 16, 6:03 PM CST": Arkansas local time, whatever the visitor's own time zone. */
function formatArkansasTime(date) {
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "America/Chicago",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(date);
}

function hoursSince(date) {
  return Math.max(0, Math.floor((Date.now() - date.getTime()) / 3600000));
}

/** When a kept record first missed a refresh (roadmaps L01, A10), or null: its age, apart from the check time. */
function staleSince(bill) {
  return bill?.stale_since && !Number.isNaN(Date.parse(bill.stale_since)) ? new Date(bill.stale_since) : null;
}

/** The line above the list, kept separate from each bill's last legislative action. */
function renderFreshness() {
  const checked = checkedAt();
  if (!checked) {
    const ahead = checkTimeAhead();
    dataFreshness.textContent = ahead ? `${UNKNOWN_CHECK_TEXT}. Check a bill's official page before relying on its status.` : "";
    dataFreshness.hidden = !ahead;
    dataFreshness.classList.toggle("is-stale", ahead);
    return;
  }
  const cadence = cadenceHours();
  dataFreshness.hidden = false;
  dataFreshness.classList.toggle("is-stale", isDataStale());
  // The same counts as meta.json and the validator: records older than this check, and new bills not fetched yet (A10).
  const older = bills.filter(staleSince).length;
  const waiting = Number.isInteger(dataMeta.never_fetched) && dataMeta.never_fetched > 0 ? dataMeta.never_fetched : 0;
  dataFreshness.textContent = [
    `Data checked ${formatArkansasTime(checked)}`,
    `usually every ${cadence} hours`,
    older ? `${older} ${older === 1 ? "bill's record is" : "bills' records are"} older` : "",
    waiting ? `${waiting} newly listed ${waiting === 1 ? "bill" : "bills"} not added yet` : "",
  ].filter(Boolean).join(" · ");
}

/* Coverage (roadmap A07): once a day the sync compares this list with the Legislature's own lists. */
async function loadCoverage() {
  let data = null;
  try {
    const response = await fetch("./data/coverage.json", { cache: "no-cache" });
    data = response.ok ? await response.json() : null;
  } catch {
    // No comparison yet, or offline: the line stays hidden.
  }
  dataCoverage.innerHTML = coverageMarkup(data);
  dataCoverage.hidden = dataCoverage.innerHTML === "";
  coverage = dataCoverage.hidden ? null : data; // coverageMarkup draws nothing for a comparison that doesn't read as valid
  renderBills(); // a bill number already searched for may be one it names (F12)
}

/** A missing review file doesn't mean nobody has checked any summaries (K11). */
async function loadReviews() {
  const request = ++reviewRequest;
  summaryReviews.clear();
  reviewState = "loading";
  refreshReviewLabels();
  let reviews = null;
  try {
    // Without reviews.js (blocked or missing) no check can be read, so the records count as unavailable (L11).
    const response = window.FiscalLensReviews ? await fetch("./data/reviews.json", { cache: "no-cache" }) : null;
    if (response?.ok) reviews = (await response.json())?.summaries;
  } catch {
    // The rest of the bill list works without the review file.
  }
  if (request !== reviewRequest) return;
  if (reviews && typeof reviews === "object" && !Array.isArray(reviews)) {
    // A current check fingerprints its evidence; an older one, recorded before K09, the wording alone.
    summaryReviews = new Map(Object.entries(reviews).filter(([id, review]) => /^[A-Z]{2,4}\d{1,5}$/.test(id)
      && isDay(review?.date) && /^[0-9a-z]{1,7}$/.test(String(review?.evidence ?? review?.fingerprint ?? ""))));
    reviewState = "ready";
  } else {
    reviewState = "unavailable";
  }
  refreshReviewLabels();
  updateEditor();
  if (summaryFilter.value === "reviewed") renderBills();
}

/* Editor mode: the person who runs FiscalLens ticks the summaries they checked, and one GitHub issue records them
 * (scripts/record_checks.py), only while each still reads as it did when ticked. */
function loadEditor(params) {
  const wanted = params.get("editor");
  try {
    if (wanted === "0") localStorage.removeItem(EDITOR_KEY);
    else if (wanted !== null && localStorage.getItem(EDITOR_KEY) === null) localStorage.setItem(EDITOR_KEY, "{}");
    const saved = JSON.parse(localStorage.getItem(EDITOR_KEY) ?? "null");
    editorMarks = saved && typeof saved === "object" && !Array.isArray(saved) ? saved : null;
  } catch {
    editorMarks = wanted !== null && wanted !== "0" ? {} : null; // storage blocked: editor mode for this page only
  }
  if (wanted === null) return;
  const url = new URL(window.location.href);
  url.searchParams.delete("editor"); // so a copied address doesn't switch anyone else's mode
  window.history.replaceState(window.history.state, "", url);
}

function saveEditor() {
  try {
    if (editorMarks) localStorage.setItem(EDITOR_KEY, JSON.stringify(editorMarks));
    else localStorage.removeItem(EDITOR_KEY);
  } catch {
    // Storage blocked: the ticks last as long as this page.
  }
}

/** The evidence a check of this bill would record now; "" when it can't be checked yet or already is. */
function checkableEvidence(bill) {
  const session = dataMeta?.session?.id;
  if (reviewState !== "ready" || bill.summaryPending || FiscalLensReviews.uncheckedReason(bill, session)
    || summaryReview(bill)?.kind === "current") return "";
  return FiscalLensReviews.evidence(bill, session);
}

function updateEditor() {
  editorBar.hidden = !editorMarks;
  if (!editorMarks) return;
  const waiting = reviewState === "ready" ? bills.filter((bill) => checkableEvidence(bill)) : [];
  const ticked = waiting.filter((bill) => editorMarks[bill.bill_id] === checkableEvidence(bill));
  editorStatus.textContent = reviewState !== "ready" || bills.length === 0
    ? `Editor mode. ${reviewState === "unavailable" ? "Review records are unavailable, so nothing can be ticked." : "Loading the bills and review records…"}`
    : `Editor mode. ${waiting.length === 1 ? "1 AI summary isn't" : `${waiting.length} AI summaries aren't`} checked by a person yet; you've ticked ${ticked.length}.`;
  editorNext.hidden = waiting.length === ticked.length;
  editorRecord.hidden = ticked.length === 0;
  editorRecord.innerHTML = `Record ${ticked.length === 1 ? "1 check" : `${ticked.length} checks`} on GitHub${NEW_TAB_MARK}`;
  const body = ["I checked the topic, summary and possible arguments of these bills against their official bill pages. Each line is a bill and a fingerprint of what I checked, so a bill whose summary changed since isn't recorded.",
    "", ...ticked.map((bill) => `${bill.bill_id} ${editorMarks[bill.bill_id]}`)].join("\n");
  editorRecord.href = `${REPORT_ISSUE_URL}?${new URLSearchParams({ title: CHECKS_ISSUE_TITLE, body })}`;
}

function editorCheckMarkup(bill) {
  const evidence = editorMarks ? checkableEvidence(bill) : "";
  return evidence ? `<p class="editor-check"><label><input type="checkbox" data-editor-check${editorMarks[bill.bill_id] === evidence ? " checked" : ""}> I checked this topic, summary and the possible arguments against the official bill</label></p>` : "";
}

function reviewStatusText() {
  if (reviewState === "loading") return "Loading review records…";
  if (reviewState === "unavailable") return "Review records are unavailable.";
  return "";
}

function argumentReviewText(bill) {
  const review = summaryReview(bill);
  if (review?.kind === "wording") return olderCheckText(review);
  return review ? `The person who runs FiscalLens checked them on ${formatDate(review.date)}.` : reviewStatusText();
}

/** A check from before checks recorded the bill's version (K09); scripts/build_bill_pages.py says the same. */
function olderCheckText(review) {
  return `The person who runs FiscalLens checked this wording on ${formatDate(review.date)}, but that older check didn't record which version of the bill it was made against.`;
}

/** Change only the notes. Reopening the dialog would lose a draft report, focus and reading position. */
function refreshReviewLabels() {
  if (!modal.open || !displayedBill) return;
  const summary = modalContent.querySelector("#summary-heading ~ .provenance");
  const argumentsNote = modalContent.querySelector("[data-argument-review]");
  if (summary) summary.textContent = summaryProvenance(displayedBill);
  if (argumentsNote) argumentsNote.textContent = argumentReviewText(displayedBill);
}

/**
 * A person's check of this bill's topic, summary and possible arguments (K06, K09), or null. Its kind is
 * "current" only while the session, text version, title and wording are all as checked, so a rewritten
 * summary or a new text version loses the mark; "wording" is an older check of the wording alone, which
 * never counts as current. reviews.js holds the rules, shared with about.html and scripts/record_reviews.py.
 */
function summaryReview(bill) {
  const review = summaryReviews.get(bill.bill_id);
  const kind = review ? FiscalLensReviews.checkOf(bill, review, dataMeta?.session?.id) : null;
  return kind ? { date: review.date, kind } : null;
}

/** How old a comparison can be and still back "every measure is here": it runs about once a day (roadmap A13). */
const COVERAGE_CURRENT_HOURS = 48;

/** The bill number of an entry in coverage.json's lists: "SB14" or { bill_id: "SB14", first_seen }. */
function coverageId(entry) {
  return String((typeof entry === "string" ? entry : entry?.bill_id) ?? "");
}

/** The comparison is recent and read the Legislature's lists in full. */
function coverageCurrent(data) {
  const age = Date.now() - Date.parse(data.checked);
  return data.status === "ok" && age >= -CLOCK_SKEW_MS && age <= COVERAGE_CURRENT_HOURS * 3600000;
}

/**
 * What the last comparison says about a bill number that isn't in FiscalLens (roadmap F12), with its date, or "".
 * Only that exact number counts. Callers ask only about numbers not in the list, so a bill that has arrived since wins.
 */
function coverageGapText(number) {
  if (!coverage) return "";
  const late = coverage.missing.some((entry) => coverageId(entry) === number);
  if (!late && !coverage.delayed.some((entry) => coverageId(entry) === number)) return "";
  const id = billRef(formatBillId(number));
  const hours = Number(coverage.lag_hours) || 48;
  const when = escapeHtml(formatArkansasTime(new Date(Date.parse(coverage.checked))));
  const status = coverage.status === "unavailable" ? " The latest try couldn't read those lists, so this is the last comparison."
    : coverageCurrent(coverage) ? "" : " No comparison has run since, so it may be out of date.";
  return `The Legislature's list had ${id} when FiscalLens last compared, ${when}, ${late
    ? `and it's still missing here after ${hours} hours.`
    : `but it isn't here yet. New filings can take up to ${hours} hours to reach FiscalLens.`}${status}`;
}

function coverageMarkup(data) {
  const checked = Date.parse(data?.checked);
  if (!data || typeof data !== "object" || Number.isNaN(checked) || !["delayed", "missing", "extra"].every((field) => Array.isArray(data[field]))) return "";
  const ids = (field) => data[field].map(coverageId).filter((id) => /^[A-Z]{2,4}\d{1,5}$/.test(id));
  const links = (list) => list.slice(0, 8)
    .map((id) => `<a href="${escapeAttribute(officialBillUrl(id))}" target="_blank" rel="noopener noreferrer">${escapeHtml(formatBillId(id))}${NEW_TAB_MARK}</a>`)
    .join(", ") + (list.length > 8 ? ` and ${list.length - 8} more` : "");
  const count = (list) => `${list.length} ${list.length === 1 ? "measure" : "measures"}`;
  const hours = Number(data.lag_hours) || 48;
  const [delayed, missing, extra] = [ids("delayed"), ids("missing"), ids("extra")];
  // "Every measure is here" only from a comparison that read every kind in full, recently (roadmap A13).
  const current = coverageCurrent(data);
  const complete = Array.isArray(data.kinds) && Object.keys(MEASURE_NAMES).every((kind) => data.kinds.includes(kind));
  const when = escapeHtml(formatArkansasTime(new Date(checked)));
  const parts = [`Checked against the Legislature's own lists ${when}:`];
  if (!delayed.length && !missing.length && !extra.length) parts.push(current && complete ? "every measure listed there is here." : "the lists matched at that time.");
  if (delayed.length) parts.push(`${count(delayed)} listed there ${delayed.length === 1 ? "isn't" : "aren't"} here yet: ${links(delayed)}. New filings can take up to ${hours} hours to reach FiscalLens.`);
  if (missing.length) parts.push(`${count(missing)} listed there ${missing.length === 1 ? "is" : "are"} still missing here after ${hours} hours: ${links(missing)}.`);
  if (extra.length) parts.push(`${count(extra)} here ${extra.length === 1 ? "isn't" : "aren't"} on those lists: ${links(extra)}.`);
  if (data.status === "unavailable") parts.push("The latest try couldn't read those lists, so this is the last comparison.");
  else if (!current) parts.push("No comparison has run since, so it may be out of date.");
  else if (!complete) parts.push("It doesn't say it read every kind of measure.");
  const gist = missing.length ? `${count(missing)} ${missing.length === 1 ? "is" : "are"} missing here`
    : delayed.length ? `${delayed.length} new ${delayed.length === 1 ? "filing isn't" : "filings aren't"} here yet`
      : extra.length ? `${count(extra)} here ${extra.length === 1 ? "isn't" : "aren't"} on the Legislature's lists`
        : current && complete ? "Every measure on the Legislature's lists is here" : `Last compared with the Legislature's lists ${when}`;
  return `<details class="coverage-details"><summary>${gist}</summary><p>${parts.join(" ")}</p></details>`;
}

/** A dated saved copy, or data older than two update cycles, gets a visible notice. */
function renderDataNotice() {
  const messages = [];
  if (dataSource?.kind === "fallback") {
    messages.push(
      `The latest list didn't load (${dataSource.reason}), so this is a copy saved on this device on ${formatArkansasTime(new Date(dataSource.savedAt))}.`
    );
  }
  const checked = checkedAt();
  if (checked && isDataStale()) {
    messages.push(
      `This list may be out of date: bill data was last checked ${hoursSince(checked)} hours ago, and it normally updates every ${cadenceHours()} hours. Before relying on a bill's status, check its official page on arkleg.state.ar.us.`
    );
  }
  dataNotice.hidden = messages.length === 0;
  dataNoticeText.textContent = messages.join(" ");
  dataNoticeRetry.hidden = dataSource?.kind !== "fallback";
}

/* ------------------------------------------------------------------ *
 * Session dates (roadmap C02)
 *
 * Why a list in December already has bills, and what happens when. The dates
 * come from the Bureau of Legislative Research's "2027 Regular Session:
 * Important Dates and Deadlines" (SESSION.datesUrl, issued November 2026). The
 * session convenes at noon on the second Monday in January of odd-numbered years
 * (Ark. Code § 10-2-101(a)). meta.json's session.sine_die says when it has ended.
 * ------------------------------------------------------------------ */
const SESSION = {
  name: "96th General Assembly",
  opensAt: "2027-01-11T18:00:00Z", // 12:00 noon Central Standard Time (UTC-6)
  datesUrl: "https://arkleg.state.ar.us/Home/FTPDocument?path=%2Fassembly%2F2027%2FDocuments%2FSession_Important_Dates_2027.pdf",
  calendarUrl: "https://arkleg.state.ar.us/Calendars",
  // One row per entry in the PDF, with its page there. recess: the PDF stars (*) it as one that "may be extended if
  // House and Senate recess for more than four (4) days" (roadmap G09); whether that has happened isn't known here.
  deadlines: [
    { date: "2026-11-16", page: 1, text: "Legislators could start prefiling bills and resolutions on this date, or on the day the 2026 election results were certified if that was later." },
    { date: "2027-01-11", page: 2, text: "The regular session convenes at noon." },
    { date: "2027-01-25", page: 2, recess: true, text: "Last day to file bills about public retirement plans, unless three-fourths of all members of each chamber agree." },
    { date: "2027-01-25", page: 2, text: "Last day to file bills licensing a new kind of health care provider or widening what one may do, unless three-fourths of all members of each chamber agree." },
    { date: "2027-01-25", page: 2, recess: true, text: "Last day to file bills about the State and Public School Life and Health Insurance Program, unless three-fourths of all members of each chamber agree." },
    { date: "2027-02-10", page: 2, text: "Last day to file proposed constitutional amendments." },
    { date: "2027-02-10", page: 2, recess: true, text: "Last day to file lottery-funded scholarship bills, unless three-fourths of all members of each chamber agree." },
    { date: "2027-03-01", page: 3, text: "Last day to file appropriation bills, unless two-thirds of all members of each chamber agree." },
  ],
};

/** "prefile" before the session convenes, "session" while it meets, "adjourned" once it has ended. */
function sessionPhase(meta, now = new Date()) {
  if (meta?.session?.sine_die) return "adjourned";
  return now.getTime() < Date.parse(SESSION.opensAt) ? "prefile" : "session";
}

/** Whole days from today to a YYYY-MM-DD date, both on the Arkansas calendar (negative once past). */
function daysUntil(isoDate, now = new Date()) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Chicago", year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
  return Math.round((Date.parse(`${isoDate}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 86400000);
}

function sessionBannerMarkup(phase, now = new Date()) {
  const days = daysUntil("2027-01-11", now);
  const countdown = days > 1 ? ` (in ${days} days)` : days === 1 ? " (tomorrow)" : days === 0 ? " (today)" : "";
  const lead = {
    prefile: ["Before the session.",
      `The ${SESSION.name} convenes at noon on Monday, January 11, 2027${countdown}. These bills were prefiled (filed early), and none can pass before then.`],
    session: ["In session.",
      `The ${SESSION.name} has been meeting since January 11, 2027. Bills can move quickly now, so check a bill's official page before relying on its status.`],
    adjourned: ["Session adjourned.",
      "The 2027 regular session has formally ended, so bills that didn't pass are no longer moving. Acts without an emergency clause or their own effective date generally take effect on the 91st day after the session ends."],
  }[phase];
  const dates = SESSION.deadlines.map((item) => {
    const past = daysUntil(item.date, now) < 0;
    const text = item.recess ? `${item.text} This deadline may be extended if the House and Senate recess for more than four days.` : item.text;
    return `<li${past ? ' class="is-past"' : ""}><time datetime="${item.date}">${escapeHtml(formatDate(item.date))}</time><span>${escapeHtml(text)}${past ? '<span class="sr-only"> (past)</span>' : ""}
      <a class="session-page" href="${escapeAttribute(`${SESSION.datesUrl}#page=${item.page}`)}" target="_blank" rel="noopener noreferrer">Source: page ${item.page}${NEW_TAB_MARK}</a></span></li>`;
  }).join("");
  return `<p class="session-lead"><strong>${escapeHtml(lead[0])}</strong> ${escapeHtml(lead[1])}</p>
    <details class="session-dates">
      <summary>Key dates for 2027</summary>
      <p>Arkansas legislators may file bills before a regular session begins. This is called prefiling.</p>
      <ul>${dates}</ul>
      <p class="session-source">Source: <a href="${escapeAttribute(SESSION.datesUrl)}" target="_blank" rel="noopener noreferrer">2027 Regular Session Important Dates and Deadlines, Bureau of Legislative Research (PDF)${NEW_TAB_MARK}</a>.
        Committee meetings and floor calendars: <a href="${escapeAttribute(SESSION.calendarUrl)}" target="_blank" rel="noopener noreferrer">arkleg.state.ar.us calendars${NEW_TAB_MARK}</a>.
        <a href="./guide.html">How Arkansas bills become law</a></p>
    </details>`;
}

function renderSessionBanner() {
  const phase = sessionPhase(dataMeta);
  const wasOpen = Boolean(sessionBanner.querySelector("details")?.open);
  sessionBanner.innerHTML = sessionBannerMarkup(phase);
  sessionBanner.dataset.phase = phase;
  sessionBanner.querySelector("details").open = wasOpen;
  sessionBanner.hidden = false;
}

/* ------------------------------------------------------------------ *
 * Deep links (?bill=HB1008)
 *
 * The bill view opens at once with placeholders, before the list arrives, and
 * the real content replaces them when it does. If the visitor closes the
 * placeholder first, the late data must not reopen it: pendingDeepLink is
 * cleared on close, and resolveDeepLink() checks it.
 * ------------------------------------------------------------------ */
function requestedBillParam() {
  const requested = new URLSearchParams(window.location.search).get("bill");
  return requested ? requested.trim().slice(0, 40) : "";
}

function findBill(requested) {
  const wanted = normalizeBillNumber(requested) || String(requested ?? "").trim().toUpperCase();
  return bills.find((bill) => bill.bill_id.toUpperCase() === wanted) ?? null;
}

/**
 * Hold the page still behind an open bill. Hiding a classic scrollbar would make
 * the page wider, so everything behind the dialog would reflow and shift, and a
 * short page would lose its scroll position. The scrollbar's width is put back as
 * padding instead (see html.page-locked in styles.css). Call it before the dialog
 * opens, so the dialog measures itself in the viewport it will sit in.
 */
function lockPageScroll() {
  const root = document.documentElement;
  if (root.classList.contains("page-locked")) return;
  const gutter = Math.max(0, window.innerWidth - root.clientWidth);
  root.style.setProperty("--locked-gutter", `${gutter}px`);
  root.classList.add("page-locked");
}

function unlockPageScroll() {
  const root = document.documentElement;
  root.classList.remove("page-locked");
  root.style.removeProperty("--locked-gutter");
}

function showBillSkeleton(requested) {
  const id = normalizeBillNumber(requested) || requested.toUpperCase();
  const hasCalculator = Object.prototype.hasOwnProperty.call(VERIFIED_CALCULATORS, id);
  modalContent.className = "modal-content";
  modalContent.innerHTML = billSkeletonMarkup(formatBillId(id), hasCalculator);
  modal.setAttribute("aria-busy", "true");
  scrollBeforeModal = window.scrollY;
  currentModalBillId = null;
  lockPageScroll();
  showDialogFrom(null);
}

function billSkeletonMarkup(label, hasCalculator) {
  const line = (modifier = "") => `<span class="skeleton-line${modifier}"></span>`;
  const box = () => `<div class="skeleton-box">${line(" skeleton-line--text skeleton-line--short")}${line(" skeleton-line--figure")}</div>`;
  return `
    <h2 id="modal-title" class="sr-only">Loading ${escapeHtml(label)}…</h2>
    <div class="modal-skeleton" aria-hidden="true">
      <span class="skeleton-row">${line(" skeleton-line--id")}${line(" skeleton-line--chip")}</span>
      ${line(" skeleton-line--headline")}${line(" skeleton-line--headline skeleton-line--short")}
      <div class="skeleton-panel">${line(" skeleton-line--text")}${line(" skeleton-line--text")}${line(" skeleton-line--text skeleton-line--short")}</div>
      <div class="skeleton-panel skeleton-panel--tall">${line(" skeleton-line--text skeleton-line--shorter")}${line(" skeleton-line--text")}${line(" skeleton-line--text")}${line(" skeleton-line--text skeleton-line--short")}</div>
      ${hasCalculator ? `<div class="skeleton-outputs">${box()}${box()}${box()}</div>` : ""}
    </div>`;
}

function resolveDeepLink() {
  if (!pendingDeepLink) return;
  const requested = pendingDeepLink;
  pendingDeepLink = null;
  const match = findBill(requested);
  if (match) {
    openBill(match, { source: "link" });
    return;
  }
  dismissBillSkeleton();
  const shown = requested.length > 24 ? `${requested.slice(0, 24)}…` : requested;
  billNoticeText.textContent =
    `No bill matches "${shown}". The link may have a typo, or the bill may not be in FiscalLens yet. Search the list below instead.`;
  billNotice.hidden = false;
}

/**
 * Closes a placeholder bill view (never a real one), keeping ?bill= and any
 * pending link: after a failed load, a successful retry still opens the bill.
 */
function dismissBillSkeleton() {
  if (!modal.open || currentModalBillId) return;
  closeModal({ keepDeepLink: true });
}

document.querySelector("#bill-notice-dismiss").addEventListener("click", () => {
  billNotice.hidden = true;
  if (modal.open) return; // the URL now belongs to the open bill
  const url = new URL(window.location);
  url.searchParams.delete("bill");
  window.history.replaceState(window.history.state, "", url);
});

/* ------------------------------------------------------------------ *
 * Bill numbers and headlines
 * ------------------------------------------------------------------ */
/** "HB1004" -> "HB 1004" */
function formatBillId(billId) {
  return String(billId ?? "").replace(/^([A-Za-z]+)\s*(\d+)$/, "$1 $2");
}

/** Arkansas measure prefixes, longest first where one is the start of another. */
const MEASURE_PREFIX = /^(HJR|SJR|HCR|SCR|HMR|SMR|HB|SB|HR|SR)0*(\d{1,5})$/;
const MEASURE_WORDS = [
  [/^HOUSEJOINTRESOLUTION/, "HJR"], [/^SENATEJOINTRESOLUTION/, "SJR"],
  [/^HOUSECONCURRENTRESOLUTION/, "HCR"], [/^SENATECONCURRENTRESOLUTION/, "SCR"],
  [/^HOUSERESOLUTION/, "HR"], [/^SENATERESOLUTION/, "SR"],
  [/^HOUSEBILL/, "HB"], [/^SENATEBILL/, "SB"],
];

/**
 * The canonical bill number in a typed query, or null if the query isn't one.
 * "H.B. 1008", "hb-1008", "HB 01008" and "house bill 1008" all give "HB1008".
 * Ordinary phrases ("minimum wage") return null and are searched as text.
 */
function normalizeBillNumber(text) {
  let compact = String(text ?? "").toUpperCase().replace(/[\s.\-_#]/g, "");
  if (!compact || compact.length > 40) return null;
  MEASURE_WORDS.forEach(([pattern, prefix]) => { compact = compact.replace(pattern, prefix); });
  const match = compact.match(MEASURE_PREFIX);
  return match ? `${match[1]}${match[2]}` : null;
}

/* Kinds of measure (roadmaps F04, B06, C06) ---------------------------- */
const MEASURE_NAMES = {
  HB: "House bill",
  SB: "Senate bill",
  HJR: "House joint resolution",
  SJR: "Senate joint resolution",
  HCR: "House concurrent resolution",
  SCR: "Senate concurrent resolution",
  HMR: "House memorial resolution",
  SMR: "Senate memorial resolution",
  HR: "House resolution",
  SR: "Senate resolution",
};

/** "HJR1001" -> { prefix: "HJR", chamber: "house", isBill: false }. Only HB and SB are bills. */
function measureInfo(billId) {
  const prefix = (String(billId ?? "").toUpperCase().match(/^[A-Z]+/) || [""])[0];
  return {
    prefix,
    chamber: prefix.startsWith("H") ? "house" : prefix.startsWith("S") ? "senate" : "",
    isBill: prefix === "HB" || prefix === "SB",
  };
}

/**
 * A joint resolution whose official title says it proposes an amendment to the
 * Arkansas Constitution ("An Amendment To The Arkansas Constitution To ..."). The
 * prefix alone isn't enough: not every joint resolution goes to the ballot.
 */
function isConstitutionalAmendment(bill) {
  const { prefix } = measureInfo(bill.bill_id);
  return (prefix === "HJR" || prefix === "SJR")
    && /\bamendment to the (?:arkansas )?constitution\b/i.test(String(bill.title || ""));
}

/**
 * One plain sentence on what kind of measure this is and where it goes if it
 * passes. Sources: Ark. Const. art. 6, § 15 (bills go to the governor) and
 * art. 19, § 22 (amendments proposed by the legislature go to voters). It never
 * says whether a particular measure will pass.
 */
function measureExplainer(bill) {
  const { prefix } = measureInfo(bill.bill_id);
  const chamber = prefix.startsWith("S") ? "Senate" : "House";
  if (prefix === "HB" || prefix === "SB") {
    return "A proposed law. To become law it must pass the House and the Senate in the same form, then go to the governor.";
  }
  if (bill.isConstitutionalAmendment ?? isConstitutionalAmendment(bill)) {
    return "A proposed amendment to the Arkansas Constitution. It doesn't go to the governor: if a majority of the members of each chamber adopt it, it goes to Arkansas voters at the next general election. The legislature can send voters no more than three at a time.";
  }
  if (prefix === "HJR" || prefix === "SJR") return "A joint resolution: a measure voted on by both chambers.";
  if (prefix === "HCR" || prefix === "SCR") return "A concurrent resolution: a statement or decision of both chambers. It doesn't create a law.";
  if (prefix === "HMR" || prefix === "SMR") return `A memorial resolution of the ${chamber}: a formal message, such as a request to Congress. It doesn't create a law.`;
  if (prefix === "HR" || prefix === "SR") return `A resolution of the ${chamber} alone, about its own business or to recognize someone. It doesn't create a law.`;
  return "";
}

/** What a status means for this kind of measure. Resolutions are adopted, not signed into law. */
function statusExplainer(bill) {
  const status = String(bill.status ?? "").trim().toLowerCase();
  if (bill.isBill) {
    return {
      introduced: "Filed and numbered. It hasn't passed either chamber.",
      engrossed: "Passed the chamber where it was filed. It now goes to the other chamber.",
      enrolled: "Passed both chambers in the same form. The final copy goes to the governor.",
      passed: "Finished: it became law. The official page has its act number and when it takes effect.",
      vetoed: "The governor rejected it. A majority of the members elected to each chamber can still override the veto.",
      failed: "It didn't pass, for example after a losing vote or when the session ended.",
    }[status] || "";
  }
  return {
    introduced: "Filed and numbered. It hasn't been adopted.",
    engrossed: "Adopted by the chamber where it was filed.",
    enrolled: "Adopted by both chambers.",
    passed: "Adopted. The official page says what happens next.",
    failed: "It wasn't adopted.",
  }[status] || "";
}

/* Search (roadmaps F01, F02) --------------------------------------------
 * Every word typed has to appear in the bill (its number, titles, summary,
 * sponsors or latest action), in any order. "Quoted words" have to appear
 * together. Case, accents, apostrophes and punctuation are ignored, so
 * "homeowners association" finds "Homeowners' Associations". Bill numbers
 * ("HB 1008") are recognized separately, by normalizeBillNumber().
 * ---------------------------------------------------------------------- */
function foldText(text) {
  return String(text ?? "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
    .replace(/['’‘`]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
}

/** Words a resident adds that no bill needs to say (F16). */
const SEARCH_FILLER = new Set(["bill", "bills", "about"]);

/** The words (and "quoted phrases") of a search, folded like the bills' text, without SEARCH_FILLER. */
function queryTerms(raw) {
  const terms = [];
  const rest = String(raw ?? "").replace(/[“”]/g, '"').replace(/"([^"]*)"/g, (_, phrase) => {
    const folded = foldText(phrase);
    if (folded) terms.push(folded);
    return " ";
  });
  const words = foldText(rest).split(" ").filter(Boolean);
  // Every result is a bill, so "minimum wage bill" mustn't need the word (F16). Alone, these words still search.
  const kept = words.filter((word) => !SEARCH_FILLER.has(word));
  (kept.length > 0 || terms.length > 0 ? kept : words).forEach((word) => terms.push(word));
  return terms;
}

/**
 * Other forms a search word can take (roadmap F09): its plural or its singular, by the ordinary English rules
 * (wage and wages, tax and taxes, policy and policies). For a quoted phrase, its last word.
 */
function wordForms(term) {
  const words = term.split(" ");
  const last = words.pop();
  if (last.length < 3 || /\d/.test(last)) return [];
  let form;
  if (/[^aeiou]ies$/.test(last)) form = `${last.slice(0, -3)}y`;
  else if (/(?:s|x|z|ch|sh)es$/.test(last)) form = last.slice(0, -2);
  else if (/[^s]s$/.test(last)) form = last.slice(0, -1);
  else if (/[^aeiou]y$/.test(last)) form = `${last.slice(0, -1)}ies`;
  else form = /(?:s|x|z|ch|sh)$/.test(last) ? `${last}es` : `${last}s`;
  return [[...words, form].join(" ")];
}

/**
 * Reviewed search aliases (roadmap F02): names for exactly the same thing, such as
 * a program and its abbreviation, or an everyday name and the statute's words.
 * Never a topic guess: "Medicaid" isn't widened to programs the reader didn't name, and a
 * narrower word isn't another name: "handgun" stays out of "gun" (F15).
 * Searching one name also finds bills that use another; the page says so, and
 * "Exact words only" turns it off. Keep the first name the familiar one.
 */
const SEARCH_ALIASES = [
  ["ARHOME", "Arkansas Health and Opportunity for Me"],
  ["APRN", "advanced practice registered nurse"],
  ["NOL", "net operating loss"],
  ["EFA", "Educational Freedom Account"],
  ["HOA", "homeowners association"],
  ["car insurance", "auto insurance", "motor vehicle liability insurance"],
  ["voter rolls", "voter registration list"],
  ["gun", "firearm"],
  ["kids", "children"],
  ["kid", "child"],
  ["food stamps", "SNAP", "Supplemental Nutrition Assistance Program"],
  ["drunk driving", "DWI", "driving while intoxicated"],
  ["gas tax", "motor fuel tax"],
  ["car tag", "license plate"],
  ["groceries", "food and food ingredients"],
  ["sports betting", "sports wagering"],
];

/** Other ways to read the search, one per alias it contains: { terms, typed, other }. */
function aliasVariants(raw, terms) {
  const folded = ` ${foldText(raw)} `;
  const variants = [];
  SEARCH_ALIASES.forEach((group) => group.forEach((typed) => {
    // As typed or in its other form (F14), so "guns" reaches "gun" and "HOAs" reaches "HOA".
    const written = [foldText(typed), ...wordForms(foldText(typed))].find((name) => folded.includes(` ${name} `));
    if (!written) return;
    group.filter((other) => other !== typed).forEach((other) => {
      const remaining = [...terms];
      written.split(" ").forEach((word) => {
        const index = remaining.indexOf(word);
        if (index !== -1) remaining.splice(index, 1);
      });
      variants.push({ terms: [...remaining, foldText(other)], typed, other });
    });
  }));
  return variants;
}

/**
 * Plain-English card headline.
 * Uses an explicit `plain_title` if the data pipeline ever provides one; otherwise
 * derives it from the first sentence of the `what_it_does` summary, dropping the
 * "This bill ..." lead-in so it reads like a headline ("Creates a sales tax exemption...").
 * Very short first sentences ("This bill creates the Step Up Act.") get the second
 * sentence appended so the headline actually says what the bill does.
 * A bill whose summary is still pending falls back to its official title.
 */
const SUMMARY_LEAD_IN = /^(?:this|the)\s+(?:proposed\s+)?(?:bill|legislation|act|measure|resolution)\s+(?:would\s+)?/i;
const SENTENCE = /^[\s\S]{20,}?[.!?](?=\s+["'“A-Z]|$)/;

function getPlainHeadline(bill) {
  // A pending summary's words describe an earlier version of the bill, so the official title leads (K10).
  if (bill.summary_status === "pending") return String(bill.title || bill.bill_id || "");
  const explicit = bill.plain_title || bill.plain_english_title;
  if (explicit) return String(explicit).trim();

  const summary = String(bill.what_it_does || "").trim();
  if (!summary) return String(bill.title || bill.bill_id || "");

  const first = (summary.match(SENTENCE)?.[0] ?? summary).trim();
  let headline = first.replace(SUMMARY_LEAD_IN, "");
  // Measure after stripping "This bill ..." so "Creates the X Act." counts as thin.
  if (headline.length < 64 && summary.length > first.length) {
    const rest = summary.slice(first.length).trim();
    const second = (rest.match(SENTENCE)?.[0] ?? rest).trim();
    headline = `${headline} ${second}`;
  }

  headline = headline.replace(/\.$/, "");
  return wouldVoice(headline.charAt(0).toUpperCase() + headline.slice(1));
}

/* Older summaries open "This bill amends ..."; newer ones "Would amend ...", as the summary
   prompt asks. Card headlines all read the newer way. Verbs not listed stay as written. */
const HEADLINE_VERBS = ("add adopt allow amend apply authorize ban change clarify create define designate direct eliminate "
  + "ensure establish exempt expand extend grant impose increase limit lower make modify permit prevent prohibit protect "
  + "provide raise reduce regulate remove rename repeal replace require restrict revise set specify terminate transfer update").split(" ");
const BASE_VERB = new Map(HEADLINE_VERBS.map((verb) => [
  /[^aeiou]y$/.test(verb) ? `${verb.slice(0, -1)}ies` : /(s|sh|ch|x|z|o)$/.test(verb) ? `${verb}es` : `${verb}s`, verb]));
/* These are plural nouns too ("licenses and permits for drones"), so they count as verbs only before an object. */
const NOUN_TOO = new Set(["bans", "changes", "grants", "increases", "limits", "permits", "raises", "sets", "transfers", "updates"]);

/** "amends" -> "amend", given the word after it; undefined when it isn't a listed verb there. */
function baseVerb(word, next) {
  const lower = word.toLowerCase();
  if (NOUN_TOO.has(lower) && !/^(?!(?:to|in|on|for|of|from|at|by|with|under|and|or)\b)\S/i.test(next || "")) return undefined;
  return BASE_VERB.get(lower);
}

/** "amends X and creates Y" -> "amend X and create Y": the clause's leading verb and the verbs joined to it. */
function baseClause(clause) {
  const words = clause.split(" ");
  return words.map((word, i) => ((i === 0 || /^(?:and|or)$/.test(words[i - 1])) && baseVerb(word, words[i + 1])) || word).join(" ");
}

/** "Amends X. It establishes Y" -> "Would amend X. It would establish Y". */
function wouldVoice(headline) {
  const [lead, next] = headline.split(" ");
  if (!baseVerb(lead, next)) return headline;
  const [first, ...more] = headline.split(". ");
  const second = more.join(". ").replace(/^(.*?\b[Ii]t) (also )?(\w+)\b(.*)$/,
    (match, it, also, verb, rest) => (baseVerb(verb, rest.trim().split(" ")[0]) ? `${it} would ${also || ""}${baseClause(verb + rest)}` : match));
  return [`Would ${baseClause(first)}`, second].filter(Boolean).join(". ");
}

/**
 * Bills that share an official title with another bill (HB1022 and HB1024 do).
 * Nothing here guesses how they differ, or that one replaces the other.
 */
function linkSameTitleBills(list) {
  const byTitle = new Map();
  list.forEach((bill) => {
    const key = String(bill.title || "").trim().toLowerCase();
    if (!key) return;
    if (!byTitle.has(key)) byTitle.set(key, []);
    byTitle.get(key).push(bill);
  });
  list.forEach((bill) => {
    const group = byTitle.get(String(bill.title || "").trim().toLowerCase()) || [];
    bill.sameTitleAs = group.filter((other) => other !== bill).map((other) => other.bill_id);
  });
}

/** "HB1008" -> "HB  001008": sorts by prefix, then by number (SB9 before SB10), as plain text. */
function billNumberKey(billId) {
  const match = String(billId ?? "").toUpperCase().match(/^([A-Z]+)(\d+)$/);
  return match ? `${match[1].padEnd(4, " ")}${match[2].padStart(6, "0")}` : String(billId ?? "");
}

/* Committees and sponsors (roadmaps G01, H02) ----------------------------
 * From LegiScan, through the sync bot: the committee a bill is waiting in, and
 * its sponsors with LegiScan's IDs and roles. Read defensively: anything odd is
 * left out, and older records without these fields say "not recorded yet".
 * ---------------------------------------------------------------------- */
const SPONSOR_ROLES = ["primary", "joint", "cosponsor", "sponsor"];
const PARTY_NAMES = { R: "Republican", D: "Democrat", I: "Independent", L: "Libertarian", G: "Green" };

/** undefined (not recorded yet), null (not in a committee now) or { id, name, chamber }. */
function readCommittee(raw) {
  if (raw === undefined) return undefined;
  if (!raw || typeof raw !== "object") return null;
  const id = Number.isInteger(raw.id) && raw.id > 0 ? raw.id : null;
  const name = typeof raw.name === "string" ? raw.name.trim() : "";
  if (!id && !name) return null;
  const chamber = raw.chamber === "House" || raw.chamber === "Senate" ? raw.chamber : "";
  return { id, name, chamber };
}

/** The committee filter's value for a bill: its LegiScan ID, or chamber and name when there is none. */
function committeeKeyOf(committee) {
  if (!committee) return "";
  if (committee.id) return String(committee.id);
  return committee.name ? `${committee.chamber}:${committee.name}` : "";
}

/**
 * The legislature's own page for each standing committee of the 2027 session (roadmap G01),
 * with its members and meetings. Names are as arkleg.state.ar.us lists them.
 * shortcut: codes copied from arkleg.state.ar.us/Committees/List on Dec 20, 2026; recheck if the 2027 committees are reorganized.
 */
const COMMITTEE_PAGES = [
  ["House", "860", "AGING, CHILDREN AND YOUTH, & LEGISLATIVE AFFAIRS"], ["House", "870", "AGRICULTURE, FORESTRY & ECONOMIC DEVELOPMENT"],
  ["House", "880", "CITY, COUNTY & LOCAL AFFAIRS"], ["House", "810", "EDUCATION"], ["House", "890", "INSURANCE & COMMERCE"],
  ["House", "820", "JUDICIARY"], ["House", "830", "PUBLIC HEALTH, WELFARE AND LABOR"], ["House", "840", "PUBLIC TRANSPORTATION"],
  ["House", "850", "REVENUE & TAXATION"], ["House", "900", "STATE AGENCIES & GOVT'L AFFAIRS"], ["House", "962", "HOUSE RULES"],
  ["House", "963", "HOUSE MANAGEMENT"], ["House", "688", "ADVANCED COMMUNICATIONS AND INFORMATION TECHNOLOGY"],
  ["Senate", "470", "AGRICULTURE, FORESTRY & ECONOMIC DEVELOPMENT"], ["Senate", "550", "CHILDREN AND YOUTH"],
  ["Senate", "480", "CITY, COUNTY & LOCAL AFFAIRS"], ["Senate", "410", "EDUCATION"], ["Senate", "490", "INSURANCE & COMMERCE"],
  ["Senate", "420", "JUDICIARY"], ["Senate", "430", "PUBLIC HEALTH, WELFARE AND LABOR"],
  ["Senate", "531", "PUBLIC RETIREMENT AND SOCIAL SECURITY PROGRAMS"], ["Senate", "450", "REVENUE & TAX"],
  ["Senate", "500", "STATE AGENCIES & GOVT'L AFFAIRS"], ["Senate", "440", "TRANSPORTATION, TECHNOLOGY & LEGISLATIVE AFFAIRS"],
  ["Senate", "951", "SENATE EFFICIENCY"], ["Senate", "952", "SENATE RULES, RESOLUTIONS & MEMORIALS"],
  ["Joint", "005", "JOINT BUDGET COMMITTEE"], ["Joint", "530", "PUBLIC RETIREMENT & SOCIAL SECURITY PROGRAMS"], ["Joint", "510", "ENERGY"],
  ["Joint", "560", "JOINT COMMITTEE ON MILITARY AND VETERANS AFFAIRS"], ["Joint", "685", "ADVANCED COMMUNICATIONS AND INFORMATION TECHNOLOGY"],
  ["Joint", "905", "LEGISLATIVE JOINT AUDITING"],
];
const COMMITTEE_FILLER = new Set(["the", "committee", "on", "and", "house", "senate", "joint"]);
const COMMITTEE_SYNONYMS = { tax: "taxation", govtl: "governmental", govt: "governmental", gov: "governmental" };

/** "REVENUE & TAX - SENATE" and "Revenue and Taxation" both fold to "revenue taxation". */
function committeeKey(name) {
  return String(name ?? "").toLowerCase().replace(/['’]/g, "").replace(/[^a-z]+/g, " ").trim().split(" ")
    .filter((word) => word && !COMMITTEE_FILLER.has(word)).map((word) => COMMITTEE_SYNONYMS[word] || word).join(" ");
}

const committeeCodes = new Map(COMMITTEE_PAGES.map(([chamber, code, name]) => [`${chamber}:${committeeKey(name)}`, code]));

/** { url, exact }: the committee's own page, or its chamber's committee list when the name isn't one FiscalLens knows. */
function committeePage(committee) {
  const chamber = /\bjoint\b/i.test(committee.name) || !committee.chamber ? "Joint" : committee.chamber;
  const code = committeeCodes.get(`${chamber}:${committeeKey(committee.name)}`);
  if (code) return { url: `https://arkleg.state.ar.us/Committees/Detail?code=${code}&ddBienniumSession=2027%2F2027R`, exact: true };
  const type = chamber === "Joint" ? "" : `type=${chamber}&`;
  return { url: `https://arkleg.state.ar.us/Committees/List?${type}ddBienniumSession=2027%2F2027R`, exact: false };
}

/** "Judiciary (Senate)": the committee's name tidied, with its chamber once (never "(Senate) (Senate)"). */
function committeeLabel(committee) {
  const name = committeeName(committee.name, committee.chamber);
  return committee.chamber ? `${name} (${committee.chamber})` : name;
}

/** Sponsors with an ID and a known role, in LegiScan's order; null when the record has none (older data). */
function readSponsorRefs(raw) {
  if (!Array.isArray(raw)) return null;
  return raw
    .filter((ref) => ref && typeof ref.name === "string" && ref.name.trim())
    .map((ref) => ({
      id: Number.isInteger(ref.id) && ref.id > 0 ? ref.id : null,
      name: ref.name.trim(),
      type: SPONSOR_ROLES.includes(ref.type) ? ref.type : "sponsor",
      party: typeof ref.party === "string" ? ref.party.trim() : "",
      district: typeof ref.district === "string" ? ref.district.trim() : "",
      committee: ref.committee === true,
    }));
}

function buildSponsorIndex(list) {
  const index = new Map();
  list.forEach((bill) => (bill.sponsorRefs || []).forEach((ref) => {
    if (!ref.id) return;
    const entry = index.get(ref.id) || { ...ref, count: 0, leadCount: 0, bills: new Set() };
    if (entry.bills.has(bill.bill_id)) return; // listed twice on one bill: count it once
    entry.bills.add(bill.bill_id);
    entry.count += 1;
    if (ref.type === "primary") entry.leadCount += 1;
    index.set(ref.id, entry);
  }));
  return index;
}

/** "HD-012" -> "House District 12"; anything else is shown as LegiScan sent it. */
function districtLabel(district) {
  const match = String(district || "").match(/^([HS])D-?0*(\d+)$/i);
  if (!match) return String(district || "");
  return `${match[1].toUpperCase() === "H" ? "House" : "Senate"} District ${match[2]}`;
}

/** "Republican, House District 12", "a committee", or "" when LegiScan gave neither. */
function sponsorDetails(ref) {
  if (ref.committee) return "a committee";
  return [PARTY_NAMES[ref.party] || ref.party, districtLabel(ref.district)].filter(Boolean).join(", ");
}

function sponsorDisplayName(ref) {
  const details = sponsorDetails(ref);
  return details ? `${ref.name} (${details})` : ref.name;
}

/* ------------------------------------------------------------------ *
 * Filters
 *
 * Topic chips are a radio group: one is always selected. Tab lands on the
 * selected chip; arrow keys, Home and End move and select (interactions.js).
 * A single highlight (the "glider") slides to the selected chip.
 * ------------------------------------------------------------------ */
let pillGlider = null;

function buildFilters() {
  // The chips are fixed, so they are built once; a reload keeps them (and the glider).
  if (!categoryFilters.querySelector(".pill")) {
    const fragment = document.createDocumentFragment();
    categories.forEach((category) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "pill";
      button.dataset.category = category;
      button.setAttribute("role", "radio");
      button.textContent = category;
      fragment.appendChild(button);
    });
    categoryFilters.appendChild(fragment);
    if (motion) pillGlider = new motion.Glider(categoryFilters);
  }
  syncCategoryPills({ animate: false });

  // Status options come from the data, so they are rebuilt, keeping the visitor's choice.
  const previous = statusFilter.value;
  const statuses = [...new Set(bills.map((bill) => bill.status).filter(Boolean))].sort();
  statusFilter.innerHTML = '<option value="All">All statuses</option>';
  statuses.forEach((status) => {
    const option = document.createElement("option");
    option.value = status;
    option.textContent = isUnconfirmed(status) ? "Status unconfirmed" : status;
    statusFilter.appendChild(option);
  });
  statusFilter.value = statuses.includes(previous) ? previous : "All";
  // A ?status= from the address waited for the options; an unknown one is ignored.
  if (pendingStatusParam !== null) {
    const wanted = statuses.find((status) => status.toLowerCase() === pendingStatusParam);
    if (wanted) statusFilter.value = wanted;
    pendingStatusParam = null;
  }
  buildCommitteeFilter();
}

/**
 * The committee each bill is waiting in now, grouped by chamber (roadmap G01). It
 * filters by the current committee only: a bill sent on to another committee
 * leaves the old one's list, and its history keeps the old referral. Hidden
 * until a bill in the data has a committee.
 */
function buildCommitteeFilter() {
  const previous = committeeFilter.value;
  const committees = new Map();
  bills.forEach((bill) => {
    if (bill.committeeKey && bill.committeeInfo?.name) committees.set(bill.committeeKey, bill.committeeInfo);
  });
  committeeFilter.innerHTML = '<option value="All">Any committee</option>';
  ["House", "Senate", ""].forEach((chamber) => {
    // Within a chamber's group the chamber goes unsaid ("Judiciary", not "Judiciary (Senate)").
    const label = (committee) => committeeName(committee.name, committee.chamber);
    const members = [...committees.entries()].filter(([, committee]) => committee.chamber === chamber)
      .sort(([, a], [, b]) => label(a).localeCompare(label(b)));
    if (members.length === 0) return;
    const group = document.createElement("optgroup");
    group.label = chamber ? `${chamber} committees` : "Other committees";
    members.forEach(([key, committee]) => {
      const option = document.createElement("option");
      option.value = key;
      option.textContent = label(committee);
      group.appendChild(option);
    });
    committeeFilter.appendChild(group);
  });
  committeeField.hidden = committees.size === 0;
  committeeFilter.value = committees.has(previous) ? previous : "All";
  if (pendingCommitteeParam !== null) {
    if (committees.has(pendingCommitteeParam)) committeeFilter.value = pendingCommitteeParam;
    pendingCommitteeParam = null;
  }
}

function syncCategoryPills({ animate = true } = {}) {
  categoryFilters.querySelectorAll(".pill").forEach((pill) => {
    const isActive = pill.dataset.category === activeCategory;
    pill.classList.toggle("active", isActive);
    pill.setAttribute("aria-checked", String(isActive));
    pill.tabIndex = isActive ? 0 : -1; // roving tabindex: one Tab stop for the group
  });
  pillGlider?.move({ animate });
}

function selectCategory(category) {
  if (!categories.includes(category)) return;
  const changed = category !== activeCategory;
  activeCategory = category;
  syncCategoryPills();
  if (changed) {
    renderBills();
    revealResults();
  }
}

/** Whether any of the element shows on screen, outside the sticky search bar (roadmap J11). */
function inPlainSight(element) {
  const box = element.getBoundingClientRect();
  const bar = controlBar.getBoundingClientRect();
  const top = Math.max(box.top, 0);
  const bottom = Math.min(box.bottom, window.innerHeight);
  return bottom > top && (top < bar.top || bottom > bar.bottom);
}

/**
 * After a committed change to the list (a topic, a menu, Show in the Filters drawer, Reset, Enter in the search box),
 * brings the start of the results under the sticky bar if the first answer is out of view (roadmap F10). Typing,
 * saving a bill, Show more and Back keep the reader's place, and focus stays where it is either way.
 */
function revealResults() {
  if (!listReady || isFilterDrawerOpen()) return; // the drawer's Show button reveals them as it closes
  const start = listSection.getBoundingClientRect().top;
  const first = (visibleBills.length > 0 ? grid.querySelector(".bill-card") : emptyState)?.getBoundingClientRect().top ?? start;
  if (start >= controlBar.getBoundingClientRect().bottom - 1 && first <= window.innerHeight - 48) return;
  window.scrollTo(0, window.scrollY + start - controlBar.offsetHeight - 8); // smooth unless motion is reduced (styles.css)
}

/**
 * Radio-group keyboard behaviour (WAI-ARIA APG): Tab enters on the checked
 * option, arrows move and select, Home/End jump. One delegated listener per
 * group, so options can be rebuilt without re-binding anything. Here, not in interactions.js,
 * so the keys work even when that file doesn't load (roadmap L11).
 */
function rovingRadios(group, { onSelect }) {
  group.addEventListener("click", (event) => {
    const option = event.target.closest("[role='radio']");
    if (option && group.contains(option)) onSelect(option, { via: "pointer" });
  });
  group.addEventListener("keydown", (event) => {
    const options = [...group.querySelectorAll("[role='radio']")];
    const index = options.indexOf(document.activeElement);
    if (index === -1 || event.altKey || event.ctrlKey || event.metaKey) return;
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    let next = null;
    if (step) next = options[(index + step + options.length) % options.length];
    else if (event.key === "Home") next = options[0];
    else if (event.key === "End") next = options[options.length - 1];
    if (!next) return;
    event.preventDefault(); // arrows would otherwise scroll the page or the row
    next.focus(); // focus first, so a scrolling row brings it into view
    onSelect(next, { via: "keyboard" });
  });
}
rovingRadios(categoryFilters, { onSelect: (pill) => selectCategory(pill.dataset.category) });

/** Number of narrowing filters in effect (sort order and the Saved view are not filters). */
function countActiveFilters() {
  return [activeCategory !== "All", statusFilter.value !== "All", chamberFilter.value !== "All",
    typeFilter.value !== "All", calculatorFilter.value !== "All", committeeFilter.value !== "All",
    summaryFilter.value !== "All", sponsorFilter !== null].filter(Boolean).length;
}

/** Updates the mobile "Filters" badge, the Reset button and the Done label. */
function updateFilterSummary() {
  const count = countActiveFilters();
  filterCount.hidden = count === 0;
  filterCount.textContent = String(count);
  filterToggle.classList.toggle("has-active", count > 0);
  filterToggle.setAttribute("aria-label", count > 0 ? `Filters, ${count} active` : "Filters");
  filterReset.disabled = count === 0;
  filterDone.textContent = summaryFilter.value === "reviewed" && reviewState !== "ready"
    ? "Show results"
    : `Show ${visibleBills.length.toLocaleString("en-US")} ${visibleBills.length === 1 ? "bill" : "bills"}`;
}

function resetFilters() {
  activeCategory = "All";
  [statusFilter, chamberFilter, typeFilter, calculatorFilter, committeeFilter, summaryFilter].forEach((select) => { select.value = "All"; });
  sponsorFilter = null;
  leadOnly = false;
  syncCategoryPills();
  renderBills();
}

/* Mobile filter drawer ------------------------------------------------ */
function isFilterDrawerOpen() {
  return controlBar.classList.contains("filters-open");
}

/**
 * The drawer hangs under the sticky search bar, and the bar's distance from the top
 * of the screen changes as the brand bar scrolls away. styles.css sizes the drawer
 * from this value, so its Done button stays on screen. (A fixed guess of 88px cut
 * the button off on short phones before the page was scrolled.)
 */
function syncDrawerSpace() {
  const top = Math.max(0, controlBar.getBoundingClientRect().bottom);
  filterPanel.style.setProperty("--drawer-top", `${Math.round(top)}px`);
}

/** The sticky bar's height, for styles.css to keep focus and jumps clear of it: its filters wrap onto more rows at
 * large text sizes (roadmap J13). */
function syncControlBarHeight() {
  document.documentElement.style.setProperty("--control-bar-height", `${controlBar.offsetHeight}px`);
}
if ("ResizeObserver" in window) new ResizeObserver(syncControlBarHeight).observe(controlBar);

function setFilterDrawer(open, { returnFocus = true } = {}) {
  const shouldOpen = open && mobileQuery.matches;
  if (shouldOpen) syncDrawerSpace();
  // Grow out of the Filters button, and shrink back into it. Measured again on
  // close: the button widens when its count badge appears while the drawer is open.
  if (motion && (shouldOpen || isFilterDrawerOpen())) {
    motion.setOrigin(filterPanel, motion.originToward(filterPanel, filterToggle, 0), "--drawer-origin");
  }
  controlBar.classList.toggle("filters-open", shouldOpen);
  filterScrim.classList.toggle("visible", shouldOpen);
  filterToggle.setAttribute("aria-expanded", String(shouldOpen));

  if (shouldOpen) {
    filterPanel.scrollTop = 0;
    filterPanel.focus({ preventScroll: true });
  } else if (returnFocus && filterPanel.contains(document.activeElement)) {
    filterToggle.focus({ preventScroll: true });
  }
}

filterToggle.addEventListener("click", () => setFilterDrawer(!isFilterDrawerOpen()));
// Tab past the drawer's last control closes it, so focus never lands on a page link hidden under it (J09).
controlBar.addEventListener("focusout", (event) => {
  if (isFilterDrawerOpen() && event.relatedTarget && !controlBar.contains(event.relatedTarget)) setFilterDrawer(false, { returnFocus: false });
});
filterDone.addEventListener("click", () => {
  setFilterDrawer(false);
  revealResults();
});
filterScrim.addEventListener("click", () => setFilterDrawer(false, { returnFocus: false }));
filterReset.addEventListener("click", () => {
  resetFilters();
  revealResults();
});
// Leaving the mobile layout (rotation, window resize) must never strand an open drawer.
mobileQuery.addEventListener("change", (event) => {
  if (!event.matches) setFilterDrawer(false, { returnFocus: false });
});
// While the drawer is open, keep its height in step with where the bar now sits.
["scroll", "resize"].forEach((type) => window.addEventListener(type, () => {
  if (isFilterDrawerOpen()) syncDrawerSpace();
}, { passive: true }));

/* ------------------------------------------------------------------ *
 * Bill list
 * ------------------------------------------------------------------ */
/**
 * What the search box holds: its words (folded like the bills' text), the bill
 * number in it if it is one, and other names for what was typed (SEARCH_ALIASES).
 */
function interpretQuery(raw) {
  const trimmed = String(raw ?? "").trim();
  const billNumber = normalizeBillNumber(trimmed);
  // "Act 12": the bill that became Act 12 of this session (roadmap C08).
  const actNumber = billNumber ? null : Number(trimmed.match(/^act\s*(?:no\.?|number|#)?\s*(\d{1,4})$/i)?.[1]) || null;
  const terms = billNumber || actNumber ? [] : queryTerms(trimmed);
  const variants = billNumber || actNumber ? [] : aliasVariants(trimmed, terms);
  return {
    raw: trimmed,
    text: billNumber || actNumber ? trimmed.toLowerCase() : terms.join(" "),
    billNumber,
    actNumber,
    terms,
    forms: terms.map(wordForms),
    // The last word may still be being typed, so it can be the start of a longer word, unless a quote or other
    // punctuation ends the search. Spaces after it don't count: a link drops them, and must show the same list.
    typing: /[\p{L}\p{N}]$/u.test(trimmed),
    variants,
    // Other names are searched too, unless the reader asked for exact words only.
    aliases: exactOnly ? [] : variants,
    aliasesOff: exactOnly && variants.length > 0,
  };
}

/**
 * The phrases of a bill's official text (TEXT_SOURCES) that find it when its record doesn't (F11): every term is
 * in the record or, as whole words, in one of those phrases, and at least one only in a phrase. Null otherwise.
 * As in otherForms, the last word may still be being typed, so it can start a word, unless exact words only.
 */
function textPhrases(bill, search) {
  const used = new Set();
  for (const [index, term] of search.terms.entries()) {
    if (bill.haystack.includes(` ${term} `)) continue;
    const end = search.typing && !exactOnly && index === search.terms.length - 1 ? "" : " ";
    const phrase = bill.textSources.phrases.find(([words]) => ` ${foldText(words)} `.includes(` ${term}${end}`));
    if (!phrase) return null;
    used.add(phrase);
  }
  return used.size > 0 ? [...used] : null;
}

/** Every term appears in the bill as whole words, in any order: never inside a word, so "rent" doesn't find "current" (F09). */
function hasAllTerms(bill, terms) {
  return terms.length > 0 && terms.every((term) => bill.haystack.includes(` ${term} `));
}

/** hasAllTerms, where a term may also be in its other form (F14): "homeowners association" finds "homeowners associations". */
function hasAllTermsOrForms(bill, terms) {
  return terms.length > 0 && terms.every((term) => [term, ...wordForms(term)].some((word) => bill.haystack.includes(` ${word} `)));
}

/**
 * The words a bill matches the search by when they aren't exactly the ones typed (F09): another form of a word, or,
 * for the last word while it may still be being typed, a longer word it starts ("minim" for "minimum"). Null unless
 * every term matches one way or the other. Exact words only leaves these out; the page names them.
 */
function otherForms(bill, search) {
  const used = [];
  for (const [index, term] of search.terms.entries()) {
    if (bill.haystack.includes(` ${term} `)) continue;
    const form = search.forms[index].find((candidate) => bill.haystack.includes(` ${candidate} `));
    const start = !form && search.typing && index === search.terms.length - 1 ? bill.haystack.indexOf(` ${term}`) : -1;
    if (form) used.push({ typed: term, word: form, prefix: false });
    else if (start !== -1) used.push({ typed: term, word: bill.haystack.slice(start + 1, bill.haystack.indexOf(" ", start + 1)), prefix: true });
    else return null;
  }
  return used.length > 0 ? used : null;
}

function matchesQuery(bill, search) {
  if (!search.text) return true;
  // "SB1" matches SB1 itself and numbers that start with it (SB10, SB11); renderBills
  // puts an exact match first and says so when there is none.
  if (search.billNumber) return bill.bill_id.toUpperCase().startsWith(search.billNumber);
  if (search.actNumber) return bill.actNumber === search.actNumber;
  return hasAllTerms(bill, search.terms);
}

/** The filters a list link carries (everything but the search and the Saved view, which renderBills applies). */
function passesFilters(bill) {
  const status = statusFilter.value;
  const chamber = chamberFilter.value;
  const type = typeFilter.value;
  return (activeCategory === "All" || bill.category === activeCategory)
    && (status === "All" || bill.status === status)
    && (chamber === "All" || bill.chamber === chamber)
    && (type === "All" || (type === "bills" ? bill.isBill : !bill.isBill))
    && (calculatorFilter.value === "All" || Boolean(bill.calculator))
    && (committeeFilter.value === "All" || bill.committeeKey === committeeFilter.value)
    && (summaryFilter.value === "All" || (summaryFilter.value === "reviewed" ? summaryReview(bill)?.kind === "current" : summaryKind(bill) === summaryFilter.value))
    && (sponsorFilter === null || (leadOnly ? bill.leadIds : bill.sponsorIds).has(sponsorFilter));
}

let handoffTimer = 0;

/**
 * Cards are drawn in batches (roadmap L05). With 2,000 bills, building every card
 * on each keystroke would make typing lag on a slow phone. The count, Previous and
 * Next, and the CSV download always use the whole list; "Show more" and "Show all"
 * add cards, and keyboard focus moves to the first new one. A short tail (half a
 * batch or less) joins the batch before it, so 50 bills show as 50, not as 48 and
 * "Show 2 more".
 */
const CARD_BATCH = 48;

/** Where a batch meant to end at `target` ends: there, or at the end of the list if only a short tail would be left. */
function batchEnd(target) {
  const total = visibleBills.length;
  return total - target <= CARD_BATCH / 2 ? total : target;
}

/** Anything that changes which bills are listed, or their order. */
function currentListKey() {
  return `${listStateKey()}|${savedOnly}`;
}

/**
 * A bill's card, built once and kept while nothing on it changes (its Saved state,
 * or the other name it was found by), so a card that comes back when a search is
 * undone or a filter cleared isn't built again. A reloaded list brings new bill
 * objects, and with them new cards.
 */
let cardCache = new WeakMap(); // bill -> { key, card }

function cardFor(bill) {
  const alias = aliasMatches.get(bill.bill_id);
  const key = `${savedBills.has(bill.bill_id) ? `saved:${changeSinceSaved(bill)}|${summaryRewritten(bill)}` : ""}|${alias ? `${alias.typed}|${alias.other}` : ""}`
    + `|${textMatches.get(bill.bill_id)?.map(([words]) => words).join("|") ?? ""}`;
  const cached = cardCache.get(bill);
  if (cached?.key === key) return cached.card;
  const card = createBillCard(bill);
  cardCache.set(bill, { key, card });
  return card;
}

/**
 * Makes the list hold exactly these cards, in this order, touching only what
 * differs. A card already in its place stays put: a redraw that changes one card
 * (a bill saved) leaves the rest of the page, its scroll position and focus alone.
 */
function placeCards(cards) {
  let current = grid.firstElementChild;
  cards.forEach((card) => {
    if (card === current) current = current.nextElementSibling;
    else grid.insertBefore(card, current);
  });
  while (current) {
    const next = current.nextElementSibling;
    current.remove();
    current = next;
  }
}

/** Adds cards up to `upTo` bills into the list. Returns the index of the first new card. */
function appendCards(upTo) {
  const first = cardsRendered;
  const end = batchEnd(upTo);
  if (end > first) {
    const fragment = document.createDocumentFragment();
    for (let i = first; i < end; i++) fragment.appendChild(cardFor(visibleBills[i]));
    grid.appendChild(fragment);
    cardsRendered = end;
  }
  updateListMore();
  return first;
}

function updateListMore() {
  const total = visibleBills.length;
  const remaining = total - cardsRendered;
  listMore.hidden = remaining <= 0;
  if (remaining <= 0) return;
  const next = batchEnd(cardsRendered + CARD_BATCH) - cardsRendered;
  listMoreStatus.textContent = `Showing ${cardsRendered.toLocaleString("en-US")} of ${total.toLocaleString("en-US")} ${savedOnly ? "saved bills" : "bills"}.`;
  showMoreButton.textContent = `Show ${next} more`;
  showAllButton.hidden = next >= remaining;
  showAllButton.textContent = `Show all ${total.toLocaleString("en-US")}`;
}

/** Puts a bill's card on the page if the list has it, adding batches as needed (closing a bill, Back). */
function ensureCardRendered(billId) {
  if (!billId) return;
  const index = visibleBills.findIndex((bill) => bill.bill_id === billId);
  if (index >= cardsRendered) appendCards(Math.ceil((index + 1) / CARD_BATCH) * CARD_BATCH);
}

function showMoreCards(upTo) {
  const first = appendCards(upTo);
  // Continue from the first new card, so keyboard and screen reader users don't start over.
  grid.querySelectorAll(".card-open")[first]?.focus();
}

showMoreButton.addEventListener("click", () => showMoreCards(cardsRendered + CARD_BATCH));
showAllButton.addEventListener("click", () => showMoreCards(visibleBills.length));

function renderBills({ handoff = false } = {}) {
  if (!listReady) return; // still loading, or the load failed: the placeholders or Try again stay
  const search = interpretQuery(searchInput.value);
  const literal = new Set(bills.filter((bill) => matchesQuery(bill, search)));
  // Bills that use another form of a word typed (F09). Worked out with exact words only too, so the page can offer them.
  formMatches = new Map();
  if (search.terms.length > 0) {
    bills.forEach((bill) => {
      const forms = literal.has(bill) ? null : otherForms(bill, search);
      if (forms) formMatches.set(bill.bill_id, forms);
    });
  }
  // Bills that use another name for what was typed ("ARHOME" is written out in full
  // in bill titles). Each one says which name matched, on its card and above the list.
  aliasMatches = new Map();
  search.aliases.forEach((variant) => bills.forEach((bill) => {
    if (!literal.has(bill) && !formMatches.has(bill.bill_id) && !aliasMatches.has(bill.bill_id) && hasAllTermsOrForms(bill, variant.terms)) {
      aliasMatches.set(bill.bill_id, variant);
    }
  }));
  const found = (bill) => literal.has(bill) || (!exactOnly && formMatches.has(bill.bill_id)) || aliasMatches.has(bill.bill_id);
  // Bills whose official text says what was searched, in words their record doesn't use (F11).
  textMatches = new Map();
  bills.forEach((bill) => {
    const phrases = bill.textSources?.phrases && !found(bill) ? textPhrases(bill, search) : null;
    if (phrases) textMatches.set(bill.bill_id, phrases);
  });
  const queryMatches = bills.filter((bill) => found(bill) || textMatches.has(bill.bill_id));
  const linkMatches = queryMatches.filter(passesFilters);
  linkBillCount = linkMatches.length;
  visibleBills = savedOnly ? linkMatches.filter((bill) => savedBills.has(bill.bill_id)) : linkMatches;
  if (listShareKey !== null && listShareKey !== listStateKey()) {
    listShareKey = null;
    listStatus.textContent = "";
    listLinkBox.hidden = true;
  }

  // Plain text comparisons of precomputed keys: quick enough for thousands of bills.
  const byNumber = (a, b) => (a.numberKey < b.numberKey ? -1 : a.numberKey > b.numberKey ? 1 : 0);
  if (search.billNumber) {
    const exact = (bill) => (bill.bill_id.toUpperCase() === search.billNumber ? 0 : 1);
    visibleBills.sort((a, b) => exact(a) - exact(b) || byNumber(a, b));
  } else if (sortFilter.value === "bill") {
    visibleBills.sort(byNumber);
  } else {
    visibleBills.sort((a, b) => {
      const dateA = a.last_action_date || "";
      const dateB = b.last_action_date || "";
      return dateA < dateB ? 1 : dateA > dateB ? -1 : 0;
    });
  }

  const count = visibleBills.length;
  const shown = count.toLocaleString("en-US");
  const reviewStatus = summaryFilter.value === "reviewed" ? reviewStatusText() : "";
  resultsCount.textContent = reviewStatus || (savedOnly
    ? `${shown} saved ${count === 1 ? "bill" : "bills"}`
    : `${shown} ${count === 1 ? "bill" : "bills"} found`);
  // A first visit's calculator shortcut (F13) counts the bills whose calculator is available now; with none, or with
  // the filter already on, it goes.
  const withCalculator = bills.filter((bill) => bill.calculator);
  const calculators = withCalculator.length;
  calculatorShortcut.hidden = calculators === 0 || calculatorFilter.value !== "All";
  // Name the kind while there is one (F17): "a calculator" alone doesn't tell a reader whether it concerns them.
  const kind = withCalculator.every((bill) => bill.calculator.type === "min_wage") ? "a minimum wage calculator" : "a calculator";
  calculatorShortcut.textContent = calculators === 1 ? `Show the bill with ${kind}` : `Show the ${calculators} bills with ${kind}`;
  renderSearchNote(search);
  renderEmptyState(search, queryMatches);
  renderSavedNote();
  renderSponsorNote();

  // The same list redrawn (a bill saved, marked as seen) keeps the cards already
  // shown, so the page doesn't shrink under the reader. A new search or filter starts over.
  const listKey = currentListKey();
  const keep = listKey === renderedListKey ? cardsRendered : 0;
  renderedListKey = listKey;
  cardsRendered = batchEnd(Math.max(CARD_BATCH, keep));
  placeCards(visibleBills.slice(0, cardsRendered).map(cardFor));
  updateListMore();

  // Skeleton handoff: the first real cards fade in where the placeholders were.
  // Content is clickable at once; nothing waits for the animation.
  clearTimeout(handoffTimer);
  const fade = handoff && motion ? motion.duration("--motion-base") : 0;
  grid.classList.toggle("is-handoff", fade > 0);
  if (fade > 0) handoffTimer = setTimeout(() => grid.classList.remove("is-handoff"), fade + 100);

  updateFilterSummary();
  downloadCsvButton.disabled = count === 0;
  syncListUrl();
}

/**
 * Notes above the list: a typed bill number with no exact match (instead of
 * silently showing SB10 for "SB 1"), and bills found through another name for
 * what was typed, with a way to turn that off (roadmap F02).
 */
function renderSearchNote(search) {
  const parts = [];
  if (search.billNumber && visibleBills.length > 0
    && !visibleBills.some((bill) => bill.bill_id.toUpperCase() === search.billNumber)) {
    const label = formatBillId(search.billNumber);
    const hidden = bills.some((bill) => bill.bill_id.toUpperCase() === search.billNumber);
    parts.push(`${hidden ? `<strong>${billRef(label)}</strong> is in FiscalLens, but your filters hide it.`
      : `No bill numbered <strong>${billRef(label)}</strong> is in FiscalLens.${coverageGapText(search.billNumber) ? ` ${coverageGapText(search.billNumber)}` : ""}`} `
      + `Showing bills whose numbers start with ${billRef(label)}. `
      + `<a href="${escapeAttribute(officialBillUrl(search.billNumber))}" target="_blank" rel="noopener noreferrer">Look up ${billRef(label)} on arkleg.state.ar.us${NEW_TAB_MARK}</a>`);
  }
  const byForm = exactOnly ? [] : visibleBills.filter((bill) => formMatches.has(bill.bill_id));
  if (byForm.length > 0) {
    // One phrase per word typed and kind of match: “wages”, another form of “wage”; or “rental” or “renters”, which start with “rent”.
    const groups = new Map();
    byForm.flatMap((bill) => formMatches.get(bill.bill_id)).forEach(({ typed, word, prefix }) => {
      const key = `${prefix}|${typed}`;
      if (!groups.has(key)) groups.set(key, { typed, prefix, words: new Set() });
      groups.get(key).words.add(word);
    });
    const quote = (word) => `“${escapeHtml(word)}”`;
    const names = [...groups.values()].map(({ typed, prefix, words }) => {
      const list = [...words].map(quote);
      if (!prefix) return `${list[0]}, another form of ${quote(typed)}`;
      if (list.length > 3) return `${list.slice(0, 3).join(", ")} and other words that start with ${quote(typed)}`;
      return `${list.length > 1 ? `${list.slice(0, -1).join(", ")} or ` : ""}${list.at(-1)}, which ${list.length > 1 ? "start" : "starts"} with ${quote(typed)}`;
    }).join("; or ");
    parts.push(`Also showing ${byForm.length} ${byForm.length === 1 ? "bill that says" : "bills that say"} ${names}.`);
  }
  const byAlias = visibleBills.filter((bill) => aliasMatches.has(bill.bill_id));
  if (byAlias.length > 0) {
    const used = [...new Map(byAlias.map((bill) => {
      const variant = aliasMatches.get(bill.bill_id);
      return [`${variant.typed}|${variant.other}`, variant];
    })).values()];
    const names = used.map((variant) => `“${escapeHtml(variant.other)}”, another name for “${escapeHtml(variant.typed)}”`).join("; or ");
    parts.push(`Also showing ${byAlias.length} ${byAlias.length === 1 ? "bill that says" : "bills that say"} ${names}.`);
  }
  const byText = visibleBills.filter((bill) => textMatches.has(bill.bill_id));
  if (byText.length > 0) {
    const each = byText.map((bill) => `${billRef(bill.displayId)}, whose official text says ${textMatches.get(bill.bill_id)
      .map(([words, pointers]) => `“${escapeHtml(words)}” (${pointerLinks(bill.textSources, pointers)})`).join(" and ")}`);
    parts.push(`Also showing ${each.join("; and ")}. AI found those words in the ${byText.length === 1
      ? "version of the bill its summary was" : "versions of the bills their summaries were"} written from; no person has checked them.`);
  }
  if (byForm.length > 0 || byAlias.length > 0) {
    parts.push('<button type="button" class="link-button" data-exact="on">Show exact words only</button>');
  } else if (search.aliasesOff) {
    parts.push(`Showing exact words only. <button type="button" class="link-button" data-exact="off">Also find other names for “${escapeHtml(search.variants[0].typed)}”</button>`);
  } else if (exactOnly && formMatches.size > 0) {
    parts.push('Showing exact words only. <button type="button" class="link-button" data-exact="off">Also find other forms of these words</button>');
  }
  searchNote.hidden = parts.length === 0;
  searchNote.innerHTML = parts.join(" ");
}

/** Exact words only, or other names too. The toggle is re-drawn, so focus follows it. */
function setExactOnly(value) {
  exactOnly = value;
  renderBills();
  const again = searchNote.querySelector("[data-exact]") || emptyState.querySelector("[data-exact]");
  (again || pageHeading).focus({ preventScroll: true });
}

searchNote.addEventListener("click", (event) => {
  const toggle = event.target.closest("[data-exact]");
  if (toggle) setExactOnly(toggle.dataset.exact === "on");
});

/**
 * Why nothing matched, and the smallest fix. If filters hide matching bills,
 * offer to loosen exactly those filters (the query stays). If nothing in
 * FiscalLens matches, point to the legislature's own lookup.
 */
function renderEmptyState(search, queryMatches) {
  if (visibleBills.length > 0 || bills.length === 0) {
    emptyState.hidden = true;
    emptyState.innerHTML = "";
    return;
  }
  const quoted = search.raw ? `“${escapeHtml(search.raw.length > 60 ? `${search.raw.slice(0, 60)}…` : search.raw)}”` : "";
  if (summaryFilter.value === "reviewed" && reviewState !== "ready") {
    emptyState.innerHTML = `<h2>${reviewStatusText()}</h2>
      <p>We need those records to show which summaries a person has checked.</p>
      <div class="empty-actions"><button type="button" class="empty-action" data-loosen="summary">Show every summary</button></div>`;
    emptyState.hidden = false;
    return;
  }
  if (savedOnly && savedBills.size === 0) {
    emptyState.innerHTML = `<h2>No saved bills yet</h2>
      <p>Open any bill and choose <strong>Save bill</strong> to keep it here. Saved bills stay in this browser on this device, with no account.</p>
      <div class="empty-actions"><button type="button" class="empty-action" data-loosen="saved">Show all bills</button></div>`;
    emptyState.hidden = false;
    return;
  }
  const buttons = [];
  if (savedOnly) buttons.push(["saved", "Show all bills, not only saved ones"]);
  if (activeCategory !== "All") buttons.push(["category", "Show all topics"]);
  if (statusFilter.value !== "All") buttons.push(["status", "Show every status"]);
  if (chamberFilter.value !== "All") buttons.push(["chamber", "Show both chambers"]);
  if (typeFilter.value !== "All") buttons.push(["type", "Show every type"]);
  if (calculatorFilter.value !== "All") buttons.push(["calculator", "Include bills without a calculator"]);
  if (committeeFilter.value !== "All") buttons.push(["committee", "Show every committee"]);
  if (summaryFilter.value !== "All") buttons.push(["summary", "Show every summary"]);
  if (sponsorFilter !== null) buttons.push(["sponsor", leadOnly ? "Include bills they cosponsor" : "Show every sponsor's bills"]);
  const exactButton = search.aliasesOff
    ? `<button type="button" class="empty-action" data-exact="off">Also find other names for “${escapeHtml(search.variants[0].typed)}”</button>`
    : exactOnly && formMatches.size > 0 ? '<button type="button" class="empty-action" data-exact="off">Also find other forms of these words</button>' : "";

  let html;
  if (queryMatches.length > 0 && buttons.length > 0) {
    const count = queryMatches.length;
    const shown = count.toLocaleString("en-US");
    const onlySaved = savedOnly && buttons.length === 1;
    const hider = onlySaved ? "your saved list doesn't include" : "your filters hide";
    const lead = search.text
      ? `${shown} ${count === 1 ? "bill matches" : "bills match"} ${quoted}, but ${hider} ${count === 1 ? "it" : "them"}.`
      : `${onlySaved ? "Your saved list doesn't include" : "Your filters hide"} all ${shown} bills.`;
    if (buttons.length > 1) buttons.push(["all", "Clear all filters"]);
    html = `<h2>${onlySaved ? "No saved bills match" : "No bills with these filters"}</h2><p>${lead}</p>
      <div class="empty-actions">${buttons.map(([kind, label]) => `<button type="button" class="empty-action" data-loosen="${kind}">${label}</button>`).join("")}${exactButton}</div>`;
  } else {
    const number = search.billNumber;
    const official = number
      ? `<a href="${escapeAttribute(officialBillUrl(number))}" target="_blank" rel="noopener noreferrer">Look up ${billRef(formatBillId(number))} on arkleg.state.ar.us${NEW_TAB_MARK}</a>`
      : `<a href="${OFFICIAL_BILL_SEARCH_URL}" target="_blank" rel="noopener noreferrer">Search all bills on arkleg.state.ar.us${NEW_TAB_MARK}</a>`;
    const missing = number
      ? `<p class="empty-report">Think FiscalLens should have it? <a href="${escapeAttribute(missingBillReportUrl(number))}" target="_blank" rel="noopener noreferrer" data-report-missing="${escapeAttribute(number)}">Report ${billRef(formatBillId(number))} as missing on GitHub${NEW_TAB_MARK}</a></p>`
      : "";
    const gap = number ? coverageGapText(number) : "";
    html = gap ? `<h2>${billRef(formatBillId(number))} isn't in FiscalLens yet</h2><p>${gap}</p><div class="empty-actions">${official}</div>` : `<h2>No bills found</h2>
      <p>Nothing in FiscalLens matches ${quoted || "that search"}${savedOnly ? " among your saved bills" : ""}. FiscalLens has ${bills.length.toLocaleString("en-US")} ${bills.length === 1 ? "bill" : "bills"} so far, and the legislature's site has every one that has been filed.</p>
      <div class="empty-actions">${exactButton}${official}</div>${missing}`;
  }
  emptyState.innerHTML = html;
  emptyState.hidden = false;
}

emptyState.addEventListener("click", (event) => {
  const exact = event.target.closest("[data-exact]");
  if (exact) {
    setExactOnly(exact.dataset.exact === "on");
    return;
  }
  const loosen = event.target.closest("[data-loosen]")?.dataset.loosen;
  if (loosen) {
    if (loosen === "category" || loosen === "all") activeCategory = "All";
    if (loosen === "status" || loosen === "all") statusFilter.value = "All";
    if (loosen === "chamber" || loosen === "all") chamberFilter.value = "All";
    if (loosen === "type" || loosen === "all") typeFilter.value = "All";
    if (loosen === "calculator" || loosen === "all") calculatorFilter.value = "All";
    if (loosen === "committee" || loosen === "all") committeeFilter.value = "All";
    if (loosen === "summary" || loosen === "all") summaryFilter.value = "All";
    if (loosen === "sponsor" && leadOnly) leadOnly = false;
    else if (loosen === "sponsor" || loosen === "all") {
      sponsorFilter = null;
      leadOnly = false;
    }
    if (loosen === "saved" || loosen === "all") {
      savedOnly = false;
      updateViewSwitch();
    }
    syncCategoryPills();
    renderBills();
    // The button just disappeared with the empty state; continue from the heading.
    pageHeading.focus({ preventScroll: true });
    return;
  }
  const missing = event.target.closest("[data-report-missing]");
  if (missing) trackEvent("report_draft_opened", { bill_id: missing.dataset.reportMissing, kind: "missing_bill", method: "github" });
});

/**
 * Colour family for a status badge (see the --tone-* tokens in styles.css). Colour is
 * kept for change: a bill that has only been introduced stays neutral, so the eye goes
 * to the bills that moved. These are LegiScan's six statuses; "Unconfirmed" (an odd or
 * missing upstream code) gets its own dashed style; anything else is neutral.
 */
const STATUS_TONES = {
  introduced: "neutral",
  engrossed: "moving", // passed the chamber it started in
  enrolled: "pending", // passed both chambers; waiting on the governor
  passed: "passed",
  vetoed: "stopped",
  failed: "stopped",
  unconfirmed: "unknown",
};

function statusTone(status) {
  return STATUS_TONES[String(status ?? "").trim().toLowerCase()] ?? "neutral";
}

function isUnconfirmed(status) {
  return String(status ?? "").trim().toLowerCase() === "unconfirmed";
}

function statusLabel(status) {
  if (isUnconfirmed(status)) return "Status unconfirmed";
  return String(status || "Status unknown");
}

function statusBadge(bill) {
  return `<span class="status-badge" data-tone="${statusTone(bill.status)}">${escapeHtml(statusLabel(bill.status))}</span>`;
}

function categoryLabel(category) {
  return category === "Uncategorized" || !category ? "Topic not set yet" : category;
}

// One formatter, and each date formatted once: building an Intl formatter per card
// was most of the cost of drawing a card on a slow phone (roadmap L05).
const DAY_FORMAT = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" });
const formattedDays = new Map();

function formatDate(isoDate) {
  if (!isoDate) return "Pending";
  let text = formattedDays.get(isoDate);
  if (text === undefined) {
    const parsed = new Date(`${isoDate}T12:00:00`);
    text = Number.isNaN(parsed.getTime()) ? String(isoDate) : DAY_FORMAT.format(parsed);
    formattedDays.set(isoDate, text);
  }
  return text;
}

/*
 * Fiscal impact is never read from `fiscal_note`. The AI wrote that field without
 * fiscal data (roadmap D01), so an old "No fiscal note filed" and a missing value
 * both show as "not checked yet" (see soWhat below).
 */
/** Clicks on these inside a card do their own thing and must not open the modal. */
const CARD_INNER_INTERACTIVE = "a, button:not(.card-open), input, select, textarea, label, [data-card-ignore]";

/**
 * Builds one bill card. The whole card is the tap target, but its one focus stop is a
 * native button in the headline (roadmap J10), named by bill number and headline and
 * described by status, latest action and notes. The card stays a plain <article>, so
 * users can still drag to select text. Clicks are handled once, on the grid (see below).
 */
function createBillCard(bill) {
  const card = document.createElement("article");
  card.className = "bill-card";
  card.dataset.billId = bill.bill_id;
  const twins = bill.sameTitleAs?.length ? bill.sameTitleAs.map(formatBillId).join(" and ") : "";
  // "Filed" only repeats the Introduced badge.
  const action = /^filed\.?$/i.test(String(bill.last_action ?? "").trim()) ? "" : cardActionText(bill);
  const saved = savedBills.has(bill.bill_id);
  const change = saved ? changeSinceSaved(bill) : "";
  const rewritten = saved && summaryRewritten(bill);
  const alias = aliasMatches.get(bill.bill_id);
  const text = textMatches.get(bill.bill_id);
  const textSays = text ? `Its official text says ${text.map(([words, pointers]) => `“${words}” (${pointers.map(pointerText).join("; ")})`).join(" and ")}.` : "";
  const about = [
    `${statusLabel(bill.status)}.`,
    action ? `Latest action: ${action}` : "",
    twins ? `Same official title as ${twins}.` : "",
    bill.summaryPending ? "Summary pending." : "",
    saved ? `Saved.${change ? ` New since you saved it: ${change}` : ""}${rewritten ? " Its summary was rewritten since then." : ""}` : "",
    alias ? `Found because it says “${alias.other}”, another name for “${alias.typed}”.` : "",
    textSays,
  ].filter(Boolean).join(" ");
  const aboutId = `card-about-${bill.bill_id}`;

  // No fiscal line on cards: no fiscal figure in the data has been checked.
  card.innerHTML = `
    <div class="card-top">
      <span class="bill-id">${escapeHtml(bill.displayId)}</span>
      ${statusBadge(bill)}
      <time class="card-date" datetime="${escapeAttribute(bill.last_action_date || "")}">${escapeHtml(formatDate(bill.last_action_date))}</time>
    </div>
    ${action ? `<p class="card-action">${escapeHtml(action)}</p>` : ""}
    <h2><button class="card-open" type="button" aria-describedby="${escapeAttribute(aboutId)}"><span class="sr-only">${escapeHtml(bill.displayId)}: </span><span class="card-headline">${escapeHtml(bill.headline)}</span></button></h2>
    ${titleAddsToHeadline(bill) ? `<p class="legal-title">${escapeHtml(bill.title)}</p>` : ""}
    ${twins ? `<p class="twin-note">Same official title as ${escapeHtml(twins)}. FiscalLens hasn't compared their texts.</p>` : ""}
    ${alias ? `<p class="alias-note">Says “${escapeHtml(alias.other)}”, another name for “${escapeHtml(alias.typed)}”.</p>` : ""}
    ${textSays ? `<p class="text-note">${escapeHtml(textSays)}</p>` : ""}
    <div class="card-footer">
      <span class="category-pill">${escapeHtml(categoryLabel(bill.category))}</span>
      ${bill.calculator ? '<span class="calc-chip">Calculator</span>' : ""}
      ${bill.summaryPending ? '<span class="pending-chip">Summary pending</span>' : ""}
      ${saved ? '<span class="saved-chip">Saved</span>' : ""}
      ${change ? '<span class="new-chip">New activity</span>' : rewritten ? '<span class="new-chip">Summary rewritten</span>' : ""}
      <span class="card-cta" aria-hidden="true">Details <span class="card-arrow">→</span></span>
    </div>
    <span id="${escapeAttribute(aboutId)}" hidden>${escapeHtml(about)}</span>`;
  return card;
}

const TITLE_FILLER = new Set(["the", "and", "for", "from", "with", "that", "this", "act", "acts", "law", "laws", "state", "arkansas", "certain"]);
/** A title's telling words, cut to five letters so "exempt" matches "exempting". */
const telling = (text) => foldText(text).split(" ").filter((word) => word.length >= 3 && !TITLE_FILLER.has(word)).map((word) => word.slice(0, 5));

/** A card repeats the official title only when it says something the headline doesn't. */
function titleAddsToHeadline(bill) {
  const headline = new Set(telling(bill.headline));
  return telling(bill.title).some((word) => !headline.has(word));
}

/* Latest action in words (roadmap C01) -----------------------------------
 * The official wording comes from LegiScan's master list (last_action), with
 * the chamber where it happened when the bill's history confirms it. A short
 * plain-English line is added only for actions recognized with certainty; any
 * other wording is shown as it is. The official wording is always one tap away.
 * ---------------------------------------------------------------------- */
const SMALL_WORDS = new Set(["a", "an", "and", "as", "at", "for", "in", "of", "on", "or", "the", "to"]);

function titleCase(text) {
  return String(text ?? "").toLowerCase().split(/(\s+)/)
    .map((word, index) => (index > 0 && SMALL_WORDS.has(word) ? word : word.charAt(0).toUpperCase() + word.slice(1)))
    .join("");
}

/**
 * "REVENUE & TAXATION- HOUSE" -> "Revenue & Taxation (House)", and "the Committee on
 * PUBLIC HEALTH" -> "Public Health". Only words in capitals change; short ones that
 * aren't ordinary small words ("ALC") are kept as abbreviations. The chamber is
 * left off when the line already names it (actionChamber).
 */
function committeeName(raw, actionChamber = "") {
  let chamber = "";
  const name = String(raw ?? "").trim().replace(/[.;,]+$/, "")
    .replace(/\s*-\s*(HOUSE|SENATE)$/i, (_, which) => { chamber = titleCase(which); return ""; })
    .replace(/^the\s+/i, "").replace(/^committee on\s+/i, "").trim()
    .split(/(\s+)/)
    .map((word, index) => {
      const letters = word.replace(/[^A-Za-z]/g, "");
      if (letters.length < 2 || letters !== letters.toUpperCase()) return word;
      const lower = word.toLowerCase();
      if (SMALL_WORDS.has(lower)) return index > 0 ? lower : lower.charAt(0).toUpperCase() + lower.slice(1);
      if (letters.length <= 3) return word;
      return word.charAt(0) + word.slice(1).toLowerCase();
    })
    .join("");
  // "(House)" only when it adds something: not after "House:" on the same line.
  return chamber && chamber !== actionChamber ? `${name} (${chamber})` : name;
}

/** The act number an "is now Act N" notice gives this measure, or null: it must name the whole measure, so HB1 isn't HB10 (roadmap C09). */
function actNoticeNumber(action, billId) {
  const match = String(action ?? "").match(/\b([A-Z]{1,4})\s*0*(\d{1,5}) is now act (\d{1,4})\b/i);
  const want = String(billId ?? "").match(/^([A-Z]+)(\d+)$/);
  return match && want && match[1].toUpperCase() === want[1] && Number(match[2]) === Number(want[2]) && Number(match[3]) > 0 ? Number(match[3]) : null;
}

/** A plain-English line for an official action of the bill `billId`, or "" when it isn't a familiar one. */
function describeAction(text, chamber = "", billId = "") {
  const action = String(text ?? "").replace(/\s+/g, " ").trim();
  if (!action) return "";
  const place = chamber === "House" || chamber === "Senate" ? `the ${chamber}` : "";
  let match;
  const act = actNoticeNumber(action, billId);
  if (act) return `Became Act ${act}.`;
  // Only the sponsor withdrawing the measure itself: "Withdrawn from committee" and
  // "Amendment No. 1 withdrawn" aren't that.
  if (/^(?:bill )?withdrawn by (?:the )?(?:author|sponsor)\b/i.test(action)) return "Withdrawn by its sponsor.";
  // Only wording that says it happened: a motion to override can be withdrawn or fail (roadmap C09).
  if (/\bveto\b.*\b(?:overridden|overrode)\b|\b(?:overridden|overrode)\b.*\bveto\b/i.test(action)
    && !/\b(?:motion|withdrawn|failed|tabled)\b/i.test(action)) return "The governor's veto was overridden.";
  if (/\bvetoed\b/i.test(action)) return "Vetoed by the governor.";
  if (/\bsigned by the governor\b/i.test(action)) return "Signed by the governor.";
  if (/\b(?:delivered|transmitted|sent) to the governor\b/i.test(action)) return "Sent to the governor.";
  if (/\bread (?:the )?third time and passed\b/i.test(action)) return place ? `Passed ${place}.` : "Passed a floor vote.";
  if ((match = action.match(/\breceived from the (house|senate)\b/i))) return `Arrived from the ${titleCase(match[1])}.`;
  if (/\bdo not pass\b/i.test(action)) return "A committee recommended that it not pass.";
  if (/\bdo pass as amended\b/i.test(action)) return "A committee recommended it pass, with changes.";
  if (/\bdo pass\b/i.test(action)) return "A committee recommended it pass.";
  if ((match = action.match(/\bre-?referred to (.+)$/i))) return `Sent to another committee: ${committeeName(match[1], chamber)}.`;
  if ((match = action.match(/\breferred to (.+)$/i))) return `Sent to a committee: ${committeeName(match[1], chamber)}.`;
  if (/^(?:pre-?filed|filed)\b/i.test(action)) return "Filed.";
  return "";
}

/** The card's action line: chamber, then the plain line, or the official wording when there is none. */
function cardActionText(bill) {
  if (!bill.last_action) return "";
  const chamber = bill.last_action_chamber === "House" || bill.last_action_chamber === "Senate" ? `${bill.last_action_chamber}: ` : "";
  return `${chamber}${describeAction(bill.last_action, bill.last_action_chamber, bill.bill_id) || bill.last_action}`;
}

function billForCard(card) {
  return bills.find((bill) => bill.bill_id === card.dataset.billId) ?? null;
}

grid.addEventListener("click", (event) => {
  const card = event.target.closest(".bill-card");
  if (!card || !grid.contains(card)) return;
  // Inner controls (tags, share buttons, links added later) handle themselves.
  const inner = event.target.closest(CARD_INNER_INTERACTIVE);
  if (inner && card.contains(inner)) return;
  // A pointer that dragged to highlight text: let them copy it instead of opening the modal.
  // Enter and Space on the card's button click with detail 0, and always open.
  if (event.detail && hasTextSelectionIn(card)) return;
  const bill = billForCard(card);
  if (bill) openBill(bill, { source: "list", originRect: card.getBoundingClientRect() });
});

function hasTextSelectionIn(element) {
  const selection = window.getSelection();
  return Boolean(
    selection &&
    !selection.isCollapsed &&
    selection.toString().trim() !== "" &&
    element.contains(selection.anchorNode)
  );
}

/* ------------------------------------------------------------------ *
 * Bill modal
 *
 * Layout, most useful first: the plain-English headline and a "so what" line
 * (who gains, who pays, how much: stated only where FiscalLens has checked
 * it), then the source link, a copy-link button and when the data was checked,
 * then the summary and arguments. The official record (legal title, sponsors,
 * status, dates) and the problem report come after.
 * ------------------------------------------------------------------ */
function openBill(bill, { fromNav = null, source = "list", originRect = null, fromHistory = false, track = true } = {}) {
  flushCalculatorUse();
  clearTimeout(copyResetTimer);
  const wasOpen = modal.open;
  const wasPlaceholder = wasOpen && modal.hasAttribute("aria-busy");

  modalContent.className = "modal-content";
  modalContent.innerHTML = billViewMarkup(bill);
  modal.removeAttribute("aria-busy");

  if (!wasOpen) {
    // Remember where the feed was so closing the modal puts the user back exactly there.
    scrollBeforeModal = window.scrollY;
    openedFromList = source === "history" || Boolean(originRect);
    lockPageScroll();
    showDialogFrom(originRect);
  } else if (wasPlaceholder && motion?.duration("--motion-base")) {
    modalContent.classList.add("is-handoff");
  }
  billNotice.hidden = true; // a "no such bill" message is out of date once a bill is open
  currentModalBillId = bill.bill_id;
  displayedBill = bill;
  // Previous/Next should start the new bill at its top, not where the last one was scrolled.
  modalShell.scrollTop = 0;

  // Opening from the list adds a history entry, so Back closes the bill and returns to
  // the list. Previous/Next and links replace it: one visit, one entry (roadmap I04).
  if (!fromHistory && !historyBackPending) {
    if (source === "list" && !fromNav && !wasOpen) pushBillEntry(bill.bill_id);
    else replaceBillEntry(bill.bill_id);
  }

  if (bill.calculator) {
    renderCalculator(bill, modalContent.querySelector("#calculator-mount"));
  }
  loadHistory(bill);

  const navList = visibleBills.length > 0 ? visibleBills : bills;
  const index = navList.findIndex((item) => item.bill_id === bill.bill_id);
  const previousButton = modalContent.querySelector("#previous-bill");
  const nextButton = modalContent.querySelector("#next-bill");
  previousButton.disabled = index <= 0;
  nextButton.disabled = index === -1 || index >= navList.length - 1;
  previousButton.addEventListener("click", () => {
    if (index > 0) openBill(navList[index - 1], { fromNav: "previous-bill" });
  });
  nextButton.addEventListener("click", () => {
    if (index >= 0 && index < navList.length - 1) openBill(navList[index + 1], { fromNav: "next-bill" });
  });

  // The nav buttons were just re-created; keep keyboard focus on the one that was used.
  if (fromNav) {
    const again = modalContent.querySelector(`#${fromNav}`);
    (again.disabled ? modalContent.querySelector(".bill-nav button:not(:disabled)") : again)
      ?.focus({ preventScroll: true });
  }

  if (track) trackEvent("bill_opened", { bill_id: bill.bill_id, category: bill.category, source: fromNav ? "nav" : source });
}

/* ------------------------------------------------------------------ *
 * History (roadmap I04)
 *
 * A bill opened from the list gets its own history entry ({ fiscallensBill }),
 * so the browser's Back button closes it and returns to the same list, scroll
 * position and card, and Forward opens it again. Previous/Next replace that
 * entry. Closing the bill with its own button goes back too, so no duplicate
 * list entry is left behind. history.back() is asynchronous: while it is on its
 * way (historyBackPending), a bill opened in the meantime gets its entry when
 * it lands, and work queued with afterHistoryBack() runs then.
 * ------------------------------------------------------------------ */
let afterBackCallback = null;

function billEntryUrl(billId) {
  const url = new URL(window.location.href);
  url.searchParams.set("bill", billId);
  return url;
}

function pushBillEntry(billId) {
  // The page puts the list back itself when a bill closes (or at the top, for a sponsor's list). The browser's own
  // restore on Back would land after that and undo it, so it is off for the list's entry and the bill's.
  window.history.scrollRestoration = "manual";
  window.history.pushState({ fiscallensBill: true }, "", billEntryUrl(billId));
}

function replaceBillEntry(billId) {
  window.history.replaceState(window.history.state, "", billEntryUrl(billId));
}

/** Runs `callback` once the address is back on the list: at once, or when a pending Back lands. */
function afterHistoryBack(callback) {
  if (historyBackPending) afterBackCallback = callback;
  else callback();
}

window.addEventListener("popstate", () => {
  if (historyBackPending) {
    // The Back started by closing a bill has landed on the list's entry.
    historyBackPending = false;
    if (modal.open && currentModalBillId) pushBillEntry(currentModalBillId); // opened meanwhile
    const callback = afterBackCallback;
    afterBackCallback = null;
    callback?.();
    return;
  }
  // The browser's Back or Forward: the address says what to show. Search text is never
  // in it, so the search box stays as it is.
  if (applyListParams(new URLSearchParams(window.location.search)) && bills.length > 0) renderBills();
  const requested = requestedBillParam();
  if (!requested) {
    pendingDeepLink = null;
    if (modal.open) closeModal({ history: "none" });
    return;
  }
  if (bills.length === 0) {
    pendingDeepLink = requested;
    if (!modal.open) showBillSkeleton(requested);
    return;
  }
  const match = findBill(requested);
  if (!match) {
    if (modal.open) closeModal({ history: "none" });
    return;
  }
  if (!modal.open || currentModalBillId !== match.bill_id) openBill(match, { source: "history", fromHistory: true });
});

// A page restored from the back/forward cache starts with no Back on its way.
window.addEventListener("pageshow", (event) => {
  if (event.persisted) {
    historyBackPending = false;
    afterBackCallback = null;
  }
});

/**
 * Opens the dialog so it grows out of the card that was clicked (or from the
 * centre, for links and keyboard paging). CSS runs the transition; this only
 * points its transform-origin at the card. See .modal in styles.css.
 */
function showDialogFrom(originRect) {
  if (motion) motion.setOrigin(modal, null); // measure from a centred origin
  modal.showModal();
  if (motion && originRect) motion.setOrigin(modal, motion.originToward(modal, originRect, 32));
}

function billViewMarkup(bill) {
  const pendingWithoutText = bill.summaryPending && !bill.what_it_does;
  const superseded = bill.summaryPending && Boolean(bill.what_it_does); // K10: its words are history now
  return `
    <header class="modal-header">
      <div class="modal-meta">
        <span class="bill-id">${escapeHtml(bill.displayId)}</span>
        ${statusBadge(bill)}
        <span class="category-pill">${escapeHtml(categoryLabel(bill.category))}</span>
      </div>
      <h2 id="modal-title" tabindex="-1">${escapeHtml(bill.headline)}</h2>
      ${soWhat(bill)}
      ${sourceBar(bill)}
      ${contentsNav(bill, bill.summaryPending)}
    </header>
    ${savedChangeNotice(bill)}
    ${recordNotices(bill)}
    <div class="detail-grid">
      ${pendingWithoutText
        ? detailSection("What it does", "Summary pending. FiscalLens couldn't write a plain-English summary for this bill yet and will try again at its next update. Until then, the official bill page has the full text.", "", "wide", "summary-heading")
        : superseded
          ? `${detailSection("What it does", bill.summaryHold
            ? "Summary on hold. Until FiscalLens can tell which version of the text is current, the official bill page has every version."
            : "An updated summary is pending. Until FiscalLens writes it, the official bill page has the current text.", "", "wide", "summary-heading")}${earlierSummary(bill)}`
          : detailSection("What it does", bill.what_it_does || "No summary is available for this bill yet.", summaryProvenance(bill), "wide", "summary-heading", sourcedSummary(bill))}
      ${readingNote(bill)}
      ${bill.summaryPending ? "" : `<div class="support-critics">
        ${detailSection("Possible arguments for", bill.supporters_argue || "Not available.", "", "", "arguments-heading")}
        ${detailSection("Possible concerns", bill.critics_argue || "Not available.")}
        <p class="ai-note">Both lists are written by AI to show the kinds of arguments a bill like this tends to draw. They are not statements made by identified people or groups. <span data-argument-review>${escapeHtml(argumentReviewText(bill))}</span> <a class="record-more" href="./about.html#how-summaries-are-made">How summaries are made</a></p>
      </div>`}
      ${editorCheckMarkup(bill)}
    </div>
    ${bill.calculator ? '<section class="detail-grid calculator-block" aria-labelledby="calculator-heading"><h3 id="calculator-heading" tabindex="-1">Interactive calculator</h3><div id="calculator-mount"></div></section>' : ""}
    ${bill.calculatorOff ? `<p class="record-notice calculator-off">The calculator for ${escapeHtml(bill.displayId)} is off. A person checked it against ${escapeHtml(VERIFIED_CALCULATORS[bill.bill_id].textVersion)}, but ${escapeHtml(bill.calculatorOff)}. It comes back when the current text is the one checked, or once a person checks the new text.</p>` : ""}
    ${recordSection(bill)}
    <p class="back-to-top"><button type="button" class="link-button" data-jump-to="top">Back to the top of ${billRef(bill.displayId)}</button></p>
    ${printSource(bill)}
    <nav class="bill-nav" aria-label="Browse bills">
      <button id="previous-bill" type="button" aria-keyshortcuts="ArrowLeft">← Previous bill</button>
      <button id="next-bill" type="button" aria-keyshortcuts="ArrowRight">Next bill →</button>
    </nav>`;
}

/**
 * A changed or held bill's earlier summary (roadmap K10): dated history, closed by default and so left
 * off paper, without the arguments written with it. Never the current answer, which waits for a rewrite.
 */
function earlierSummary(bill) {
  const written = isDay(bill.summary_generated) ? ` written ${formatDate(bill.summary_generated)}` : "";
  return `<details class="detail-section detail-section--wide earlier-summary">
      <summary>Earlier summary${written}, from before the bill's latest change</summary>
      <p>${escapeHtml(bill.what_it_does)}</p>
      <p class="provenance">${escapeHtml(summaryProvenance(bill))}</p>
    </details>`;
}

/**
 * A short contents list under the header (roadmap J02). Buttons, not #links, so
 * the address and the history stay as they are. Only parts this bill has.
 */
function contentsNav(bill, withoutArguments) {
  const items = [
    ["summary-heading", "Summary"],
    bill.textSources?.note ? ["reading-heading", "In the text"] : null,
    withoutArguments ? null : ["arguments-heading", "Arguments"],
    bill.calculator ? ["calculator-heading", "Calculator"] : null,
    ["record-heading", "Status and sources"],
    ["history-heading", "History"],
  ].filter(Boolean);
  return `<nav class="bill-contents" aria-label="On this page">
      <span class="bill-contents-label" aria-hidden="true">Jump to</span>
      <ul>${items.map(([id, label]) => `<li><button type="button" data-jump-to="${id}">${label}</button></li>`).join("")}</ul>
    </nav>`;
}

/** Scrolls the bill view to a part of it and moves keyboard focus there. */
function jumpTo(id) {
  const target = modalContent.querySelector(id === "top" ? "#modal-title" : `#${CSS.escape(id)}`);
  if (!target) return;
  const behavior = motion?.duration("--motion-base") ? "smooth" : "auto";
  if (id === "top") modalShell.scrollTo({ top: 0, behavior });
  else target.scrollIntoView({ block: "start", behavior });
  target.focus({ preventScroll: true });
}

/** For paper: where the bill lives online, and how fresh the data was (roadmap J01). */
function printSource(bill) {
  return `<div class="print-only print-source">
      <p><strong>Official bill page:</strong> ${escapeHtml(safeOfficialUrl(bill))}</p>
      <p><strong>On FiscalLens AR:</strong> ${escapeHtml(shareUrlFor(bill))}</p>
      <p>${escapeHtml(billFreshnessText(bill))}. FiscalLens AR is independent and not part of the Arkansas General Assembly. Its summaries are written by AI; the official bill page is the record.</p>
    </div>`;
}

/**
 * The "so what" line. Who gains, who pays and how much are stated only where a
 * calculator models the bill's text (VERIFIED_CALCULATORS); everywhere else the
 * page says plainly that they haven't been checked, rather than letting an AI
 * that only read the title guess at dollar figures.
 */
function soWhat(bill) {
  const calc = bill.calculator;
  if (calc?.type === "min_wage") {
    const defaults = CALCULATOR_DEFAULTS.min_wage;
    const result = minimumWageImpact(Number(defaults.wage), Number(defaults.hours), calc.newMinimum);
    return `<dl class="so-what" aria-label="Who gains, who pays, and how much">
      <div><dt>Who gains</dt><dd>${escapeHtml(calc.gains)}</dd></div>
      <div><dt>Who pays</dt><dd>${escapeHtml(calc.pays)}</dd></div>
      <div><dt>How much</dt><dd>About <strong>${moneyWhole(result.annual)} a year</strong> more before taxes for someone paid ${money(Number(defaults.wage))} an hour for ${escapeHtml(defaults.hours)} hours a week, starting ${escapeHtml(calc.effectiveDate)}, if the bill becomes law as filed. An educational estimate. <button type="button" class="link-button" data-jump="calculator">Try your own numbers</button></dd></div>
    </dl>`;
  }
  return `<p class="so-what so-what--unchecked"><strong>Who gains, who pays and how much:</strong> Not worked out yet. FiscalLens states these only after a person has checked them against the bill text. The official bill page has the full text and any fiscal impact statement.</p>`;
}

/** Where to verify, how fresh the data is, and what a reader can do with the bill: in every bill view. */
function sourceBar(bill) {
  const saved = savedBills.has(bill.bill_id);
  return `<div class="source-bar">
      <a class="source-link" href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">Official bill page<span class="sr-only"> on arkleg.state.ar.us, opens in a new tab</span><span aria-hidden="true">↗</span></a>
      <button class="copy-link" type="button" data-copy-link>
        <svg class="icon" viewBox="0 0 20 20" width="15" height="15" aria-hidden="true" focusable="false"><path d="M8.5 11.5a3 3 0 0 0 4.24 0l2.83-2.83a3 3 0 0 0-4.24-4.24l-.7.7M11.5 8.5a3 3 0 0 0-4.24 0l-2.83 2.83a3 3 0 0 0 4.24 4.24l.7-.7"/></svg>
        <span class="copy-link-label">Copy link</span>
      </button>
      <button class="save-bill" type="button" data-save-bill data-saved="${saved}">
        <svg class="icon" viewBox="0 0 20 20" width="15" height="15" aria-hidden="true" focusable="false"><path d="M6 3.5h8a.5.5 0 0 1 .5.5v12.2l-4.5-3-4.5 3V4a.5.5 0 0 1 .5-.5Z"/></svg>
        <span class="save-bill-label">${saved ? "Remove from saved" : "Save bill"}</span>
      </button>
      <button class="print-bill" type="button" data-print>
        <svg class="icon" viewBox="0 0 20 20" width="15" height="15" aria-hidden="true" focusable="false"><path d="M6 7.5V3.5h8v4M6 13.5H4.5a1 1 0 0 1-1-1V8.5a1 1 0 0 1 1-1h11a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H14M6 11h8v5.5H6Z"/></svg>
        <span>Print</span>
      </button>
      <span class="sr-only" role="status" data-copy-status></span>
      <span class="sr-only" role="status" data-save-status></span>
      <p class="freshness">${escapeHtml(billFreshnessText(bill))}</p>
    </div>
    <p class="save-warning"${savedStorage === "blocked" && saved ? "" : " hidden"}>${escapeHtml(STORAGE_BLOCKED_TEXT)}</p>`;
}

/** A saved bill that moved since it was saved (or last marked as seen) says how. */
function savedChangeNotice(bill) {
  const change = [changeSinceSaved(bill), summaryRewritten(bill) ? "FiscalLens rewrote its plain-English summary, which isn't the bill moving." : ""].filter(Boolean).join(" ");
  if (!change) return "";
  return `<p class="record-notice saved-change"><strong>New since you saved ${billRef(bill.displayId)}:</strong> ${escapeHtml(change)}
      <button type="button" class="link-button" data-mark-seen>Mark as seen</button></p>`;
}

function billFreshnessText(bill) {
  const checked = checkedAt();
  if (!checked) return checkTimeAhead() ? UNKNOWN_CHECK_TEXT : "When this data was last checked isn't recorded yet";
  const since = staleSince(bill);
  const parts = [`Data checked ${formatArkansasTime(checked)}${since ? `, but this bill's record is from before ${formatArkansasTime(since)}` : ""}`];
  if (isDataStale()) parts.push("may be out of date");
  if (dataSource?.kind === "fallback") parts.push("saved copy on this device");
  return parts.join(" · ");
}

function recordNotices(bill) {
  const notes = [];
  const since = staleSince(bill);
  if (since) {
    const when = formatArkansasTime(since);
    notes.push(bill.stale_reason === "absent"
      ? `LegiScan has stopped listing this bill (since ${when}), so this is the last record FiscalLens got. Check the official bill page.`
      : bill.stale_reason === "deferred" || bill.stale_reason === "rate_limited"
        ? `This bill changed at LegiScan, and FiscalLens hasn't fetched the change yet (waiting since ${when}). Check the official bill page for what changed.`
        : `FiscalLens couldn't refresh this bill's record at its recent checks (since ${when}). Details may be out of date, so check the official bill page.`);
  }
  if (bill.summaryHold) {
    notes.push("This bill's summary is on hold: LegiScan lists versions of its text that can't be put in order, so FiscalLens can't tell which one is current. Check the official bill page, which has every version.");
  } else if (bill.summaryPending && bill.what_it_does) {
    notes.push("This bill changed after its summary was written. An updated summary is pending, so check the official bill page for what changed.");
  }
  if (bill.actNumber) {
    notes.push(`${bill.displayId} became Act ${bill.actNumber} of 2027. The plain-English summary here describes the bill as it was proposed, so read it as history: the act's text is the law. FiscalLens doesn't link agency guidance on carrying out acts.`);
  }
  if (bill.sameTitleAs?.length) {
    const others = bill.sameTitleAs.map(formatBillId).join(" and ");
    notes.push(`${bill.displayId} has the same official title as ${others}. FiscalLens hasn't compared their texts, and neither replaces the other unless the legislature says so. Compare their official pages.`);
  }
  return notes.map((text) => `<p class="record-notice">${escapeHtml(text)}</p>`).join("");
}

/** What to name when writing to a legislator (roadmap H07): the bill, its session, its latest text once known, the official page. Copied, never sent. */
function contactText(bill, details) {
  const latest = details?.latest_text;
  const version = latest && typeof latest === "object"
    ? `Latest text: ${versionLabel(latest)}${isDay(latest.date) ? `, ${formatDate(latest.date)}` : ""}\n` : "";
  return `${bill.displayId}, 2027 regular session of the Arkansas General Assembly\nTitle: ${bill.title}\n${version}Official page: ${safeOfficialUrl(bill)}`;
}

/** A citation of the bill itself (roadmap K08): session, bill, version, its text and official page, the day consulted. FiscalLens's own words stay out. */
function citationText(bill, details, now = new Date()) {
  const latest = details?.latest_text;
  const version = latest && typeof latest === "object"
    ? `Version: ${versionLabel(latest)}${isDay(latest.date) ? `, ${formatDate(latest.date)}` : ""}${Number.isInteger(latest.doc_id) ? ` (LegiScan document ${latest.doc_id})` : ""}${safeLink(latest.url) ? `\nBill text: ${safeLink(latest.url)}` : ""}`
    : `Version: ${latest === null ? "not named, because the record doesn't say which version is the latest" : "not shown here"}. Every version is on the official bill page.`;
  return `${bill.displayId}, 96th Arkansas General Assembly, 2027 Regular Session\n${version}\nOfficial bill page: ${safeOfficialUrl(bill)}\nConsulted ${DAY_FORMAT.format(now)}`;
}

/** Official district finders (roadmap H01). Both take a home address; FiscalLens never sees it. */
const HOUSE_FINDER_URL = "https://www.arkansashouse.org/learn/district-map/";
const SENATE_FINDER_URL = "https://senate.arkansas.gov/senators/senator-search/";

/**
 * Legal title, type, sponsors, status, latest action and sources: the official
 * record, after the explanation. Each status and type says what it means for
 * this kind of measure (roadmaps B06, C06), and never whether it will pass.
 */
function recordSection(bill) {
  const unconfirmed = isUnconfirmed(bill.status);
  const status = unconfirmed
    ? `Not confirmed. LegiScan reported ${bill.status_raw && bill.status_raw !== "missing" ? `an unfamiliar status code (${escapeHtml(bill.status_raw)})` : "no status"}, so check the official bill page.`
    : escapeHtml(statusLabel(bill.status));
  const statusNote = unconfirmed ? "" : statusExplainer(bill);
  const { prefix } = measureInfo(bill.bill_id);
  const typeName = MEASURE_NAMES[prefix] || "Measure";
  return `
    <section class="record" aria-labelledby="record-heading">
      <h3 id="record-heading" tabindex="-1">Official record</h3>
      <dl class="record-list">
        <div><dt>Official title</dt><dd class="modal-legal-title">${escapeHtml(bill.title)}</dd></div>
        <div><dt>Type</dt><dd>${escapeHtml(typeName)} (${escapeHtml(prefix)}). <span class="record-explainer">${escapeHtml(measureExplainer(bill))}</span>
          <a class="record-more" href="./guide.html#kinds">Kinds of measures</a></dd></div>
        <div><dt>Sponsors</dt><dd>${sponsorsMarkup(bill)}</dd></div>
        <div><dt>Status</dt><dd>${status}${statusNote ? ` <span class="record-explainer">${escapeHtml(statusNote)}</span>
          <a class="record-more" href="./guide.html#steps">How a bill moves</a>` : ""}</dd></div>
        ${latestActionRow(bill)}
        ${committeeRow(bill)}
        ${nextStepRow(bill)}
        ${lawRow(bill)}
        <div><dt>Sources</dt><dd><a href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">Official bill page on arkleg.state.ar.us${NEW_TAB_MARK}</a>.
          Bill data from LegiScan. ${escapeHtml(billFreshnessText(bill))}.</dd></div>
        <div class="citation"><dt>Citation</dt><dd>
          <pre class="citation-text">${escapeHtml(citationText(bill, matchedDetails(bill)))}</pre>
          <button type="button" class="citation-copy">Copy the citation</button>
          <p class="citation-note">This cites the bill itself. FiscalLens's summary, notes and estimates are commentary, not the bill's words: quote the bill's official text, and if you cite one part, add its section number as the text prints it, such as SECTION 2.</p></dd></div>
      </dl>
    </section>
    ${historySection(bill)}
    <section class="record-follow" aria-label="Following ${escapeAttribute(bill.displayId)}">
      <p class="state-alerts"><strong>Want an email when ${billRef(bill.displayId)} moves?</strong>
        The Arkansas Legislature's own site can send one. It's a separate site with its own free account, and FiscalLens never sees your email address.
        <a href="${STATE_TRACKING_URL}" target="_blank" rel="noopener noreferrer">Set up tracking for ${billRef(bill.displayId)} on arkleg.state.ar.us${NEW_TAB_MARK}</a></p>
      <p class="state-alerts legislators"><strong>Want to tell your legislators what you think?</strong>
        You have one state representative and one state senator, chosen by district. Find yours by home address with the
        <a href="${HOUSE_FINDER_URL}" target="_blank" rel="noopener noreferrer">Arkansas House district map${NEW_TAB_MARK}</a> and the
        <a href="${SENATE_FINDER_URL}" target="_blank" rel="noopener noreferrer">Arkansas Senate's senator search${NEW_TAB_MARK}</a>.
        A ZIP code can cover more than one district, so a full address is more exact. Both are official legislature sites, and FiscalLens never sees what you enter there.</p>
      <div class="contact-context">
        <p class="state-alerts"><strong>Writing to them?</strong> Name the bill exactly, and add the section number if you mean one part of it.
          You choose who to write to and what to say, and you send it yourself. FiscalLens sends nothing and takes no side.</p>
        <pre class="contact-text">${escapeHtml(contactText(bill, matchedDetails(bill)))}</pre>
        <button type="button" class="contact-copy">Copy the bill reference</button>
      </div>
      ${reportMarkup(bill)}
    </section>`;
}

/**
 * Sponsors grouped by role (roadmap H02): lead sponsors first, each with party and
 * district when LegiScan gives them, so two members with the same name read
 * differently. Older data lists names only. No list at all says so, with the source.
 */
function sponsorsMarkup(bill) {
  const refs = bill.sponsorRefs;
  if (refs?.length) {
    const groups = [["primary", "Lead sponsor", "Lead sponsors"], ["joint", "Joint sponsor", "Joint sponsors"],
      ["cosponsor", "Cosponsor", "Cosponsors"], ["sponsor", "Sponsor", "Sponsors"]];
    return groups.map(([type, one, many]) => {
      const members = refs.filter((ref) => ref.type === type);
      if (members.length === 0) return "";
      return `<span class="sponsor-group"><span class="sponsor-role">${members.length === 1 ? one : many}:</span> ${members.map(sponsorRefMarkup).join(", ")}</span>`;
    }).join(" ");
  }
  const names = Array.isArray(bill.sponsors) ? bill.sponsors.filter(Boolean) : [];
  if (names.length > 0) return names.map(sponsorMarkup).join(", ");
  return `None listed in the data FiscalLens receives. The official bill page lists its sponsors.
    <a href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">Check the sponsors of ${billRef(bill.displayId)} on arkleg.state.ar.us${NEW_TAB_MARK}</a>`;
}

/** One sponsor by LegiScan ID: a button to their other bills when they have more than one here. */
function sponsorRefMarkup(ref) {
  const details = sponsorDetails(ref);
  const about = details ? ` <span class="sponsor-details">(${escapeHtml(details)})</span>` : "";
  const entry = ref.id ? sponsorIndex.get(ref.id) : null;
  if (!entry || entry.count < 2) return `<span class="sponsor-name">${escapeHtml(ref.name)}${about}</span>`;
  const spoken = `${ref.name}${details ? `, ${details}` : ""}: show all ${entry.count} bills in FiscalLens with this sponsor`;
  return `<button type="button" class="link-button sponsor-link sponsor-link--member" data-sponsor-id="${ref.id}" aria-label="${escapeAttribute(spoken)}"><span class="sponsor-link-name">${escapeHtml(ref.name)}</span>${about}<span class="sponsor-count"> · ${entry.count} bills</span></button>`;
}

/**
 * The committee the bill is waiting in, as LegiScan reports it (roadmap G01).
 * Every case is said plainly: a named committee, one LegiScan doesn't name, none
 * now, or not recorded yet (a record from before FiscalLens kept committees).
 */
function committeeRow(bill) {
  const committee = bill.committeeInfo;
  const official = `<a href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">official bill page${NEW_TAB_MARK}</a>`;
  let text;
  if (committee === undefined) {
    text = `Not recorded yet. FiscalLens adds committees at its next data update; the ${official} shows the current one.`;
  } else if (committee === null) {
    text = `Not waiting in a committee now, according to LegiScan. <span class="record-explainer">The ${official} has every referral.</span>`;
  } else if (!committee.name) {
    text = `In a committee LegiScan doesn't name. The ${official} shows which one.`;
  } else {
    const page = committeePage(committee);
    text = `${escapeHtml(committeeLabel(committee))}. <span class="record-explainer">LegiScan lists ${billRef(bill.displayId)} as waiting in this committee.
      Meeting times and agendas are on the <a href="${escapeAttribute(SESSION.calendarUrl)}" target="_blank" rel="noopener noreferrer">legislature's calendar${NEW_TAB_MARK}</a>.
      Members and contacts: <a href="${escapeAttribute(page.url)}" target="_blank" rel="noopener noreferrer" data-committee-page>${page.exact ? "the committee's page" : `the ${committee.chamber || "legislature"}'s committee list`} on arkleg.state.ar.us${NEW_TAB_MARK}</a>.</span>
      <a class="record-more" href="./guide.html#committee-visit">Going to a committee meeting</a>`;
  }
  return `<div><dt>Committee</dt><dd>${text}</dd></div>`;
}

/**
 * Who acts next (roadmap G02), only for states the record shows for certain. An
 * expected step is never called scheduled: agendas and calendars set hearings and
 * votes. Anything else says FiscalLens can't tell, and points to the official page.
 */
function nextStepRow(bill) {
  const plain = describeAction(bill.last_action, bill.last_action_chamber, bill.bill_id);
  const status = String(bill.status ?? "").trim().toLowerCase();
  const home = { house: "House", senate: "Senate" }[measureInfo(bill.bill_id).chamber] || "";
  const other = { House: "Senate", Senate: "House" }[home] || "";
  const committee = bill.committeeInfo;
  let text = "";
  if (plain === "Withdrawn by its sponsor.") {
    text = "No one: its sponsor withdrew it, so no further step is expected.";
  } else if (bill.isBill && !isUnconfirmed(bill.status)) {
    if (status === "passed") text = "No one in the legislature: it became law.";
    else if (status === "vetoed") text = "The House and Senate: each can vote to override the veto.";
    else if (status === "enrolled") text = "The governor, who can sign it, veto it, or let it become law without signing.";
    else if (status === "introduced" || status === "engrossed") {
      if (committee?.name) {
        text = `The committee that has it, ${committeeLabel(committee)}: it can recommend that the bill pass, with or without changes, or not act on it. A hearing is set only when the bill is on the committee's agenda.`;
      } else if (committee) {
        text = "The committee that has it. The official bill page shows which one.";
      } else if (committee === null && status === "introduced" && plain === "Filed." && home) {
        text = `The ${home}: it sends the bill to a committee.${sessionPhase(dataMeta) === "prefile" ? " Bills filed before the session are sent once it opens on January 11, 2027." : ""}`;
      } else if (committee === null && plain.startsWith("A committee recommended it pass")) {
        text = `The whole ${bill.last_action_chamber === "House" || bill.last_action_chamber === "Senate" ? bill.last_action_chamber : "chamber"}: it can vote on the bill once it's on the chamber's calendar.`;
      } else if (committee === null && status === "engrossed" && other && (plain === `Passed the ${home}.` || plain === `Arrived from the ${home}.`)) {
        text = `The ${other}: it sends the bill to a committee.`;
      }
    }
  }
  if (!text) {
    text = `FiscalLens can't tell from the record it has, so it doesn't guess. The <a href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">official bill page${NEW_TAB_MARK}</a> has the latest.`;
  } else {
    text = escapeHtml(text);
  }
  return `<div><dt>Who acts next</dt><dd>${text}</dd></div>`;
}

/**
 * Is it law yet? Read only from events in the record and the status, never from
 * time passed: a bill left with the governor isn't assumed to have become law
 * (roadmap C05). Without the full history, the latest action stands in for it.
 */
function lawRow(bill, history = null, texts = []) {
  const status = String(bill.status ?? "").trim().toLowerCase();
  const events = history ?? (bill.last_action ? [{ date: bill.last_action_date, action: bill.last_action, chamber: bill.last_action_chamber }] : []);
  let act = null;
  let veto = null;
  let sent = null;
  const passed = {};
  for (const entry of events) {
    const plain = describeAction(entry.action, entry.chamber, bill.bill_id);
    const number = plain.match(/^Became Act (\d+)\.$/)?.[1];
    // The list's act number, dated by its earliest notice, whatever order the history comes in (C09).
    if (number && Number(number) === bill.actNumber && (!act || String(entry.date) < String(act.date))) act = { ...entry, number };
    else if (plain === "Vetoed by the governor.") veto = entry;
    else if (plain === "Sent to the governor.") sent = entry;
    else if (plain === "Passed the House." || plain === "Passed the Senate.") passed[entry.chamber] = entry;
  }
  if (!act && bill.actNumber) act = { number: String(bill.actNumber) }; // the list knows it even when the latest action doesn't say
  // The enacted version, as LegiScan names it (roadmap C08).
  const finalText = texts.filter((version) => /^chaptered$/i.test(String(version.type ?? "")) && safeLink(version.url)).at(-1);
  const on = (entry) => (isDay(entry?.date) ? ` on ${formatDate(entry.date)}` : "");
  const start = " When it takes effect isn't in the record FiscalLens has. Acts without an emergency clause or their own effective date generally take effect on the 91st day after the session ends; the act's text on the official bill page says which applies.";
  const home = passed.House ? "House" : passed.Senate ? "Senate" : { house: "House", senate: "Senate" }[measureInfo(bill.bill_id).chamber] || "";
  const other = { House: "Senate", Senate: "House" }[home];
  let text = "";
  if (!bill.isBill || status === "failed" || describeAction(bill.last_action, "", bill.bill_id) === "Withdrawn by its sponsor.") text = "";
  else if (act) text = `Yes. It became Act ${act.number}${on(act)}.${start}`;
  else if (status === "passed") text = `Yes, by LegiScan's status. The act number isn't in the record FiscalLens has; the official bill page lists it.${start}`;
  else if (veto || status === "vetoed") text = `No. The governor vetoed it${on(veto)}. It becomes law only if a majority of the members elected to each chamber vote to override the veto.`;
  else if (sent || status === "enrolled") text = `Not yet. Both chambers passed it${sent ? `, and it went to the governor${on(sent)}` : ""}. The governor can sign it, veto it or let it become law without signing; FiscalLens shows which only when the record does.`;
  else if (passed.House && passed.Senate) text = `Not yet. It passed the House${on(passed.House)} and the Senate${on(passed.Senate)}. It becomes law only after the governor acts, and the record will show that.`;
  else if ((passed[home] || status === "engrossed") && other) text = `Not yet. It passed the ${home}${on(passed[home])}. The ${other} has to pass it too before it goes to the governor.`;
  const read = text && act && finalText
    ? ` <a href="${escapeAttribute(safeLink(finalText.url))}" target="_blank" rel="noopener noreferrer">Read Act ${escapeHtml(act.number)}'s text${NEW_TAB_MARK}</a>` : "";
  return `<div data-law-row${text ? "" : " hidden"}><dt>Is it law yet</dt><dd>${escapeHtml(text)}${read}</dd></div>`;
}

/** A sponsor with more than one bill here becomes a button that lists them all (older data: names only). */
function sponsorMarkup(name) {
  const count = sponsorBillCounts.get(name) || 0;
  if (count < 2) return escapeHtml(name);
  return `<button type="button" class="link-button sponsor-link" data-sponsor="${escapeAttribute(name)}"
    aria-label="${escapeAttribute(`${name}: show all ${count} bills in FiscalLens with this sponsor`)}">${escapeHtml(name)}<span class="sponsor-count"> (${count} bills)</span></button>`;
}

/** The latest action: its date and chamber, a plain-English line if one is known, and the official wording. */
function latestActionRow(bill) {
  const date = `<time datetime="${escapeAttribute(bill.last_action_date || "")}">${escapeHtml(formatDate(bill.last_action_date))}</time>`;
  if (!bill.last_action) return `<div><dt>Last action</dt><dd>${date}</dd></div>`;
  const chamber = bill.last_action_chamber === "House" || bill.last_action_chamber === "Senate" ? ` · ${bill.last_action_chamber}` : "";
  const plain = describeAction(bill.last_action, bill.last_action_chamber, bill.bill_id);
  const wording = plain
    ? `${escapeHtml(plain)} <span class="official-wording">Official wording: “${escapeHtml(bill.last_action)}”</span>`
    : `<span class="official-wording official-wording--only">“${escapeHtml(bill.last_action)}”</span>`;
  // The space after <br> keeps the two lines apart in copied text; on screen it collapses.
  return `<div><dt>Latest action</dt><dd>${date}${escapeHtml(chamber)}<br> ${wording}</dd></div>`;
}

/* ------------------------------------------------------------------ *
 * History (roadmap C03)
 *
 * The actions LegiScan reports for the bill, oldest first, with its chamber,
 * a plain line where one is known and the official wording; then roll calls,
 * text versions, amendments and other filed documents. They live in a small
 * file per bill (data/details/<BILL>.json), loaded when the bill is opened, so
 * the list itself stays small. A file is shown only when its change_hash
 * matches the list's record of the bill, so an older list never sits beside
 * newer details (or the reverse) and the latest entry agrees with the card.
 * ------------------------------------------------------------------ */
const detailCache = new Map(); // bill_id -> { status: "ok" | "missing", data }; emptied when the list reloads
/** The details only when they are this list's record of the bill: same bill, same change_hash, else null. Everything drawn from details goes through here (roadmap C10). */
function matchedDetails(bill, result = detailCache.get(bill.bill_id)) {
  return result?.status === "ok" && result.data.bill_id === bill.bill_id && (result.data.change_hash ?? null) === (bill.change_hash ?? null) ? result.data : null;
}
const HISTORY_RECENT_DAYS = 5; // dates shown at first; earlier ones wait behind a button

function historySection(bill) {
  return `<section class="history" aria-labelledby="history-heading" data-history-for="${escapeAttribute(bill.bill_id)}">
      <h3 id="history-heading" tabindex="-1">History</h3>
      <div class="history-body" aria-busy="true">
        <p class="history-status">Loading the history of ${billRef(bill.displayId)}…</p>
      </div>
    </section>`;
}

/** The bill's detail file: { status: "ok", data }, { status: "missing" } (not published yet) or { status: "error", detail }. */
async function fetchDetails(billId) {
  const cached = detailCache.get(billId);
  if (cached) return cached;
  const list = bills;
  let result;
  try {
    const response = await fetch(`./data/details/${encodeURIComponent(billId)}.json`, { cache: "no-cache" });
    if (response.status === 404) {
      result = { status: "missing" };
    } else if (!response.ok) {
      result = { status: "error", detail: `HTTP ${response.status}` };
    } else {
      const data = await response.json().catch(() => null);
      result = data && typeof data === "object" && data.bill_id === billId
        ? { status: "ok", data }
        : { status: "error", detail: "the file couldn't be read" };
    }
  } catch {
    result = { status: "error", detail: "the network request failed" };
  }
  if (result.status !== "error" && list === bills) detailCache.set(billId, result); // a reply begun under an older list isn't kept for this one
  return result;
}

function historyBody(billId) {
  return modalContent.querySelector(`.history[data-history-for="${CSS.escape(billId)}"] .history-body`);
}

/** Loads and shows the open bill's history. An answer for a bill, or a copy of the list, that is no longer shown is dropped (roadmap C10). */
async function loadHistory(bill) {
  const waiting = historyBody(bill.bill_id);
  if (!waiting) return;
  waiting.setAttribute("aria-busy", "true");
  const result = await fetchDetails(bill.bill_id);
  const body = historyBody(bill.bill_id);
  if (!body || currentModalBillId !== bill.bill_id || displayedBill !== bill) return;
  body.innerHTML = historyMarkup(bill, result);
  body.removeAttribute("aria-busy");
  const details = matchedDetails(bill, result);
  const contact = modalContent.querySelector(".contact-text");
  if (contact && details) contact.textContent = contactText(bill, details);
  const citation = modalContent.querySelector(".citation-text");
  if (citation && details) citation.textContent = citationText(bill, details);
  // The full history can confirm an act number or a date the latest action alone doesn't give.
  const law = modalContent.querySelector("[data-law-row]");
  if (law && details) {
    law.outerHTML = lawRow(bill, entriesOf(details, "history", (entry) => isDay(entry.date) && isText(entry.action)),
      entriesOf(details, "texts", (version) => isText(version.type)));
  }
  // A saved bill: the first details seen set its text version; a newer one is known only once they arrive (roadmap I02).
  const saved = savedBills.get(bill.bill_id);
  const textId = String(loadedLatestText(bill, details)?.doc_id ?? "");
  if (saved && textId && !saved.textId) {
    changeSavedBills(() => {
      const stored = savedBills.get(bill.bill_id);
      if (stored && !stored.textId) savedBills.set(bill.bill_id, { ...stored, textId });
    });
  } else if (saved && textId && textId !== saved.textId) {
    modalContent.querySelector(".saved-change")?.remove();
    modalContent.querySelector(".modal-header")?.insertAdjacentHTML("afterend", savedChangeNotice(bill));
    renderBills(); // the card behind gets its New activity chip
  }
}

/** An https link to the legislature or LegiScan, or "" for anything else. */
function safeLink(value) {
  try {
    const url = new URL(String(value ?? ""));
    if (url.protocol === "https:" && OFFICIAL_LINK_HOSTS.has(url.hostname)) return url.href;
  } catch {
    // Not a parseable URL.
  }
  return "";
}

const isDay = (value) => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value);
const isText = (value) => typeof value === "string" && value.trim() !== "";
const entriesOf = (details, field, keep) => (Array.isArray(details[field]) ? details[field] : []).filter((entry) => entry && typeof entry === "object" && keep(entry));
const documentLink = (url, label) => (safeLink(url) ? ` <a href="${escapeAttribute(safeLink(url))}" target="_blank" rel="noopener noreferrer">${label}${NEW_TAB_MARK}</a>` : "");
const dayOf = (entry) => (isDay(entry.date) ? `<time datetime="${entry.date}">${escapeHtml(formatDate(entry.date))}</time>` : "");
const datedLabel = (entry) => (isDay(entry.date) ? `, ${dayOf(entry)}` : "");
/** A text version's type, or a plain admission that the record doesn't give one (roadmap A12). */
const versionLabel = (text) => (isText(text.type) ? text.type : "Unlabeled version");

function historyMarkup(bill, result) {
  const official = `<a href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">See the history on arkleg.state.ar.us${NEW_TAB_MARK}</a>`;
  if (result.status === "missing") {
    const checked = checkedAt();
    const when = checked && !Number.isNaN(checked.getTime()) ? ` (the data was last checked ${escapeHtml(formatArkansasTime(checked))})` : "";
    return `<p class="history-status">The full history of ${billRef(bill.displayId)} isn't in FiscalLens yet${when}. It's added at the next data update. ${official}</p>`;
  }
  if (result.status === "error") {
    return `<p class="history-status">The history didn't load (${escapeHtml(result.detail)}). <button type="button" class="link-button" data-history-retry>Try again</button> ${official}</p>`;
  }
  const details = result.data;
  if ((details.change_hash ?? null) !== (bill.change_hash ?? null)) {
    return `<p class="history-status">This history and the rest of the page come from different updates, so it isn't shown here.
      <button type="button" class="link-button" data-history-refresh>Load the latest list</button> ${official}</p>`;
  }

  const history = entriesOf(details, "history", (entry) => isDay(entry.date) && isText(entry.action));
  const parts = [timelineMarkup(bill, history)];

  const votes = entriesOf(details, "votes", (vote) => isDay(vote.date) && isText(vote.description));
  const fetchedAt = typeof details.fetched === "string" && !Number.isNaN(Date.parse(details.fetched)) ? formatArkansasTime(new Date(details.fetched)) : "";
  if (votes.length > 0) {
    parts.push(`<h4 class="history-subhead">Recorded votes</h4>
      <p class="history-note">Each vote is on the motion named, such as an amendment or a committee's recommendation, which isn't always the bill's final passage. These are totals; the roll call shows how each member voted.</p>
      <ul class="history-list">${votes.map((vote) => voteMarkup(vote, bill)).join("")}</ul>`);
  } else {
    // No roll call is not a vote with everyone absent: say what was checked, and when (roadmap H08).
    parts.push(`<h4 class="history-subhead">Recorded votes</h4>
      <p class="history-note">No roll calls are in LegiScan's copy of the record${fetchedAt ? ` as of ${escapeHtml(fetchedAt)}` : ""}. A vote taken by voice has no roll call, so it isn't listed here; the actions above keep the official wording.</p>`);
  }
  const texts = entriesOf(details, "texts", (text) => isText(text.type) || isDay(text.date) || Number.isInteger(text.doc_id) || isText(text.url));
  if (texts.length > 0) {
    // The sync names the newest version, or null when the versions can't be put in order (roadmap A02, A12).
    const latest = details.latest_text;
    const latestNote = latest && typeof latest === "object"
      ? `<p class="history-note">Latest official text: ${escapeHtml(versionLabel(latest))}${datedLabel(latest)}.${documentLink(latest.url, "Read it")}</p>`
      : latest === null
        ? `<p class="history-note">The record doesn't say which version is the latest, so FiscalLens doesn't name one. <a href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">See every version on arkleg.state.ar.us${NEW_TAB_MARK}</a></p>`
        : "";
    parts.push(`<h4 class="history-subhead">Versions of the bill text</h4>${latestNote}
      <ul class="history-list">${texts.map((text) => `<li>${escapeHtml(versionLabel(text))}${datedLabel(text)}.${documentLink(text.url, "Read this version")}</li>`).join("")}</ul>`);
  }
  const amendments = entriesOf(details, "amendments", (item) => isText(item.title) || isText(item.description));
  if (amendments.length > 0) {
    parts.push(`<h4 class="history-subhead">Amendments</h4>
      <ul class="history-list">${amendments.map(amendmentMarkup).join("")}</ul>`);
  }
  const documents = entriesOf(details, "supplements", (item) => isText(item.type) || isText(item.title));
  if (documents.length > 0) {
    parts.push(`<h4 class="history-subhead">Other documents filed with it</h4>
      <ul class="history-list">${documents.map((item) => {
        const label = [item.type, item.title].filter(isText).filter((text, index, all) => all.indexOf(text) === index).join(": ");
        return `<li>${escapeHtml(label)}${datedLabel(item)}.${documentLink(item.url, "Open it")}</li>`;
      }).join("")}</ul>`);
  }
  const fetched = fetchedAt ? `, fetched ${fetchedAt}, after the bill's latest change` : "";
  parts.push(`<p class="provenance">From LegiScan's copy of the official record${escapeHtml(fetched)}. Actions on the same day are in the order LegiScan reports them. The official bill page is the record. ${official}</p>`);
  const shown = { history: history.length, votes: votes.length, texts: texts.length, amendments: amendments.length, supplements: documents.length };
  return partialHistoryNote(details.omitted, shown, fetchedAt, official) + parts.join("");
}

const OMITTED_PARTS = [ // the lists the history shows, and what an unreadable row of each lacked
  ["history", "Actions", "without a date or wording"],
  ["votes", "Recorded votes", "without a date or description"],
  ["texts", "Versions of the bill text", "without a label, date or link"],
  ["amendments", "Amendments", "without a title"],
  ["supplements", "Other documents", "without a type or title"],
];

/**
 * What a detail file leaves out of LegiScan's record, list by list, with the totals and the date it was fetched
 * (roadmap C11). Nothing when nothing is left out, or for a file from before the count, which promises nothing.
 */
function partialHistoryNote(omitted, shown, fetchedAt, official) {
  const count = (value) => (Number.isInteger(value) && value > 0 ? value : 0);
  const items = OMITTED_PARTS.map(([field, label, lacking]) => {
    const older = count(omitted?.[field]?.older);
    const unreadable = count(omitted?.[field]?.unreadable);
    if (!older && !unreadable) return "";
    const left = [older && `the ${older === 1 ? "oldest one" : `${older} oldest`}, to keep the page quick to load`,
      unreadable && `${unreadable === 1 ? "one" : unreadable} that came ${lacking}`].filter(Boolean).join(", and ");
    return `<li>${label}: ${shown[field]} here of the ${shown[field] + older + unreadable} in LegiScan's record. Left out: ${left}.</li>`;
  }).filter(Boolean);
  if (items.length === 0) return "";
  return `<div class="history-partial">
      <p class="history-status">This history isn't complete. LegiScan's record${fetchedAt ? `, as fetched ${escapeHtml(fetchedAt)},` : ""} has more than FiscalLens keeps:</p>
      <ul class="history-list">${items.join("\n")}</ul>
      <p class="history-status">The official bill page has all of it. ${official}</p>
    </div>`;
}

/** Actions grouped by date, oldest first; the latest marked. Long histories start with the recent dates. */
function timelineMarkup(bill, history) {
  if (history.length === 0) return `<p class="history-status">LegiScan lists no actions for ${billRef(bill.displayId)} yet.</p>`;
  const days = [];
  history.forEach((entry) => {
    const day = days[days.length - 1];
    if (day && day.date === entry.date) day.entries.push(entry);
    else days.push({ date: entry.date, entries: [entry] });
  });
  const hiddenDays = days.length > HISTORY_RECENT_DAYS + 1 ? days.length - HISTORY_RECENT_DAYS : 0;
  const hiddenActions = days.slice(0, hiddenDays).reduce((sum, day) => sum + day.entries.length, 0);
  const latest = history[history.length - 1];
  const items = days.map((day, index) => `<li class="timeline-day"${index < hiddenDays ? " hidden" : ""}>
      <p class="timeline-date" tabindex="-1"><time datetime="${day.date}">${escapeHtml(formatDate(day.date))}</time></p>
      <ol class="timeline-events">${day.entries.map((entry) => timelineEvent(entry, entry === latest, bill.bill_id)).join("")}</ol>
    </li>`).join("");
  const earlier = hiddenDays
    ? `<button type="button" class="link-button timeline-earlier" data-history-earlier>Show ${hiddenDays} earlier ${hiddenDays === 1 ? "date" : "dates"} (${hiddenActions} ${hiddenActions === 1 ? "action" : "actions"})</button>`
    : "";
  // The card's latest action comes from LegiScan's list, the timeline from the bill itself.
  // They should agree; if they ever don't, say so instead of letting them silently differ.
  const agrees = !bill.last_action
    || (latest.date === bill.last_action_date && foldText(latest.action) === foldText(bill.last_action));
  const mismatch = agrees ? ""
    : `<p class="history-status">The latest action shown on the list (${escapeHtml(formatDate(bill.last_action_date))}) isn't the last entry here yet. The official bill page is the record.</p>`;
  return `${earlier}<ol class="timeline" aria-label="Actions on ${escapeAttribute(bill.displayId)}, oldest first">${items}</ol>${mismatch}`;
}

function timelineEvent(entry, isLatest, billId) {
  const chamber = entry.chamber === "House" || entry.chamber === "Senate" ? entry.chamber : "";
  const plain = describeAction(entry.action, chamber, billId);
  const wording = plain
    ? `${escapeHtml(plain)} <span class="official-wording">Official wording: “${escapeHtml(entry.action)}”</span>`
    : `<span class="official-wording official-wording--only">“${escapeHtml(entry.action)}”</span>`;
  return `<li${isLatest ? ' class="is-latest"' : ""}>${isLatest ? '<span class="timeline-latest">Latest</span> ' : ""}${chamber ? `<span class="timeline-chamber">${chamber}</span> ` : ""}${wording}</li>`;
}

/** One roll call: what it was on, the totals LegiScan gives, and the result reported for that motion. */
/** One roll call on its own motion (roadmap H04). Without its own official link, it points to the bill page's votes. */
function voteMarkup(vote, bill) {
  const shown = [["yea", "yes"], ["nay", "no"], ["not_voting", "not voting"], ["absent", "absent"]]
    .filter(([key]) => Number.isInteger(vote[key]) && vote[key] >= 0);
  // Counts that add up to more than the total can't all be right, so none is shown as a tally (roadmap H09).
  const overTotal = Number.isInteger(vote.total) && shown.reduce((sum, [key]) => sum + vote[key], 0) > vote.total;
  const counts = overTotal ? "" : shown.map(([key, label]) => `${vote[key]} ${label}`).join(", ");
  const unclear = overTotal ? ` Its counts in LegiScan's copy add up to more than the total of ${vote.total}, so they aren't shown.` : "";
  const result = vote.passed === true ? " Reported result: passed." : vote.passed === false ? " Reported result: failed." : "";
  const where = vote.chamber === "House" || vote.chamber === "Senate" ? ` · ${vote.chamber}` : "";
  const record = documentLink(vote.url, "Roll call")
    || ` <a href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">Roll call on the official bill page${NEW_TAB_MARK}</a>`;
  return `<li>${dayOf(vote)}${escapeHtml(where)} · <strong>${escapeHtml(vote.description)}</strong>${counts ? `: ${escapeHtml(counts)}.` : "."}${escapeHtml(unclear)}${escapeHtml(result)}${record}</li>`;
}

function amendmentMarkup(item) {
  const label = isText(item.title) ? item.title : item.description;
  const where = item.chamber === "House" || item.chamber === "Senate" ? ` (${item.chamber})` : "";
  const state = item.adopted === true ? " Adopted." : item.adopted === false ? " Not adopted." : " Whether it was adopted isn't in LegiScan's copy.";
  const about = isText(item.title) && isText(item.description) ? ` <span class="record-explainer">${escapeHtml(item.description)}</span>` : "";
  return `<li>${escapeHtml(label)}${escapeHtml(where)}${datedLabel(item)}.${escapeHtml(state)}${about}${documentLink(item.url, "Read it")}</li>`;
}

/** Shows the dates hidden at first, and moves focus to the earliest. */
function showEarlierHistory(button) {
  const body = button.closest(".history-body");
  const revealed = [...body.querySelectorAll(".timeline-day[hidden]")];
  revealed.forEach((day) => { day.hidden = false; });
  button.remove();
  revealed[0]?.querySelector(".timeline-date")?.focus({ preventScroll: false });
}

/** "Load the latest list": fetches the list again, then redraws the open bill with it. */
async function refreshForHistory(billId) {
  const body = historyBody(billId);
  if (body) {
    body.setAttribute("aria-busy", "true");
    body.innerHTML = '<p class="history-status">Loading the latest list…</p>';
  }
  await loadBills();
  const fresh = findBill(billId);
  if (!fresh || !modal.open || currentModalBillId !== billId) return;
  // Redrawing the bill keeps a report being written (roadmap C10).
  const form = modalContent.querySelector(".report-form");
  const draft = form && { open: form.closest("details").open, kind: reportKindChosen(), text: form.elements.details.value };
  openBill(fresh, { source: "refresh", track: false });
  const again = modalContent.querySelector(".report-form");
  if (draft && again) {
    again.closest("details").open = draft.open;
    const kind = again.querySelector(`input[name='report-kind'][value="${CSS.escape(draft.kind)}"]`);
    if (kind) kind.checked = true;
    again.elements.details.value = draft.text;
  }
  jumpTo("history-heading");
}

function detailSection(title, text, note = "", modifier = "", headingId = "", body = `<p>${escapeHtml(text)}</p>`) {
  return `<section class="detail-section${modifier ? ` detail-section--${modifier}` : ""}"><h3${headingId ? ` id="${headingId}" tabindex="-1"` : ""}>${escapeHtml(title)}</h3>${body}${
    note ? `<p class="provenance">${escapeHtml(note)}</p>` : ""
  }</section>`;
}

/**
 * Says honestly what the AI was given when it wrote the summary.
 * Every summary published so far was written from the bill's title and short
 * description only: the workflow never enabled FETCH_BILL_TEXT, and that code path
 * decoded PDFs as plain text anyway. So "title only" is the default until the
 * pipeline records a `summary_basis` for each bill.
 */
/**
 * Where a bill's summary stands (roadmap K06): pending (none yet, or an update is due),
 * else written from the full text or from the title and description. Every bill is
 * exactly one, so the counts on the about page add up to the list.
 */
function summaryKind(bill) {
  if (bill.summaryPending || !bill.what_it_does) return "pending";
  return bill.summary_basis === "bill_text" ? "text" : "title";
}

function summaryProvenance(bill) {
  // When and with which model (roadmap A05); summaries from before that was recorded say so.
  const made = isDay(bill.summary_generated) && /^[a-z0-9][a-z0-9.-]{0,63}$/.test(String(bill.summary_model ?? ""))
    ? ` It was written on ${formatDate(bill.summary_generated)} by ${bill.summary_model}.` : "";
  const review = summaryReview(bill);
  const checked = review?.kind === "wording" ? ` ${olderCheckText(review)}`
    : review ? ` The person who runs FiscalLens checked it against the official bill page on ${formatDate(review.date)}.`
      : reviewState === "ready" ? "" : ` ${reviewStatusText()}`;
  if (bill.summary_basis === "bill_text") {
    return `Written by AI from the bill's full text${review || reviewState !== "ready" ? "" : " and not reviewed by a person"}.${made}${checked} Check the official bill page before relying on it.`;
  }
  return `Written by AI from the bill's title and short official description only, not the full bill text, so it may miss or misstate details.${made || " It's an older summary: FiscalLens didn't record when or with which model it was written."}${checked} Check the official bill page before relying on it.`;
}

/**
 * Only https links to the legislature (or LegiScan) are ever rendered. Anything else
 * in the data (a `javascript:` URL, a typo, another site) is replaced with the bill's
 * arkleg.state.ar.us page, built from its number.
 */
const OFFICIAL_LINK_HOSTS = new Set(["arkleg.state.ar.us", "www.arkleg.state.ar.us", "legiscan.com"]);

function safeOfficialUrl(bill) {
  return safeLink(bill.official_url) || officialBillUrl(bill.bill_id);
}

/** The legislature's page for a bill number, the same address its own quick search opens. */
function officialBillUrl(billId) {
  const id = String(billId ?? "").toLowerCase();
  const chamber = id.startsWith("s") ? "Senate" : "House";
  return `https://arkleg.state.ar.us/Bills/Detail?id=${encodeURIComponent(id)}&chamber=${chamber}&ddBienniumSession=2027%2F2027R`;
}

/** The link to share: this page with only ?bill= (no search text or calculator values). */
function shareUrlFor(bill) {
  const url = new URL(window.location.href);
  url.search = "";
  url.hash = "";
  url.searchParams.set("bill", bill.bill_id);
  return url.href;
}

/**
 * The link Copy link gives: the bill's own page, bills/HB1008.html beside this one (so the GitHub Pages folder
 * stays), whose title and preview name the bill, and whose first link opens it here (roadmap K13).
 */
function summaryPageUrl(bill) {
  return new URL(`bills/${encodeURIComponent(bill.bill_id)}.html`, window.location.href).href;
}

/**
 * Closes the bill view. `history`: "auto" goes Back if the bill has its own
 * history entry (opened from the list), otherwise removes ?bill= in place;
 * "replace" always removes it in place; "none" leaves the address alone (the
 * browser already moved: Back or Forward). `restoreFocus: false` skips putting
 * focus and scroll back on the list, for a caller that moves them itself.
 */
function closeModal({ keepDeepLink = false, history: historyMode = "auto", restoreFocus = true } = {}) {
  if (modal.open) {
    flushCalculatorUse();
    // Previous/Next may have gone past the cards on the page: add them, so focus can return there.
    ensureCardRendered(currentModalBillId);
    // Shrink back toward the card of the bill being closed, if it's on the page.
    const card = currentModalBillId
      && grid.querySelector(`.bill-card[data-bill-id="${CSS.escape(currentModalBillId)}"]`);
    if (motion) motion.setOrigin(modal, card ? motion.originToward(modal, card, 32) : null);
    modal.close(); // re-enters via the "close" event; the guard below makes that a no-op
  }
  if (scrollBeforeModal === null) return;

  if (!keepDeepLink) pendingDeepLink = null;
  modal.removeAttribute("aria-busy");
  unlockPageScroll();
  if (!keepDeepLink && historyMode !== "none" && !historyBackPending) {
    if (historyMode === "auto" && window.history.state?.fiscallensBill) {
      historyBackPending = true;
      window.history.back();
    } else {
      const url = new URL(window.location);
      url.searchParams.delete("bill");
      window.history.replaceState(null, "", url);
    }
  }

  const savedScroll = scrollBeforeModal;
  const lastBillId = currentModalBillId;
  const fromList = openedFromList;
  scrollBeforeModal = null;
  currentModalBillId = null;
  displayedBill = null;
  if (!restoreFocus) return;

  // <dialog> puts focus back on what opened it, which can scroll the page. Wait a frame,
  // put the feed back where it was, then focus something the reader can see (roadmap J11):
  // the card of the bill last viewed (Previous/Next may have changed it), or, if that bill
  // has left the list, the first card in sight. A bill opened from a link goes back to what
  // opened it when that's in sight, or else to the list's heading. Out of sight, it's scrolled to.
  requestAnimationFrame(() => {
    if (modal.open) return; // a bill was reopened within the same frame; don't steal its focus
    // Jump (don't smooth-scroll) back: html has `scroll-behavior: smooth`.
    const root = document.documentElement;
    root.style.scrollBehavior = "auto";
    window.scrollTo(0, savedScroll);
    const lastCard = grid.querySelector(`.bill-card[data-bill-id="${CSS.escape(lastBillId || "")}"] .card-open`);
    const restored = document.activeElement !== document.body ? document.activeElement : null;
    // Cards first: a button's box is read only for a card on screen, never for one skipped off screen (L05).
    const firstInSight = () => [...grid.querySelectorAll(".bill-card")].find((card) => inPlainSight(card) && inPlainSight(card.querySelector(".card-open")));
    const target = fromList
      ? lastCard || firstInSight()?.querySelector(".card-open") || pageHeading
      : restored && inPlainSight(restored) ? restored : pageHeading;
    target.focus({ preventScroll: true });
    if (!inPlainSight(target)) (target.closest(".bill-card") || target).scrollIntoView({ block: "nearest" });
    root.style.scrollBehavior = "";
  });
}

document.querySelector("#modal-close").addEventListener("click", () => closeModal());

// Close on backdrop clicks only if the press also *started* on the backdrop. Otherwise,
// dragging a calculator slider (or selecting text) and releasing outside the dialog
// fires a click whose target is the dialog itself and wipes the user's session.
let pressStartedOnBackdrop = false;
modal.addEventListener("pointerdown", (event) => {
  pressStartedOnBackdrop = event.target === modal;
});
modal.addEventListener("click", (event) => {
  if (event.target === modal && pressStartedOnBackdrop) closeModal();
  pressStartedOnBackdrop = false;
});
// Native closes (Esc / form method=dialog) need the same cleanup. The "close" event is
// async, so if the user already reopened a bill, it must not close the new one.
modal.addEventListener("close", () => {
  if (!modal.open) closeModal();
});

modalContent.addEventListener("change", (event) => {
  if (!event.target.matches("[data-editor-check]") || !editorMarks) return;
  const bill = bills.find((item) => item.bill_id === currentModalBillId);
  const evidence = bill ? checkableEvidence(bill) : "";
  if (!evidence) return;
  if (event.target.checked) editorMarks[bill.bill_id] = evidence;
  else delete editorMarks[bill.bill_id];
  saveEditor();
  updateEditor();
});

editorNext.addEventListener("click", () => {
  const queue = bills.filter((bill) => checkableEvidence(bill) && editorMarks?.[bill.bill_id] !== checkableEvidence(bill));
  let next = queue.find((bill) => !editorShown.has(bill.bill_id));
  if (!next) {
    editorShown.clear(); // every one has been shown once: start again with those still unticked
    next = queue[0];
  }
  if (!next) return;
  editorShown.add(next.bill_id);
  openBill(next, { track: false });
});

document.querySelector("#editor-leave").addEventListener("click", () => {
  editorMarks = null;
  saveEditor();
  updateEditor();
});

/* Actions inside the bill view, delegated once to the content wrapper ---- */
modalContent.addEventListener("click", (event) => {
  const bill = bills.find((item) => item.bill_id === currentModalBillId);
  if (!bill) return;

  if (event.target.closest("[data-copy-link]")) {
    copyBillLink(event.target.closest("[data-copy-link]"), bill);
    return;
  }
  if (event.target.closest("[data-save-bill]")) {
    toggleSaved(bill);
    return;
  }
  if (event.target.closest("[data-mark-seen]")) {
    markSeen(bill);
    modalContent.querySelector(".saved-change")?.remove();
    announceSave(`Marked ${bill.displayId} as seen.`);
    modalContent.querySelector("[data-save-bill]")?.focus({ preventScroll: true });
    if (bills.length > 0) renderBills();
    return;
  }
  if (event.target.closest("[data-print]")) {
    window.print();
    return;
  }
  const sponsor = event.target.closest("[data-sponsor-id], [data-sponsor]");
  if (sponsor) {
    showSponsorBills({ id: Number(sponsor.dataset.sponsorId) || null, name: sponsor.dataset.sponsor || "" });
    return;
  }
  const jump = event.target.closest("[data-jump-to]");
  if (jump) {
    jumpTo(jump.dataset.jumpTo);
    return;
  }
  const earlier = event.target.closest("[data-history-earlier]");
  if (earlier) {
    showEarlierHistory(earlier);
    return;
  }
  if (event.target.closest("[data-history-retry]")) {
    // The pressed button is about to be replaced: keep focus just above, on the heading.
    const body = historyBody(bill.bill_id);
    if (body) body.innerHTML = `<p class="history-status">Loading the history of ${billRef(bill.displayId)}…</p>`;
    modalContent.querySelector("#history-heading")?.focus({ preventScroll: true });
    loadHistory(bill);
    return;
  }
  if (event.target.closest("[data-history-refresh]")) {
    refreshForHistory(bill.bill_id);
    return;
  }
  const source = event.target.closest("a[data-source-kind]");
  if (source) {
    trackEvent("source_clicked", { bill_id: bill.bill_id, kind: source.dataset.sourceKind });
    return;
  }
  if (event.target.closest("[data-jump='calculator']")) {
    const calculator = modalContent.querySelector("#calculator-mount");
    calculator?.scrollIntoView({ block: "start", behavior: motion?.duration("--motion-base") ? "smooth" : "auto" });
    calculator?.querySelector("input")?.focus({ preventScroll: true });
    return;
  }
  if (event.target.closest(".report-post")) {
    // Only the draft is seen opening, not whether it is sent (roadmap K15).
    trackEvent("report_draft_opened", { bill_id: bill.bill_id, kind: reportKindChosen(), method: "github" });
    return;
  }
  if (event.target.closest(".report-email")) {
    trackEvent("report_draft_opened", { bill_id: bill.bill_id, kind: reportKindChosen(), method: "email" });
    return;
  }
  const copyContact = event.target.closest(".contact-copy");
  if (copyContact) {
    copyText(modalContent.querySelector(".contact-text")?.textContent || "").then((copied) => {
      flashButton(copyContact, copied ? "Bill reference copied" : "Couldn't copy: select the text and copy it");
    });
    return;
  }
  const copyCitation = event.target.closest(".citation-copy");
  if (copyCitation) {
    copyText(modalContent.querySelector(".citation-text")?.textContent || "").then((copied) => {
      flashButton(copyCitation, copied ? "Citation copied" : "Couldn't copy: select the text and copy it");
    });
    return;
  }
  const copyReport = event.target.closest(".report-copy");
  if (copyReport) {
    const text = modalContent.querySelector(".report-text")?.textContent || "";
    copyText(text).then((copied) => {
      flashButton(copyReport, copied ? "Report copied" : "Couldn't copy: select the text and copy it");
      trackEvent(copied ? "report_copied" : "report_copy_failed", { bill_id: bill.bill_id, kind: reportKindChosen() });
    });
  }
});

/* Copy link -------------------------------------------------------------- */
let copyResetTimer = 0;

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Clipboard API refused (insecure context, permissions, older browser).
  }
  try {
    const field = document.createElement("textarea");
    field.value = text;
    field.setAttribute("readonly", "");
    field.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0";
    // Inside the open dialog: anything outside it is inert and can't be selected.
    (modal.open ? modalContent : document.body).appendChild(field);
    field.select();
    const copied = document.execCommand("copy");
    field.remove();
    return copied;
  } catch {
    return false;
  }
}

async function copyBillLink(button, bill) {
  const copied = await copyText(summaryPageUrl(bill));
  if (currentModalBillId !== bill.bill_id) return; // the visitor moved on to another bill
  const label = copied ? "Link copied" : "Couldn't copy. Copy the address bar instead.";
  button.dataset.state = copied ? "copied" : "failed";
  button.querySelector(".copy-link-label").textContent = label;
  const status = modalContent.querySelector("[data-copy-status]");
  if (status) status.textContent = label;
  clearTimeout(copyResetTimer);
  copyResetTimer = setTimeout(() => {
    if (!button.isConnected) return;
    delete button.dataset.state;
    button.querySelector(".copy-link-label").textContent = "Copy link";
    if (status) status.textContent = "";
  }, 2400);
  if (copied) trackEvent("link_copied", { bill_id: bill.bill_id, category: bill.category });
}

function flashButton(button, label) {
  const original = button.dataset.label || button.textContent;
  button.dataset.label = original;
  button.textContent = label;
  setTimeout(() => {
    if (button.isConnected) button.textContent = original;
  }, 2400);
}

/* ------------------------------------------------------------------ *
 * Saved bills (roadmaps I01, I02)
 *
 * A private list on this device: localStorage, never sent anywhere, no account.
 * Each entry keeps the bill's status, latest action and its date, text version
 * and a fingerprint of its summary from when it was saved (or last marked as
 * seen), so a later visit can say what moved and why. Only the official status,
 * actions and text versions count as movement; a rewritten summary is named
 * apart from it. An old saved copy of the data, or a status the sync couldn't
 * confirm, can't mark anything as new, and only "Mark as seen" marks it read.
 * If the browser blocks storage, saving still works for the open tab, and the
 * page says so.
 * ------------------------------------------------------------------ */
const SAVED_KEY = "fiscallens-saved-v1";
const SAVED_SESSION = "2027R"; // a list belongs to one session: 2029's HB1004 is a different bill
const SAVED_ID = /^[A-Z]{1,4}\d{1,5}$/;
const STORAGE_BLOCKED_TEXT = "This browser is blocking storage for this site, so saved bills last only until this tab closes.";

function loadSavedBills() {
  let raw = null;
  try {
    raw = localStorage.getItem(SAVED_KEY);
    savedStorage = "ok";
  } catch {
    savedStorage = "blocked";
    return; // keep whatever this tab has saved
  }
  const next = new Map();
  try {
    const parsed = JSON.parse(raw || "null");
    if (parsed?.session === SAVED_SESSION && parsed.bills && typeof parsed.bills === "object") {
      Object.entries(parsed.bills).forEach(([id, info]) => {
        if (!SAVED_ID.test(id) || !info || typeof info !== "object") return;
        const textOf = (value) => (typeof value === "string" ? value : "");
        next.set(id, {
          savedAt: Number(info.savedAt) || 0,
          status: textOf(info.status),
          lastActionDate: textOf(info.lastActionDate),
          lastAction: textOf(info.lastAction),
          summary: textOf(info.summary),
          textId: textOf(info.textId),
        });
      });
    }
  } catch {
    // Unreadable: start empty; the next save replaces it.
  }
  savedBills = next;
}

/**
 * Changes the saved bills from what's stored right now, so a save, a "Mark as seen" or a text version noted here
 * never undoes what another tab or About's Clear did a moment ago, before this tab heard of it (roadmap I11). Once
 * storage has refused this tab it keeps its own list, since what's stored lacks the bills it couldn't write.
 */
function changeSavedBills(change) {
  if (savedStorage !== "blocked") loadSavedBills();
  change();
  persistSavedBills();
}

function persistSavedBills() {
  try {
    if (savedBills.size === 0) localStorage.removeItem(SAVED_KEY);
    else localStorage.setItem(SAVED_KEY, JSON.stringify({ session: SAVED_SESSION, bills: Object.fromEntries(savedBills) }));
    savedStorage = "ok";
  } catch {
    savedStorage = "blocked";
  }
}

/** A short fingerprint of a text, so a rewritten summary is noticed without keeping a copy of it. */
function fingerprint(text) {
  return window.FiscalLensReviews?.fingerprint(text) ?? ""; // none without reviews.js, and "" never counts as a rewrite
}

/** The newest text version in this bill's loaded details (roadmap A02), when they match the list, or null. */
function loadedLatestText(bill, details = matchedDetails(bill)) {
  const text = details?.latest_text;
  return text && Number.isInteger(text.doc_id) ? text : null;
}

function savedSnapshotOf(bill) {
  return {
    status: String(bill.status ?? ""),
    lastActionDate: String(bill.last_action_date ?? ""),
    lastAction: String(bill.last_action ?? ""),
    summary: fingerprint(bill.what_it_does),
    textId: String(loadedLatestText(bill)?.doc_id ?? ""),
  };
}

/**
 * Official movement since the bill was saved (or last marked as seen), with its reasons, or "".
 * shortcut: a card names a new text version only once that bill's details are loaded; the action that comes with it shows sooner.
 */
function changeSinceSaved(bill) {
  const saved = savedBills.get(bill.bill_id);
  // An older copy of the list (the network failed) can't say what's new.
  if (!saved || dataSource?.kind === "fallback") return "";
  const now = savedSnapshotOf(bill);
  const reasons = [];
  // A status the sync couldn't confirm isn't movement, so a bad sync can't flag every bill.
  if (saved.status && now.status && saved.status !== now.status && !isUnconfirmed(saved.status) && !isUnconfirmed(now.status)) {
    reasons.push(`Status changed from ${statusLabel(saved.status)} to ${statusLabel(now.status)}.`);
  }
  // YYYY-MM-DD dates compare correctly as text. A second action on the same day changes the wording.
  if (saved.lastActionDate && (now.lastActionDate > saved.lastActionDate
    || (now.lastActionDate === saved.lastActionDate && saved.lastAction && now.lastAction && saved.lastAction !== now.lastAction))) {
    reasons.push(`New action on ${formatDate(now.lastActionDate)}.`);
  }
  const text = loadedLatestText(bill);
  if (saved.textId && text && String(text.doc_id) !== saved.textId) {
    reasons.push(`New version of its text: ${text.type}${isDay(text.date) ? `, ${formatDate(text.date)}` : ""}.`);
  }
  return reasons.join(" ");
}

/** A rewritten plain-English summary since then: named apart from movement, since the bill itself may not have moved. */
function summaryRewritten(bill) {
  const saved = savedBills.get(bill.bill_id);
  if (!saved?.summary || dataSource?.kind === "fallback") return false;
  const now = fingerprint(bill.what_it_does);
  return Boolean(now) && now !== saved.summary;
}

function markSeen(bill) {
  changeSavedBills(() => {
    const saved = savedBills.get(bill.bill_id);
    if (!saved) return; // removed in another tab meanwhile
    const now = savedSnapshotOf(bill);
    savedBills.set(bill.bill_id, { ...saved, ...now, textId: now.textId || saved.textId, summary: now.summary || saved.summary });
  });
}

function announceSave(message) {
  const status = modalContent.querySelector("[data-save-status]");
  if (status) status.textContent = message;
}

/** Save or remove the open bill, then bring the button, the warning, the list and the switch up to date. */
function toggleSaved(bill) {
  const wasSaved = savedBills.has(bill.bill_id); // what the button said when pressed
  changeSavedBills(() => {
    if (wasSaved) savedBills.delete(bill.bill_id);
    // Saved meanwhile in another tab: keep that copy, so what moved since then still shows as new.
    else if (!savedBills.has(bill.bill_id)) savedBills.set(bill.bill_id, { savedAt: Date.now(), ...savedSnapshotOf(bill) });
  });
  syncSaveButton();
  if (wasSaved) modalContent.querySelector(".saved-change")?.remove();
  announceSave(wasSaved
    ? `${bill.displayId} removed from your saved bills.`
    : `${bill.displayId} saved on this device.${savedStorage === "blocked" ? ` ${STORAGE_BLOCKED_TEXT}` : ""}`);
  updateViewSwitch();
  if (bills.length > 0) renderBills(); // the card behind gets, or loses, its Saved chip
}

/** The open bill's Save button and storage warning, after a change here or in another tab. */
function syncSaveButton() {
  const button = modalContent.querySelector("[data-save-bill]");
  if (!button || !currentModalBillId) return;
  const saved = savedBills.has(currentModalBillId);
  button.dataset.saved = String(saved);
  button.querySelector(".save-bill-label").textContent = saved ? "Remove from saved" : "Save bill";
  const warning = modalContent.querySelector(".save-warning");
  if (warning) warning.hidden = !(saved && savedStorage === "blocked");
}

/** "All bills | Saved n" appears once something is saved (or while the Saved view is on). */
function updateViewSwitch() {
  viewSwitch.hidden = savedBills.size === 0 && !savedOnly;
  savedCountBadge.textContent = String(savedBills.size);
  viewAllButton.setAttribute("aria-pressed", String(!savedOnly));
  viewSavedButton.setAttribute("aria-pressed", String(savedOnly));
}

function renderSavedNote() {
  const parts = [];
  if (savedOnly) {
    parts.push("Saved bills stay in this browser on this device. There's no account, and nothing is sent. A copied link to this list can't include them: it shows every bill that fits the search and filters. A private window forgets them when it closes. To remove one, open it and choose Remove from saved, or "
      + '<a href="./about.html#privacy">clear everything FiscalLens saved</a>.');
  }
  if (savedStorage === "blocked" && (savedOnly || savedBills.size > 0)) parts.push(`<strong>${escapeHtml(STORAGE_BLOCKED_TEXT)}</strong>`);
  savedNote.hidden = parts.length === 0;
  savedNote.innerHTML = parts.join(" ");
}

function setSavedView(on) {
  if (savedOnly === on) return;
  savedOnly = on;
  updateViewSwitch();
  renderBills();
  if (viewSwitch.hidden) pageHeading.focus({ preventScroll: true }); // the button just pressed is gone
}

viewAllButton.addEventListener("click", () => setSavedView(false));
viewSavedButton.addEventListener("click", () => setSavedView(true));

// Saved in another tab: follow along, so two tabs never disagree.
window.addEventListener("storage", (event) => {
  if (event.key !== SAVED_KEY && event.key !== null) return;
  loadSavedBills();
  updateViewSwitch();
  syncSaveButton();
  if (bills.length > 0) renderBills();
});

/* A sponsor's other bills (roadmap H02) ---------------------------------------
 * By LegiScan's ID when the data has one, so two members with the same name
 * never share a list; the list can be narrowed to bills they lead. Older data
 * (names only) falls back to searching for the name in quotes.
 * ------------------------------------------------------------------------- */
function showSponsorBills({ id = null, name = "" }) {
  closeModal({ restoreFocus: false });
  afterHistoryBack(() => {
    activeCategory = "All";
    [statusFilter, chamberFilter, typeFilter, calculatorFilter, committeeFilter, summaryFilter].forEach((select) => { select.value = "All"; });
    savedOnly = false;
    updateViewSwitch();
    syncCategoryPills({ animate: false });
    if (id && sponsorIndex.has(id)) {
      sponsorFilter = id;
      leadOnly = false;
      setQuery("");
    } else {
      sponsorFilter = null;
      setQuery(`"${name}"`);
    }
    const root = document.documentElement;
    root.style.scrollBehavior = "auto";
    window.scrollTo(0, 0);
    root.style.scrollBehavior = "";
    pageHeading.focus({ preventScroll: true });
  });
}

/** The line above a sponsor's list: who, how many, "Lead sponsor only" and a way back to every bill. */
function renderSponsorNote() {
  const sponsor = sponsorFilter === null ? null : sponsorIndex.get(sponsorFilter);
  if (!sponsor) {
    sponsorNote.hidden = true;
    sponsorNote.innerHTML = "";
    delete sponsorNote.dataset.sponsor;
    return;
  }
  const summary = `${sponsor.count} ${sponsor.count === 1 ? "bill" : "bills"} in FiscalLens, ${sponsor.leadCount} as lead sponsor.`;
  // Redrawn only for another sponsor, so the checkbox keeps focus while it filters.
  if (sponsorNote.dataset.sponsor !== String(sponsor.id)) {
    sponsorNote.innerHTML = `<p><strong>Bills sponsored by ${escapeHtml(sponsorDisplayName(sponsor))}</strong>
        <span class="sponsor-note-summary">${escapeHtml(summary)}</span></p>
      <div class="sponsor-note-actions">
        <label class="sponsor-lead"><input type="checkbox" data-lead-only> Lead sponsor only</label>
        <button type="button" class="link-button" data-clear-sponsor>Show every sponsor's bills</button>
      </div>`;
    sponsorNote.dataset.sponsor = String(sponsor.id);
  } else {
    sponsorNote.querySelector(".sponsor-note-summary").textContent = summary;
  }
  sponsorNote.querySelector("[data-lead-only]").checked = leadOnly;
  sponsorNote.hidden = false;
}

sponsorNote.addEventListener("change", (event) => {
  if (!event.target.matches?.("[data-lead-only]")) return;
  leadOnly = event.target.checked;
  renderBills();
});
sponsorNote.addEventListener("click", (event) => {
  if (!event.target.closest("[data-clear-sponsor]")) return;
  sponsorFilter = null;
  leadOnly = false;
  renderBills();
  pageHeading.focus({ preventScroll: true }); // the button just pressed is gone
});

/* ------------------------------------------------------------------ *
 * The list in the address (roadmap I03)
 *
 * Topic, status, chamber, type, tools, sort and "exact words" are mirrored into
 * the address as they change (replaceState, no new history entries), so a
 * reload or a bookmark keeps the list. Search text is never written there on
 * its own: it goes into a link only when the reader asks for one ("Copy link
 * to this list"). Saved bills and calculator numbers are never in any link.
 * Unknown or misspelled values are ignored rather than guessed.
 * ------------------------------------------------------------------ */
const TOPIC_SLUGS = {
  "Taxes & Economy": "taxes-economy",
  Education: "education",
  Healthcare: "healthcare",
  "Tech & Energy": "tech-energy",
  Business: "business",
  "Crime & Safety": "crime-safety",
  Government: "government",
};
const LIST_PARAM_KEYS = ["topic", "status", "chamber", "type", "committee", "sponsor", "lead", "tools", "summary", "sort", "exact", "q"];
const MAX_QUERY_LENGTH = 200;

/** The list's settings as [key, value] pairs, in a fixed order, leaving out defaults. */
function listParamEntries({ includeSearch = false } = {}) {
  const entries = [];
  if (TOPIC_SLUGS[activeCategory]) entries.push(["topic", TOPIC_SLUGS[activeCategory]]);
  if (statusFilter.value !== "All") entries.push(["status", statusFilter.value.toLowerCase()]);
  if (chamberFilter.value !== "All") entries.push(["chamber", chamberFilter.value]);
  if (typeFilter.value !== "All") entries.push(["type", typeFilter.value]);
  if (committeeFilter.value !== "All") entries.push(["committee", committeeFilter.value]);
  if (sponsorFilter !== null) entries.push(["sponsor", String(sponsorFilter)]);
  if (sponsorFilter !== null && leadOnly) entries.push(["lead", "1"]);
  if (calculatorFilter.value !== "All") entries.push(["tools", "calculator"]);
  if (summaryFilter.value !== "All") entries.push(["summary", summaryFilter.value]);
  if (sortFilter.value === "bill") entries.push(["sort", "bill"]);
  if (exactOnly) entries.push(["exact", "1"]);
  const query = searchInput.value.trim().slice(0, MAX_QUERY_LENGTH);
  if (includeSearch && query) entries.push(["q", query]);
  return entries;
}

function listStateKey() {
  return JSON.stringify([activeCategory, statusFilter.value, chamberFilter.value, typeFilter.value,
    committeeFilter.value, sponsorFilter, leadOnly, calculatorFilter.value, summaryFilter.value, sortFilter.value, exactOnly, searchInput.value]);
}

/**
 * Applies list settings from an address. Returns whether anything changed.
 * `includeSearch` (a first visit only) also fills the search box from ?q=.
 */
function applyListParams(params, { includeSearch = false } = {}) {
  const before = listStateKey();
  const value = (key) => String(params.get(key) ?? "").trim().toLowerCase();
  activeCategory = Object.keys(TOPIC_SLUGS).find((name) => TOPIC_SLUGS[name] === value("topic")) || "All";
  const status = value("status");
  const option = status ? [...statusFilter.options].find((item) => item.value !== "All" && item.value.toLowerCase() === status) : null;
  statusFilter.value = option ? option.value : "All";
  // Before the list arrives there are no status options yet: buildFilters() applies it then.
  pendingStatusParam = status && !option && bills.length === 0 ? status : null;
  chamberFilter.value = ["house", "senate"].includes(value("chamber")) ? value("chamber") : "All";
  typeFilter.value = ["bills", "resolutions"].includes(value("type")) ? value("type") : "All";
  // Committee and sponsor options come from the data: before it arrives, they wait (see
  // buildCommitteeFilter and applySnapshot); after, an unknown value is ignored.
  const committee = String(params.get("committee") ?? "").trim().slice(0, 120);
  const knownCommittee = committee && [...committeeFilter.options].some((option) => option.value === committee);
  committeeFilter.value = knownCommittee ? committee : "All";
  pendingCommitteeParam = committee && !knownCommittee && bills.length === 0 ? committee : null;
  const sponsorId = /^\d{1,9}$/.test(value("sponsor")) ? Number(value("sponsor")) : null;
  if (sponsorId !== null && bills.length === 0) {
    pendingSponsorParam = sponsorId;
    sponsorFilter = null;
  } else {
    pendingSponsorParam = null;
    sponsorFilter = sponsorId !== null && sponsorIndex.has(sponsorId) ? sponsorId : null;
  }
  leadOnly = (sponsorFilter !== null || pendingSponsorParam !== null) && value("lead") === "1";
  calculatorFilter.value = value("tools") === "calculator" ? "Calculator" : "All";
  summaryFilter.value = ["text", "title", "pending", "reviewed"].includes(value("summary")) ? value("summary") : "All";
  sortFilter.value = value("sort") === "bill" ? "bill" : "newest";
  exactOnly = value("exact") === "1";
  if (includeSearch) {
    const query = String(params.get("q") ?? "").slice(0, MAX_QUERY_LENGTH);
    searchInput.value = query;
    clearSearch.classList.toggle("visible", query.length > 0);
  }
  syncCategoryPills({ animate: false });
  return listStateKey() !== before;
}

/** Mirrors the list's settings into the address bar, keeping ?bill= and anything else there. */
function syncListUrl() {
  const current = new URLSearchParams(window.location.search);
  const wanted = listParamEntries();
  const now = LIST_PARAM_KEYS.filter((key) => current.has(key)).map((key) => [key, current.get(key)]);
  if (JSON.stringify(now) === JSON.stringify(wanted)) return;
  const url = new URL(window.location.href);
  LIST_PARAM_KEYS.forEach((key) => url.searchParams.delete(key));
  wanted.forEach(([key, val]) => url.searchParams.set(key, val));
  window.history.replaceState(window.history.state, "", url);
}

/** A link to this list as it is, search included. Never saved bills, a bill or calculator values. */
function listShareUrl() {
  const url = new URL(window.location.href);
  url.search = "";
  url.hash = "";
  listParamEntries({ includeSearch: true }).forEach(([key, val]) => url.searchParams.set(key, val));
  return url.href;
}

copyListLinkButton.addEventListener("click", async () => {
  const url = listShareUrl();
  const copied = await copyText(url);
  flashButton(copyListLinkButton, copied ? "Link copied" : "Couldn't copy");
  const seen = linkBillCount === 0 ? "no bills" : `${linkBillCount.toLocaleString("en-US")} ${linkBillCount === 1 ? "bill" : "bills"}`;
  const scope = savedOnly ? `every bill that fits the search and filters (${seen}), not just your saved ones, which stay on this device` : seen;
  listStatus.textContent = `${copied ? "Link to this list copied." : "Couldn't copy the link, so it's selected in the box below for you to copy."} Anyone who opens it now sees ${scope}.`;
  listShareKey = listStateKey();
  listLinkBox.hidden = copied;
  if (!copied) {
    listLinkField.value = url;
    listLinkField.focus();
    listLinkField.select();
  }
});

/* ------------------------------------------------------------------ *
 * Download the list as a spreadsheet file (CSV)
 *
 * The bills shown, in the order shown, with the official links and when the
 * data was checked. Every cell is quoted, and a cell that starts like a
 * formula (= + - @, tab or return) gets a leading apostrophe, so a spreadsheet
 * shows it as text instead of running it. No searches, saved bills or
 * calculator values go in.
 * ------------------------------------------------------------------ */
const CSV_SESSION = "2027 Regular Session, 96th General Assembly";
const CSV_HEADER = ["Session", "Bill", "Official title", "Plain-English headline (written by AI)", "Status",
  "Latest action", "Latest action chamber", "Latest action date", "Committee now", "Topic", "Sponsors",
  "Official bill page", "FiscalLens page", "Data checked (UTC)"];

/** The committee column, saying plainly when there is none or it isn't known. */
function committeeCsvText(bill) {
  const committee = bill.committeeInfo;
  if (committee === undefined) return "Not recorded yet";
  if (committee === null) return "None now";
  return committee.name ? committeeLabel(committee) : "Not named by LegiScan";
}

function csvCell(value) {
  let text = String(value ?? "");
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}

function billsCsv(list) {
  const checked = dataMeta?.last_checked || "";
  const rows = list.map((bill) => [
    CSV_SESSION, bill.displayId, bill.title, bill.headline, statusLabel(bill.status),
    bill.last_action || "", bill.last_action_chamber || "", bill.last_action_date || "", committeeCsvText(bill),
    categoryLabel(bill.category), Array.isArray(bill.sponsors) ? bill.sponsors.join("; ") : "",
    safeOfficialUrl(bill), shareUrlFor(bill), checked,
  ]);
  // A byte-order mark first, so spreadsheet apps read the file as UTF-8.
  return `\uFEFF${[CSV_HEADER, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n")}\r\n`;
}

/** "fiscallens-ar-bills-2026-12-17.csv": the Arkansas date the data was checked (or today). */
function csvFileName() {
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Chicago", year: "numeric", month: "2-digit", day: "2-digit" })
    .format(checkedAt() || new Date());
  return `fiscallens-ar-bills-${day}.csv`;
}

downloadCsvButton.addEventListener("click", () => {
  if (visibleBills.length === 0) return;
  const href = URL.createObjectURL(new Blob([billsCsv(visibleBills)], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = href;
  link.download = csvFileName();
  link.hidden = true;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(href), 10000);
  const count = visibleBills.length;
  listStatus.textContent = `Downloaded ${count} ${count === 1 ? "bill" : "bills"} as a spreadsheet file (CSV).`;
});

/* Problem reports -----------------------------------------------------------
 * A public GitHub issue, previewed in full before anything is sent. It carries
 * the bill, the part of the page and the data's check time, plus whatever the
 * reader types: never calculator inputs, searches or other saved values.
 * ------------------------------------------------------------------------- */
const REPORT_KINDS = [
  { id: "summary", label: "The plain-English summary" },
  { id: "arguments", label: "The possible arguments" },
  { id: "record", label: "The status, dates or sponsors" },
  { id: "calculator", label: "The calculator", calculatorOnly: true },
  { id: "other", label: "Something else on this page" },
];

function reportMarkup(bill) {
  const kinds = REPORT_KINDS.filter((kind) => !kind.calculatorOnly || bill.calculator);
  return `
    <details class="report">
      <summary>Report a problem with this page</summary>
      <form class="report-form" novalidate>
        <fieldset>
          <legend>Which part looks wrong?</legend>
          ${kinds.map((kind, index) => `<label class="report-choice"><input type="radio" name="report-kind" value="${kind.id}"${index === 0 ? " checked" : ""}> ${escapeHtml(kind.label)}</label>`).join("")}
        </fieldset>
        <label class="report-label" for="report-details">What should it say instead? <span>(optional)</span></label>
        <textarea id="report-details" name="details" rows="3" maxlength="600"></textarea>
        <p class="report-warning">A report posted on GitHub is public: anyone can read it. An emailed report is addressed to the person who runs FiscalLens and shows them your email address. Either way, don't include your name, address, wage or other personal details.</p>
        <button type="submit" class="report-preview-button">Preview report</button>
        <div class="report-preview" hidden>
          <p class="report-preview-label" tabindex="-1">This is exactly what will be sent:</p>
          <pre class="report-text"></pre>
          <div class="report-actions">
            <a class="report-post" href="${REPORT_ISSUE_URL}" target="_blank" rel="noopener noreferrer">Post on GitHub<span class="sr-only">, opens in a new tab</span><span aria-hidden="true">↗</span></a>
            <a class="report-email" href="mailto:${REPORT_EMAIL}">Email it instead</a>
            <button type="button" class="report-copy">Copy report</button>
          </div>
          <p class="report-note">Posting on GitHub needs a free account, and GitHub receives this report as soon as its page opens. Email needs no account: it opens your email app with this report filled in, addressed to ${REPORT_EMAIL}, and nothing goes out until you press send.</p>
        </div>
      </form>
    </details>`;
}

function reportKindChosen() {
  return modalContent.querySelector(".report-form input[name='report-kind']:checked")?.value || "other";
}

/** Builds the report text, the prefilled GitHub issue address and the same report as an email. */
function buildReport(bill, kindId, details) {
  const text = loadedLatestText(bill);
  const kind = REPORT_KINDS.find((item) => item.id === kindId) || REPORT_KINDS[REPORT_KINDS.length - 1];
  const title = `${formatBillId(bill.bill_id)}: problem with ${kind.label.toLowerCase().replace(/^the /, "the ")}`;
  const body = [
    `Bill: ${formatBillId(bill.bill_id)} (2027 regular session)`,
    `Part of the page: ${kind.label}`,
    `FiscalLens page: ${shareUrlFor(bill)}`,
    `Official page: ${safeOfficialUrl(bill)}`,
    `Data checked: ${dataMeta?.last_checked || "not recorded"}`,
    `Bill text version: ${text ? `${text.type || "Text"} of ${text.date || "an unknown date"}, LegiScan document ${text.doc_id}` : "not in FiscalLens's record yet"}`,
    "",
    "What should it say instead?",
    String(details || "").trim().slice(0, 600) || "(not given)",
  ].join("\n");
  const url = `${REPORT_ISSUE_URL}?${new URLSearchParams({ title, body })}`;
  const email = `mailto:${REPORT_EMAIL}?subject=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
  return { title, body, url, email };
}

modalContent.addEventListener("submit", (event) => {
  const form = event.target.closest(".report-form");
  if (!form) return;
  event.preventDefault();
  const bill = bills.find((item) => item.bill_id === currentModalBillId);
  if (!bill) return;
  const report = buildReport(bill, reportKindChosen(), form.elements.details.value);
  const preview = form.querySelector(".report-preview");
  preview.querySelector(".report-text").textContent = `${report.title}\n\n${report.body}`;
  preview.querySelector(".report-post").href = report.url;
  preview.querySelector(".report-email").href = report.email;
  preview.hidden = false;
  preview.querySelector(".report-preview-label").focus({ preventScroll: false });
});

// Editing after a preview hides it: what is posted must match what was shown.
["input", "change"].forEach((type) => modalContent.addEventListener(type, (event) => {
  const form = event.target.closest?.(".report-form");
  if (form) form.querySelector(".report-preview").hidden = true;
}));

/* ------------------------------------------------------------------ *
 * Search + global keyboard shortcuts
 * ------------------------------------------------------------------ */
const searchExpander = motion && searchSlot ? new motion.SearchExpander(searchSlot, searchInput) : null;

function setQuery(value) {
  searchInput.value = value;
  clearSearch.classList.toggle("visible", value.length > 0);
  renderBills();
}

searchInput.addEventListener("input", () => {
  clearSearch.classList.toggle("visible", searchInput.value.length > 0);
  renderBills();
});
// First Escape clears the text; the next one collapses the field. Focus stays put.
searchInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") revealResults();
  if (event.key !== "Escape") return;
  if (searchInput.value) {
    event.stopPropagation();
    setQuery("");
  } else if (searchExpander?.expanded) {
    event.stopPropagation();
    searchExpander.collapse();
  }
});
[statusFilter, sortFilter, calculatorFilter, chamberFilter, typeFilter, committeeFilter, summaryFilter].forEach((select) => {
  select.addEventListener("change", () => {
    renderBills();
    revealResults();
  });
});
// A first visit's ways in (F13): the list's own calculator filter, and a jump that lands on the first bill, below
// the search bar, with focus on it, so the next Tab goes on through the list.
calculatorShortcut.addEventListener("click", () => {
  calculatorFilter.value = "Calculator";
  calculatorFilter.dispatchEvent(new Event("change"));
});
jumpToBills.addEventListener("click", (event) => {
  const first = grid.querySelector(".card-open");
  if (!first) return; // no list yet: the link's own jump goes to the list's place
  event.preventDefault();
  window.scrollTo(0, window.scrollY + grid.getBoundingClientRect().top - controlBar.offsetHeight - 8);
  first.focus({ preventScroll: true });
});
// Keep focus in the field while pressing Clear, so it doesn't collapse mid-click.
clearSearch.addEventListener("mousedown", (event) => event.preventDefault());
clearSearch.addEventListener("click", () => {
  setQuery("");
  searchInput.focus();
});

document.addEventListener("keydown", (event) => {
  if (
    event.key === "/" &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.altKey &&
    !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName) &&
    !modal.open
  ) {
    event.preventDefault();
    searchInput.focus();
  }
  if (event.key === "Escape") {
    if (modal.open) closeModal();
    else if (isFilterDrawerOpen()) setFilterDrawer(false);
    else if (isNewsletterOpen()) setNewsletterOpen(false, { returnFocus: true });
  }
  // Left and right arrows page through bills, unless focus is somewhere arrows already
  // mean something (a text field, a slider, a menu, the report's choices).
  if ((event.key === "ArrowLeft" || event.key === "ArrowRight") && modal.open && currentModalBillId
    && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey
    && !event.target.closest?.("input, textarea, select, summary, [contenteditable], .report-form")) {
    const button = modalContent.querySelector(event.key === "ArrowLeft" ? "#previous-bill" : "#next-bill");
    if (!button || button.disabled) return;
    event.preventDefault();
    button.click();
    // Start reading the new bill from its title, rather than from the button at the bottom.
    modalContent.querySelector("#modal-title")?.focus({ preventScroll: true });
  }
});

/* ------------------------------------------------------------------ *
 * Theme
 *
 * The theme lives on <html data-theme>, so the whole canvas changes. (On <body>
 * alone, the area below the footer and the overscroll bounce stayed cream in dark
 * mode.) The inline script in index.html applies the saved choice before the first
 * paint; <body data-theme> is kept in step for anything that still reads it.
 *
 * Storage access is wrapped because browsers that block storage throw on it. An
 * unguarded throw here used to stop this whole script, so the bill list never loaded.
 * ------------------------------------------------------------------ */
const THEME_STORAGE_KEY = "fiscalscan-theme";
const themeToggle = document.querySelector("#theme-toggle");

function readSavedTheme() {
  try {
    return localStorage.getItem(THEME_STORAGE_KEY);
  } catch {
    return null;
  }
}

function saveTheme(theme) {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // Storage blocked: the choice lasts until the page is closed.
  }
}

function isDarkTheme() {
  return document.documentElement.dataset.theme === "dark";
}

function applyTheme(theme) {
  [document.documentElement, document.body].forEach((element) => {
    if (theme === "dark") element.dataset.theme = "dark";
    else delete element.dataset.theme;
  });
}

/** CSS swaps the icon (sun in light mode, moon in dark mode); only the label changes here. */
function updateThemeButton() {
  themeToggle.setAttribute("aria-label", isDarkTheme() ? "Switch to light mode" : "Switch to dark mode");
}

applyTheme(readSavedTheme() === "dark" ? "dark" : "light");
updateThemeButton();
themeToggle.addEventListener("click", () => {
  const next = isDarkTheme() ? "light" : "dark";
  applyTheme(next);
  saveTheme(next);
  updateThemeButton();
});

/* ------------------------------------------------------------------ *
 * Newsletter
 *
 * "Get updates" offers the ways to follow bills that work today: the state's own
 * bill tracking emails and the updates feed. The Sunday Brief has not launched,
 * and the panel says so without collecting email addresses (it used to show a form
 * that only revealed "Coming soon" after someone typed their address in). When a
 * real signup exists, it goes here.
 *
 * The panel is anchored to its button: placed under it (or above, if there is
 * more room), clamped inside the screen, and grown from the button. Escape,
 * the button and a tap outside close it.
 * ------------------------------------------------------------------ */
const newsletterTrigger = document.querySelector("#newsletter-trigger");
const newsletter = document.querySelector("#newsletter");
let newsletterFrame = 0;

function setNewsletterOpen(open, { returnFocus = false } = {}) {
  if (open) {
    newsletter.hidden = false;
    newsletter.classList.add("open");
    motion?.placeAnchored(newsletter, newsletterTrigger, { align: "end" });
  } else {
    newsletter.classList.remove("open");
    newsletter.hidden = true;
  }
  newsletterTrigger.setAttribute("aria-expanded", String(open));
  if (!open && returnFocus) newsletterTrigger.focus();
}

function isNewsletterOpen() {
  return newsletter.classList.contains("open");
}

newsletterTrigger.addEventListener("click", () => setNewsletterOpen(!isNewsletterOpen()));
document.addEventListener("pointerdown", (event) => {
  if (!isNewsletterOpen()) return;
  if (newsletter.contains(event.target) || newsletterTrigger.contains(event.target)) return;
  setNewsletterOpen(false);
}, true);
// Keep it attached to its button as the page scrolls or resizes; once the button
// scrolls off screen (phones, where the brand bar scrolls away), close it.
["scroll", "resize"].forEach((type) => window.addEventListener(type, () => {
  if (!isNewsletterOpen()) return;
  cancelAnimationFrame(newsletterFrame);
  newsletterFrame = requestAnimationFrame(() => {
    if (newsletterTrigger.getBoundingClientRect().bottom < 0) setNewsletterOpen(false);
    else motion?.placeAnchored(newsletter, newsletterTrigger, { align: "end" });
  });
}, { passive: true }));

/* ------------------------------------------------------------------ *
 * Where the bill says it (roadmap B05)
 *
 * The section and page of the official text behind each sentence of a
 * summary, read in one version of the bill: its LegiScan document ID, in that
 * session (the calculators' rule). A pointer shows only while its sentence is
 * in the summary word for word and the summary was written from that very
 * document, so a new text or a rewritten sentence withdraws it.
 *
 * To add a bill:
 *  1. Download the PDF its latest_text points to and check its MD5 is that
 *     record's text_hash: then it's the text the summary was written from.
 *  2. For each sentence of what_it_does, note the section (and subsection) that
 *     says it and the page it's on. The PDF's pages are its printed pages.
 *  3. Add an entry below, and a check to tests/ui-tests.html.
 * Each pointer is [label, first page, last page if it runs on].
 *
 * phrases (roadmap F11): words a reader might search that a short-title
 * record doesn't use, each where this text says it word for word. A search
 * finds the bill by them only while the entry's version is the current one.
 *
 * note (roadmap B10, B11, D09, D10): what the text says on one question a
 * summary can't carry, point by point, each point with its section and page.
 * Words in “curly quotes” are the text's own, word for word; the note says
 * where the text is silent, and never guesses past it (no predictions, no
 * personal figures, no claim of a drafting error). It shows under the summary
 * while the entry's version is the current one, and goes with it.
 * ------------------------------------------------------------------ */
const TEXT_SOURCES = {
  HB1014: {
    session: 2284,
    textId: 3467938,
    textVersion: "the bill as filed on December 1, 2026",
    url: "https://arkleg.state.ar.us/Home/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FHB1014.pdf",
    sentences: [
      ["Would remove limits on income tax adjustments for inflation for residents.", [["Section 2", 1, 2], ["Section 3", 2]]],
      ["Sections 2 and 3 take effect for tax years beginning on or after January 1, 2027.", [["Section 4", 2]]],
    ],
    phrases: [
      ["income tax", [["Section 2", 1], ["Section 3", 2]]],
      ["CPI", [["Section 2", 1]]],
      ["Consumer Price Index", [["Section 2", 1, 2], ["Section 3", 2]]],
      ["cost-of-living adjustment", [["Section 2", 1], ["Section 3", 2]]],
      ["standard deduction", [["Section 3", 2]]],
    ],
    note: {
      heading: "Inflation indexing, not a new tax rate",
      lead: "The bill changes how two parts of the state income tax keep up with prices each year. It doesn't change any tax rate.",
      points: [
        ["The tax tables: the tables that determine how much individual income tax is due are adjusted each year by a cost-of-living adjustment, “the percentage, if any, by which the CPI for the current calendar year exceeds the CPI for the preceding calendar year”. The bill strikes the limit “not to exceed three percent (3%)”.", [["Section 2", 1]]],
        ["The standard deduction: its yearly increase uses the same kind of adjustment, rounded to the nearest ten dollars, and loses the same 3% limit.", [["Section 3", 2]]],
        ["The index: for both, “Consumer Price Index” would mean the one for “the West South Central division of the South region” instead of the one for “All Urban Consumers”, still published by the United States Department of Labor.", [["Section 2", 2], ["Section 3", 2]]],
        ["When prices don't rise: the adjustment is the rise “if any”, and the text keeps the rule that, if the index doesn't go up, “the standard deduction shall not be adjusted under this subsection for that year”.", [["Section 2", 1], ["Section 3", 2]]],
        ["When: Sections 2 and 3 apply “for tax years beginning on or after January 1, 2027”.", [["Section 4", 2]]],
        ["An example: if the index rose 4% in a year, today's limit would hold the adjustment to 3%; under the bill it would be the full 4%. The rates stay as they are; what changes is how much the tables and the deduction are adjusted. FiscalLens doesn't estimate what this would mean for anyone's taxes.", [["Section 2", 1], ["Section 3", 2]]],
      ],
      words: [["deduction", "./guide.html#deduction"], ["tax rate", "./guide.html#tax-rate"], ["tax owed", "./guide.html#tax-owed"], ["indexing", "./guide.html#indexing"]],
    },
  },
  SB9: {
    session: 2284,
    textId: 3467101,
    textVersion: "the bill as filed on November 20, 2026",
    url: "https://arkleg.state.ar.us/Home/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FSB9.pdf",
    sentences: [
      ["Would end a state healthcare program and move participants into regular Medicaid coverage.", [["Section 2", 2], ["Section 5", 3, 24]]],
      ["All program enrollees will transfer to the traditional Arkansas Medicaid program on January 1, 2028.", [["Section 2(a)(3)", 2]]],
    ],
    note: {
      heading: "The dates in Section 2",
      points: [
        ["Termination: people enrolled are to be told that the program “ended on December 31, 2027”, and the department may stop new enrollment before “the termination date of December 31, 2027”.", [["Section 2(a)(1)–(2) and (b)", 2]]],
        ["Transfer: everyone enrolled, and “any person who enrolled in the Arkansas Health and Opportunity for Me Program after December 31, 2027”, moves to traditional Arkansas Medicaid coverage “on January 1, 2028”.", [["Section 2(a)(3)", 2]]],
        ["Federal approval: on the act's effective date, the department must submit “any Medicaid state plan amendments and federal waivers necessary to eliminate the eligibility in the Arkansas Health and Opportunity for Me Program after December 31, 2028”.", [["Section 2(c)", 2]]],
        ["Past expenses: the section doesn't stop payment of expenses “incurred before December 31, 2027”.", [["Section 2(d)", 2]]],
        ["Not settled by the text: subsection (c) names December 31, 2028, a year after the termination date in subsections (a) and (b), and subsection (a)(3) speaks of people enrolling after the date the program is said to have ended. The bill doesn't say how these dates fit together. FiscalLens doesn't guess which one would govern, or what it would mean for anyone's coverage.", [["Section 2", 2]]],
      ],
    },
  },
  SB11: {
    session: 2284,
    textId: 3468476,
    textVersion: "the bill as filed on December 2, 2026",
    url: "https://arkleg.state.ar.us/Home/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FSB11.pdf",
    sentences: [
      ["Would require data centers and cryptocurrency mining operations to cover their full energy costs.", [["Section 2", 2]]],
      ["It prohibits electric utilities from passing facility upgrade and electricity costs on to other retail customers.", [["Section 2, subsection (b)(1)", 2]]],
    ],
    note: {
      heading: "Who pays for serving a data center, under Section 2",
      lead: "The bill calls a data center or a similar site a “computational load site”. This note is about how an electric utility shares its costs among its customers, not about the state budget.",
      points: [
        ["Incremental cost: “Retail incremental cost” is “a reasonable assessment of costs that are avoided if a specific computational load owner or a computational load operator had not been served by an electric utility”, including all costs to build, own and run power generation or storage and to provide transmission and distribution service for the site.", [["Section 2, subsection (a)(5)", 2]]],
        ["Embedded cost: “Retail embedded cost” is “the average cost of retail service reflected in the rates otherwise in effect for the customer class” the site is in. The rules that follow use the incremental cost; the section doesn't use the embedded cost again.", [["Section 2, subsection (a)(4)", 2]]],
        ["The data center's owner or operator: its rate, charge or agreement must be designed to recover “the full retail incremental cost of the electric utility” from it, and recovery continues if it ends its contract or stops buying power before that cost is fully recovered.", [["Section 2, subsection (b)(3)", 3]]],
        ["The electric utility: before building or upgrading a generation, transmission or distribution facility needed to serve the site, it must require “reasonable financial assurances or contributions sufficient to cover the expected cost” from the owner or operator. Assurances or contributions provided for the same site or upgrade are credited.", [["Section 2, subsection (b)(4)", 3]]],
        ["Other customers: “Any portion of the retail incremental cost shall not be allocated to, or recovered in the rates of,” a retail customer other than the site's owner or operator.", [["Section 2, subsection (b)(1)", 2]]],
        ["The Public Service Commission: the bill doesn't limit its power to recover from the owner or operator amounts above the incremental cost, or to credit other customers “as a rebate or a reduction” to the costs their rates are based on. So credits are allowed, not required.", [["Section 2, subsection (b)(2)", 2, 3]]],
        ["An example from the text: a power line built to serve a data center is part of the incremental cost, so the data center pays for it and it can't go into other customers' rates. Whether other customers would get a credit is up to the Commission. The bill gives no dollar figures, and FiscalLens doesn't estimate anyone's power bill.", [["Section 2, subsections (a)(5)(B), (b)(1) and (b)(2)", 2, 3]]],
      ],
    },
  },
  HB1018: {
    session: 2284,
    textId: 3469386,
    textVersion: "the bill as filed on December 7, 2026",
    url: "https://arkleg.state.ar.us/Home/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FHB1018.pdf",
    sentences: [
      ["Would ban schools from serving certain foods to students during the normal school day.", [["Section 1, subsection (c)", 2]]],
      ["This ban applies to foods produced after January 1, 2028, that contain specific additives like potassium bromate and certain food dyes.", [["Section 1, subsections (b)(2) and (c)", 2]]],
    ],
    note: {
      heading: "What the bill counts as “ultra-processed food”",
      points: [
        ["The bill defines “ultra-processed food” as “a food or beverage that contains one (1) or more of the following ingredients”: potassium bromate, propylparaben, titanium dioxide, yellow dye 5, yellow dye 6, blue dye 1, blue dye 2, green dye 3, red dye 3 or red dye 40.", [["Section 1, subsection (b)(2)", 2]]],
        ["So the ten ingredients alone decide it, not how processed a food is: a food or drink with none of them is outside the ban, however it was made.", [["Section 1, subsection (b)(2)", 2]]],
        ["The ban: a school “shall not serve or sell on the school campus during the normal school day” such food “that is produced after January 1, 2028”. “School” means a public school district, an open-enrollment public charter school or a private school.", [["Section 1, subsections (b)(1) and (c)", 2]]],
        ["Also outside it: the bill doesn't stop “a parent, legal guardian, or person standing in loco parentis to a student” from providing such food to their own child during the school day.", [["Section 1, subsection (d)", 2]]],
        ["When it ends: “Upon the enactment of federal legislation concerning ultra-processed food, this section shall cease to be effective.” The bill doesn't say what such a law would have to do.", [["Section 1, subsection (f)", 2]]],
        ["Not settled by the text: the rule is on what a school serves or sells, and the bill doesn't say whether that includes sales on campus by others, such as a parent group's bake sale during the school day. The Department of Education may write rules to carry out the section.", [["Section 1, subsections (c)–(e)", 2]]],
      ],
    },
  },
};

/** "Section 2, pages 1–2": a TEXT_SOURCES pointer in words. */
const pointerText = ([label, first, last]) => `${label}, ${last ? `pages ${first}–${last}` : `page ${first}`}`;
/** Each pointer as a link to its first page of the official PDF. */
const pointerLinks = (sources, pointers) => pointers.map((pointer) => documentLink(`${sources.url}#page=${pointer[1]}`, escapeHtml(pointerText(pointer)))).join(";").trim();

/** A bill's note on reading its text (TEXT_SOURCES note): under the summary, a point per line, each with its section and page. */
function readingNote(bill) {
  const sources = bill.textSources;
  const note = sources?.note;
  if (!note) return "";
  const words = note.words
    ? ` What these words mean: ${note.words.map(([label, href]) => `<a href="${escapeAttribute(href)}">${escapeHtml(label)}</a>`).join(", ")}.` : "";
  return `<section class="detail-section detail-section--wide reading-note">
      <h3 id="reading-heading" tabindex="-1">${escapeHtml(note.heading)}</h3>
      ${note.lead ? `<p>${escapeHtml(note.lead)}</p>` : ""}
      <ul>${note.points.map(([text, pointers]) => `<li>${escapeHtml(text)} <span class="summary-source">(${pointerLinks(sources, pointers)})</span></li>`).join("")}</ul>
      <p class="source-note">From ${escapeHtml(sources.textVersion)}, the text the summary was written from. AI wrote this note from it; no person has checked it.${words}</p>
    </section>`;
}

/** The summary as a paragraph, each sourced sentence followed by links to its pages, then which text they're in. */
function sourcedSummary(bill) {
  const sources = bill.textSources;
  let html = escapeHtml(bill.what_it_does || "No summary is available for this bill yet.");
  let linked = false;
  for (const [sentence, pointers] of sources?.sentences ?? []) {
    const links = pointerLinks(sources, pointers);
    html = html.replace(escapeHtml(sentence), (said) => { linked = true; return `${said} <span class="summary-source">(${links})</span>`; });
  }
  return `<p>${html}</p>${linked ? `<p class="source-note">Section and page links go to ${escapeHtml(sources.textVersion)}, the text this summary was written from. AI matched them to it; no person has checked them.</p>` : ""}`;
}

/* ------------------------------------------------------------------ *
 * Calculators
 *
 * ACCURACY RULE: a calculator appears on a bill only if that bill is listed in
 * VERIFIED_CALCULATORS, with the exact provision it models. The `calculator_id`
 * field in data/bills.json is ignored on purpose. That file is rewritten by the
 * sync bot, and an unchecked calculator is worse than none: in Dec 2026 it attached
 * a "3.9% -> 3.4% income tax cut" calculator to HB1014, a bill that changes how tax
 * brackets are adjusted for inflation and does not change any tax rate.
 *
 * To add a calculator for a bill:
 *  1. Read the bill text (PDF on arkleg.state.ar.us). Note the section, the
 *     numbers, the effective date and the version (the date printed on the PDF).
 *  2. Add an entry below, and pure math functions with a comment showing the formula.
 *  3. Add hand-checked cases to tests/ui-tests.html.
 *  4. If the bill is amended, re-check it against the new text before keeping it.
 * ------------------------------------------------------------------ */
const VERIFIED_CALCULATORS = {
  HB1008: {
    type: "min_wage",
    newMinimum: 15.0,
    currentMinimum: 11.0, // Ark. Code § 11-4-210(a)(3): $11.00 since January 1, 2021
    effectiveDate: "January 1, 2028",
    textVersion: "the bill as filed on November 20, 2026",
    // That version's LegiScan document ID, in that session (roadmap E02): any other text switches the calculator off.
    session: 2284,
    textId: 3467139,
    provision:
      "Section 2 would raise Arkansas's minimum wage from $11.00 to $15.00 per hour, starting January 1, 2028 (amending Ark. Code § 11-4-210(a)).",
    // The bill view's "so what" lines. Keep them to what Section 2 itself says.
    gains: "Workers paid less than $15.00 an hour in jobs covered by Arkansas's minimum wage law.",
    pays: "Their employers, through the higher wages Section 2 would require. Federal payroll tax on the raise would add to that cost, but it comes from federal law, not this bill.",
    sourceUrl: "https://arkleg.state.ar.us/Bills/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FHB1008.pdf",
    // Review record (roadmap E01), shown under the calculator. Credit a person only with
    // what a person checked; AI work stays labeled as AI. Re-check after any amendment.
    review: {
      date: "2026-12-21",
      section: "Section 2",
      version: "the bill as filed on November 20, 2026",
      byPerson: "$15.00 minimum, its January 1, 2028 start and the $11.00 minimum it replaces",
      // Independent arithmetic, also checked by the maintainer on 2026-12-21 (first worked by an AI assistant):
      // ($15.00 - $12.50) x 30 hours = $75.00 a week; x 52 = $3,900 a year; / 12 = $325.00 a month;
      // 7.65% of $3,900 = $298.35 employer payroll tax. tests/ui-tests.html checks the same case.
      earlier: "2026-12-15: figures and dates checked against the official PDF by an AI assistant.",
    },
  },
};

/**
 * Why a checked calculator can't be offered for this record (roadmap E02), or "" while the record shows the
 * text it was checked against: same session, a current summary written from that very document, and a
 * record refreshed at the latest check. An amendment brings a new text, so its summary is rewritten or
 * pending and the calculator switches off; an action alone changes none of these, so it stays.
 */
function calculatorOffReason(bill, sessionId) {
  const calculator = VERIFIED_CALCULATORS[bill.bill_id];
  return calculator ? textChangedReason(calculator, bill, sessionId) : "";
}

/** Why a bill's record no longer has the text an entry (a calculator, or summary sources) was read against, or "". */
function textChangedReason(entry, bill, sessionId) {
  if (sessionId !== entry.session) return "this list isn't from the session it was checked in";
  if (bill.stale_since) return "this bill's record couldn't be refreshed at the latest check";
  if (bill.summary_status === "pending") return "the bill has changed since, and FiscalLens hasn't confirmed its current text";
  if (bill.summary_text_id !== entry.textId) {
    return bill.summary_text_id ? "the bill's text has changed since" : "FiscalLens has no record of which text version is current";
  }
  return "";
}

/** Employer share of payroll tax on wages, in hundredths of a percent: 6.2% Social Security + 1.45% Medicare. */
const EMPLOYER_PAYROLL_TAX_BASIS_POINTS = 765;
/** Where those rates come from (roadmap E11): federal law, not any bill. IRS Topic 751 as read on that day
 *  (the page was last updated 2026-12-17). Read it again before the rates, or the wage base's year, go stale. */
const PAYROLL_TAX_SOURCE = { url: "https://www.irs.gov/taxtopics/tc751", read: "2026-12-26", wageBase: "$192,300 for 2027" };
const WEEKS_PER_YEAR = 52;

/**
 * Change in gross pay (before taxes) if the hourly minimum rises to `newMinimum`.
 *   weekly  = max(0, newMinimum - wage) x hours    (no change if you already earn more)
 *   annual  = weekly x weeks                       (52 unless fewer are entered, roadmap E06)
 *   monthly = annual / 12                          (an average month, not 4 weeks)
 *   employerPayrollTax = annual x 7.65%            (the employer's added cost on the raise)
 * Worked exactly in cents and hundredths of an hour, each period from the unrounded weekly amount, then rounded
 * once to the nearest cent, half a cent up (roadmap E10): $11.05 for 20.50 hours is $80.975, so $80.98 a week and
 * $4,210.70 a year. Inputs are clamped (wage 0-1000, hours 0-80, weeks 1-52) so a typo can't produce absurd numbers.
 * Pure function: no DOM, so tests can call it directly.
 */
function minimumWageImpact(wage, hours, newMinimum, weeks = WEEKS_PER_YEAR) {
  // Cents times hundredths of an hour: a whole number, under 5e11 even times 52 x 765.
  const units = Math.max(0, Math.round(newMinimum * 100) - Math.round(clamp(wage, 0, 1000) * 100)) * Math.round(clamp(hours, 0, 80) * 100);
  const yearly = units * clamp(Math.round(weeks), 1, WEEKS_PER_YEAR);
  // numerator / denominator cents to the nearest cent in dollars. Math.round takes halves up, and a quotient of
  // whole numbers this size lands exactly on a half or well clear of one, so floating point can't tip it.
  const dollars = (numerator, denominator) => Math.round(numerator / denominator) / 100;
  return {
    weekly: dollars(units, 100),
    monthly: dollars(yearly, 1200),
    annual: dollars(yearly, 100),
    employerPayrollTax: dollars(yearly * EMPLOYER_PAYROLL_TAX_BASIS_POINTS, 1000000),
    exactWeekly: units, // the weekly change before rounding, in ten-thousandths of a dollar, for showing the working (E05)
  };
}

/**
 * The working behind an estimate (roadmap E05): the hourly difference, then a week, a year and an average month, each
 * from the exact weekly change minimumWageImpact rounds, saying where it rounds. Pay before taxes only.
 */
function calculationSteps(wage, hours, newMinimum, weeks = WEEKS_PER_YEAR) {
  const counted = clamp(hours, 0, 80);
  const forHours = `${counted} hour${counted === 1 ? "" : "s"}${hours > 80 ? " (the most this estimate counts)" : ""}`;
  if (wage >= newMinimum) {
    return [wage > newMinimum
      ? `${money(newMinimum)} − ${money(wage)} is below zero, so the difference counts as $0.00 an hour: a new minimum doesn't change pay already above it.`
      : `${money(newMinimum)} − ${money(wage)} = $0.00 more an hour: pay already at the new minimum doesn't change.`,
      `$0.00 × ${forHours} = $0.00 a week, so $0.00 a month and $0.00 a year.`];
  }
  const weeksCounted = clamp(Math.round(weeks), 1, WEEKS_PER_YEAR);
  const { exactWeekly, weekly, annual, monthly } = minimumWageImpact(wage, hours, newMinimum, weeksCounted);
  const yearly = exactWeekly * weeksCounted;
  const exact = (tenThousandths) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 4 }).format(tenThousandths / 10000);
  const rounding = (tenThousandths, rounded) => (tenThousandths % 100 ? `, which rounds to ${money(rounded)}` : "");
  const difference = money((Math.round(newMinimum * 100) - Math.round(wage * 100)) / 100);
  return [
    `${money(newMinimum)} − ${money(wage)} = ${difference} more an hour.`,
    `${difference} × ${forHours} = ${exact(exactWeekly)} a week${rounding(exactWeekly, weekly)}.`,
    `${exact(exactWeekly)} × ${weeksCounted} week${weeksCounted === 1 ? "" : "s"} = ${exact(yearly)} a year${rounding(yearly, annual)}.`,
    `${exact(yearly)} ÷ 12 = ${money(monthly)} in an average month${yearly % 1200 ? ", rounded to the nearest cent" : ""}.`,
  ];
}

/*
 * Input rules that prevent the old "zeroing out" bug:
 *  1. Inputs are type="text" + inputmode, not type="number". A number input reports
 *     value "" for any incomplete/invalid entry ("75,000", "1.", a paste with "$"),
 *     and Number("") === 0, so results collapsed to $0.00 mid-typing.
 *  2. We never write to a text field's .value while the user is typing in it.
 *     Formatting happens on blur, and only for valid values; an empty field stays empty.
 *  3. Empty/incomplete input shows "—" in the results instead of a fake $0.00
 *     (for the wage calculator, treating a blank wage as $0 would claim a $600/week raise).
 *  4. Values are kept in `calculatorState`, so they survive bill switching.
 */
const EMPTY_RESULT = "—";

/**
 * A comma used as the decimal point ("12,50", as typed in much of the world). Read
 * as a thousands separator it would silently become $1,250, so it's refused with
 * a message instead (roadmap E03). "1,250" (three digits after the comma) is fine.
 */
const DECIMAL_COMMA = /^\$?\d+,\d{1,2}$/;

/**
 * Each calculator field's grammar and bounds (roadmap E09). The whole text must be one number: an optional "$"
 * first and digits grouped by commas in threes (wages only), then an optional decimal part. So a paste like
 * "12 50" or "2$0" is refused instead of read as 1250 or 20, and a 300-digit paste can't reach the arithmetic.
 */
const AMOUNT_FIELDS = {
  wage: { grammar: /^\$?(?:\d{1,3}(?:,\d{3})+|\d*)(?:\.\d*)?$/, max: 1000, // minimumWageImpact's own cap
    error: "Enter the wage as one number, like 12.50.", tooLarge: "Enter a wage of $1,000 an hour or less." },
  hours: { grammar: /^\d*(?:\.\d*)?$/, max: 168,
    error: "Enter the hours as one number, like 40.", tooLarge: "A week has 168 hours, so enter 168 or fewer." },
  // Weeks worked in a year (roadmap E06): whole weeks, at least one, and a year counts as 52.
  weeks: { grammar: /^\d*$/, min: 1, max: WEEKS_PER_YEAR, error: "Enter the weeks as a whole number, like 26.",
    tooLarge: "A year counts as 52 weeks here, so enter 52 or fewer.", tooSmall: "Enter at least 1 week." },
};

/**
 * What a calculator field's text holds: { value }, { unfinished: true } while typing more could still make a
 * number (blank, ".", "$", "1,"), or { error } saying how to fix it ("12.5o", "-5", "12,50", "1,2345").
 */
function readAmount(raw, field) {
  const rules = AMOUNT_FIELDS[field];
  const text = String(raw ?? "").trim();
  if (DECIMAL_COMMA.test(text)) return { error: "Use a period for the decimal point, like 12.50." };
  if (text === "" || text === "." || (field === "wage" && /^\$?(?:\d{1,3}(?:,\d{3})*,|\.?)$/.test(text))) return { unfinished: true };
  if (!rules.grammar.test(text)) return { error: rules.error };
  const plain = text.replace(/[$,]/g, "");
  const value = Number(plain);
  if (!(value <= rules.max)) return { error: rules.tooLarge };
  if (value < (rules.min ?? 0)) return { error: rules.tooSmall };
  // In hundredths, rounded half up on the digits themselves (E10): 10.075 is 1008, where 10.075 * 100 rounds to 1007.
  const [whole, fraction = ""] = plain.split(".");
  return { value, hundredths: Number(whole || 0) * 100 + Number(fraction.slice(0, 2).padEnd(2, "0")) + (fraction[2] >= "5" ? 1 : 0) };
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

/* calc_used: one event per burst of changes, never the values themselves. */
const CALC_EVENT_DELAY_MS = 1200;
let calcEventTimer = 0;
let calcEventPending = null;

function noteCalculatorUse(bill, field) {
  calcEventPending = { bill_id: bill.bill_id, calculator: bill.calculator.type, field };
  clearTimeout(calcEventTimer);
  calcEventTimer = setTimeout(flushCalculatorUse, CALC_EVENT_DELAY_MS);
}

/** Sends a pending calc_used now (on close or bill change, so a quick exit still counts). */
function flushCalculatorUse() {
  clearTimeout(calcEventTimer);
  if (!calcEventPending) return;
  const event = calcEventPending;
  calcEventPending = null;
  trackEvent("calc_used", event);
}

function renderCalculator(bill, mountElement) {
  if (!mountElement) return;
  if (bill.calculator.type === "min_wage") renderMinWageCalculator(bill, mountElement);
}

function renderMinWageCalculator(bill, mountElement) {
  const calc = bill.calculator;
  const state = calculatorState.min_wage;
  const defaults = CALCULATOR_DEFAULTS.min_wage;
  const FLOOR = calc.newMinimum;
  // The sliders span every amount the estimate tells apart: it counts at most 80 hours, and any wage from the new
  // minimum up gives $0. Drags and keys move by `step`; the inputs' own step is a cent or a hundredth of an hour,
  // the units the estimate uses, so a typed $14.99 or 30.5 hours sits exactly where it is (E12).
  const WAGE_RANGE = { min: 0, max: 20, step: 0.25 };
  const HOURS_RANGE = { min: 0, max: 80, step: 1 };
  const WEEKS_RANGE = { min: 1, max: WEEKS_PER_YEAR, step: 1 };
  const sliderValue = (raw, field, range) => clamp((readAmount(raw, field).hundredths ?? Number(defaults[field]) * 100) / 100, range.min, range.max);

  mountElement.innerHTML = `
    <section class="calculator">
      <h3>Minimum Wage Impact Estimator</h3>
      <p class="calc-basis">
        <strong>What ${billRef(bill.displayId)} would change:</strong> ${escapeHtml(calc.provision)}
        <a href="${escapeAttribute(calc.sourceUrl)}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_text">Read the bill text${NEW_TAB_MARK}</a>
      </p>
      <div class="calc-field calc-field--pair">
        <label for="current-wage">Current hourly wage</label>
        <div class="calc-control">
          <div class="calc-affix">
            <span aria-hidden="true">$</span>
            <input id="current-wage" type="text" inputmode="decimal" autocomplete="off" enterkeyhint="done"
              aria-describedby="current-wage-error" value="${escapeAttribute(state.wage)}">
          </div>
          <input id="current-wage-range" type="range" min="${WAGE_RANGE.min}" max="${WAGE_RANGE.max}" step="0.01"
            value="${sliderValue(state.wage, "wage", WAGE_RANGE)}" aria-label="Current hourly wage slider">
        </div>
        <p class="calc-error" id="current-wage-error" hidden></p>
      </div>
      <div class="calc-field calc-field--pair">
        <label for="hours-worked">Hours worked per week</label>
        <div class="calc-control">
          <div class="calc-affix calc-affix--plain">
            <input id="hours-worked" type="text" inputmode="decimal" autocomplete="off" enterkeyhint="done"
              aria-describedby="hours-worked-error" value="${escapeAttribute(state.hours)}">
          </div>
          <input id="hours-worked-range" type="range" min="${HOURS_RANGE.min}" max="${HOURS_RANGE.max}" step="0.01"
            value="${sliderValue(state.hours, "hours", HOURS_RANGE)}" aria-label="Hours worked per week slider">
        </div>
        <p class="calc-error" id="hours-worked-error" hidden></p>
      </div>
      <div class="calc-field calc-field--pair">
        <label for="weeks-worked">Weeks worked per year</label>
        <div class="calc-control">
          <div class="calc-affix calc-affix--plain">
            <input id="weeks-worked" type="text" inputmode="numeric" autocomplete="off" enterkeyhint="done"
              aria-describedby="weeks-worked-error" value="${escapeAttribute(state.weeks)}">
          </div>
          <input id="weeks-worked-range" type="range" min="${WEEKS_RANGE.min}" max="${WEEKS_RANGE.max}" step="1"
            value="${sliderValue(state.weeks, "weeks", WEEKS_RANGE)}" aria-label="Weeks worked per year slider">
        </div>
        <p class="calc-error" id="weeks-worked-error" hidden></p>
      </div>
      <div class="calc-output" aria-live="polite">
        <div class="output-box">Weekly change<strong id="weekly-change">${EMPTY_RESULT}</strong></div>
        <div class="output-box">Monthly change, averaged over the year<strong id="monthly-change">${EMPTY_RESULT}</strong></div>
        <div class="output-box">Annual change<strong id="annual-change">${EMPTY_RESULT}</strong></div>
      </div>
      <details class="calc-work">
        <summary>How these figures are worked out</summary>
        <ol id="calc-steps"></ol>
        <p>They are changes in pay before taxes. The employer's payroll tax below is a cost to the employer, so it is never added to them.</p>
      </details>
      <div class="output-box">Employer's payroll tax on that raise, per year (an illustration at today's federal rates)<strong id="payroll-impact">${EMPTY_RESULT}</strong></div>
      <p class="calc-note" id="payroll-note">Not part of ${billRef(bill.displayId)}: this is the employer's cost, not money the worker receives. Federal law has employers pay 6.2% Social Security tax and 1.45% Medicare tax on covered wages, 7.65% in all, according to <a href="${PAYROLL_TAX_SOURCE.url}" target="_blank" rel="noopener noreferrer">IRS Topic 751${NEW_TAB_MARK}</a> as read on ${formatDate(PAYROLL_TAX_SOURCE.read)}. Social Security tax stops at a yearly wage base, ${PAYROLL_TAX_SOURCE.wageBase}, far above a minimum-wage income. Congress can change the rates and the base before 2028, so the cost in 2028 could differ.</p>
      <p class="calc-note" id="wage-note" hidden></p>
      <div class="calc-tools">
        <button type="button" class="calc-reset">Reset to ${money(Number(defaults.wage))} an hour, ${escapeHtml(defaults.hours)} hours, ${escapeHtml(defaults.weeks)} weeks</button>
      </div>
      <p class="disclaimer">Educational estimate, not an official fiscal projection. It shows the change in gross pay (before taxes) if your hourly pay rose to ${money(FLOOR)} and you kept working the same hours and weeks, starting ${escapeHtml(calc.effectiveDate)}, if ${billRef(bill.displayId)} becomes law as written in ${escapeHtml(calc.textVersion)}. It does not account for jobs that are exempt from the state minimum wage, tipped wages, overtime, or any change in hours or employment. Each figure is worked from the exact weekly change and rounded once, to the nearest cent, with half a cent rounded up.</p>
      <p class="disclaimer calc-review">Checked on ${formatDate(calc.review.date)}: the person who runs FiscalLens confirmed ${escapeHtml(calc.review.section)}'s ${escapeHtml(calc.review.byPerson)} against ${escapeHtml(calc.review.version)}, and checked its arithmetic for a 52-week year. Fewer weeks use the same arithmetic, which automated tests re-check on every change.</p>
    </section>`;

  const wageText = mountElement.querySelector("#current-wage");
  const wageRange = mountElement.querySelector("#current-wage-range");
  const hoursText = mountElement.querySelector("#hours-worked");
  const hoursRange = mountElement.querySelector("#hours-worked-range");
  const weeksText = mountElement.querySelector("#weeks-worked");
  const weeksRange = mountElement.querySelector("#weeks-worked-range");
  const note = mountElement.querySelector("#wage-note");
  const out = (id, text) => { mountElement.querySelector(`#${id}`).textContent = text; };
  const work = mountElement.querySelector(".calc-work");

  /**
   * Marks a field that holds text which can't be a number, and says how to fix it.
   * The message is cleared when the field is fine, because aria-describedby still
   * reads text from a hidden element.
   */
  const checkField = (input, field) => {
    const { error = "" } = readAmount(input.value, field);
    const box = mountElement.querySelector(`#${input.id}-error`);
    input.setAttribute("aria-invalid", String(Boolean(error)));
    box.hidden = !error;
    box.textContent = error;
    return Boolean(error);
  };

  const update = () => {
    const wageInvalid = checkField(wageText, "wage");
    const hoursInvalid = checkField(hoursText, "hours");
    const weeksInvalid = checkField(weeksText, "weeks");
    const typedWage = readAmount(wageText.value, "wage");
    const typedHours = readAmount(hoursText.value, "hours");
    const typedWeeks = readAmount(weeksText.value, "weeks");
    // The estimate uses cents and hundredths of an hour, the same values the fields
    // show once tidied, so what's on screen always matches what was calculated.
    const wage = typedWage.value === undefined ? null : typedWage.hundredths / 100;
    const hours = typedHours.value === undefined ? null : typedHours.hundredths / 100;
    const weeks = typedWeeks.value === undefined ? null : typedWeeks.value;
    // A slider says what the estimate uses, not where its thumb is: past 80 hours, or above $20, the thumb waits at the end.
    wageRange.setAttribute("aria-valuetext", wage === null ? "Not set" : `${money(wage)} an hour`);
    hoursRange.setAttribute("aria-valuetext", hours === null ? "Not set" : `${hours} hours a week${hours > 80 ? ", counted as 80" : ""}`);
    weeksRange.setAttribute("aria-valuetext", weeks === null ? "Not set" : `${weeks} week${weeks === 1 ? "" : "s"} a year`);

    work.hidden = wage === null || hours === null || weeks === null;
    if (wage === null || hours === null || weeks === null) {
      ["weekly-change", "monthly-change", "annual-change", "payroll-impact"].forEach((id) => out(id, EMPTY_RESULT));
      note.hidden = false;
      note.textContent = wageInvalid || hoursInvalid || weeksInvalid
        ? "Fix the marked field to see an estimate."
        : "Enter your hourly wage, weekly hours and weeks worked to see an estimate.";
      return;
    }

    const result = minimumWageImpact(wage, hours, FLOOR, weeks);
    out("weekly-change", money(result.weekly));
    out("monthly-change", money(result.monthly));
    out("annual-change", money(result.annual));
    out("payroll-impact", money(result.employerPayrollTax));
    work.querySelector("#calc-steps").innerHTML = calculationSteps(wage, hours, FLOOR, weeks).map((step) => `<li>${escapeHtml(step)}</li>`).join("");

    // Explain results that could otherwise look like a broken calculator or a
    // promise the bill doesn't make.
    const messages = [];
    if (wage !== typedWage.value) messages.push(`Rounded to ${money(wage)} an hour for this estimate.`);
    if (hours !== typedHours.value) messages.push(`Rounded to ${hours} hours for this estimate.`);
    if (wage >= FLOOR) {
      // A $0 result is correct for anyone already at or above the new minimum.
      messages.push(`At ${money(wage)}/hr you already earn at least ${money(FLOOR)}, so this bill would not change your base pay.`);
    } else if (wage < calc.currentMinimum) {
      messages.push(`Arkansas's minimum wage is already ${money(calc.currentMinimum)} for covered jobs. If you are paid less, your job may be exempt or tipped, and this estimate may not apply to you.`);
    }
    if (hours > 80) messages.push("Hours are capped at 80 per week for this estimate.");
    note.hidden = messages.length === 0;
    note.textContent = messages.join(" ");
  };

  // Text field -> slider (never the reverse while typing, so the cursor isn't hijacked).
  const bindPair = (textInput, rangeInput, key, range, formatOnBlur) => {
    textInput.addEventListener("input", () => {
      state[key] = textInput.value;
      const { hundredths } = readAmount(textInput.value, key);
      if (hundredths !== undefined) rangeInput.value = String(clamp(hundredths / 100, range.min, range.max));
      update();
      noteCalculatorUse(bill, key);
    });
    // Slider -> text field: safe, because focus is on the slider, not the text.
    const fromSlider = (value) => {
      rangeInput.value = String(clamp(value, range.min, range.max));
      textInput.value = formatOnBlur(Number(rangeInput.value));
      state[key] = textInput.value;
      update();
      noteCalculatorUse(bill, key);
    };
    // A drag goes to the step nearest the pointer. Anything else, a key or a screen reader's swipe, nudges the slider
    // by its own tiny step, so it goes on one whole step that way: from a typed $14.99, Up is $15.00 and Down $14.75.
    // The text field still holds where the slider was.
    let dragging = false;
    rangeInput.addEventListener("pointerdown", () => {
      dragging = true;
      const done = () => { dragging = false; };
      addEventListener("pointerup", done, { once: true });
      addEventListener("pointercancel", done, { once: true });
    });
    rangeInput.addEventListener("input", () => {
      const at = Number(rangeInput.value) / range.step;
      const typed = readAmount(textInput.value, key).hundredths;
      const was = typed === undefined ? at : clamp(typed / 100, range.min, range.max) / range.step;
      const next = dragging || at === was ? Math.round(at)
        : at > was ? Math.max(Math.round(at), Math.floor(was + 1e-9) + 1) : Math.min(Math.round(at), Math.ceil(was - 1e-9) - 1);
      fromSlider(next * range.step);
    });
    // Tidy formatting only once the user is done, and only for valid values, then
    // recalculate from exactly what the field now shows.
    textInput.addEventListener("blur", () => {
      const { hundredths } = readAmount(textInput.value, key);
      if (hundredths === undefined) return; // leave empty, unfinished and refused text alone
      textInput.value = formatOnBlur(hundredths / 100);
      state[key] = textInput.value;
      update();
    });
  };

  bindPair(wageText, wageRange, "wage", WAGE_RANGE, (value) => value.toFixed(2));
  bindPair(hoursText, hoursRange, "hours", HOURS_RANGE, (value) => String(value));
  bindPair(weeksText, weeksRange, "weeks", WEEKS_RANGE, (value) => String(value));

  mountElement.querySelector(".calc-reset").addEventListener("click", () => {
    Object.assign(state, defaults);
    wageText.value = defaults.wage;
    hoursText.value = defaults.hours;
    weeksText.value = defaults.weeks;
    wageRange.value = String(sliderValue(defaults.wage, "wage", WAGE_RANGE));
    hoursRange.value = String(sliderValue(defaults.hours, "hours", HOURS_RANGE));
    weeksRange.value = String(sliderValue(defaults.weeks, "weeks", WEEKS_RANGE));
    update();
    noteCalculatorUse(bill, "reset");
  });
  update();
}

/* ------------------------------------------------------------------ *
 * Helpers
 * ------------------------------------------------------------------ */
function money(value) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(value);
}

function moneyWhole(value) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(value);
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[character]);
}

function escapeAttribute(value) {
  return escapeHtml(value).replace(/`/g, "&#96;");
}

function missingBillReportUrl(billId) {
  const label = formatBillId(billId);
  const title = `Missing bill: ${label}`;
  const body = `FiscalLens doesn't list ${label}.\nOfficial page: ${officialBillUrl(billId)}\nData checked: ${dataMeta?.last_checked || "not recorded"}`;
  return `${REPORT_ISSUE_URL}?${new URLSearchParams({ title, body })}`;
}

/* ------------------------------------------------------------------ *
 * Start
 * ------------------------------------------------------------------ */
(function start() {
  loadSavedBills();
  updateViewSwitch();
  // A shared or bookmarked list: filters, sort and (only from a link) the search.
  applyListParams(new URLSearchParams(window.location.search), { includeSearch: true });
  loadEditor(new URLSearchParams(window.location.search));
  updateEditor();
  renderSessionBanner();
  const requested = requestedBillParam();
  if (requested) {
    pendingDeepLink = requested;
    showBillSkeleton(requested);
  }
  loadBills({ preferCache: true });
  document.documentElement.dataset.app = "started"; // index.html's startup check (roadmap L11)
})();
