"use strict";
// Followthrough single-page app. No build step, no dependencies.
// Sign-in: Cognito authorization code + PKCE on AWS; a staff picker in local dev.

const state = { cfg: null, me: null, aiSeen: {} };

// ---------- helpers ----------
const $ = (sel) => document.querySelector(sel);
function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function fmt(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}
function overdue(iso) { return iso && new Date(iso) < new Date(); }
function label(s) { return String(s ?? "").replaceAll("_", " "); }
function nice(s) { const t = label(s); return t.charAt(0).toUpperCase() + t.slice(1); }
function toast(msg, isError) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.toggle("is-error", !!isError);
  t.classList.remove("show"); void t.offsetWidth; t.classList.add("show");
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 5000);
}
const has = (...roles) => state.me && roles.includes(state.me.role);
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const initials = (name) => String(name || "?").replace(/\(.*?\)/g, "").trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
function setTitle(t) { document.title = t ? `${t} · Followthrough` : "Followthrough"; }

// Inline icons (stroke, 24px grid). Decorative: hidden from screen readers.
const ICONS = {
  alert: '<path d="M12 9v4m0 4h.01M10.3 3.9L1.8 18.2A2 2 0 003.5 21h17a2 2 0 001.7-2.8L13.7 3.9a2 2 0 00-3.4 0z"/>',
  check: '<path d="M20 6L9 17l-5-5"/>',
  checkCircle: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.5 2.5L16 9.5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M3 3l18 18M10.6 5.1A10 10 0 0112 5c6.4 0 10 7 10 7a17 17 0 01-3.1 3.9M6.6 6.6C3.9 8.4 2 12 2 12s3.6 7 10 7a9.7 9.7 0 005.4-1.6M9.9 9.9a3 3 0 004.2 4.2"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/>',
  arrowLeft: '<path d="M19 12H5m6-6l-6 6 6 6"/>',
  logout: '<path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4m7 14l5-5-5-5m5 5H9"/>',
  upload: '<path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4m14-7l-5-5-5 5m5-5v12"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0116 0"/>',
  message: '<path d="M21 12a8 8 0 01-11.6 7.1L3 21l1.9-6.4A8 8 0 1121 12z"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.4 8.4-8 9-4.6-.6-8-4-8-9V6l8-3z"/><path d="M9 12l2 2 4-4"/>',
  route: '<circle cx="6" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M8 19h8.5a3.5 3.5 0 000-7h-9a3.5 3.5 0 010-7H16"/>',
};
function icon(name, cls = "icon") {
  return `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`;
}
const LOGO = `<svg class="logo-lg" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#1b64be"/><path d="M8 17.5l5 5L24 10" fill="none" stroke="#fff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const spinner = (text) => `<div class="loading" role="status"><span class="spinner" aria-hidden="true"></span>${esc(text)}</div>`;

function relative(iso) {
  const ms = new Date(iso) - new Date();
  const abs = Math.abs(ms), h = Math.round(abs / 3.6e6), d = Math.round(abs / 8.64e7);
  const span = abs < 3.6e6 ? "under 1 h" : h < 48 ? `${h} h` : `${d} d`;
  return ms < 0 ? `Overdue by ${span}` : `Due in ${span}`;
}
function dueCell(iso) {
  if (!iso) return `<span class="muted">—</span>`;
  const ms = new Date(iso) - new Date();
  const cls = ms < 0 ? "late" : ms < 8.64e7 ? "soon" : "later";
  const ic = ms < 0 ? icon("alert") : ms < 8.64e7 ? icon("clock") : "";
  return `<span class="due"><span>${fmt(iso)}</span><span class="due-tag ${cls}">${ic}${relative(iso)}</span></span>`;
}
function statePill(st, outcome) {
  return `<span class="pill s-${esc(st)}">${esc(nice(st))}</span>${outcome ? ` <span class="pill plain o-${esc(outcome)}">${esc(nice(outcome))}</span>` : ""}`;
}
function pageHead(title, sub, extra = "") {
  return `<div class="page-head"><div><h1>${esc(title)}</h1>${sub ? `<p>${sub}</p>` : ""}</div>${extra}</div>`;
}

// ---------- auth ----------
const store = sessionStorage;
function b64url(bytes) { return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
function randomString(n) { return b64url(crypto.getRandomValues(new Uint8Array(n))); }
const redirectUri = () => location.origin + "/";

async function login() {
  const c = state.cfg;
  const verifier = randomString(48), st = randomString(16);
  store.setItem("pkce_verifier", verifier); store.setItem("pkce_state", st);
  const challenge = b64url(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
  const q = new URLSearchParams({
    response_type: "code", client_id: c.clientId, redirect_uri: redirectUri(), scope: "openid profile",
    code_challenge_method: "S256", code_challenge: challenge, state: st,
  });
  location.assign(`https://${c.cognitoDomain}/oauth2/authorize?${q}`);
}

async function tokenRequest(params) {
  const r = await fetch(`https://${state.cfg.cognitoDomain}/oauth2/token`, {
    method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: state.cfg.clientId, ...params }),
  });
  if (!r.ok) throw new Error("sign-in failed");
  const t = await r.json();
  store.setItem("access_token", t.access_token);
  store.setItem("expires_at", String(Date.now() + (t.expires_in - 60) * 1000));
  if (t.refresh_token) store.setItem("refresh_token", t.refresh_token);
}

async function finishLoginIfReturning() {
  const p = new URLSearchParams(location.search);
  if (!p.get("code")) return;
  if (p.get("state") !== store.getItem("pkce_state")) throw new Error("sign-in state mismatch");
  await tokenRequest({ grant_type: "authorization_code", code: p.get("code"), redirect_uri: redirectUri(), code_verifier: store.getItem("pkce_verifier") });
  store.removeItem("pkce_verifier"); store.removeItem("pkce_state");
  history.replaceState(null, "", "/" + location.hash);
}

async function authHeader() {
  if (state.cfg.auth === "dev") {
    const id = localStorage.getItem("dev_staff_id");
    return id ? { "X-Staff-Id": id } : {};
  }
  if (Date.now() > Number(store.getItem("expires_at") || 0)) {
    const rt = store.getItem("refresh_token");
    if (!rt) return {};
    try { await tokenRequest({ grant_type: "refresh_token", refresh_token: rt }); } catch { return {}; }
  }
  const at = store.getItem("access_token");
  return at ? { Authorization: `Bearer ${at}` } : {};
}

function logout() {
  if (state.cfg.auth === "dev") { localStorage.removeItem("dev_staff_id"); location.hash = "#/"; location.reload(); return; }
  store.clear();
  const q = new URLSearchParams({ client_id: state.cfg.clientId, logout_uri: redirectUri() });
  location.assign(`https://${state.cfg.cognitoDomain}/logout?${q}`);
}

// ---------- API ----------
async function api(path, opts = {}) {
  const headers = { ...(await authHeader()), ...(opts.body ? { "Content-Type": "application/json" } : {}) };
  const r = await fetch("/api" + path, { method: opts.method || (opts.body ? "POST" : "GET"), headers, body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (r.status === 401) { const e = new Error("Please sign in."); e.status = 401; throw e; }
  const data = r.status === 204 ? null : await r.json().catch(() => null);
  if (!r.ok) {
    const detail = data && data.detail;
    const e = new Error(Array.isArray(detail) ? detail.map((d) => d.msg).join("; ") : detail || `Request failed (${r.status})`);
    e.status = r.status; throw e;
  }
  return data;
}

// ---------- views ----------
const routes = [];
function route(pattern, fn) { routes.push([pattern, fn]); }

function setNav(active) {
  const links = [["#/", "My tasks"], ["#/cases", "Cases"]];
  if (has("radiographer", "doctor")) links.push(["#/screen", "New screening"]);
  links.push(["#/dashboard", "Dashboard"], ["#/site", "Site settings"]);
  const current = active.startsWith("#/case/") ? "#/cases" : active === "#" || active === "" ? "#/" : active;
  $("#nav").innerHTML = links.map(([h, t]) => `<a href="${h}"${h === current ? ' aria-current="page"' : ""}>${t}</a>`).join("");
  $("#who").innerHTML = `<span class="avatar" aria-hidden="true">${esc(initials(state.me.name))}</span>
    <span class="who-text"><b>${esc(state.me.name)}</b><span>${esc(nice(state.me.role))} · ${esc(state.me.site_name)}</span></span>
    <button id="logout" class="ghost small" title="Sign out">${icon("logout")}<span>Sign out</span></button>`;
  $("#logout").onclick = logout;
}

function caseRows(cases, empty) {
  if (!cases.length) return `<div class="empty">${icon("checkCircle")}<p>${empty}</p></div>`;
  return `<div class="table-wrap"><table class="list"><thead><tr><th>Case</th><th>Person</th><th>Step</th><th>Due</th><th>Escalated</th></tr></thead><tbody>${cases.map((c) => `
    <tr><td data-label="Case"><a class="case-link" href="#/case/${c.id}">#${c.id}</a></td>
    <td data-label="Person"><span>${esc(c.person_name)}<span class="person-ref">${esc(c.person_ref)}</span></span></td>
    <td data-label="Step"><span>${statePill(c.state, c.outcome)}${c.lost_from ? ` <span class="muted small">from ${esc(label(c.lost_from))}</span>` : ""}</span></td>
    <td data-label="Due">${dueCell(c.due_at)}</td>
    <td data-label="Escalated">${c.escalation_level ? `<span class="pill plain s-lost">${icon("alert")}×${c.escalation_level}</span>` : `<span class="muted">—</span>`}</td></tr>`).join("")}</tbody></table></div>`;
}

route(/^#?\/?$/, async (v) => {
  setTitle("My tasks");
  const tasks = await api("/tasks");
  const late = tasks.filter((t) => overdue(t.due_at)).length;
  v.innerHTML = pageHead("Waiting on you", tasks.length
    ? `${plural(tasks.length, "open task")}, soonest deadline first.${late ? ` <span class="overdue">${icon("alert")} ${late} past deadline.</span>` : ""}`
    : "Everything assigned to you is done.")
    + `<div class="card">${caseRows(tasks, "Nothing waiting on you.")}</div>`;
});

route(/^#\/cases$/, async (v) => {
  setTitle("Cases");
  const filter = new URLSearchParams(location.hash.split("?")[1] || "").get("state") || "";
  const select = `<label style="margin:0;min-width:220px">Step <select id="st"><option value="">All steps</option>${["flagged", "referred", "sample_collected", "confirmed", "lost", "rejected_quality", "closed", "routine"].map((s) => `<option ${s === filter ? "selected" : ""} value="${s}">${nice(s)}</option>`).join("")}</select></label>`;
  v.innerHTML = pageHead("Cases at this site", "Every screened person with an open or closed case.", select)
    + `<div class="card" id="list">${spinner("Loading cases…")}</div>`;
  const load = async (s) => {
    $("#list").innerHTML = spinner("Loading cases…");
    const rows = await api("/cases" + (s ? `?state=${encodeURIComponent(s)}` : ""));
    $("#list").innerHTML = `<p class="muted small" role="status">${plural(rows.length, "case")}${s ? ` at step “${esc(label(s))}”` : ""}.</p>` + caseRows(rows, "No cases.");
  };
  $("#st").onchange = (e) => { history.replaceState(null, "", e.target.value ? `#/cases?state=${e.target.value}` : "#/cases"); load(e.target.value); };
  await load(filter);
});

// Where a case is on the path from flag to treatment.
const STAGES = [["flagged", "Flagged"], ["referred", "Referred"], ["sample_collected", "Sample collected"], ["confirmed", "Confirmed"], ["treatment_started", "Treatment started"]];
function tracker(c) {
  const idx = (st) => STAGES.findIndex(([k]) => k === st);
  let reached = -1, mark = null, markClass = "";
  if (c.state === "closed") {
    if (c.outcome === "treatment_started") reached = STAGES.length;
    else {
      const closing = [...c.events].reverse().find((e) => e.to_state === "closed");
      reached = closing ? idx(closing.from_state) + 1 : 0;
      mark = nice(c.outcome || "closed"); markClass = "ended";
    }
  } else if (c.state === "lost") {
    reached = Math.max(idx(c.lost_from), 0); mark = "Lost here"; markClass = "stopped";
  } else if (idx(c.state) >= 0) reached = idx(c.state);
  else return "";
  return `<ol class="tracker" aria-label="Progress from flag to treatment">${STAGES.map(([, name], i) => {
    let cls = "", sr = "not reached";
    if (i < reached || (reached === STAGES.length)) { cls = "done"; sr = "done"; }
    else if (i === reached && mark) { cls = markClass; sr = mark; }
    else if (i === reached) { cls = "current"; sr = "current step"; }
    const text = i === reached && mark ? `${name}<br><span>${esc(mark)}</span>` : name;
    return `<li class="${cls}"${cls === "current" ? ' aria-current="step"' : ""}>${text}<span class="sr-only"> (${sr})</span></li>`;
  }).join("")}</ol>`;
}

route(/^#\/case\/(\d+)$/, async (v, [, id]) => {
  setTitle(`Case #${id}`);
  const c = await api(`/cases/${id}`);
  const ai = c.ai_result;
  const seen = !!state.aiSeen[id];
  const p = c.person;
  const aboveThreshold = ai && ai.score != null && ai.threshold_used != null && ai.score >= ai.threshold_used;
  const canClaim = c.allowed_actions.length && !c.assignee_id && (c.owner_role === state.me.role || has("supervisor", "programme_officer"));
  const forward = ["agree", "sample_collected", "result_positive", "treatment_started", "reopen"];

  const aiBody = !ai ? `<div class="empty-media">${icon("image")}<p>No AI result yet.</p></div>`
    : !seen ? `<div class="hidden-ai">${icon("eyeOff")}<p class="muted">Hidden so you can form your own view first. Opening it is recorded with your read.</p><button id="reveal">${icon("eye")}Show AI result</button></div>`
    : `<div class="split"><div class="score"><b>${ai.score == null ? "—" : ai.score.toFixed(2)}</b><span class="muted">AI score</span></div>
        ${ai.score == null ? "" : `<span class="pill ${aboveThreshold ? "s-flagged" : "s-closed"}">${aboveThreshold ? "At or above threshold" : "Below threshold"}</span>`}</div>
      ${ai.score == null || ai.threshold_used == null ? "" : `<div class="meter" aria-hidden="true"><div class="meter-fill" style="width:${Math.round(ai.score * 100)}%"></div><div class="meter-mark" style="left:calc(${Math.round(ai.threshold_used * 100)}% - 1px)"></div></div>
        <div class="meter-legend" aria-hidden="true"><span>0</span><span>threshold ${ai.threshold_used.toFixed(2)}</span><span>1</span></div>`}
      <p>Score <b>${ai.score == null ? "—" : ai.score.toFixed(2)}</b> against threshold <b>${ai.threshold_used == null ? "—" : ai.threshold_used.toFixed(2)}</b>
        <span class="muted">(${esc((ai.threshold_rules || []).join(", "))}; threshold version ${ai.threshold_version_id})</span></p>
      ${ai.details && ai.details.top_finding ? `<p>Strongest finding: <b>${esc(ai.details.top_finding)}</b></p>` : ""}
      <p class="muted small">${esc(ai.source)} · ${esc(ai.model_version)} · image quality ${ai.quality_ok ? "passed" : "failed"}</p>
      ${(ai.warnings || []).map((w) => `<p class="callout warn">${icon("alert")}<span>${esc(w)}</span></p>`).join("")}
      ${(ai.details && ai.details.quality_reasons || []).map((w) => `<p class="callout warn">${icon("alert")}<span>${esc(w)}</span></p>`).join("")}
      ${ai.heatmap_url ? `<div class="xray-frame"><img class="xray" src="${esc(ai.heatmap_url)}" alt="Heatmap of the areas that drove the score"></div>` : ""}
      ${ai.details && ai.details.findings ? `<details><summary>All finding scores</summary><table>${Object.entries(ai.details.findings).sort((a, b) => b[1] - a[1]).map(([k, s]) => `<tr><td>${esc(k)}</td><td class="num">${s.toFixed(2)}</td></tr>`).join("")}</table></details>` : ""}
      <p class="notice">The score supports, and does not replace, clinical judgement. The built-in demo model is not validated for TB.</p>`;

  v.innerHTML = `
  <a class="back" href="#/">${icon("arrowLeft")}My tasks</a>
  <div class="card">
    <div class="split">
      <div class="case-title"><h1>Case #${c.id}</h1>${statePill(c.state, c.outcome)}</div>
      ${canClaim ? `<button id="claim" class="primary">${icon("user")}Take this case</button>` : ""}
    </div>
    <dl class="facts">
      <div><dt>Person</dt><dd>${esc(p.display_name)} <span class="muted">${esc(p.external_ref)}</span></dd></div>
      <div><dt>Age</dt><dd>${p.age_years ?? "Unknown"}${p.sex ? `, ${esc(p.sex)}` : ""}${p.prior_tb ? `<br><span class="small warn">Previously treated for TB</span>` : ""}</dd></div>
      <div><dt>Waiting on</dt><dd>${esc(nice(c.owner_role) || "Nobody")}${c.assignee_id ? ` <span class="muted">(staff #${c.assignee_id})</span>` : ""}</dd></div>
      <div><dt>Due</dt><dd>${dueCell(c.due_at)}${c.escalation_level ? `<br><span class="small overdue">Escalated ×${c.escalation_level}</span>` : ""}</dd></div>
      <div><dt>Study</dt><dd>#${c.study.id} · ${esc(c.study.view)} view<br><span class="muted small">${fmt(c.study.captured_at)}</span></dd></div>
    </dl>
    ${tracker(c)}
  </div>
  <div class="grid">
    <div class="card"><h2>Image</h2>${c.study.image_url ? `<div class="xray-frame"><img class="xray" src="${esc(c.study.image_url)}" alt="Chest X-ray"></div>` : `<div class="empty-media">${icon("image")}<p>No image stored (score supplied by an external reader or demo data).</p></div>`}</div>
    <div class="card"><h2>AI result</h2>${aiBody}</div>
  </div>
  ${c.can_read ? `<div class="card"><h2>Your read</h2>
    <p class="muted">Do you agree this person needs a confirmatory test?</p>
    <label>Reason (required if you disagree)<textarea id="reason" rows="2" placeholder="e.g. old healed scarring only"></textarea></label>
    <div class="actions"><button class="primary" data-read="agree">${icon("check")}Agree: refer for confirmatory test</button>
    <button class="danger" data-read="disagree">Disagree: close case</button></div>
    <p class="recorded">${icon(seen ? "eye" : "eyeOff")}${seen ? "You opened the AI result before deciding; this is recorded." : "You have not opened the AI result; this is recorded."}</p></div>` : ""}
  ${c.actions_for_me.length ? `<div class="card"><h2>Next step</h2>
    <p class="muted">Record what happened. The case moves on and the next person is told.</p>
    <label>Note (optional)<input type="text" id="note" placeholder="e.g. visited at home"></label>
    <div class="actions">${c.actions_for_me.map((a) => `<button data-act="${a}" class="${forward.includes(a) ? "primary" : ""}">${esc(nice(a))}</button>`).join("")}</div></div>` : ""}
  ${c.allowed_actions.length ? `<div class="card"><h2>Message the person</h2>${p.consent_contact && p.has_phone ? `
    <p class="notice">${icon("shield")} Messages never mention the disease, the test or results. Nothing is sent yet: messages are queued.</p>
    <div class="row"><label>Template<select id="tpl"></select></label><label>Channel<select id="chan"><option>sms</option><option>voice</option><option>whatsapp</option></select></label></div>
    <div id="tplfields" class="row"></div><div class="actions"><button id="queue">${icon("message")}Queue message</button></div>` : `<p class="muted">No consent to contact, or no phone number.</p>`}
    ${c.messages.map((m) => `<div class="message">${icon("message")}<div><span class="pill plain">${esc(m.channel)} · ${esc(m.status)}</span><p style="margin:6px 0 0">${esc(m.body)}</p></div></div>`).join("")}</div>` : ""}
  <div class="card"><h2>History</h2><div class="table-wrap"><table class="list"><thead><tr><th>When</th><th>Event</th><th>Change</th><th>By</th></tr></thead><tbody>
    ${c.events.map((e) => `<tr><td data-label="When">${fmt(e.created_at)}</td><td data-label="Event">${esc(nice(e.kind))}${e.detail && e.detail.action ? ` (${esc(label(e.detail.action))})` : ""}</td>
      <td data-label="Change">${esc(label(e.from_state))}${e.to_state ? " → " + esc(label(e.to_state)) : ""}</td><td data-label="By">${e.actor_id ? "Staff #" + e.actor_id : "System"}</td></tr>`).join("")}</tbody></table></div></div>`;

  const rerender = () => render();
  if ($("#reveal")) $("#reveal").onclick = () => { state.aiSeen[id] = true; rerender(); };
  if ($("#claim")) $("#claim").onclick = async () => { await api(`/cases/${id}/assign`, { body: { assignee_id: state.me.id } }); toast("Case assigned to you."); rerender(); };
  v.querySelectorAll("[data-read]").forEach((b) => (b.onclick = async () => {
    await api(`/cases/${id}/read`, { body: { decision: b.dataset.read, ai_shown_first: seen, reason: $("#reason").value || null } });
    toast("Read recorded."); location.hash = "#/";
  }));
  v.querySelectorAll("[data-act]").forEach((b) => (b.onclick = async () => {
    await api(`/cases/${id}/actions`, { body: { action: b.dataset.act, note: $("#note").value || null } });
    toast(`Recorded: ${label(b.dataset.act)}.`); rerender();
  }));
  if ($("#tpl")) {
    const templates = await api("/message-templates");
    $("#tpl").innerHTML = templates.map((t) => `<option value="${esc(t.id)}">${esc(t.id)}</option>`).join("");
    const showFields = () => {
      const t = templates.find((x) => x.id === $("#tpl").value);
      $("#tplfields").innerHTML = t.fields.map((f) => `<label>${esc(nice(f))}<input type="text" data-field="${esc(f)}"></label>`).join("");
    };
    $("#tpl").onchange = showFields; showFields();
    $("#queue").onclick = async () => {
      const fields = {}; v.querySelectorAll("[data-field]").forEach((i) => (fields[i.dataset.field] = i.value));
      await api(`/cases/${id}/messages`, { body: { template_id: $("#tpl").value, channel: $("#chan").value, fields } });
      toast("Message queued."); rerender();
    };
  }
});

route(/^#\/screen$/, async (v) => {
  setTitle("New screening");
  v.innerHTML = pageHead("New screening", "Find or register the person, then upload their chest X-ray. The AI reads it in under a minute.")
  + `<div class="grid">
   <div class="card"><h2>1. Find the person</h2>
     <label>Search by name or ID<input type="search" id="q" placeholder="e.g. DEMO-0001" autocomplete="off"></label><div id="found" aria-live="polite"></div>
     <details class="subpanel"><summary>Register a new person</summary>
       <div class="row"><label>ID at this site<input type="text" id="ref"></label><label>Name<input type="text" id="pname" autocomplete="off"></label></div>
       <div class="row"><label>Age<input type="number" id="age" min="0" max="130" inputmode="numeric"></label><label>Sex<select id="sex"><option value="">—</option><option>female</option><option>male</option><option>other</option></select></label></div>
       <div class="row"><label>Phone<input type="text" id="phone" inputmode="tel" autocomplete="off"></label><label>Language<select id="lang"><option value="en">English</option><option value="hi">Hindi</option></select></label></div>
       <label class="check"><input type="checkbox" id="prior">Previously treated for TB</label>
       <label class="check"><input type="checkbox" id="consent">Consents to be contacted by phone</label>
       <div class="actions"><button id="register">Register</button></div></details>
   </div>
   <div class="card"><h2>2. Upload the X-ray</h2>
     <p id="chosen" class="callout" style="background:var(--surface-2)">${icon("user")}<span class="muted">No person selected.</span></p>
     <label>View<select id="xrayView"><option>PA</option><option>AP</option><option>LATERAL</option></select></label>
     <label>Image (PNG or JPEG, up to 20 MB)<input type="file" id="file" accept="image/png,image/jpeg"></label>
     <div class="actions"><button class="primary" id="upload" disabled>${icon("upload")}Upload and read</button></div>
     <div id="progress" aria-live="polite"></div></div></div>`;
  let person = null;
  const SHOW = 8;
  const choose = (p) => {
    person = p;
    $("#chosen").className = "callout ok";
    $("#chosen").innerHTML = `${icon("checkCircle")}<span>Selected: <b>${esc(p.display_name)}</b> (${esc(p.external_ref)})</span>`;
    $("#upload").disabled = false;
  };
  const search = async () => {
    const rows = await api(`/persons?q=${encodeURIComponent($("#q").value)}`);
    $("#found").innerHTML = rows.length ? `<table>${rows.slice(0, SHOW).map((p, i) => `<tr><td>${esc(p.display_name)}<span class="person-ref">${esc(p.external_ref)}${p.age_years != null ? ` · age ${p.age_years}` : ""}</span></td><td class="num"><button class="small" data-i="${i}">Select</button></td></tr>`).join("")}</table>
      ${rows.length > SHOW ? `<p class="muted small">Showing ${SHOW} of ${rows.length}. Type to narrow the list.</p>` : ""}` : `<p class="muted">No match. Register them below.</p>`;
    $("#found").querySelectorAll("[data-i]").forEach((b) => (b.onclick = () => choose(rows[b.dataset.i])));
  };
  let timer; $("#q").oninput = () => { clearTimeout(timer); timer = setTimeout(search, 250); };
  await search();
  $("#register").onclick = async () => {
    const p = await api("/persons", { body: {
      external_ref: $("#ref").value, display_name: $("#pname").value, age_years: $("#age").value ? Number($("#age").value) : null,
      sex: $("#sex").value || null, phone: $("#phone").value || null, preferred_language: $("#lang").value,
      prior_tb: $("#prior").checked, consent_contact: $("#consent").checked } });
    toast("Registered."); choose(p);
  };
  $("#upload").onclick = async () => {
    const file = $("#file").files[0];
    if (!file) return toast("Choose an image first.", true);
    const prog = $("#progress"); $("#upload").disabled = true;
    const step = (t) => (prog.innerHTML = spinner(t));
    try {
      step("Creating study…");
      const study = await api("/studies", { body: { person_id: person.id, view: $("#xrayView").value } });
      const form = await api(`/studies/${study.id}/upload`, { body: { content_type: file.type } });
      step("Uploading…");
      const fd = new FormData();
      Object.entries(form.fields).forEach(([k, val]) => fd.append(k, val));
      fd.append("file", file);
      const up = await fetch(form.url, { method: "POST", body: fd, headers: form.url.startsWith("/") ? await authHeader() : {} });
      if (!up.ok) throw new Error(`upload failed (${up.status})`);
      step("Reading the image… (the first read after a quiet period can take up to a minute)");
      for (let i = 0; i < 60; i++) {
        const s = await api(`/studies/${study.id}`);
        if (s.status === "read") { prog.innerHTML = `<p class="callout ok">${icon("checkCircle")}<span>Done. <a href="#/case/${s.case_id}">Open case #${s.case_id}</a></span></p>`; return; }
        if (s.status === "failed") { prog.innerHTML = `<p class="callout error">${icon("alert")}<span>${esc(s.error)}</span></p>`; return; }
        await new Promise((r) => setTimeout(r, 2000));
      }
      prog.innerHTML = `<p class="callout warn">${icon("clock")}<span>Still reading. Check Cases in a minute.</span></p>`;
    } catch (e) { prog.innerHTML = `<p class="callout error">${icon("alert")}<span>${esc(e.message)}</span></p>`; }
    finally { $("#upload").disabled = false; }
  };
});

route(/^#\/dashboard$/, async (v) => {
  setTitle("Dashboard");
  const f = await api("/funnel");
  const r = f.reached, base = r.flagged || 0;
  const share = (n) => (base ? Math.round((100 * n) / base) : 0);
  const steps = [["Flagged by AI", "flagged"], ["Referred by doctor", "referred"], ["Sample collected", "sample_collected"], ["Confirmed", "confirmed"], ["Treatment started", "treatment_started"]];
  const kpi = (lbl, value, note, alert) => `<div class="kpi${alert ? " alert" : ""}"><div class="kpi-label">${lbl}</div><div class="kpi-value">${value}</div>${note ? `<div class="kpi-note">${note}</div>` : ""}</div>`;
  v.innerHTML = pageHead(`Follow-through at ${state.me.site_name}`, "How many people flagged by AI reach each step, and where the rest are.")
    + `<div class="kpis">
      ${kpi("People screened", f.screened, r.rejected_quality ? `${plural(r.rejected_quality, "image")} needed a re-take` : "")}
      ${kpi("Flagged by AI", r.flagged, f.screened ? `${Math.round((100 * r.flagged) / f.screened)}% of screened` : "")}
      ${kpi("Started treatment", r.treatment_started, base ? `${share(r.treatment_started)}% of flagged` : "")}
      ${kpi("Lost at some point", r.ever_lost, r.ever_lost ? "Can be reopened" : "")}
      ${kpi("Past deadline now", f.overdue_now, f.overdue_now ? `${icon("alert")}Needs action` : `${icon("check")}All on time`, f.overdue_now > 0)}
    </div>
    <div class="card"><h2>How far flagged people get</h2><p class="muted small">Share of the ${base} ${base === 1 ? "person" : "people"} flagged by AI who reached each step.</p>
      <ol class="funnel">${steps.map(([t, k]) => `<li title="${t}: ${r[k]} (${share(r[k])}% of flagged)"><span class="funnel-name">${t}</span>
        <span class="funnel-lane"><span class="funnel-bar" style="width:calc((100% - 92px) * ${share(r[k]) / 100})"></span><span class="funnel-val"><b>${r[k]}</b> · ${base ? share(r[k]) + "%" : "—"}</span></span></li>`).join("")}</ol>
      <details><summary>Show as table</summary><table><thead><tr><th>Step reached</th><th class="num">People</th><th class="num">Share of flagged</th></tr></thead><tbody>
        ${steps.map(([t, k]) => `<tr><td>${t}</td><td class="num">${r[k]}</td><td class="num">${base ? share(r[k]) + "%" : "—"}</td></tr>`).join("")}</tbody></table></details></div>
    <div class="grid"><div class="card"><h2>Where cases are now</h2><table>${Object.entries(f.current_state).map(([k, n]) => `<tr><td><a href="#/cases?state=${k}">${esc(nice(k))}</a></td><td class="num">${n}</td></tr>`).join("")}</table></div>
    <div class="card"><h2>How closed cases ended</h2><table>${Object.entries(f.outcomes).map(([k, n]) => `<tr><td>${esc(nice(k))}</td><td class="num">${n}</td></tr>`).join("")}</table></div></div>
    ${has("programme_officer") ? `<div class="card split"><div><h2>Deadline check</h2><p class="muted small" style="margin:0">Escalates missed deadlines and marks cases lost. Runs automatically every few hours.</p></div><button id="esc">${icon("clock")}Run deadline check now</button></div>` : ""}`;
  if ($("#esc")) $("#esc").onclick = async () => { const out = await api("/jobs/escalate", { body: {} }); toast(`${out.changed.length} case(s) escalated or marked lost.`); render(); };
});

route(/^#\/site$/, async (v) => {
  setTitle("Site settings");
  const [thresholds, staff] = await Promise.all([api("/thresholds"), api("/staff")]);
  const canSet = has("doctor", "supervisor", "programme_officer"), canStaff = has("supervisor", "programme_officer");
  v.innerHTML = pageHead("Site settings", `Thresholds and staff at ${esc(state.me.site_name)}.`)
    + `<div class="card"><h2>Thresholds</h2>
    <p class="notice">Scores from different AI readers are not comparable, so each reader has its own threshold. Calibrate on local data before real use.</p>
    <div class="table-wrap"><table><thead><tr><th>Reader</th><th class="num">Base</th><th class="num">Age 60+</th><th class="num">Prior TB</th><th>Set</th><th>Note</th></tr></thead><tbody>
    ${thresholds.map((t) => `<tr class="${t.in_force ? "" : "muted"}"><td>${esc(t.source)}${t.in_force ? ` <span class="pill o-treatment_started">in force</span>` : ""}</td><td class="num">${t.base}</td><td class="num">${t.age_60_plus ?? "—"}</td><td class="num">${t.prior_tb ?? "—"}</td><td>${fmt(t.created_at)}</td><td>${esc(t.note)}</td></tr>`).join("")}</tbody></table></div>
    ${canSet ? `<div class="subpanel"><h3>Set a new version</h3><div class="row"><label>Reader<input type="text" id="src" value="xrv-densenet121-res224-all"></label><label>Base<input type="number" step="0.01" id="tb"></label><label>Age 60+<input type="number" step="0.01" id="t60"></label><label>Prior TB<input type="number" step="0.01" id="tp"></label></div>
      <label>Why (calibration data, date)<input type="text" id="tnote"></label><div class="actions"><button id="saveT" class="primary">Save threshold</button></div></div>` : ""}</div>
    ${canSet ? calibrationCard() : ""}
    <div class="card"><h2>Staff</h2><div class="table-wrap"><table class="list"><thead><tr><th>#</th><th>Name</th><th>Role</th><th>Sign-in</th></tr></thead><tbody>
    ${staff.map((s) => `<tr><td data-label="#">${s.id}</td><td data-label="Name">${esc(s.name)}</td><td data-label="Role">${esc(nice(s.role))}</td><td data-label="Sign-in">${esc(s.login || "—")}</td></tr>`).join("")}</tbody></table></div>
    ${canStaff ? `<div class="subpanel"><h3>Add staff</h3><div class="row"><label>Name<input type="text" id="sname"></label><label>Role<select id="srole">${["radiographer", "doctor", "health_worker", "supervisor", "programme_officer"].map((r) => `<option value="${r}">${nice(r)}</option>`).join("")}</select></label><label>Sign-in username<input type="text" id="slogin"></label></div>
      <p class="notice" style="margin-top:12px">An administrator also creates the matching sign-in account (tools/add_user.py).</p><div class="actions"><button id="saveS">Add</button></div></div>` : ""}</div>`;
  const num = (sel) => ($(sel).value === "" ? null : Number($(sel).value));
  if ($("#saveT")) $("#saveT").onclick = async () => { await api("/thresholds", { body: { source: $("#src").value, base: num("#tb"), age_60_plus: num("#t60"), prior_tb: num("#tp"), note: $("#tnote").value || null } }); toast("Threshold saved."); render(); };
  if (canSet) wireCalibration();
  if ($("#saveS")) $("#saveS").onclick = async () => { await api("/staff", { body: { name: $("#sname").value, role: $("#srole").value, login: $("#slogin").value || null } }); toast("Staff added."); render(); };
});

// ---------- threshold calibration ----------
const pct = (x) => (x == null ? "—" : `${Math.round(x * 100)}%`);
const ci = (a) => (a ? ` <span class="muted">(${pct(a[0])}–${pct(a[1])})</span>` : "");

function calibrationCard() {
  return `<div class="card"><h2>Calibrate a threshold</h2>
    <p class="notice">Use data where <b>everyone</b> got a confirmatory test, whatever their AI score. Outcomes from routine follow-up only cover flagged people and overstate sensitivity.</p>
    <p class="muted small" style="margin-top:10px">CSV with a header: <code>score,label</code> and optionally <code>age,prior_tb</code>. Label is 1/0, yes/no or positive/negative. Nothing is saved until you save a threshold above.</p>
    <div class="row"><label>Reader<input type="text" id="calSrc" value="xrv-densenet121-res224-all"></label>
      <label>Sensitivity target<input type="number" id="calTarget" value="0.90" min="0.5" max="0.99" step="0.01"></label>
      <label>CSV file<input type="file" id="calFile" accept=".csv,text/csv"></label></div>
    <label>Or paste CSV<textarea id="calCsv" rows="4" placeholder="score,label,age,prior_tb&#10;0.91,1,64,0&#10;0.12,0,31,0"></textarea></label>
    <div class="actions"><button id="calRun" class="primary">Analyse</button><button id="calExample">Load synthetic example</button></div>
    <div id="calOut" aria-live="polite"></div></div>`;
}

function exampleCsv(n = 1500) {
  let seed = 42;
  const rand = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
  const gauss = () => Math.sqrt(-2 * Math.log(rand() + 1e-12)) * Math.cos(2 * Math.PI * rand());
  const lines = ["score,label,age,prior_tb"];
  for (let i = 0; i < n; i++) {
    const pos = rand() < 0.12, age = 15 + Math.floor(rand() * 70), prior = rand() < 0.1;
    const mean = pos ? (age >= 60 ? 0.55 : 0.7) : 0.3;
    lines.push(`${Math.min(1, Math.max(0, mean + 0.13 * gauss())).toFixed(3)},${pos ? 1 : 0},${age},${prior ? 1 : 0}`);
  }
  return lines.join("\n");
}

function rocSvg(curve, chosen) {
  const pts = [[0, 0], ...curve.filter((p) => p.sensitivity != null && p.specificity != null).map((p) => [1 - p.specificity, p.sensitivity]).reverse(), [1, 1]];
  const X = (x) => 34 + x * 180, Y = (y) => 196 - y * 180;
  const xy = ([x, y]) => `${X(x).toFixed(1)},${Y(y).toFixed(1)}`;
  const ticks = [0, 0.5, 1].map((t) => `<text x="${X(t)}" y="212" font-size="10" text-anchor="middle" fill="#5b6578">${t}</text><text x="28" y="${Y(t) + 3}" font-size="10" text-anchor="end" fill="#5b6578">${t}</text>`).join("");
  let mark = "";
  if (chosen) {
    const cx = X(1 - chosen.specificity), cy = Y(chosen.sensitivity);
    mark = `<circle cx="${cx}" cy="${cy}" r="5" fill="#141a26" stroke="#fff" stroke-width="2"><title>Recommended threshold ${chosen.threshold}: sensitivity ${pct(chosen.sensitivity)}, specificity ${pct(chosen.specificity)}</title></circle>
      <text x="${cx + 9}" y="${cy + 14}" font-size="10" fill="#141a26">threshold ${chosen.threshold}</text>`;
  }
  return `<svg viewBox="0 0 230 236" width="260" height="267" role="img" aria-label="ROC curve; the dark dot is the recommended threshold">
    <line x1="${X(0)}" y1="${Y(0)}" x2="${X(1)}" y2="${Y(0)}" stroke="#cfd5df"/><line x1="${X(0)}" y1="${Y(0)}" x2="${X(0)}" y2="${Y(1)}" stroke="#cfd5df"/>
    <line x1="${X(0)}" y1="${Y(0)}" x2="${X(1)}" y2="${Y(1)}" stroke="#9aa3b2" stroke-width="1.5" stroke-dasharray="6 4"/>
    <polyline points="${pts.map(xy).join(" ")}" fill="none" stroke="#2370cd" stroke-width="2" stroke-linejoin="round"/>${mark}${ticks}
    <text x="${X(0.5)}" y="230" font-size="10" text-anchor="middle" fill="#3d4656">1 − specificity</text>
    <text x="10" y="${Y(0.5)}" font-size="10" text-anchor="middle" fill="#3d4656" transform="rotate(-90 10 ${Y(0.5)})">sensitivity</text></svg>`;
}

function calibrationResult(out) {
  const groups = [["Everyone", out.all], ["Age 60+", out.subgroups.age_60_plus], ["Prior TB", out.subgroups.prior_tb]].filter(([, g]) => g);
  const row = ([name, g]) => {
    const r = g.recommended;
    return `<tr><td><b>${name}</b></td><td class="num">${g.n}</td><td class="num">${g.positives}</td><td class="num">${g.auc ?? "—"}</td>
      <td class="num"><b>${r ? r.threshold : "—"}</b></td><td>${r ? pct(r.sensitivity) + ci(r.sensitivity_ci) : "—"}</td>
      <td>${r ? pct(r.specificity) + ci(r.specificity_ci) : "—"}</td><td class="num">${r ? pct(r.flag_rate) : "—"}</td>
      <td>${r ? (r.meets_targets ? `<span class="ok">${icon("check")} yes</span>` : `<span class="warn">${icon("alert")} no</span>`) : "—"}</td></tr>`;
  };
  const s = out.suggested;
  return `<div class="subpanel"><h3>Result for ${esc(out.source)}</h3>
    ${out.warnings.map((w) => `<p class="callout warn">${icon("alert")}<span>${esc(w)}</span></p>`).join("")}
    <div class="cal-top"><div>${rocSvg(out.all.curve, out.all.recommended)}</div>
    <div><p class="callout ok">${icon("checkCircle")}<span>Suggested rule: base <b>${s.base}</b>, age 60+ <b>${s.age_60_plus ?? "same as base"}</b>, prior TB <b>${s.prior_tb ?? "same as base"}</b>.</span></p>
    <p class="muted small">Threshold = the highest score cut-off that still reaches ${pct(out.targets.min_sensitivity)} sensitivity. WHO target: ≥${pct(out.targets.min_sensitivity)} sensitivity and ≥${pct(out.targets.min_specificity)} specificity.</p>
    <button id="calUse">Copy into "Set a new version"</button></div></div>
    <div class="table-wrap"><table><thead><tr><th>Group</th><th class="num">People</th><th class="num">Positive</th><th class="num">AUC</th><th class="num">Threshold</th><th>Sensitivity (95% CI)</th><th>Specificity (95% CI)</th><th class="num">Flagged</th><th>WHO target</th></tr></thead><tbody>
      ${groups.map(row).join("")}</tbody></table></div></div>`;
}

function wireCalibration() {
  $("#calExample").onclick = () => { $("#calCsv").value = exampleCsv(); toast("Loaded 1,500 synthetic rows."); };
  $("#calFile").onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    if (f.size > 5_000_000) { toast("File is larger than 5 MB.", true); return; }
    $("#calCsv").value = await f.text();
  };
  $("#calRun").onclick = async () => {
    const out = $("#calOut");
    out.innerHTML = spinner("Analysing…");
    try {
      const res = await api("/thresholds/calibrate", { body: { source: $("#calSrc").value, csv: $("#calCsv").value, min_sensitivity: Number($("#calTarget").value) } });
      out.innerHTML = calibrationResult(res);
      $("#calUse").onclick = () => {
        const s = res.suggested;
        $("#src").value = res.source; $("#tb").value = s.base; $("#t60").value = s.age_60_plus ?? ""; $("#tp").value = s.prior_tb ?? ""; $("#tnote").value = s.note;
        $("#tb").scrollIntoView({ behavior: "smooth", block: "center" });
        toast("Review the values, then press Save threshold.");
      };
    } catch (e) { out.innerHTML = `<p class="callout error" style="margin-top:12px">${icon("alert")}<span>${esc(e.message)}</span></p>`; }
  };
}

async function devPicker(v) {
  setTitle("Sign in");
  const staff = await api("/dev/staff");
  v.innerHTML = `<div class="hero" style="max-width:820px">${LOGO}<h1>Choose who to sign in as</h1>
    <p>Local development: pick a staff member to act as.${staff.length ? "" : " No staff yet: run <code>python -m followthrough.demo</code>."}</p>
    <div class="people">${staff.map((s) => `<button class="person-btn" data-id="${s.id}"><span class="avatar" aria-hidden="true">${esc(initials(s.name))}</span><span><b>${esc(s.name)}</b><span>${esc(nice(s.role))} · site ${s.site_id}</span></span></button>`).join("")}</div></div>`;
  v.querySelectorAll("[data-id]").forEach((b) => (b.onclick = () => { localStorage.setItem("dev_staff_id", b.dataset.id); location.hash = "#/"; location.reload(); }));
}

function signInPage(v) {
  setTitle("Sign in");
  v.innerHTML = `<div class="hero">${LOGO}<h1>Followthrough</h1>
    <p>From an AI flag on a chest X-ray to a confirmed diagnosis and treatment, with nobody lost in between.</p>
    <ul>
      <li>${icon("route")}<span>Every flagged person gets a named owner and a deadline at each step.</span></li>
      <li>${icon("eyeOff")}<span>Doctors form their own view before they see the AI result.</span></li>
      <li>${icon("shield")}<span>Messages to patients never mention the disease.</span></li>
    </ul>
    <button class="primary" id="signin" style="min-width:200px">Sign in</button></div>`;
  $("#signin").onclick = login;
}

// Page loads run one at a time, so a slow earlier page can never overwrite
// the page the user navigated to last (each load reads the current hash).
let renderQueue = Promise.resolve();
function render(fromNav) {
  renderQueue = renderQueue.then(() => renderNow(fromNav), () => renderNow(fromNav));
  return renderQueue;
}

async function renderNow(fromNav) {
  const v = $("#view");
  const hash = location.hash || "#/";
  const path = hash.split("?")[0];
  for (const [re, fn] of routes) {
    const m = path.match(re);
    if (m) {
      setNav(path);
      if (fromNav) v.innerHTML = spinner("Loading…");
      try { await fn(v, m); } catch (e) {
        // Signed out meanwhile (the session ran out): offer sign-in, not a dead end.
        if (e.status === 401 && state.cfg.auth !== "dev") return signInPage(v);
        v.innerHTML = `<div class="card"><p class="callout error">${icon("alert")}<span>${esc(e.message)}</span></p><button id="retry">Try again</button></div>`;
        $("#retry").onclick = () => render(true);
      }
      if (fromNav) { const h = v.querySelector("h1"); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); } window.scrollTo(0, 0); }
      return;
    }
  }
  setNav(path); setTitle("Not found");
  v.innerHTML = `<div class="card empty"><h1>Page not found.</h1><p><a href="#/">Go to my tasks</a></p></div>`;
}

window.addEventListener("unhandledrejection", (e) => { e.preventDefault(); toast(e.reason && e.reason.message ? e.reason.message : String(e.reason), true); });

(async function main() {
  const v = $("#view");
  try {
    state.cfg = await fetch("/config.json", { cache: "no-store" }).then((r) => r.json());
    if (state.cfg.auth !== "dev") await finishLoginIfReturning();
    try {
      state.me = await api("/me");
    } catch (e) {
      if (e.status === 401 || (state.cfg.auth === "dev" && e.status === 403)) {
        if (state.cfg.auth === "dev") return devPicker(v);
        return signInPage(v);
      }
      throw e;
    }
    window.addEventListener("hashchange", () => render(true));
    await render();
  } catch (e) {
    v.innerHTML = `<div class="card"><p class="callout error">${icon("alert")}<span>${esc(e.message)}</span></p></div>`;
  }
})();
