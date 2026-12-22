/* Test-only snapshots (L09). A new filing, amendment, referral or review in
 * data/ must not change the starting conditions of an interaction test.
 * Use the real pages for the separate checks of the published files.
 */
function exampleBills() {
  const ids = [
    ...Array.from({ length: 37 }, (_, i) => "HB" + (1004 + i)), "HJR1001",
    ...Array.from({ length: 12 }, (_, i) => "SB" + (2 + i)),
  ];
  const titles = {
    HB1008: "To raise the Arkansas minimum wage.",
    HB1014: "To change how Arkansas adjusts tax brackets for inflation.",
    HB1016: "To create an Arkansas sales tax exemption.",
    HB1022: "To amend the Arkansas rules for school reports.",
    HB1024: "To amend the Arkansas rules for school reports.",
    HJR1001: "An amendment to the Arkansas Constitution on tax policy.",
    SB9: "To amend the Arkansas Health and Opportunity for Me program.",
  };
  const topics = {
    HB1008: "Taxes & Economy", HB1014: "Taxes & Economy", HB1016: "Taxes & Economy",
    HB1017: "Business & Law", HB1018: "Tech & Energy", SB9: "Healthcare",
  };
  return ids.map((id) => {
    const chamber = id.startsWith("H") ? "House" : "Senate";
    return {
      bill_id: id,
      title: titles[id] || `To amend the Arkansas school district reporting requirements under ${id}.`,
      status: "Introduced",
      sponsors: ["HB1016", "HB1017"].includes(id) ? ["Deann Vaught"] : ["Test Sponsor"],
      last_action: "Filed", last_action_date: "2026-11-20", last_action_chamber: chamber,
      official_url: `https://arkleg.state.ar.us/Bills/Detail?id=${id.toLowerCase()}&chamber=${chamber}&ddBienniumSession=2027%2F2027R`,
      change_hash: `fixture-${id}`, committee: null,
      category: topics[id] || "Education",
      what_it_does: `This bill would change a district reporting requirement in ${id}.`,
      supporters_argue: "Reporting could give families more information.",
      critics_argue: "Schools may need time to prepare reports.",
    };
  });
}

// Keep exercising the estimator when the reviewed proposal is suspended.
// Only installed on a fixture page. No change to the public registry or data.
function exampleCalculator() {
  const version = "the bill as filed on November 20, 2026";
  return {
    type: "min_wage", newMinimum: 15, currentMinimum: 11, effectiveDate: "January 1, 2028",
    textVersion: version, provision: "Proposed $15.00 on January 1, 2028 (§ 11-4-210).",
    gains: "Workers paid less than $15.00 in covered jobs.", pays: "Their employers.",
    sourceUrl: "https://arkleg.state.ar.us/Home/FTPDocument?path=/Bills/2027R/Public/HB1008.pdf",
    review: {
      date: "2026-12-21", section: "Section 2", version,
      byPerson: "$15.00 minimum, its January 1, 2028 start and the $11.00 minimum it replaces",
    },
  };
}

// Derive the expected set independently of the site's summaryReview() and the
// About page, following the four-field contract of scripts/record_reviews.py.
function currentReviewIds(bills, reviews) {
  return bills.filter((bill) => {
    const entry = reviews[bill.bill_id];
    if (!entry || !/^\d{4}-\d{2}-\d{2}$/.test(entry.date)) return false;
    const text = [bill.category, bill.what_it_does, bill.supporters_argue, bill.critics_argue].join("\n").trim();
    let hash = 2166136261;
    for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 16777619);
    return text && entry.fingerprint === (hash >>> 0).toString(36);
  }).map((bill) => bill.bill_id).sort();
}
