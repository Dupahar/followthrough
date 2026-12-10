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
function toast(msg, isError) {
  let t = $("#toast");
  if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.appendChild(t); }
  t.textContent = msg; t.style.background = isError ? "#b42318" : "#1d2433"; t.style.display = "block";
  clearTimeout(t._h); t._h = setTimeout(() => (t.style.display = "none"), 5000);
}
const has = (...roles) => state.me && roles.includes(state.me.role);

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
  $("#nav").innerHTML = links.map(([h, t]) => `<a href="${h}" class="${h === active ? "active" : ""}">${t}</a>`).join("");
  $("#who").innerHTML = `${esc(state.me.name)} · ${esc(label(state.me.role))} · ${esc(state.me.site_name)} <button id="logout">Sign out</button>`;
  $("#logout").onclick = logout;
}

function caseRows(cases, empty) {
  if (!cases.length) return `<p class="muted">${empty}</p>`;
  return `<table><tr><th>Case</th><th>Person</th><th>Step</th><th>Due</th><th>Escalated</th></tr>${cases.map((c) => `
    <tr><td><a href="#/case/${c.id}">#${c.id}</a></td>
    <td>${esc(c.person_name)} <span class="muted">${esc(c.person_ref)}</span></td>
    <td><span class="pill">${esc(label(c.state))}</span>${c.outcome ? ` <span class="pill">${esc(label(c.outcome))}</span>` : ""}${c.lost_from ? ` <span class="muted">from ${esc(label(c.lost_from))}</span>` : ""}</td>
    <td class="${overdue(c.due_at) ? "overdue" : ""}">${fmt(c.due_at)}</td>
    <td>${c.escalation_level || ""}</td></tr>`).join("")}</table>`;
}

route(/^#?\/?$/, async (v) => {
  const tasks = await api("/tasks");
  v.innerHTML = `<div class="card"><h2>Waiting on you</h2>
    <p class="muted">${tasks.length} open task${tasks.length === 1 ? "" : "s"}, soonest deadline first.</p>${caseRows(tasks, "Nothing waiting on you.")}</div>`;
});

route(/^#\/cases$/, async (v) => {
  const filter = new URLSearchParams(location.hash.split("?")[1] || "").get("state") || "";
  v.innerHTML = `<div class="card"><h2>Cases at this site</h2>
    <label>Step <select id="st"><option value="">All</option>${["flagged", "referred", "sample_collected", "confirmed", "lost", "rejected_quality", "closed", "routine"].map((s) => `<option ${s === filter ? "selected" : ""} value="${s}">${label(s)}</option>`).join("")}</select></label>
    <div id="list"><p class="muted">Loading…</p></div></div>`;
  const load = async (s) => { $("#list").innerHTML = caseRows(await api("/cases" + (s ? `?state=${s}` : "")), "No cases."); };
  $("#st").onchange = (e) => load(e.target.value);
  await load(filter);
});

route(/^#\/case\/(\d+)$/, async (v, [, id]) => {
  const c = await api(`/cases/${id}`);
  const ai = c.ai_result;
  const seen = !!state.aiSeen[id];
  const p = c.person;
  v.innerHTML = `
  <p><a href="#/">← My tasks</a></p>
  <div class="card">
    <h2>Case #${c.id} <span class="pill">${esc(label(c.state))}</span>${c.outcome ? ` <span class="pill">${esc(label(c.outcome))}</span>` : ""}</h2>
    <p>${esc(p.display_name)} <span class="muted">(${esc(p.external_ref)}), age ${p.age_years ?? "unknown"}${p.sex ? ", " + esc(p.sex) : ""}${p.prior_tb ? ", previously treated for TB" : ""}</span></p>
    <p class="muted">Study #${c.study.id}, ${esc(c.study.view)} view, ${fmt(c.study.captured_at)}. Waiting on: ${esc(label(c.owner_role) || "nobody")}${c.assignee_id ? ` (staff #${c.assignee_id})` : ""}. Due: <span class="${overdue(c.due_at) ? "overdue" : ""}">${fmt(c.due_at)}</span>${c.escalation_level ? `, escalated ×${c.escalation_level}` : ""}</p>
    ${c.allowed_actions.length && !c.assignee_id && (c.owner_role === state.me.role || has("supervisor", "programme_officer")) ? `<button id="claim">Take this case</button>` : ""}
  </div>
  <div class="grid">
    <div class="card"><h3>Image</h3>${c.study.image_url ? `<img class="xray" src="${esc(c.study.image_url)}" alt="Chest X-ray">` : `<p class="muted">No image stored (score supplied by an external reader or demo data).</p>`}</div>
    <div class="card"><h3>AI result</h3>
      ${!ai ? `<p class="muted">None.</p>` : !seen ? `<p class="muted">Hidden so you can form your own view first. Opening it is recorded with your read.</p><button id="reveal">Show AI result</button>` : `
        <p>Score <b>${ai.score == null ? "—" : ai.score.toFixed(2)}</b> against threshold <b>${ai.threshold_used == null ? "—" : ai.threshold_used.toFixed(2)}</b>
          <span class="muted">(${esc((ai.threshold_rules || []).join(", "))}; threshold version ${ai.threshold_version_id})</span></p>
        ${ai.details && ai.details.top_finding ? `<p>Strongest finding: ${esc(ai.details.top_finding)}</p>` : ""}
        <p class="muted">${esc(ai.source)} · ${esc(ai.model_version)} · image quality ${ai.quality_ok ? "passed" : "failed"}</p>
        ${(ai.warnings || []).map((w) => `<p class="warn">${esc(w)}</p>`).join("")}
        ${(ai.details && ai.details.quality_reasons || []).map((w) => `<p class="warn">${esc(w)}</p>`).join("")}
        ${ai.heatmap_url ? `<img class="xray" src="${esc(ai.heatmap_url)}" alt="Areas that drove the score">` : ""}
        ${ai.details && ai.details.findings ? `<details><summary>All finding scores</summary><table>${Object.entries(ai.details.findings).sort((a, b) => b[1] - a[1]).map(([k, s]) => `<tr><td>${esc(k)}</td><td>${s.toFixed(2)}</td></tr>`).join("")}</table></details>` : ""}
        <p class="notice">The score supports, and does not replace, clinical judgement. The built-in demo model is not validated for TB.</p>`}
    </div>
  </div>
  ${c.can_read ? `<div class="card"><h3>Your read</h3>
    <label>Reason (required if you disagree)<textarea id="reason" rows="2"></textarea></label>
    <p class="muted">${seen ? "You opened the AI result before deciding; this is recorded." : "You have not opened the AI result; this is recorded."}</p>
    <button class="primary" data-read="agree">Agree: refer for confirmatory test</button>
    <button data-read="disagree">Disagree: close case</button></div>` : ""}
  ${c.actions_for_me.length ? `<div class="card"><h3>Next step</h3>
    <label>Note (optional)<input type="text" id="note"></label>
    ${c.actions_for_me.map((a) => `<button data-act="${a}">${esc(label(a))}</button>`).join("")}</div>` : ""}
  ${c.allowed_actions.length ? `<div class="card"><h3>Message the person</h3>${p.consent_contact && p.has_phone ? `
    <p class="notice">Messages never mention the disease, the test or results. Nothing is sent yet: messages are queued.</p>
    <div class="row"><label>Template<select id="tpl"></select></label><label>Channel<select id="chan"><option>sms</option><option>voice</option><option>whatsapp</option></select></label></div>
    <div id="tplfields" class="row"></div><button id="queue">Queue message</button>` : `<p class="muted">No consent to contact, or no phone number.</p>`}
    ${c.messages.map((m) => `<p><span class="pill">${esc(m.channel)} · ${esc(m.status)}</span> ${esc(m.body)}</p>`).join("")}</div>` : ""}
  <div class="card"><h3>History</h3><table><tr><th>When</th><th>Event</th><th>Change</th><th>By</th></tr>
    ${c.events.map((e) => `<tr><td>${fmt(e.created_at)}</td><td>${esc(label(e.kind))}${e.detail && e.detail.action ? ` (${esc(label(e.detail.action))})` : ""}</td>
      <td>${esc(label(e.from_state))}${e.to_state ? " → " + esc(label(e.to_state)) : ""}</td><td>${e.actor_id ? "#" + e.actor_id : "system"}</td></tr>`).join("")}</table></div>`;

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
      $("#tplfields").innerHTML = t.fields.map((f) => `<label>${esc(f)}<input type="text" data-field="${esc(f)}"></label>`).join("");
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
  v.innerHTML = `<div class="grid">
   <div class="card"><h2>1. Find the person</h2>
     <label>Search by name or ID<input type="text" id="q" placeholder="e.g. DEMO-0001"></label><div id="found"></div>
     <details><summary>Register a new person</summary>
       <div class="row"><label>ID at this site<input type="text" id="ref"></label><label>Name<input type="text" id="pname"></label></div>
       <div class="row"><label>Age<input type="number" id="age" min="0" max="130"></label><label>Sex<select id="sex"><option value="">—</option><option>female</option><option>male</option><option>other</option></select></label></div>
       <div class="row"><label>Phone<input type="text" id="phone"></label><label>Language<select id="lang"><option value="en">English</option><option value="hi">Hindi</option></select></label></div>
       <label><input type="checkbox" id="prior">Previously treated for TB</label>
       <label><input type="checkbox" id="consent">Consents to be contacted by phone</label>
       <button id="register">Register</button></details>
   </div>
   <div class="card"><h2>2. Upload the X-ray</h2>
     <p id="chosen" class="muted">No person selected.</p>
     <label>View<select id="view"><option>PA</option><option>AP</option><option>LATERAL</option></select></label>
     <label>Image (PNG or JPEG, up to 20 MB)<input type="file" id="file" accept="image/png,image/jpeg"></label>
     <button class="primary" id="upload" disabled>Upload and read</button>
     <div id="progress"></div></div></div>`;
  let person = null;
  const choose = (p) => { person = p; $("#chosen").innerHTML = `Selected: <b>${esc(p.display_name)}</b> (${esc(p.external_ref)})`; $("#upload").disabled = false; };
  const search = async () => {
    const rows = await api(`/persons?q=${encodeURIComponent($("#q").value)}`);
    $("#found").innerHTML = rows.length ? `<table>${rows.map((p, i) => `<tr><td>${esc(p.display_name)}</td><td class="muted">${esc(p.external_ref)}</td><td><button data-i="${i}">Select</button></td></tr>`).join("")}</table>` : `<p class="muted">No match.</p>`;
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
    try {
      prog.innerHTML = `<p class="muted">Creating study…</p>`;
      const study = await api("/studies", { body: { person_id: person.id, view: $("#view").value } });
      const form = await api(`/studies/${study.id}/upload`, { body: { content_type: file.type } });
      prog.innerHTML = `<p class="muted">Uploading…</p>`;
      const fd = new FormData();
      Object.entries(form.fields).forEach(([k, val]) => fd.append(k, val));
      fd.append("file", file);
      const up = await fetch(form.url, { method: "POST", body: fd, headers: form.url.startsWith("/") ? await authHeader() : {} });
      if (!up.ok) throw new Error(`upload failed (${up.status})`);
      prog.innerHTML = `<p class="muted">Reading the image… (the first read after a quiet period can take up to a minute)</p>`;
      for (let i = 0; i < 60; i++) {
        const s = await api(`/studies/${study.id}`);
        if (s.status === "read") { prog.innerHTML = `<p class="ok">Done. <a href="#/case/${s.case_id}">Open case #${s.case_id}</a></p>`; return; }
        if (s.status === "failed") { prog.innerHTML = `<p class="error">${esc(s.error)}</p>`; return; }
        await new Promise((r) => setTimeout(r, 2000));
      }
      prog.innerHTML = `<p class="warn">Still reading. Check Cases in a minute.</p>`;
    } catch (e) { prog.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
    finally { $("#upload").disabled = false; }
  };
});

route(/^#\/dashboard$/, async (v) => {
  const f = await api("/funnel");
  const r = f.reached, base = r.flagged || 1;
  const steps = [["Flagged by AI", "flagged"], ["Referred by doctor", "referred"], ["Sample collected", "sample_collected"], ["Confirmed", "confirmed"], ["Treatment started", "treatment_started"]];
  v.innerHTML = `<div class="card"><h2>Follow-through at ${esc(state.me.site_name)}</h2>
    <p class="muted">${f.screened} people screened · ${r.rejected_quality} images needed a re-take · ${r.ever_lost} cases lost at some point · <span class="${f.overdue_now ? "overdue" : ""}">${f.overdue_now} past deadline now</span></p>
    <table><tr><th>Step reached</th><th>People</th><th style="width:45%">Share of flagged</th></tr>
    ${steps.map(([t, k]) => `<tr><td>${t}</td><td>${r[k]}</td><td><div class="bar" style="width:${Math.round((100 * r[k]) / base)}%"></div> <span class="muted">${r.flagged ? Math.round((100 * r[k]) / base) + "%" : "—"}</span></td></tr>`).join("")}
    </table></div>
    <div class="grid"><div class="card"><h3>Where cases are now</h3><table>${Object.entries(f.current_state).map(([k, n]) => `<tr><td><a href="#/cases?state=${k}">${esc(label(k))}</a></td><td>${n}</td></tr>`).join("")}</table></div>
    <div class="card"><h3>How closed cases ended</h3><table>${Object.entries(f.outcomes).map(([k, n]) => `<tr><td>${esc(label(k))}</td><td>${n}</td></tr>`).join("")}</table></div></div>
    ${has("programme_officer") ? `<div class="card"><button id="esc">Run deadline check now</button> <span class="muted">Runs automatically every few hours.</span></div>` : ""}`;
  if ($("#esc")) $("#esc").onclick = async () => { const out = await api("/jobs/escalate", { body: {} }); toast(`${out.changed.length} case(s) escalated or marked lost.`); render(); };
});

route(/^#\/site$/, async (v) => {
  const [thresholds, staff] = await Promise.all([api("/thresholds"), api("/staff")]);
  const canSet = has("doctor", "supervisor", "programme_officer"), canStaff = has("supervisor", "programme_officer");
  v.innerHTML = `<div class="card"><h2>Thresholds</h2>
    <p class="notice">Scores from different AI readers are not comparable, so each reader has its own threshold. Calibrate on local data before real use.</p>
    <table><tr><th>Reader</th><th>Base</th><th>Age 60+</th><th>Prior TB</th><th>Set</th><th>Note</th></tr>
    ${thresholds.map((t) => `<tr class="${t.in_force ? "" : "muted"}"><td>${esc(t.source)}${t.in_force ? ` <span class="pill">in force</span>` : ""}</td><td>${t.base}</td><td>${t.age_60_plus ?? "—"}</td><td>${t.prior_tb ?? "—"}</td><td>${fmt(t.created_at)}</td><td>${esc(t.note)}</td></tr>`).join("")}</table>
    ${canSet ? `<h3>Set a new version</h3><div class="row"><label>Reader<input type="text" id="src" value="xrv-densenet121-res224-all"></label><label>Base<input type="number" step="0.01" id="tb"></label><label>Age 60+<input type="number" step="0.01" id="t60"></label><label>Prior TB<input type="number" step="0.01" id="tp"></label></div>
      <label>Why (calibration data, date)<input type="text" id="tnote"></label><button id="saveT">Save threshold</button>` : ""}</div>
    <div class="card"><h2>Staff</h2><table><tr><th>#</th><th>Name</th><th>Role</th><th>Sign-in</th></tr>
    ${staff.map((s) => `<tr><td>${s.id}</td><td>${esc(s.name)}</td><td>${esc(label(s.role))}</td><td>${esc(s.login || "—")}</td></tr>`).join("")}</table>
    ${canStaff ? `<h3>Add staff</h3><div class="row"><label>Name<input type="text" id="sname"></label><label>Role<select id="srole">${["radiographer", "doctor", "health_worker", "supervisor", "programme_officer"].map((r) => `<option value="${r}">${label(r)}</option>`).join("")}</select></label><label>Sign-in username<input type="text" id="slogin"></label></div>
      <p class="notice">An administrator also creates the matching sign-in account (tools/add_user.py).</p><button id="saveS">Add</button>` : ""}</div>`;
  const num = (sel) => ($(sel).value === "" ? null : Number($(sel).value));
  if ($("#saveT")) $("#saveT").onclick = async () => { await api("/thresholds", { body: { source: $("#src").value, base: num("#tb"), age_60_plus: num("#t60"), prior_tb: num("#tp"), note: $("#tnote").value || null } }); toast("Threshold saved."); render(); };
  if ($("#saveS")) $("#saveS").onclick = async () => { await api("/staff", { body: { name: $("#sname").value, role: $("#srole").value, login: $("#slogin").value || null } }); toast("Staff added."); render(); };
});

async function devPicker(v) {
  const staff = await api("/dev/staff");
  v.innerHTML = `<div class="card"><h2>Sign in (local development)</h2><p class="muted">Pick a staff member to act as. ${staff.length ? "" : "No staff yet: run <code>python -m followthrough.demo</code>."}</p>
    <table>${staff.map((s) => `<tr><td>${esc(s.name)}</td><td>${esc(label(s.role))}</td><td>site ${s.site_id}</td><td><button data-id="${s.id}">Use</button></td></tr>`).join("")}</table></div>`;
  v.querySelectorAll("[data-id]").forEach((b) => (b.onclick = () => { localStorage.setItem("dev_staff_id", b.dataset.id); location.hash = "#/"; location.reload(); }));
}

async function render() {
  const v = $("#view");
  const hash = location.hash || "#/";
  const path = hash.split("?")[0];
  for (const [re, fn] of routes) {
    const m = path.match(re);
    if (m) {
      setNav(path);
      try { await fn(v, m); } catch (e) { v.innerHTML = `<div class="card error">${esc(e.message)}</div>`; }
      return;
    }
  }
  v.innerHTML = `<div class="card">Page not found.</div>`;
}

window.addEventListener("unhandledrejection", (e) => toast(e.reason && e.reason.message ? e.reason.message : String(e.reason), true));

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
        v.innerHTML = `<div class="card"><h2>Followthrough</h2><p>Tracks people flagged by chest X-ray screening until they reach a confirmatory test and treatment.</p><button class="primary" id="signin">Sign in</button></div>`;
        $("#signin").onclick = login; return;
      }
      throw e;
    }
    window.addEventListener("hashchange", render);
    await render();
  } catch (e) {
    v.innerHTML = `<div class="card error">${esc(e.message)}</div>`;
  }
})();
