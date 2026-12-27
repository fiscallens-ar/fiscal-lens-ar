/* ==========================================================================
 * Privacy-first impact events.
 *
 * FiscalLens measures whether it is useful, not how many people it can count:
 * seven named events, each with a few non-personal fields. Search text, wages,
 * hours and anything typed into a report are never sent.
 *
 *   bill_opened     a bill's detail view opened        bill_id, category, source
 *   calc_used       a calculator input changed (debounced in app.js)
 *                                                      bill_id, calculator, field
 *   link_copied     "Copy link" succeeded              bill_id, category
 *   source_clicked  an official arkleg link was opened bill_id, kind
 *   report_draft_opened  a problem report opened as a GitHub issue or an email
 *                   draft; whether it was then sent can't be seen  bill_id, kind, method
 *   report_copied   a problem report's text was copied           bill_id, kind
 *   report_copy_failed  copying it failed; the reader is asked to select it
 *                                                      bill_id, kind
 *
 * Where events go: to a cookie-free analytics script that supports custom
 * events, if the page loads one (Umami's `umami.track` or Plausible's
 * `plausible`). None is configured yet. Cloudflare Web Analytics, which the
 * page already loads, counts page views only and has no custom-event API, so
 * until a provider is chosen every call is a safe no-op.
 *
 * Every call also fires a `fiscallens:track` DOM event on window and is kept in
 * a short in-memory list, `FiscalLensAnalytics.recent` (gone on reload). Nothing
 * leaves the browser for either; they let anyone check in DevTools exactly what
 * would be sent, and let the tests check it too.
 * Blocked scripts, missing providers and provider errors are all swallowed:
 * analytics can never break the page.
 * ========================================================================== */
(function () {
  "use strict";

  const EVENTS = new Set(["bill_opened", "calc_used", "link_copied", "source_clicked", "report_draft_opened", "report_copied",
    "report_copy_failed"]);
  const FIELDS = new Set(["bill_id", "category", "source", "calculator", "field", "kind", "method"]);
  const recent = [];

  /** Keeps only known fields with short plain values. */
  function clean(data) {
    const safe = {};
    Object.entries(data || {}).forEach(([key, value]) => {
      if (!FIELDS.has(key)) return;
      if (typeof value === "string") safe[key] = value.slice(0, 64);
      else if (typeof value === "number" && Number.isFinite(value)) safe[key] = value;
      else if (typeof value === "boolean") safe[key] = value;
    });
    return safe;
  }

  /** Global Privacy Control or Do Not Track: record nothing beyond the local DOM event. */
  function optedOut() {
    try {
      return navigator.globalPrivacyControl === true || navigator.doNotTrack === "1" || window.doNotTrack === "1";
    } catch {
      return false;
    }
  }

  /**
   * Records one event. Returns true only if a provider accepted it.
   * Unknown event names are refused, so a typo can't invent a new metric.
   */
  function track(name, data) {
    if (!EVENTS.has(name)) return false;
    const payload = clean(data);
    recent.push({ name, data: payload });
    if (recent.length > 50) recent.shift();
    try {
      window.dispatchEvent(new CustomEvent("fiscallens:track", { detail: { name, data: payload } }));
    } catch {
      // Very old browsers without CustomEvent: nothing to do.
    }
    if (optedOut()) return false;
    try {
      if (window.umami && typeof window.umami.track === "function") {
        window.umami.track(name, payload);
        return true;
      }
      if (typeof window.plausible === "function") {
        window.plausible(name, { props: payload });
        return true;
      }
    } catch {
      // A provider that throws (blocked, half-loaded) must not affect the page.
    }
    return false;
  }

  window.FiscalLensAnalytics = Object.freeze({
    track,
    events: [...EVENTS],
    get recent() {
      return recent.map((entry) => ({ name: entry.name, data: { ...entry.data } }));
    },
  });
})();
