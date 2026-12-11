"use strict";
// The public agent page: a human interface to the four read-only tools, and
// the same tools offered to an in-browser agent where the browser supports it.

(async function () {
  const $ = (sel) => document.querySelector(sel);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const nice = (s) => { const t = String(s ?? "").replaceAll("_", " "); return t.charAt(0).toUpperCase() + t.slice(1); };
  const raw = (result) => `<details><summary>What an agent receives</summary><pre class="json">${esc(JSON.stringify(result, null, 2))}</pre></details>`;
  const fail = (e) => `<p class="callout error"><span>${esc(e.message)}</span></p>`;

  let tools;
  try {
    const data = await fetch("agent-data.json", { cache: "no-cache" }).then((r) => r.json());
    tools = FollowthroughTools.make(data);
  } catch (e) {
    $("#agent-status").className = "callout error";
    $("#agent-status").textContent = "The rules could not be loaded. Reload the page to try again.";
    return;
  }
  const call = (name, args) => tools.call(name, args);
  window.FollowthroughAgent = { tools: tools.tools, call };

  // ---- offer the tools to an agent in this browser, where supported (WebMCP) ----
  const status = $("#agent-status");
  const context = navigator.modelContext;
  let registered = 0;
  if (context && typeof context.registerTool === "function") {
    for (const tool of tools.tools) {
      try {
        context.registerTool({
          name: tool.name,
          description: tool.description,
          inputSchema: tool.inputSchema,
          annotations: { readOnlyHint: true },
          async execute(args) {
            try {
              return { content: [{ type: "text", text: JSON.stringify(call(tool.name, args)) }] };
            } catch (e) {
              return { content: [{ type: "text", text: e.message }], isError: true };
            }
          },
        });
        registered++;
      } catch (e) { /* an older draft of the API: the page still works for people */ }
    }
  }
  status.textContent = registered
    ? `This browser offers tools to its agent: ${registered} read-only Followthrough tools are registered.`
    : "This browser does not offer page tools to an agent yet. Everything below works for people, and agents can use the data file or the MCP server.";

  // ---- explain a triage decision ----
  const number = (form, name) => (form.elements[name].value === "" ? undefined : Number(form.elements[name].value));
  function runTriage() {
    const f = $("#triage-form");
    const args = {
      score: number(f, "score"), base_threshold: number(f, "base_threshold"), age_years: number(f, "age_years"),
      age_60_plus_threshold: number(f, "age_60_plus_threshold"), prior_tb_threshold: number(f, "prior_tb_threshold"),
      prior_tb: f.elements.prior_tb.checked, view: f.elements.view.value, image_quality_ok: f.elements.image_quality_ok.checked,
    };
    for (const k of Object.keys(args)) if (args[k] === undefined) delete args[k];
    try {
      const r = call("explain_triage", args);
      const cls = { flagged: "s-flagged", routine: "s-closed", rejected_quality: "s-lost" }[r.outcome];
      $("#triage-out").innerHTML = `<div class="subpanel"><p><span class="pill ${cls}">${esc(nice(r.outcome))}</span>
        ${r.threshold_used === null ? "" : `<span class="muted"> threshold used: <b>${r.threshold_used}</b></span>`}</p>
        <p>${esc(r.explanation)}</p>
        ${r.warnings.map((w) => `<p class="callout warn"><span>${esc(w)}</span></p>`).join("")}
        ${r.next_owner ? `<p class="muted small">Next: ${esc(nice(r.next_owner))}, within ${r.deadline_hours} hours.</p>` : ""}${raw(r)}</div>`;
    } catch (e) { $("#triage-out").innerHTML = fail(e); }
  }
  $("#triage-form").addEventListener("submit", (e) => { e.preventDefault(); runTriage(); });

  // ---- check a message ----
  function runMessage() {
    try {
      const r = call("check_message", { text: $("#message-form").elements.text.value });
      $("#message-out").innerHTML = `<div class="subpanel"><p class="callout ${r.safe_to_send ? "ok" : "error"}"><span><b>${r.safe_to_send ? "Safe to send." : "Not safe to send."}</b> ${esc(r.advice)}</span></p>
        ${r.revealing_terms.length ? `<p>Revealing terms: ${r.revealing_terms.map((t) => `<span class="pill plain s-lost">${esc(t)}</span>`).join(" ")}</p>` : ""}${raw(r)}</div>`;
    } catch (e) { $("#message-out").innerHTML = fail(e); }
  }
  $("#message-form").addEventListener("submit", (e) => { e.preventDefault(); runMessage(); });
  $("#message-safe").addEventListener("click", () => {
    $("#message-form").elements.text.value = "Namaste Asha. This is City Health Centre. Please visit Room 4 on Monday for your follow-up appointment.";
    runMessage();
  });

  // ---- follow-through summary ----
  const siteSelect = $("#summary-site");
  for (const s of call("follow_through_summary", {}).by_site) siteSelect.insertAdjacentHTML("beforeend", `<option>${esc(s.site)}</option>`);
  function runSummary() {
    const r = call("follow_through_summary", siteSelect.value ? { site: siteSelect.value } : {});
    const pct = (x) => `${Math.round(x * 100)}%`;
    $("#summary-out").innerHTML = `<p class="muted small" style="margin-top:12px">${esc(r.scope)} · ${esc(r.period)} · ${r.screened.toLocaleString()} people screened</p>
      <ol class="funnel">${r.funnel.map((s) => `<li title="${esc(nice(s.step))}: ${s.people} (${pct(s.share_of_flagged)} of flagged)"><span class="funnel-name">${esc(nice(s.step))}</span>
        <span class="funnel-lane"><span class="funnel-bar" style="width:calc((100% - 110px) * ${s.share_of_flagged})"></span><span class="funnel-val"><b>${s.people.toLocaleString()}</b> · ${pct(s.share_of_flagged)}</span></span></li>`).join("")}</ol>
      <p class="callout warn"><span>Largest drop: <b>${r.largest_drop.people}</b> people between “${esc(nice(r.largest_drop.from))}” and “${esc(nice(r.largest_drop.to))}”. ${r.lost} marked lost; ${r.past_deadline_now} past deadline now.</span></p>${raw(r)}`;
  }
  siteSelect.addEventListener("change", runSummary);

  // ---- workflow ----
  const w = call("describe_workflow", {});
  $("#workflow-out").innerHTML = `<div class="table-wrap"><table class="list"><thead><tr><th>Step</th><th>Owner</th><th>Deadline</th><th>What can happen next</th></tr></thead><tbody>
    ${w.steps.map((s) => `<tr><td data-label="Step"><span class="pill s-${esc(s.step)}">${esc(nice(s.step))}</span></td><td data-label="Owner">${esc(s.owner ? nice(s.owner) : "—")}</td>
      <td data-label="Deadline">${s.deadline_hours ? s.deadline_hours + " h" : "—"}</td><td data-label="Next">${s.actions.map((a) => esc(nice(a.action))).join(", ") || "—"}</td></tr>`).join("")}</tbody></table></div>
    <p class="notice" style="margin-top:12px">${esc(w.escalation)}</p>`;

  runTriage(); runMessage(); runSummary();
})();
