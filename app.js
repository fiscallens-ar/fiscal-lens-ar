const categories = ["All", "Taxes & Economy", "Education", "Healthcare", "Tech & Energy", "Business & Law"];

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
/** data/meta.json: when the sync bot last checked LegiScan successfully. Null if unknown. */
let dataMeta = null;
/** Where the current list came from: { kind: "network" | "cache" | "fallback", savedAt, reason }. */
let dataSource = null;

/** Page scroll position saved when the bill modal opens, restored on close. */
let scrollBeforeModal = null;
/** Bill currently shown in the modal (used to return focus to its card). */
let currentModalBillId = null;
/** A ?bill= link waiting for the list to load. Cleared if the visitor closes the placeholder first. */
let pendingDeepLink = null;

/**
 * Calculator inputs live here, not in the DOM, so they survive the modal being
 * rebuilt (Previous/Next, closing and reopening a bill). We store the raw strings
 * the user typed so we never rewrite their text while they are editing.
 * Defaults are real starting values, so a calculator never opens blank or at $0.
 */
const CALCULATOR_DEFAULTS = {
  min_wage: { wage: "11.00", hours: "40" },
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
const clearSearch = document.querySelector("#clear-search");
const categoryFilters = document.querySelector("#category-filters");
const resultsCount = document.querySelector("#results-count");
const dataFreshness = document.querySelector("#data-freshness");
const emptyState = document.querySelector("#empty-state");
const modal = document.querySelector("#bill-modal");
const modalContent = document.querySelector("#modal-content");
const modalShell = modal.querySelector(".modal-shell");
const pageHeading = document.querySelector(".ledger-heading h1");
const loadError = document.querySelector("#load-error");
const loadErrorMessage = document.querySelector("#load-error-message");
const loadErrorDetail = document.querySelector("#load-error-detail");
const retryLoad = document.querySelector("#retry-load");
const billNotice = document.querySelector("#bill-notice");
const billNoticeText = document.querySelector("#bill-notice-text");
const dataNotice = document.querySelector("#data-notice");
const dataNoticeText = document.querySelector("#data-notice-text");
const dataNoticeRetry = document.querySelector("#data-notice-retry");

const controlBar = document.querySelector(".control-bar");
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
    if (!saved || !Array.isArray(saved.bills) || typeof saved.savedAt !== "number") return null;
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
  // Pre-compute display fields once instead of on every render.
  // `calculator` comes only from VERIFIED_CALCULATORS (never from the data file's
  // calculator_id); see the Calculators section for why.
  bills = data
    .filter((bill) => bill && typeof bill.bill_id === "string" && bill.bill_id)
    .map((bill) => {
      const displayId = formatBillId(bill.bill_id);
      const sponsorsText = Array.isArray(bill.sponsors) ? bill.sponsors.join(" ") : "";
      return {
        ...bill,
        displayId,
        headline: getPlainHeadline(bill),
        calculator: VERIFIED_CALCULATORS[bill.bill_id] ?? null,
        summaryPending: bill.summary_status === "pending",
        // displayId lets "HB 1004" (with a space) match as well as "HB1004".
        haystack: `${bill.bill_id} ${displayId} ${bill.title} ${bill.what_it_does || ""} ${sponsorsText}`.toLowerCase(),
      };
    });
  linkSameTitleBills(bills);
  dataMeta = isUsableMeta(meta) ? meta : null;
  dataSource = source;

  const focusWasOnRetry = document.activeElement === retryLoad;
  const fromPlaceholders = Boolean(grid.querySelector(".skeleton-card"));
  loadError.hidden = true;
  buildFilters();
  renderBills({ handoff: fromPlaceholders });
  renderFreshness();
  renderDataNotice();
  // The focused Retry button just disappeared: continue from the page heading instead.
  if (focusWasOnRetry) pageHeading.focus({ preventScroll: true });
  resolveDeepLink();
}

function showLoading() {
  emptyState.hidden = true;
  loadError.hidden = true;
  searchNote.hidden = true;
  grid.setAttribute("aria-busy", "true");
  resultsCount.textContent = "Loading bills…";
  if (!grid.querySelector(".skeleton-card") || grid.querySelector(".bill-card")) {
    grid.innerHTML = SKELETON_CARD.repeat(6);
  }
}

function showLoadError(error) {
  grid.innerHTML = "";
  emptyState.hidden = true;
  searchNote.hidden = true;
  resultsCount.textContent = "";
  // Un-hide first, then fill in: a live region announces text that changes while it is shown.
  loadError.hidden = false;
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
function checkedAt() {
  return dataMeta ? new Date(dataMeta.last_checked) : null;
}

function isDataStale() {
  const checked = checkedAt();
  if (!checked) return false;
  const cadence = Number(dataMeta.cadence_hours) || 6;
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

/** The line above the list, kept separate from each bill's last legislative action. */
function renderFreshness() {
  const checked = checkedAt();
  if (!checked) {
    dataFreshness.textContent = "";
    dataFreshness.hidden = true;
    return;
  }
  const cadence = Number(dataMeta.cadence_hours) || 6;
  dataFreshness.hidden = false;
  dataFreshness.classList.toggle("is-stale", isDataStale());
  dataFreshness.textContent = `Data checked ${formatArkansasTime(checked)} · usually every ${cadence} hours`;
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
      `This list may be out of date: bill data was last checked ${hoursSince(checked)} hours ago, and it normally updates every ${Number(dataMeta.cadence_hours) || 6} hours. Before relying on a bill's status, check its official page on arkleg.state.ar.us.`
    );
  }
  dataNotice.hidden = messages.length === 0;
  dataNoticeText.textContent = messages.join(" ");
  dataNoticeRetry.hidden = dataSource?.kind !== "fallback";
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
  window.history.replaceState({}, "", url);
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
  return headline.charAt(0).toUpperCase() + headline.slice(1);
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
  if (changed) renderBills();
}

if (motion) {
  motion.rovingRadios(categoryFilters, { onSelect: (pill) => selectCategory(pill.dataset.category) });
} else {
  categoryFilters.addEventListener("click", (event) => {
    const pill = event.target.closest(".pill");
    if (pill) selectCategory(pill.dataset.category);
  });
}

/** Number of narrowing filters in effect (sort order is not a filter). */
function countActiveFilters() {
  return [activeCategory !== "All", statusFilter.value !== "All", calculatorFilter.value !== "All"]
    .filter(Boolean).length;
}

/** Updates the mobile "Filters" badge, the Reset button and the Done label. */
function updateFilterSummary() {
  const count = countActiveFilters();
  filterCount.hidden = count === 0;
  filterCount.textContent = String(count);
  filterToggle.classList.toggle("has-active", count > 0);
  filterToggle.setAttribute("aria-label", count > 0 ? `Filters, ${count} active` : "Filters");
  filterReset.disabled = count === 0;
  filterDone.textContent = `Show ${visibleBills.length} ${visibleBills.length === 1 ? "bill" : "bills"}`;
}

function resetFilters() {
  activeCategory = "All";
  statusFilter.value = "All";
  calculatorFilter.value = "All";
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
filterDone.addEventListener("click", () => setFilterDrawer(false));
filterScrim.addEventListener("click", () => setFilterDrawer(false, { returnFocus: false }));
filterReset.addEventListener("click", resetFilters);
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
/** What the search box holds: plain text, and the bill number in it if it is one. */
function interpretQuery(raw) {
  const text = String(raw ?? "").trim().toLowerCase();
  return { raw: String(raw ?? "").trim(), text, billNumber: normalizeBillNumber(text) };
}

function matchesQuery(bill, search) {
  if (!search.text) return true;
  // "SB1" matches SB1 itself and numbers that start with it (SB10, SB11); renderBills
  // puts an exact match first and says so when there is none.
  if (search.billNumber) return bill.bill_id.toUpperCase().startsWith(search.billNumber);
  return bill.haystack.includes(search.text);
}

let handoffTimer = 0;

function renderBills({ handoff = false } = {}) {
  const search = interpretQuery(searchInput.value);
  const status = statusFilter.value;
  const calculator = calculatorFilter.value;
  const passesFilters = (bill) =>
    (activeCategory === "All" || bill.category === activeCategory)
    && (status === "All" || bill.status === status)
    && (calculator === "All" || Boolean(bill.calculator));

  const queryMatches = bills.filter((bill) => matchesQuery(bill, search));
  visibleBills = queryMatches.filter(passesFilters);

  const byNumber = (a, b) => a.bill_id.localeCompare(b.bill_id, undefined, { numeric: true });
  if (search.billNumber) {
    const exact = (bill) => (bill.bill_id.toUpperCase() === search.billNumber ? 0 : 1);
    visibleBills.sort((a, b) => exact(a) - exact(b) || byNumber(a, b));
  } else {
    visibleBills.sort((a, b) => sortFilter.value === "bill"
      ? byNumber(a, b)
      : (b.last_action_date || "").localeCompare(a.last_action_date || ""));
  }

  grid.innerHTML = "";
  resultsCount.textContent = `${visibleBills.length} ${visibleBills.length === 1 ? "bill" : "bills"} found`;
  renderSearchNote(search);
  renderEmptyState(search, queryMatches);

  const fragment = document.createDocumentFragment();
  visibleBills.forEach((bill) => fragment.appendChild(createBillCard(bill)));
  grid.appendChild(fragment);

  // Skeleton handoff: the first real cards fade in where the placeholders were.
  // Content is clickable at once; nothing waits for the animation.
  clearTimeout(handoffTimer);
  const fade = handoff && motion ? motion.duration("--motion-base") : 0;
  grid.classList.toggle("is-handoff", fade > 0);
  if (fade > 0) handoffTimer = setTimeout(() => grid.classList.remove("is-handoff"), fade + 100);

  updateFilterSummary();
}

/** A typed bill number with no exact match says so, instead of silently showing SB10 for "SB 1". */
function renderSearchNote(search) {
  if (!search.billNumber || visibleBills.length === 0
    || visibleBills.some((bill) => bill.bill_id.toUpperCase() === search.billNumber)) {
    searchNote.hidden = true;
    searchNote.innerHTML = "";
    return;
  }
  const label = formatBillId(search.billNumber);
  searchNote.hidden = false;
  searchNote.innerHTML = `No bill numbered <strong>${billRef(label)}</strong> is in FiscalLens. Showing bills whose numbers start with ${billRef(label)}. `
    + `<a href="${escapeAttribute(officialBillUrl(search.billNumber))}" target="_blank" rel="noopener noreferrer">Look up ${billRef(label)} on arkleg.state.ar.us${NEW_TAB_MARK}</a>`;
}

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
  const buttons = [];
  if (activeCategory !== "All") buttons.push(["category", "Show all topics"]);
  if (statusFilter.value !== "All") buttons.push(["status", "Show every status"]);
  if (calculatorFilter.value !== "All") buttons.push(["calculator", "Include bills without a calculator"]);

  let html;
  if (queryMatches.length > 0 && buttons.length > 0) {
    const count = queryMatches.length;
    const lead = search.text
      ? `${count} ${count === 1 ? "bill matches" : "bills match"} ${quoted}, but your filters hide ${count === 1 ? "it" : "them"}.`
      : `Your filters hide all ${count} bills.`;
    if (buttons.length > 1) buttons.push(["all", "Clear all filters"]);
    html = `<h2>No bills with these filters</h2><p>${lead}</p>
      <div class="empty-actions">${buttons.map(([kind, label]) => `<button type="button" class="empty-action" data-loosen="${kind}">${label}</button>`).join("")}</div>`;
  } else {
    const number = search.billNumber;
    const official = number
      ? `<a href="${escapeAttribute(officialBillUrl(number))}" target="_blank" rel="noopener noreferrer">Look up ${billRef(formatBillId(number))} on arkleg.state.ar.us${NEW_TAB_MARK}</a>`
      : `<a href="${OFFICIAL_BILL_SEARCH_URL}" target="_blank" rel="noopener noreferrer">Search all bills on arkleg.state.ar.us${NEW_TAB_MARK}</a>`;
    const missing = number
      ? `<p class="empty-report">Think FiscalLens should have it? <a href="${escapeAttribute(missingBillReportUrl(number))}" target="_blank" rel="noopener noreferrer" data-report-missing="${escapeAttribute(number)}">Report ${billRef(formatBillId(number))} as missing on GitHub${NEW_TAB_MARK}</a></p>`
      : "";
    html = `<h2>No bills found</h2>
      <p>Nothing in FiscalLens matches ${quoted || "that search"}. FiscalLens has ${bills.length} ${bills.length === 1 ? "bill" : "bills"} so far, and the legislature's site has every one that has been filed.</p>
      <div class="empty-actions">${official}</div>${missing}`;
  }
  emptyState.innerHTML = html;
  emptyState.hidden = false;
}

emptyState.addEventListener("click", (event) => {
  const loosen = event.target.closest("[data-loosen]")?.dataset.loosen;
  if (loosen) {
    if (loosen === "category" || loosen === "all") activeCategory = "All";
    if (loosen === "status" || loosen === "all") statusFilter.value = "All";
    if (loosen === "calculator" || loosen === "all") calculatorFilter.value = "All";
    syncCategoryPills();
    renderBills();
    // The button just disappeared with the empty state; continue from the heading.
    pageHeading.focus({ preventScroll: true });
    return;
  }
  const missing = event.target.closest("[data-report-missing]");
  if (missing) trackEvent("feedback_sent", { bill_id: missing.dataset.reportMissing, kind: "missing_bill", method: "github" });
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

function formatDate(isoDate) {
  if (!isoDate) return "Pending";
  const parsed = new Date(`${isoDate}T12:00:00`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" }).format(parsed);
}

/*
 * Fiscal impact is never read from `fiscal_note`. The AI wrote that field without
 * fiscal data (roadmap D01), so an old "No fiscal note filed" and a missing value
 * both show as "not checked yet" (see soWhat below).
 */
/** Clicks on these inside a card do their own thing and must not open the modal. */
const CARD_INNER_INTERACTIVE = "a, button, input, select, textarea, label, [data-card-ignore]";

/**
 * Builds one bill card. The whole card is the tap target (role="button"), but it is
 * a plain <article>, not a <button>, so users can still drag to select text.
 * Clicks and keys are handled once, on the grid (see below), not per card.
 */
function createBillCard(bill) {
  const card = document.createElement("article");
  card.className = "bill-card";
  card.dataset.billId = bill.bill_id;
  card.tabIndex = 0;
  card.setAttribute("role", "button");
  const twins = bill.sameTitleAs?.length ? bill.sameTitleAs.map(formatBillId).join(" and ") : "";
  card.setAttribute("aria-label", [
    `${bill.displayId}, ${statusLabel(bill.status)}: ${bill.headline}.`,
    twins ? `Same official title as ${twins}.` : "",
    bill.summaryPending && !bill.what_it_does ? "Summary pending." : "",
    "Open bill details.",
  ].filter(Boolean).join(" "));

  // No fiscal line on cards: no fiscal figure in the data has been checked.
  card.innerHTML = `
    <div class="card-top">
      <span class="bill-id">${escapeHtml(bill.displayId)}</span>
      ${statusBadge(bill)}
      <time class="card-date" datetime="${escapeAttribute(bill.last_action_date || "")}">${escapeHtml(formatDate(bill.last_action_date))}</time>
    </div>
    <h3 class="card-headline">${escapeHtml(bill.headline)}</h3>
    <p class="legal-title">${escapeHtml(bill.title)}</p>
    ${twins ? `<p class="twin-note">Same official title as ${escapeHtml(twins)}. How they differ hasn't been checked.</p>` : ""}
    <div class="card-footer">
      <span class="category-pill">${escapeHtml(categoryLabel(bill.category))}</span>
      ${bill.calculator ? '<span class="calc-chip">Calculator</span>' : ""}
      ${bill.summaryPending && !bill.what_it_does ? '<span class="pending-chip">Summary pending</span>' : ""}
      <span class="card-cta" aria-hidden="true">Details <span class="card-arrow">→</span></span>
    </div>`;
  return card;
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
  // The user dragged to highlight text: let them copy it instead of opening the modal.
  if (hasTextSelectionIn(card)) return;
  const bill = billForCard(card);
  if (bill) openBill(bill, { source: "list", originRect: card.getBoundingClientRect() });
});

grid.addEventListener("keydown", (event) => {
  const card = event.target;
  if (!card.classList?.contains("bill-card")) return; // key presses on nested controls are theirs
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault(); // stop Space from scrolling the page
    const bill = billForCard(card);
    if (bill) openBill(bill, { source: "list", originRect: card.getBoundingClientRect() });
  }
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
function openBill(bill, { fromNav = null, source = "list", originRect = null } = {}) {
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
    lockPageScroll();
    showDialogFrom(originRect);
  } else if (wasPlaceholder && motion?.duration("--motion-base")) {
    modalContent.classList.add("is-handoff");
  }
  billNotice.hidden = true; // a "no such bill" message is out of date once a bill is open
  currentModalBillId = bill.bill_id;
  // Previous/Next should start the new bill at its top, not where the last one was scrolled.
  modalShell.scrollTop = 0;

  const url = new URL(window.location);
  url.searchParams.set("bill", bill.bill_id);
  window.history.replaceState({}, "", url);

  if (bill.calculator) {
    renderCalculator(bill, modalContent.querySelector("#calculator-mount"));
  }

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

  trackEvent("bill_opened", { bill_id: bill.bill_id, category: bill.category, source: fromNav ? "nav" : source });
}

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
  return `
    <header class="modal-header">
      <div class="modal-meta">
        <span class="bill-id">${escapeHtml(bill.displayId)}</span>
        ${statusBadge(bill)}
        <span class="category-pill">${escapeHtml(categoryLabel(bill.category))}</span>
      </div>
      <h2 id="modal-title">${escapeHtml(bill.headline)}</h2>
      ${soWhat(bill)}
      ${sourceBar(bill)}
    </header>
    ${recordNotices(bill)}
    <div class="detail-grid">
      ${pendingWithoutText
        ? detailSection("What it does", "Summary pending. FiscalLens couldn't write a plain-English summary for this bill yet and will try again at its next update. Until then, the official bill page has the full text.", "", "wide")
        : detailSection("What it does", bill.what_it_does || "No summary is available for this bill yet.", summaryProvenance(bill), "wide")}
      ${pendingWithoutText ? "" : `<div class="support-critics">
        ${detailSection("Possible arguments for", bill.supporters_argue || "Not available.")}
        ${detailSection("Possible concerns", bill.critics_argue || "Not available.")}
        <p class="ai-note">Both lists are written by AI to show the kinds of arguments a bill like this tends to draw. They are not statements made by identified people or groups.</p>
      </div>`}
    </div>
    ${bill.calculator ? '<section class="detail-grid calculator-block" aria-labelledby="calculator-heading"><h3 id="calculator-heading">Interactive calculator</h3><div id="calculator-mount"></div></section>' : ""}
    ${recordSection(bill)}
    <nav class="bill-nav" aria-label="Browse bills">
      <button id="previous-bill" type="button">← Previous bill</button>
      <button id="next-bill" type="button">Next bill →</button>
    </nav>`;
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
  return `<p class="so-what so-what--unchecked"><strong>Who gains, who pays and how much:</strong> Not checked yet. FiscalLens states these only for bills it has checked against the bill text. The official bill page has the full text and any fiscal impact statement.</p>`;
}

/** Where to verify, and how fresh the data is: in every bill view. */
function sourceBar(bill) {
  return `<div class="source-bar">
      <a class="source-link" href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer" data-source-kind="bill_page">Official bill page<span class="sr-only"> on arkleg.state.ar.us, opens in a new tab</span><span aria-hidden="true">↗</span></a>
      <button class="copy-link" type="button" data-copy-link>
        <svg class="icon" viewBox="0 0 20 20" width="15" height="15" aria-hidden="true" focusable="false"><path d="M8.5 11.5a3 3 0 0 0 4.24 0l2.83-2.83a3 3 0 0 0-4.24-4.24l-.7.7M11.5 8.5a3 3 0 0 0-4.24 0l-2.83 2.83a3 3 0 0 0 4.24 4.24l.7-.7"/></svg>
        <span class="copy-link-label">Copy link</span>
      </button>
      <span class="sr-only" role="status" data-copy-status></span>
      <p class="freshness">${escapeHtml(billFreshnessText())}</p>
    </div>`;
}

function billFreshnessText() {
  const checked = checkedAt();
  if (!checked) return "When this data was last checked isn't recorded yet.";
  const parts = [`Data checked ${formatArkansasTime(checked)}`];
  if (isDataStale()) parts.push("may be out of date");
  if (dataSource?.kind === "fallback") parts.push("saved copy on this device");
  return parts.join(" · ");
}

function recordNotices(bill) {
  const notes = [];
  if (bill.stale_since && !Number.isNaN(Date.parse(bill.stale_since))) {
    notes.push(`FiscalLens couldn't refresh this bill's record at its recent checks (since ${formatArkansasTime(new Date(bill.stale_since))}). Details may be out of date, so check the official bill page.`);
  }
  if (bill.summaryPending && bill.what_it_does) {
    notes.push("This bill changed after its summary was written. An updated summary is pending, so check the official bill page for what changed.");
  }
  if (bill.sameTitleAs?.length) {
    const others = bill.sameTitleAs.map(formatBillId).join(" and ");
    notes.push(`${bill.displayId} has the same official title as ${others}. FiscalLens hasn't checked how their texts differ, and neither replaces the other unless the legislature says so. Compare their official pages.`);
  }
  return notes.map((text) => `<p class="record-notice">${escapeHtml(text)}</p>`).join("");
}

/** Legal title, sponsors, status and dates: the official record, after the explanation. */
function recordSection(bill) {
  const sponsorsList = Array.isArray(bill.sponsors) && bill.sponsors.length > 0
    ? bill.sponsors.map(escapeHtml).join(", ")
    : "None listed";
  const status = isUnconfirmed(bill.status)
    ? `Not confirmed. LegiScan reported ${bill.status_raw && bill.status_raw !== "missing" ? `an unfamiliar status code (${escapeHtml(bill.status_raw)})` : "no status"}, so check the official bill page.`
    : escapeHtml(statusLabel(bill.status));
  return `
    <section class="record" aria-labelledby="record-heading">
      <h3 id="record-heading">Official record</h3>
      <dl class="record-list">
        <div><dt>Official title</dt><dd class="modal-legal-title">${escapeHtml(bill.title)}</dd></div>
        <div><dt>Sponsors</dt><dd>${sponsorsList}</dd></div>
        <div><dt>Status</dt><dd>${status}</dd></div>
        <div><dt>Last action</dt><dd>${escapeHtml(formatDate(bill.last_action_date))}</dd></div>
      </dl>
      <p class="state-alerts"><strong>Want an email when ${billRef(bill.displayId)} moves?</strong>
        The Arkansas Legislature's own site can send one. It's a separate site with its own free account, and FiscalLens never sees your email address.
        <a href="${STATE_TRACKING_URL}" target="_blank" rel="noopener noreferrer">Set up tracking for ${billRef(bill.displayId)} on arkleg.state.ar.us${NEW_TAB_MARK}</a></p>
      ${reportMarkup(bill)}
    </section>`;
}

function detailSection(title, text, note = "", modifier = "") {
  return `<section class="detail-section${modifier ? ` detail-section--${modifier}` : ""}"><h3>${escapeHtml(title)}</h3><p>${escapeHtml(text)}</p>${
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
function summaryProvenance(bill) {
  if (bill.summary_basis === "bill_text") {
    return "Written by AI from the bill's full text and not reviewed by a person. Check the official bill page before relying on it.";
  }
  return "Written by AI from the bill's title and short official description only, not the full bill text, so it may miss or misstate details. Check the official bill page before relying on it.";
}

/**
 * Only https links to the legislature (or LegiScan) are ever rendered. Anything else
 * in the data (a `javascript:` URL, a typo, another site) is replaced with the bill's
 * arkleg.state.ar.us page, built from its number.
 */
const OFFICIAL_LINK_HOSTS = new Set(["arkleg.state.ar.us", "www.arkleg.state.ar.us", "legiscan.com"]);

function safeOfficialUrl(bill) {
  try {
    const url = new URL(String(bill.official_url ?? ""));
    if (url.protocol === "https:" && OFFICIAL_LINK_HOSTS.has(url.hostname)) return url.href;
  } catch {
    // Not a parseable URL; fall through to the constructed link.
  }
  return officialBillUrl(bill.bill_id);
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

function closeModal({ keepDeepLink = false } = {}) {
  if (modal.open) {
    flushCalculatorUse();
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
  if (!keepDeepLink) {
    const url = new URL(window.location);
    url.searchParams.delete("bill");
    window.history.replaceState({}, "", url);
  }

  const savedScroll = scrollBeforeModal;
  const lastBillId = currentModalBillId;
  scrollBeforeModal = null;
  currentModalBillId = null;

  // <dialog> restores focus to the opening card, which can scroll the page. Wait a
  // frame, focus the card of the bill the user last viewed (it may have changed via
  // Previous/Next) without scrolling, then put the feed back where it was.
  requestAnimationFrame(() => {
    if (modal.open) return; // a bill was reopened within the same frame; don't steal its focus
    const card = grid.querySelector(`.bill-card[data-bill-id="${CSS.escape(lastBillId || "")}"]`);
    card?.focus({ preventScroll: true });
    // Jump (don't smooth-scroll) back: html has `scroll-behavior: smooth`.
    const root = document.documentElement;
    root.style.scrollBehavior = "auto";
    window.scrollTo(0, savedScroll);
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

/* Actions inside the bill view, delegated once to the content wrapper ---- */
modalContent.addEventListener("click", (event) => {
  const bill = bills.find((item) => item.bill_id === currentModalBillId);
  if (!bill) return;

  if (event.target.closest("[data-copy-link]")) {
    copyBillLink(event.target.closest("[data-copy-link]"), bill);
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
    trackEvent("feedback_sent", { bill_id: bill.bill_id, kind: reportKindChosen(), method: "github" });
    return;
  }
  const copyReport = event.target.closest(".report-copy");
  if (copyReport) {
    const text = modalContent.querySelector(".report-text")?.textContent || "";
    copyText(text).then((copied) => {
      flashButton(copyReport, copied ? "Report copied" : "Couldn't copy: select the text and copy it");
      if (copied) trackEvent("feedback_sent", { bill_id: bill.bill_id, kind: reportKindChosen(), method: "copy" });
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
  const copied = await copyText(shareUrlFor(bill));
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
        <p class="report-warning">Reports are posted publicly on GitHub, where anyone can read them. Don't include your name, address, wage or other personal details.</p>
        <button type="submit" class="report-preview-button">Preview report</button>
        <div class="report-preview" hidden>
          <p class="report-preview-label" tabindex="-1">This is exactly what will be posted:</p>
          <pre class="report-text"></pre>
          <div class="report-actions">
            <a class="report-post" href="${REPORT_ISSUE_URL}" target="_blank" rel="noopener noreferrer">Post on GitHub<span class="sr-only">, opens in a new tab</span><span aria-hidden="true">↗</span></a>
            <button type="button" class="report-copy">Copy report</button>
          </div>
          <p class="report-note">Posting needs a free GitHub account. FiscalLens doesn't have another way to receive reports yet.</p>
        </div>
      </form>
    </details>`;
}

function reportKindChosen() {
  return modalContent.querySelector(".report-form input[name='report-kind']:checked")?.value || "other";
}

/** Builds the report text and the prefilled GitHub issue address. Pure: tests call it directly. */
function buildReport(bill, kindId, details) {
  const kind = REPORT_KINDS.find((item) => item.id === kindId) || REPORT_KINDS[REPORT_KINDS.length - 1];
  const title = `${formatBillId(bill.bill_id)}: problem with ${kind.label.toLowerCase().replace(/^the /, "the ")}`;
  const body = [
    `Bill: ${formatBillId(bill.bill_id)} (2027 regular session)`,
    `Part of the page: ${kind.label}`,
    `FiscalLens page: ${shareUrlFor(bill)}`,
    `Official page: ${safeOfficialUrl(bill)}`,
    `Data checked: ${dataMeta?.last_checked || "not recorded"}`,
    "Bill text version: not recorded by FiscalLens yet",
    "",
    "What should it say instead?",
    String(details || "").trim().slice(0, 600) || "(not given)",
  ].join("\n");
  const url = `${REPORT_ISSUE_URL}?${new URLSearchParams({ title, body })}`;
  return { title, body, url };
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
  if (event.key !== "Escape") return;
  if (searchInput.value) {
    event.stopPropagation();
    setQuery("");
  } else if (searchExpander?.expanded) {
    event.stopPropagation();
    searchExpander.collapse();
  }
});
statusFilter.addEventListener("change", () => renderBills());
sortFilter.addEventListener("change", () => renderBills());
calculatorFilter.addEventListener("change", () => renderBills());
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
 * The Sunday Brief has not launched. The panel says so up front and does not
 * collect email addresses (it used to show a form that only revealed "Coming soon"
 * after someone typed their address in). It points to the state's own bill
 * tracking emails instead. When a real signup exists, it goes here.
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
    provision:
      "Section 2 would raise Arkansas's minimum wage from $11.00 to $15.00 per hour, starting January 1, 2028 (amending Ark. Code § 11-4-210(a)).",
    // The bill view's "so what" lines. Keep them to what Section 2 itself says.
    gains: "Workers paid less than $15.00 an hour in jobs covered by Arkansas's minimum wage law.",
    pays: "Their employers, through the higher wages plus 7.65% payroll tax on each raise.",
    sourceUrl: "https://arkleg.state.ar.us/Bills/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FHB1008.pdf",
    // Review record. Not shown to visitors. Never claim a human checked something
    // unless one did. Update this line when a person confirms the figures.
    review: "2026-12-15: figures and dates checked against the official PDF by an AI assistant; awaiting human confirmation.",
  },
};

/** Employer share of payroll tax on wages: 6.2% Social Security + 1.45% Medicare. */
const EMPLOYER_PAYROLL_TAX_RATE = 0.0765;
const WEEKS_PER_YEAR = 52;

/**
 * Change in gross pay (before taxes) if the hourly minimum rises to `newMinimum`.
 *   weekly  = max(0, newMinimum - wage) x hours    (no change if you already earn more)
 *   annual  = weekly x 52
 *   monthly = annual / 12                          (an average month, not 4 weeks)
 *   employerPayrollTax = annual x 7.65%            (the employer's added cost on the raise)
 * Inputs are clamped (wage 0-1000, hours 0-80) so a typo can't produce absurd numbers.
 * Pure function: no DOM, so tests can call it directly.
 */
function minimumWageImpact(wage, hours, newMinimum) {
  const safeWage = clamp(wage, 0, 1000);
  const safeHours = clamp(hours, 0, 80);
  const weekly = Math.max(0, newMinimum - safeWage) * safeHours;
  const annual = weekly * WEEKS_PER_YEAR;
  return {
    weekly,
    monthly: annual / 12,
    annual,
    employerPayrollTax: annual * EMPLOYER_PAYROLL_TAX_RATE,
  };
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

/** Parses user-typed money/number text ("$75,000.50", " 40 "). Returns null if incomplete. */
function parseAmount(raw) {
  const cleaned = String(raw ?? "").replace(/[$,\s]/g, "");
  if (cleaned === "" || cleaned === "." || !/^\d*\.?\d*$/.test(cleaned)) return null;
  const value = Number(cleaned);
  return Number.isFinite(value) ? value : null;
}

/**
 * True for text that can never become a valid amount by typing more ("12.5o", "1.2.3",
 * "-5"). Blank text and a lone "." are only unfinished, so they are not flagged.
 */
function isInvalidAmount(raw) {
  const cleaned = String(raw ?? "").replace(/[$,\s]/g, "");
  return cleaned !== "" && cleaned !== "." && parseAmount(raw) === null;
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
  const WAGE_RANGE = { min: calc.currentMinimum, max: 20 };
  const HOURS_RANGE = { min: 10, max: 40 };
  const sliderValue = (raw, range, fallback) => clamp(parseAmount(raw) ?? fallback, range.min, range.max);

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
          <input id="current-wage-range" type="range" min="${WAGE_RANGE.min}" max="${WAGE_RANGE.max}" step="0.25"
            value="${sliderValue(state.wage, WAGE_RANGE, WAGE_RANGE.min)}" aria-label="Current hourly wage slider">
        </div>
        <p class="calc-error" id="current-wage-error" hidden></p>
      </div>
      <div class="calc-field calc-field--pair">
        <label for="hours-worked">Hours worked per week</label>
        <div class="calc-control">
          <div class="calc-affix calc-affix--plain">
            <input id="hours-worked" type="text" inputmode="numeric" autocomplete="off" enterkeyhint="done"
              aria-describedby="hours-worked-error" value="${escapeAttribute(state.hours)}">
          </div>
          <input id="hours-worked-range" type="range" min="${HOURS_RANGE.min}" max="${HOURS_RANGE.max}" step="1"
            value="${sliderValue(state.hours, HOURS_RANGE, HOURS_RANGE.max)}" aria-label="Hours worked per week slider">
        </div>
        <p class="calc-error" id="hours-worked-error" hidden></p>
      </div>
      <div class="calc-output" aria-live="polite">
        <div class="output-box">Weekly change<strong id="weekly-change">${EMPTY_RESULT}</strong></div>
        <div class="output-box">Monthly change<strong id="monthly-change">${EMPTY_RESULT}</strong></div>
        <div class="output-box">Annual change<strong id="annual-change">${EMPTY_RESULT}</strong></div>
      </div>
      <div class="output-box">Employer's added payroll tax per year (Social Security + Medicare, 7.65%)<strong id="payroll-impact">${EMPTY_RESULT}</strong></div>
      <p class="calc-note" id="wage-note" hidden></p>
      <div class="calc-tools">
        <button type="button" class="calc-reset">Reset to ${money(Number(defaults.wage))} an hour, ${escapeHtml(defaults.hours)} hours</button>
      </div>
      <p class="disclaimer">Educational estimate, not an official fiscal projection. It shows the change in gross pay (before taxes) if your hourly pay rose to ${money(FLOOR)} and you kept working the same hours, starting ${escapeHtml(calc.effectiveDate)}, if ${billRef(bill.displayId)} becomes law as written in ${escapeHtml(calc.textVersion)}. It does not account for jobs that are exempt from the state minimum wage, tipped wages, overtime, or any change in hours or employment.</p>
    </section>`;

  const wageText = mountElement.querySelector("#current-wage");
  const wageRange = mountElement.querySelector("#current-wage-range");
  const hoursText = mountElement.querySelector("#hours-worked");
  const hoursRange = mountElement.querySelector("#hours-worked-range");
  const note = mountElement.querySelector("#wage-note");
  const out = (id, text) => { mountElement.querySelector(`#${id}`).textContent = text; };

  /**
   * Marks a field that holds text which can't be a number, and says how to fix it.
   * The message is cleared when the field is fine, because aria-describedby still
   * reads text from a hidden element.
   */
  const checkField = (input, message) => {
    const invalid = isInvalidAmount(input.value);
    const error = mountElement.querySelector(`#${input.id}-error`);
    input.setAttribute("aria-invalid", String(invalid));
    error.hidden = !invalid;
    error.textContent = invalid ? message : "";
    return invalid;
  };

  const update = () => {
    const wageInvalid = checkField(wageText, "Enter the wage as a number, like 12.50.");
    const hoursInvalid = checkField(hoursText, "Enter the hours as a number, like 40.");
    const wage = parseAmount(wageText.value);
    const hours = parseAmount(hoursText.value);

    if (wage === null || hours === null) {
      ["weekly-change", "monthly-change", "annual-change", "payroll-impact"].forEach((id) => out(id, EMPTY_RESULT));
      note.hidden = false;
      note.textContent = wageInvalid || hoursInvalid
        ? "Fix the marked field to see an estimate."
        : "Enter your hourly wage and weekly hours to see an estimate.";
      return;
    }

    const result = minimumWageImpact(wage, hours, FLOOR);
    out("weekly-change", money(result.weekly));
    out("monthly-change", money(result.monthly));
    out("annual-change", money(result.annual));
    out("payroll-impact", money(result.employerPayrollTax));

    // Explain results that could otherwise look like a broken calculator or a
    // promise the bill doesn't make.
    const messages = [];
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
  const bindPair = (textInput, rangeInput, key, formatOnBlur) => {
    textInput.addEventListener("input", () => {
      state[key] = textInput.value;
      const value = parseAmount(textInput.value);
      if (value !== null) rangeInput.value = String(clamp(value, Number(rangeInput.min), Number(rangeInput.max)));
      update();
      noteCalculatorUse(bill, key);
    });
    // Slider -> text field: safe, because focus is on the slider, not the text.
    rangeInput.addEventListener("input", () => {
      textInput.value = formatOnBlur(Number(rangeInput.value));
      state[key] = textInput.value;
      update();
      noteCalculatorUse(bill, key);
    });
    // Tidy formatting only once the user is done, and only for valid values.
    textInput.addEventListener("blur", () => {
      const value = parseAmount(textInput.value);
      if (value === null) return; // leave empty/incomplete text alone
      textInput.value = formatOnBlur(value);
      state[key] = textInput.value;
    });
  };

  bindPair(wageText, wageRange, "wage", (value) => value.toFixed(2));
  bindPair(hoursText, hoursRange, "hours", (value) => String(Math.round(value * 100) / 100));

  mountElement.querySelector(".calc-reset").addEventListener("click", () => {
    Object.assign(state, defaults);
    wageText.value = defaults.wage;
    hoursText.value = defaults.hours;
    wageRange.value = String(sliderValue(defaults.wage, WAGE_RANGE, WAGE_RANGE.min));
    hoursRange.value = String(sliderValue(defaults.hours, HOURS_RANGE, HOURS_RANGE.max));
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
  const requested = requestedBillParam();
  if (requested) {
    pendingDeepLink = requested;
    showBillSkeleton(requested);
  }
  loadBills({ preferCache: true });
})();
