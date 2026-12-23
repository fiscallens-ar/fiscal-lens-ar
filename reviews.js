/* A person's checks of a bill's AI-written parts (roadmap K06, K09), for the list (app.js) and the About page.
 * scripts/record_reviews.py applies the same rules to data/reviews.json and the static bill pages, and
 * tests/fixtures/review_cases.json holds the cases both must agree on. */
(function () {
  /** A short fingerprint of a text (FNV-1a over UTF-16 code units, base 36), so a changed text is noticed without keeping a copy. */
  function fingerprint(text) {
    const value = String(text ?? "").trim();
    if (!value) return "";
    let hash = 0x811c9dc5;
    for (let i = 0; i < value.length; i += 1) hash = Math.imul(hash ^ value.charCodeAt(i), 0x01000193);
    return (hash >>> 0).toString(36);
  }

  const isDay = (value) => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)
    && !Number.isNaN(Date.parse(`${value}T00:00:00Z`)) && new Date(`${value}T00:00:00Z`).toISOString().startsWith(value);
  const wording = (bill) => [bill.category, bill.what_it_does, bill.supporters_argue, bill.critics_argue].join("\n");

  /** Why a check of this bill can't stand now, or "" when it can. `evidence` adds what a current check also needs. */
  function uncheckedReason(bill, session, evidence = true) {
    if (!String(bill.what_it_does ?? "").trim()) return "no summary";
    if (bill.summary_status === "pending") return "its summary is waiting to be rewritten";
    if (bill.summary_hold) return "its summary is held until its text versions are clear";
    if (evidence && !bill.summary_input_hash) return "no record of what its summary was written from";
    if (evidence && (session === undefined || session === null || session === "")) return "no session in data/meta.json";
    return "";
  }

  /** Everything a check covers: the session, the text version and input the summary was written from, the title and the wording. */
  function evidence(bill, session) {
    return fingerprint([String(session), String(bill.summary_text_id ?? ""), String(bill.summary_input_hash ?? ""),
      String(bill.title ?? ""), wording(bill)].join("\n"));
  }

  /** "current": checked exactly as it stands. "wording": an older check of the wording alone that still matches. Else null. */
  function checkOf(bill, review, session) {
    if (!review || typeof review !== "object" || !isDay(review.date)) return null;
    if (review.evidence) return !uncheckedReason(bill, session) && review.evidence === evidence(bill, session) ? "current" : null;
    if (review.fingerprint && !uncheckedReason(bill, session, false)) return review.fingerprint === fingerprint(wording(bill)) ? "wording" : null;
    return null;
  }

  window.FiscalLensReviews = { fingerprint, evidence, checkOf, uncheckedReason };
})();
