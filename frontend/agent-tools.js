"use strict";
// The four read-only tools, in the browser. Pure functions over
// agent-data.json (generated from the product's Python source), so this page
// needs no server, holds no patient data and can change nothing.
// Used by agents.js in the page and by a test that compares it with Python.

(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.FollowthroughTools = factory();
})(typeof self !== "undefined" ? self : this, function () {
  class ToolError extends Error {}

  const unit = (name, v) => {
    if (typeof v !== "number" || Number.isNaN(v) || v < 0 || v > 1) throw new ToolError(`${name} must be between 0 and 1, got ${v}`);
  };

  function make(data) {
    const steps = Object.fromEntries(data.workflow.steps.map((s) => [s.step, s]));

    function explainTriage(a) {
      const quality = a.image_quality_ok !== false;
      const view = String(a.view || "PA").toUpperCase();
      unit("base", a.base_threshold);
      for (const [name, v] of [["age_60_plus", a.age_60_plus_threshold], ["prior_tb", a.prior_tb_threshold]]) {
        if (v !== undefined && v !== null) unit(name, v);
      }
      const warnings = [];
      if (view === "AP") warnings.push("AP-view film: AI readers report reduced accuracy on AP views.");
      const age = a.age_years === undefined ? null : a.age_years;
      if (age !== null && age < data.paediatric_age_years) warnings.push("Child: check the AI reader is validated for this age group.");

      let outcome, threshold = null, rules = [], why;
      if (!quality) {
        outcome = "rejected_quality";
        why = "The image failed the quality check, so no score is trusted. The radiographer is asked for a re-take.";
      } else {
        if (a.score === undefined || a.score === null) throw new ToolError("a score is required when the image passed the quality check");
        unit("score", a.score);
        const candidates = [[a.base_threshold, "base"]];
        if (a.age_60_plus_threshold != null && age !== null && age >= data.older_age_years) candidates.push([a.age_60_plus_threshold, "age_60_plus"]);
        if (a.prior_tb_threshold != null && a.prior_tb === true) candidates.push([a.prior_tb_threshold, "prior_tb"]);
        threshold = Math.min(...candidates.map((c) => c[0]));
        rules = candidates.filter((c) => c[0] === threshold).map((c) => c[1]);
        outcome = a.score >= threshold ? "flagged" : "routine";
        why = `The score ${a.score} is ${outcome === "flagged" ? "at or above" : "below"} the threshold ${threshold} (from the ${rules.map((r) => r.replaceAll("_", " ")).join(" and ")} rule). `;
        why += outcome === "flagged"
          ? "The case is flagged and waits for a doctor's own read; the AI result stays hidden until the doctor opens it."
          : "No follow-up is opened; the screening is recorded as routine.";
        if (!(rules.length === 1 && rules[0] === "base")) {
          why += ` A lower threshold applies because AI readers are known to miss more disease in people aged ${data.older_age_years}+ and people treated before.`;
        }
      }
      const step = steps[outcome] || {};
      return {
        outcome, threshold_used: threshold, rules_applied: rules, warnings, explanation: why,
        next_owner: step.owner ?? null, deadline_hours: step.deadline_hours ?? null,
        note: "Decision support only. Thresholds are set per site and per AI reader from local validation data.",
      };
    }

    function describeWorkflow() {
      return data.workflow;
    }

    function followThroughSummary(a = {}) {
      let sites = data.district.sites;
      if (a.site) {
        sites = sites.filter((s) => s.site.toLowerCase() === String(a.site).trim().toLowerCase());
        if (!sites.length) throw new ToolError(`unknown site; choose one of: ${data.district.sites.map((s) => s.site).join(", ")}`);
      }
      const keys = ["screened", ...data.steps, "lost", "overdue_now"];
      const total = Object.fromEntries(keys.map((k) => [k, sites.reduce((n, s) => n + s[k], 0)]));
      const flagged = total.flagged || 1;
      const round3 = (x) => Math.round(x * 1000) / 1000;
      const funnel = data.steps.map((step) => ({ step, people: total[step], share_of_flagged: round3(total[step] / flagged) }));
      let worst = null;
      for (let i = 0; i < data.steps.length - 1; i++) {
        const [from, to] = [data.steps[i], data.steps[i + 1]];
        if (to === "confirmed") continue; // not everyone tested has the disease: that step is not a "drop"
        const people = total[from] - total[to];
        if (!worst || people > worst.people) worst = { from, to, people };
      }
      return {
        scope: a.site ? sites[0].site : data.district.district, period: data.district.period, screened: total.screened, funnel,
        lost: total.lost, past_deadline_now: total.overdue_now, largest_drop: worst,
        by_site: sites.map((s) => ({ site: s.site, flagged: s.flagged, treatment_started: s.treatment_started, lost: s.lost, overdue_now: s.overdue_now })),
        data: "SYNTHETIC. Made-up numbers in the shape of the product's dashboard; not real patients or places.",
      };
    }

    const escape = (w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const wordRe = new RegExp(`(?<![a-z0-9])(${data.forbidden_words.map(escape).join("|")})(?![a-z0-9])`, "gi");

    function checkMessage(a) {
      const text = String(a.text ?? "");
      if (!text.trim()) throw new ToolError("text must not be empty");
      if (text.length > 2000) throw new ToolError("text is too long (2,000 characters at most)");
      const found = new Set([...text.matchAll(wordRe)].map((m) => m[1].toLowerCase()));
      for (const term of data.forbidden_devanagari) if (text.includes(term)) found.add(term);
      const terms = [...found].sort();
      return {
        safe_to_send: terms.length === 0, revealing_terms: terms,
        advice: terms.length === 0 ? "Safe: it names no disease, test, body part or result."
          : "Rewrite without these terms. Say only that a follow-up appointment is due, where and when, and a number to call.",
        example: data.safe_example,
      };
    }

    const run = { explain_triage: explainTriage, describe_workflow: describeWorkflow, follow_through_summary: followThroughSummary, check_message: checkMessage };
    return { run, tools: data.tools, call: (name, args) => {
      if (!Object.hasOwn(run, name)) throw new ToolError(`unknown tool: ${name}`);
      return run[name](args || {});
    } };
  }

  return { make, ToolError };
});
