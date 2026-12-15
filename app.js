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
  min_wage_calc: { wage: "11.00", hours: "40" },
  income_tax_calc: { income: "75,000", filing: "Single" },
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
    bills = data.map((bill) => ({
      ...bill,
      displayId: formatBillId(bill.bill_id),
      headline: getPlainHeadline(bill),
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
    const matchesCalculator = calculator === "All" || Boolean(bill.calculator_id);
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

  const hasFiscalNote = bill.fiscal_note && bill.fiscal_note !== NO_FISCAL_NOTE;

  card.innerHTML = `
    <div class="card-top">
      <span class="bill-id">${escapeHtml(bill.displayId)}</span>
      <span class="status-badge">${escapeHtml(bill.status)}</span>
      <time class="card-date" datetime="${escapeAttribute(bill.last_action_date || "")}">${escapeHtml(formatDate(bill.last_action_date))}</time>
    </div>
    <h3 class="card-headline">${escapeHtml(bill.headline)}</h3>
    <p class="legal-title">${escapeHtml(bill.title)}</p>
    ${hasFiscalNote ? `<p class="card-fiscal">Fiscal note: ${escapeHtml(bill.fiscal_note)}</p>` : ""}
    <div class="card-footer">
      <span class="category-pill">${escapeHtml(bill.category)}</span>
      ${bill.calculator_id ? '<span class="calc-chip">Calculator</span>' : ""}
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
      ${detailSection("What It Does", bill.what_it_does)}
      ${detailSection("Fiscal Note", bill.fiscal_note || NO_FISCAL_NOTE)}
      <div class="support-critics">
        ${detailSection("Supporters Argue", bill.supporters_argue)}
        ${detailSection("Critics Argue", bill.critics_argue)}
      </div>
    </div>
    <div class="detail-footer">
      <p><strong>Sponsors:</strong> ${sponsorsList}</p>
      <a href="${escapeAttribute(bill.official_url)}" target="_blank" rel="noopener noreferrer">Official legislature text ↗</a>
    </div>
    ${bill.calculator_id ? '<section class="detail-grid"><h3>Interactive Calculator</h3><div id="calculator-mount"></div></section>' : ""}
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

  if (bill.calculator_id) {
    renderCalculator(bill.calculator_id, modalContent.querySelector("#calculator-mount"));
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

function detailSection(title, text) {
  return `<section class="detail-section"><h3>${escapeHtml(title)}</h3><p>${escapeHtml(text)}</p></section>`;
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
 * ------------------------------------------------------------------ */
const newsletterTrigger = document.querySelector("#newsletter-trigger");
const newsletter = document.querySelector("#newsletter");
if (newsletterTrigger && newsletter) {
  newsletterTrigger.addEventListener("click", () => {
    newsletter.hidden = false;
    newsletter.classList.toggle("open");
    if (newsletter.classList.contains("open")) newsletter.querySelector("input").focus();
  });

  document.querySelector("#newsletter-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector("button");
    button.textContent = "Coming soon";
    button.disabled = true;
    form.querySelector("input").disabled = true;
  });
}

/* ------------------------------------------------------------------ *
 * Calculators
 *
 * Rules that prevent the old "zeroing out" bug:
 *  1. Inputs are type="text" + inputmode, not type="number". A number input reports
 *     value "" for any incomplete/invalid entry ("75,000", "1.", a paste with "$"),
 *     and Number("") === 0, so results collapsed to $0.00 mid-typing.
 *  2. We never write to a text field's .value while the user is typing in it.
 *     Formatting happens on blur, and only for valid values; an empty field stays empty.
 *  3. Empty/incomplete input shows "—" in the results instead of a fake $0.00
 *     (for the wage calculator, treating a blank wage as $0 would claim a $600/week raise).
 *  4. Values are kept in `calculatorState`, so they survive bill switching.
 * ------------------------------------------------------------------ */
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

const groupedNumber = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });

function renderCalculator(calculatorId, mountElement) {
  if (!mountElement) return;
  if (calculatorId === "min_wage_calc") renderMinWageCalculator(mountElement);
  if (calculatorId === "income_tax_calc") renderIncomeTaxCalculator(mountElement);
}

function renderMinWageCalculator(mountElement) {
  const state = calculatorState.min_wage_calc;
  const FLOOR = 15;
  const WAGE_RANGE = { min: 11, max: 20 };
  const HOURS_RANGE = { min: 10, max: 40 };
  const sliderValue = (raw, range, fallback) => clamp(parseAmount(raw) ?? fallback, range.min, range.max);

  mountElement.innerHTML = `
    <section class="calculator">
      <h3>Minimum Wage Impact Estimator</h3>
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
      <div class="output-box">Estimated employer payroll tax impact (7.65%)<strong id="payroll-impact">${EMPTY_RESULT}</strong></div>
      <p class="calc-note" id="wage-note" hidden></p>
      <p class="disclaimer">Educational estimate only: compares your current wage against a $15.00/hr floor across 52 weeks. Excludes taxes, tips, overtime, and exemptions.</p>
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

    const safeWage = clamp(wage, 0, 1000);
    const safeHours = clamp(hours, 0, 80);
    const weekly = Math.max(0, FLOOR - safeWage) * safeHours;
    const annual = weekly * 52;
    out("weekly-change", money(weekly));
    out("monthly-change", money(annual / 12));
    out("annual-change", money(annual));
    out("payroll-impact", money(annual * 0.0765));

    // A $0 result is correct for anyone already at/above the floor; say so, so it
    // doesn't read as a broken calculator.
    if (safeWage >= FLOOR) {
      note.hidden = false;
      note.textContent = `At ${money(safeWage)}/hr you already earn at least the proposed $15.00 floor, so this bill would not change your base pay.`;
    } else if (hours > 80) {
      note.hidden = false;
      note.textContent = "Hours are capped at 80 per week for this estimate.";
    } else {
      note.hidden = true;
    }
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

function renderIncomeTaxCalculator(mountElement) {
  const state = calculatorState.income_tax_calc;
  const filingOptions = ["Single", "Married Filing Jointly"];

  mountElement.innerHTML = `
    <section class="calculator">
      <h3>State Income Tax Change Estimator</h3>
      <div class="calc-field">
        <label for="taxable-income">Annual taxable income</label>
        <div class="calc-affix">
          <span aria-hidden="true">$</span>
          <input id="taxable-income" type="text" inputmode="numeric" autocomplete="off" enterkeyhint="done"
            placeholder="75,000" value="${escapeAttribute(state.income)}">
        </div>
      </div>
      <div class="calc-field">
        <label for="filing-status">Filing status</label>
        <select id="filing-status">
          ${filingOptions.map((option) => `<option${option === state.filing ? " selected" : ""}>${option}</option>`).join("")}
        </select>
      </div>
      <div class="calc-output" aria-live="polite">
        <div class="output-box">Current top-rate tax (3.9%)<strong id="current-tax">${EMPTY_RESULT}</strong></div>
        <div class="output-box">Proposed tax (3.4%)<strong id="proposed-tax">${EMPTY_RESULT}</strong></div>
        <div class="output-box">Estimated annual savings<strong id="tax-savings">${EMPTY_RESULT}</strong></div>
      </div>
      <p class="calc-note" id="income-note" hidden></p>
      <p class="disclaimer">Educational model only: compares Arkansas's current 3.9% top rate against an illustrative 3.4% proposal, factoring in a $2,340 single / $4,680 joint standard deduction.</p>
    </section>`;

  const incomeInput = mountElement.querySelector("#taxable-income");
  const statusInput = mountElement.querySelector("#filing-status");
  const note = mountElement.querySelector("#income-note");
  const out = (id, text) => { mountElement.querySelector(`#${id}`).textContent = text; };

  const update = () => {
    const income = parseAmount(incomeInput.value);
    if (income === null) {
      ["current-tax", "proposed-tax", "tax-savings"].forEach((id) => out(id, EMPTY_RESULT));
      note.hidden = false;
      note.textContent = "Enter your annual taxable income to see an estimate.";
      return;
    }
    note.hidden = true;

    const deduction = statusInput.value === "Single" ? 2340 : 4680;
    const taxable = Math.max(0, income - deduction);
    const currentTax = taxable * 0.039;
    const proposedTax = taxable * 0.034;
    out("current-tax", money(currentTax));
    out("proposed-tax", money(proposedTax));
    out("tax-savings", money(currentTax - proposedTax));
  };

  incomeInput.addEventListener("input", () => {
    state.income = incomeInput.value; // raw text, never rewritten while typing
    update();
  });
  incomeInput.addEventListener("blur", () => {
    const income = parseAmount(incomeInput.value);
    if (income === null) return; // an empty field stays empty (no more forced "0")
    incomeInput.value = groupedNumber.format(income);
    state.income = incomeInput.value;
  });
  statusInput.addEventListener("change", () => {
    state.filing = statusInput.value;
    update();
  });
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
