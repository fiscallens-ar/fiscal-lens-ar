const categories = ["All", "Taxes & Economy", "Education", "Healthcare", "Tech & Energy", "Business & Law"];

/* ------------------------------------------------------------------ *
 * State
 * ------------------------------------------------------------------ */
let bills = [];
let visibleBills = [];
let activeCategory = "All";

/** Page scroll position saved when the bill modal opens, restored on close. */
let scrollBeforeModal = null;
/** Bill currently shown in the modal (used to return focus to its card). */
let currentModalBillId = null;

/**
 * Calculator inputs live here, not in the DOM, so they survive the modal being
 * rebuilt (Previous/Next, closing and reopening a bill). We store the raw strings
 * the user typed so we never rewrite their text while they are editing.
 */
const calculatorState = {
  min_wage: { wage: "11.00", hours: "40" },
};

/* ------------------------------------------------------------------ *
 * DOM references
 * ------------------------------------------------------------------ */
const grid = document.querySelector("#bill-grid");
const searchInput = document.querySelector("#search");
const statusFilter = document.querySelector("#status-filter");
const sortFilter = document.querySelector("#sort-filter");
const calculatorFilter = document.querySelector("#calculator-filter");
const clearSearch = document.querySelector("#clear-search");
const categoryFilters = document.querySelector("#category-filters");
const resultsCount = document.querySelector("#results-count");
const emptyState = document.querySelector("#empty-state");
const modal = document.querySelector("#bill-modal");
const modalContent = document.querySelector("#modal-content");
const modalShell = modal.querySelector(".modal-shell");

const controlBar = document.querySelector(".control-bar");
const filterToggle = document.querySelector("#filter-toggle");
const filterCount = document.querySelector("#filter-count");
const filterPanel = document.querySelector("#filter-panel");
const filterReset = document.querySelector("#filter-reset");
const filterDone = document.querySelector("#filter-done");
const filterScrim = document.querySelector("#filter-scrim");
const mobileQuery = window.matchMedia("(max-width: 768px)");

/* ------------------------------------------------------------------ *
 * Data loading
 * ------------------------------------------------------------------ */
async function loadBills() {
  try {
    const response = await fetch("./data/bills.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`Unable to load bills (${response.status})`);
    const data = await response.json();

    // Pre-compute display fields once instead of on every render.
    // `calculator` comes only from VERIFIED_CALCULATORS (never from the data file's
    // calculator_id); see the Calculators section for why.
    bills = data.map((bill) => ({
      ...bill,
      displayId: formatBillId(bill.bill_id),
      headline: getPlainHeadline(bill),
      calculator: VERIFIED_CALCULATORS[bill.bill_id] ?? null,
    }));

    buildFilters();
    renderBills();

    const requestedBill = new URLSearchParams(window.location.search).get("bill");
    if (requestedBill) {
      const match = bills.find((b) => b.bill_id.toLowerCase() === requestedBill.toLowerCase());
      if (match) openBill(match);
    }
  } catch (error) {
    grid.innerHTML = "";
    emptyState.hidden = false;
    emptyState.querySelector("h2").textContent = "Bills could not be loaded";
    emptyState.querySelector("p").textContent = error.message;
  }
}

/** "HB1004" -> "HB 1004" */
function formatBillId(billId) {
  return String(billId ?? "").replace(/^([A-Za-z]+)\s*(\d+)$/, "$1 $2");
}

/**
 * Plain-English card headline.
 * Uses an explicit `plain_title` if the data pipeline ever provides one; otherwise
 * derives it from the first sentence of the `what_it_does` summary, dropping the
 * "This bill ..." lead-in so it reads like a headline ("Creates a sales tax exemption...").
 * Very short first sentences ("This bill creates the Step Up Act.") get the second
 * sentence appended so the headline actually says what the bill does.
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

/* ------------------------------------------------------------------ *
 * Filters
 * ------------------------------------------------------------------ */
function buildFilters() {
  categoryFilters.innerHTML = "";
  categories.forEach((category) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pill";
    button.dataset.category = category;
    button.textContent = category;
    button.addEventListener("click", () => {
      activeCategory = category;
      syncCategoryPills();
      renderBills();
    });
    categoryFilters.appendChild(button);
  });
  syncCategoryPills();

  const statuses = [...new Set(bills.map((bill) => bill.status).filter(Boolean))].sort();
  statusFilter.innerHTML = '<option value="All">All statuses</option>';
  statuses.forEach((status) => {
    const option = document.createElement("option");
    option.value = status;
    option.textContent = status;
    statusFilter.appendChild(option);
  });
}

function syncCategoryPills() {
  categoryFilters.querySelectorAll(".pill").forEach((pill) => {
    const isActive = pill.dataset.category === activeCategory;
    pill.classList.toggle("active", isActive);
    pill.setAttribute("aria-pressed", String(isActive));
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

function setFilterDrawer(open, { returnFocus = true } = {}) {
  const shouldOpen = open && mobileQuery.matches;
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

/* ------------------------------------------------------------------ *
 * Bill list
 * ------------------------------------------------------------------ */
function renderBills() {
  const query = searchInput.value.trim().toLowerCase();
  const status = statusFilter.value;
  const calculator = calculatorFilter.value;

  visibleBills = bills.filter((bill) => {
    const matchesCategory = activeCategory === "All" || bill.category === activeCategory;
    const matchesStatus = status === "All" || bill.status === status;
    const matchesCalculator = calculator === "All" || Boolean(bill.calculator);
    const sponsorsText = Array.isArray(bill.sponsors) ? bill.sponsors.join(" ") : "";
    // displayId lets "HB 1004" (with a space) match as well as "HB1004".
    const haystack = `${bill.bill_id} ${bill.displayId} ${bill.title} ${bill.what_it_does} ${sponsorsText}`.toLowerCase();
    return matchesCategory && matchesStatus && matchesCalculator && haystack.includes(query);
  });

  visibleBills.sort((a, b) => sortFilter.value === "bill"
    ? a.bill_id.localeCompare(b.bill_id, undefined, { numeric: true })
    : (b.last_action_date || "").localeCompare(a.last_action_date || ""));

  grid.innerHTML = "";
  emptyState.hidden = visibleBills.length !== 0;
  resultsCount.textContent = `${visibleBills.length} ${visibleBills.length === 1 ? "bill" : "bills"} found`;

  const fragment = document.createDocumentFragment();
  visibleBills.forEach((bill) => fragment.appendChild(createBillCard(bill)));
  grid.appendChild(fragment);

  updateFilterSummary();
}

function formatDate(isoDate) {
  if (!isoDate) return "Pending";
  const parsed = new Date(`${isoDate}T12:00:00`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" }).format(parsed);
}

const NO_FISCAL_NOTE = "No fiscal note filed";
/** Clicks on these inside a card do their own thing and must not open the modal. */
const CARD_INNER_INTERACTIVE = "a, button, input, select, textarea, label, [data-card-ignore]";

/**
 * Builds one bill card. The whole card is the tap target (role="button"), but it is
 * a plain <article>, not a <button>, so users can still drag to select text.
 */
function createBillCard(bill) {
  const card = document.createElement("article");
  card.className = "bill-card";
  card.dataset.billId = bill.bill_id;
  card.tabIndex = 0;
  card.setAttribute("role", "button");
  card.setAttribute("aria-label", `${bill.displayId}, ${bill.status}: ${bill.headline}. Open bill details.`);

  // No fiscal line on cards: `fiscal_note` is AI-written without any fiscal data, so
  // it is only shown (with a caveat) in the detail view. See fiscalSection().
  card.innerHTML = `
    <div class="card-top">
      <span class="bill-id">${escapeHtml(bill.displayId)}</span>
      <span class="status-badge">${escapeHtml(bill.status)}</span>
      <time class="card-date" datetime="${escapeAttribute(bill.last_action_date || "")}">${escapeHtml(formatDate(bill.last_action_date))}</time>
    </div>
    <h3 class="card-headline">${escapeHtml(bill.headline)}</h3>
    <p class="legal-title">${escapeHtml(bill.title)}</p>
    <div class="card-footer">
      <span class="category-pill">${escapeHtml(bill.category)}</span>
      ${bill.calculator ? '<span class="calc-chip">Calculator</span>' : ""}
      <span class="card-cta" aria-hidden="true">Details <span class="card-arrow">→</span></span>
    </div>`;

  card.addEventListener("click", (event) => {
    // Inner controls (tags, share buttons, links added later) handle themselves.
    const inner = event.target.closest(CARD_INNER_INTERACTIVE);
    if (inner && card.contains(inner)) return;
    // The user dragged to highlight text: let them copy it instead of opening the modal.
    if (hasTextSelectionIn(card)) return;
    openBill(bill);
  });

  card.addEventListener("keydown", (event) => {
    if (event.target !== card) return; // key presses on nested controls are theirs
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault(); // stop Space from scrolling the page
      openBill(bill);
    }
  });

  return card;
}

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
 * ------------------------------------------------------------------ */
function openBill(bill, { fromNav = null } = {}) {
  const sponsorsList = Array.isArray(bill.sponsors) && bill.sponsors.length > 0
    ? bill.sponsors.map(escapeHtml).join(", ")
    : "None listed";

  modalContent.className = "modal-content";
  modalContent.innerHTML = `
    <header class="modal-header">
      <div class="modal-meta">
        <span class="bill-id">${escapeHtml(bill.displayId)}</span>
        <span class="status-badge">${escapeHtml(bill.status)}</span>
        <span class="category-pill">${escapeHtml(bill.category)}</span>
      </div>
      <h2 id="modal-title">${escapeHtml(bill.headline)}</h2>
      <p class="modal-legal-title"><span>Official title</span>${escapeHtml(bill.title)}</p>
    </header>
    <div class="detail-grid">
      ${detailSection("What it does", bill.what_it_does || "No summary is available for this bill yet.", summaryProvenance(bill))}
      ${fiscalSection(bill)}
      <div class="support-critics">
        ${detailSection("Possible arguments for", bill.supporters_argue || "Not available.")}
        ${detailSection("Possible concerns", bill.critics_argue || "Not available.")}
        <p class="ai-note">Both lists are written by AI to show the kinds of arguments a bill like this tends to draw. They are not statements made by identified people or groups.</p>
      </div>
    </div>
    <div class="detail-footer">
      <p><strong>Sponsors:</strong> ${sponsorsList}</p>
      <a href="${escapeAttribute(safeOfficialUrl(bill))}" target="_blank" rel="noopener noreferrer">Official bill page ↗</a>
    </div>
    ${bill.calculator ? '<section class="detail-grid"><h3>Interactive Calculator</h3><div id="calculator-mount"></div></section>' : ""}
    <nav class="bill-nav" aria-label="Browse bills">
      <button id="previous-bill" type="button">← Previous bill</button>
      <button id="next-bill" type="button">Next bill →</button>
    </nav>`;

  if (!modal.open) {
    // Remember where the feed was so closing the modal puts the user back exactly there.
    scrollBeforeModal = window.scrollY;
    modal.showModal();
  }
  document.body.style.overflow = "hidden";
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
}

function detailSection(title, text, note = "") {
  return `<section class="detail-section"><h3>${escapeHtml(title)}</h3><p>${escapeHtml(text)}</p>${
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
 * The AI produced `fiscal_note` without ever being given fiscal data, so the
 * default "No fiscal note filed" is not a checked fact. Say what we actually know.
 */
function fiscalSection(bill) {
  const note = String(bill.fiscal_note || "").trim();
  if (!note || note === NO_FISCAL_NOTE) {
    return detailSection(
      "Fiscal impact",
      "Not checked yet. FiscalLens does not yet look up official fiscal impact statements. If one has been filed, it is listed on the official bill page."
    );
  }
  return detailSection("Fiscal impact", note, "Extracted by AI. Confirm it on the official bill page.");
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
  const id = String(bill.bill_id ?? "").toLowerCase();
  const chamber = id.startsWith("s") ? "Senate" : "House";
  return `https://arkleg.state.ar.us/Bills/Detail?id=${encodeURIComponent(id)}&chamber=${chamber}&ddBienniumSession=2027%2F2027R`;
}

function closeModal() {
  if (modal.open) modal.close(); // re-enters via the "close" event; the guard below makes that a no-op
  if (scrollBeforeModal === null) return;

  document.body.style.overflow = "";
  const url = new URL(window.location);
  url.searchParams.delete("bill");
  window.history.replaceState({}, "", url);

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

document.querySelector("#modal-close").addEventListener("click", closeModal);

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

/* ------------------------------------------------------------------ *
 * Search + global keyboard shortcuts
 * ------------------------------------------------------------------ */
searchInput.addEventListener("input", () => {
  clearSearch.classList.toggle("visible", searchInput.value.length > 0);
  renderBills();
});
statusFilter.addEventListener("change", renderBills);
sortFilter.addEventListener("change", renderBills);
calculatorFilter.addEventListener("change", renderBills);
clearSearch.addEventListener("click", () => {
  searchInput.value = "";
  clearSearch.classList.remove("visible");
  searchInput.focus();
  renderBills();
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
    else if (isNewsletterOpen()) {
      setNewsletterOpen(false);
      newsletterTrigger.focus();
    }
  }
});

/* ------------------------------------------------------------------ *
 * Theme
 * ------------------------------------------------------------------ */
const savedTheme = localStorage.getItem("fiscalscan-theme");
if (savedTheme === "dark") document.body.dataset.theme = "dark";
const themeToggle = document.querySelector("#theme-toggle");
function updateThemeButton() {
  const isDark = document.body.dataset.theme === "dark";
  themeToggle.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
  themeToggle.innerHTML = isDark ? '<span aria-hidden="true">☾</span>' : '<span aria-hidden="true">☀</span>';
}
updateThemeButton();
themeToggle.addEventListener("click", () => {
  const isDark = document.body.dataset.theme === "dark";
  if (isDark) delete document.body.dataset.theme;
  else document.body.dataset.theme = "dark";
  localStorage.setItem("fiscalscan-theme", isDark ? "light" : "dark");
  updateThemeButton();
});

/* ------------------------------------------------------------------ *
 * Newsletter
 *
 * The Sunday Brief has not launched. The panel says so up front and does not
 * collect email addresses (it used to show a form that only revealed "Coming soon"
 * after someone typed their address in). When a real signup exists, it goes here.
 * ------------------------------------------------------------------ */
const newsletterTrigger = document.querySelector("#newsletter-trigger");
const newsletter = document.querySelector("#newsletter");

function setNewsletterOpen(open) {
  newsletter.hidden = !open;
  newsletter.classList.toggle("open", open);
  newsletterTrigger.setAttribute("aria-expanded", String(open));
}

function isNewsletterOpen() {
  return newsletter.classList.contains("open");
}

newsletterTrigger.addEventListener("click", () => setNewsletterOpen(!isNewsletterOpen()));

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

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function renderCalculator(bill, mountElement) {
  if (!mountElement) return;
  if (bill.calculator.type === "min_wage") renderMinWageCalculator(bill, mountElement);
}

function renderMinWageCalculator(bill, mountElement) {
  const calc = bill.calculator;
  const state = calculatorState.min_wage;
  const FLOOR = calc.newMinimum;
  const WAGE_RANGE = { min: calc.currentMinimum, max: 20 };
  const HOURS_RANGE = { min: 10, max: 40 };
  const sliderValue = (raw, range, fallback) => clamp(parseAmount(raw) ?? fallback, range.min, range.max);

  mountElement.innerHTML = `
    <section class="calculator">
      <h3>Minimum Wage Impact Estimator</h3>
      <p class="calc-basis">
        <strong>What ${escapeHtml(bill.displayId)} would change:</strong> ${escapeHtml(calc.provision)}
        <a href="${escapeAttribute(calc.sourceUrl)}" target="_blank" rel="noopener noreferrer">Read the bill text ↗</a>
      </p>
      <div class="calc-field calc-field--pair">
        <label for="current-wage">Current hourly wage</label>
        <div class="calc-control">
          <div class="calc-affix">
            <span aria-hidden="true">$</span>
            <input id="current-wage" type="text" inputmode="decimal" autocomplete="off" enterkeyhint="done"
              value="${escapeAttribute(state.wage)}">
          </div>
          <input id="current-wage-range" type="range" min="${WAGE_RANGE.min}" max="${WAGE_RANGE.max}" step="0.25"
            value="${sliderValue(state.wage, WAGE_RANGE, WAGE_RANGE.min)}" aria-label="Current hourly wage slider">
        </div>
      </div>
      <div class="calc-field calc-field--pair">
        <label for="hours-worked">Hours worked per week</label>
        <div class="calc-control">
          <div class="calc-affix calc-affix--plain">
            <input id="hours-worked" type="text" inputmode="numeric" autocomplete="off" enterkeyhint="done"
              value="${escapeAttribute(state.hours)}">
          </div>
          <input id="hours-worked-range" type="range" min="${HOURS_RANGE.min}" max="${HOURS_RANGE.max}" step="1"
            value="${sliderValue(state.hours, HOURS_RANGE, HOURS_RANGE.max)}" aria-label="Hours worked per week slider">
        </div>
      </div>
      <div class="calc-output" aria-live="polite">
        <div class="output-box">Weekly change<strong id="weekly-change">${EMPTY_RESULT}</strong></div>
        <div class="output-box">Monthly change<strong id="monthly-change">${EMPTY_RESULT}</strong></div>
        <div class="output-box">Annual change<strong id="annual-change">${EMPTY_RESULT}</strong></div>
      </div>
      <div class="output-box">Employer's added payroll tax per year (Social Security + Medicare, 7.65%)<strong id="payroll-impact">${EMPTY_RESULT}</strong></div>
      <p class="calc-note" id="wage-note" hidden></p>
      <p class="disclaimer">Educational estimate, not an official fiscal projection. It shows the change in gross pay (before taxes) if your hourly pay rose to ${money(FLOOR)} and you kept working the same hours, starting ${escapeHtml(calc.effectiveDate)}, if ${escapeHtml(bill.displayId)} becomes law as written in ${escapeHtml(calc.textVersion)}. It does not account for jobs that are exempt from the state minimum wage, tipped wages, overtime, or any change in hours or employment.</p>
    </section>`;

  const wageText = mountElement.querySelector("#current-wage");
  const wageRange = mountElement.querySelector("#current-wage-range");
  const hoursText = mountElement.querySelector("#hours-worked");
  const hoursRange = mountElement.querySelector("#hours-worked-range");
  const note = mountElement.querySelector("#wage-note");
  const out = (id, text) => { mountElement.querySelector(`#${id}`).textContent = text; };

  const update = () => {
    const wage = parseAmount(wageText.value);
    const hours = parseAmount(hoursText.value);

    if (wage === null || hours === null) {
      ["weekly-change", "monthly-change", "annual-change", "payroll-impact"].forEach((id) => out(id, EMPTY_RESULT));
      note.hidden = false;
      note.textContent = "Enter your hourly wage and weekly hours to see an estimate.";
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
    });
    // Slider -> text field: safe, because focus is on the slider, not the text.
    rangeInput.addEventListener("input", () => {
      textInput.value = formatOnBlur(Number(rangeInput.value));
      state[key] = textInput.value;
      update();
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
  update();
}

/* ------------------------------------------------------------------ *
 * Helpers
 * ------------------------------------------------------------------ */
function money(value) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(value);
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[character]);
}

function escapeAttribute(value) {
  return escapeHtml(value).replace(/`/g, "&#96;");
}

loadBills();
