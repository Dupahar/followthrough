'use strict';
// The integration's logic, with Jira and storage passed in, so it can be
// tested without an Atlassian site. src/index.js wires in the real ones.
//
// One Followthrough case = one Jira Service Management request. A request
// holds NO personal data and never names a disease: only the case number,
// the clinic, the step, the owner and the deadline.

const { timingSafeEqual } = require('node:crypto');

const STEP = {
  rejected_quality: 'X-ray needs a re-take',
  flagged: 'Waiting for the doctor\'s read',
  referred: 'Waiting for a sample',
  sample_collected: 'Waiting for the test result',
  confirmed: 'Waiting to start treatment',
  lost: 'Lost: deadlines missed',
  closed: 'Closed',
  routine: 'Routine: no follow-up needed',
};
const OWNER = {
  radiographer: 'Radiographer',
  doctor: 'Doctor',
  health_worker: 'Health worker',
  supervisor: 'Supervisor',
  programme_officer: 'Programme officer',
};
const OUTCOME = {
  treatment_started: 'treatment started',
  negative: 'follow-up completed',
  clinician_override: 'closed by the doctor',
  retaken: 'X-ray re-taken',
  declined: 'the person declined',
  transferred: 'transferred to another provider',
  below_threshold: 'no follow-up needed',
};

function secretMatches(given, expected) {
  if (typeof given !== 'string' || typeof expected !== 'string' || !expected) return false;
  const a = Buffer.from(given);
  const b = Buffer.from(expected);
  return a.length === b.length && timingSafeEqual(a, b);
}

function header(headers, name) {
  // Forge gives header values as arrays; names may differ in case.
  for (const [key, value] of Object.entries(headers || {})) {
    if (key.toLowerCase() === name) return Array.isArray(value) ? value[0] : value;
  }
  return undefined;
}

function reply(statusCode, body) {
  return { statusCode, headers: { 'Content-Type': ['application/json'] }, body: JSON.stringify(body) };
}

const caseKey = (c) => `case:${c.site_id}:${c.case_id}`;
const dueDate = (iso) => (iso ? iso.slice(0, 10) : null); // Jira's due date is a day

function summaryFor(c) {
  return `Follow-up case #${c.case_id} · ${c.site} · ${STEP[c.state] || c.state}`;
}

function descriptionFor(c, siteUrl) {
  const lines = [
    `Clinic: ${c.site}`,
    `Step: ${STEP[c.state] || c.state}`,
    `Waiting on: ${OWNER[c.owner_role] || 'nobody'}`,
    `Due: ${c.due_at ? c.due_at.replace('T', ' ').slice(0, 16) + ' UTC' : 'no deadline'}`,
  ];
  if (siteUrl) lines.push(`Open in Followthrough: ${siteUrl}#/case/${c.case_id}`);
  lines.push('This request holds no personal details. Open the case in Followthrough to act on it.');
  return lines.join('\n');
}

function labelsFor(c) {
  const labels = ['followthrough', `ft-case-${c.case_id}`, `ft-site-${c.site_id}`, `ft-step-${c.state}`];
  if (c.escalation_level > 0) labels.push('ft-escalated');
  if (c.state === 'lost') labels.push('ft-lost');
  return labels;
}

function changeNote(previous, c) {
  if (!previous) return null;
  const parts = [];
  if (previous.state !== c.state) {
    parts.push(c.open ? `Step changed: ${STEP[c.state] || c.state}.` : `Case closed: ${OUTCOME[c.outcome] || 'finished'}.`);
  }
  if (c.open && c.escalation_level > (previous.escalation_level || 0)) {
    parts.push('Deadline missed: escalated to the supervisor.');
  }
  if (c.open && previous.due_at !== c.due_at && c.due_at) parts.push(`New deadline: ${dueDate(c.due_at)}.`);
  return parts.length ? parts.join(' ') : null;
}

/** Create or update the request for one case. Returns what was done. */
async function upsertCase(c, { jira, store, config, siteUrl }) {
  const previous = await store.get(caseKey(c));
  if (!previous) {
    if (!c.open) return { case_id: c.case_id, action: 'skipped' }; // never needed a ticket
    const issueKey = await jira.createRequest({
      serviceDeskId: config.serviceDeskId,
      requestTypeId: config.requestTypeId,
      summary: summaryFor(c),
      description: descriptionFor(c, siteUrl),
    });
    await jira.updateIssue(issueKey, { duedate: dueDate(c.due_at), labels: labelsFor(c) });
    await store.set(caseKey(c), { issueKey, state: c.state, due_at: c.due_at, escalation_level: c.escalation_level });
    return { case_id: c.case_id, action: 'created', issueKey };
  }
  const note = changeNote(previous, c);
  if (!note) return { case_id: c.case_id, action: 'unchanged', issueKey: previous.issueKey };
  await jira.updateIssue(previous.issueKey, { summary: summaryFor(c), duedate: dueDate(c.due_at), labels: labelsFor(c) });
  await jira.comment(previous.issueKey, note);
  if (!c.open) await jira.resolve(previous.issueKey);
  await store.set(caseKey(c), { issueKey: previous.issueKey, state: c.state, due_at: c.due_at, escalation_level: c.escalation_level });
  return { case_id: c.case_id, action: c.open ? 'updated' : 'resolved', issueKey: previous.issueKey };
}

/** The web trigger: `cursor`, `configure` and `upsert` operations. */
async function handleSync(event, deps) {
  if (event.method !== 'POST') return reply(405, { ok: false, error: 'POST only' });
  if (!secretMatches(header(event.headers, 'x-followthrough-secret'), deps.secret)) {
    return reply(401, { ok: false, error: 'bad or missing secret' });
  }
  let body;
  try {
    body = JSON.parse(event.body || '{}');
  } catch {
    return reply(400, { ok: false, error: 'body must be JSON' });
  }
  const { store } = deps;

  if (body.op === 'cursor') {
    return reply(200, { ok: true, cursor: (await store.get('cursor')) || 0 });
  }
  if (body.op === 'configure') {
    const serviceDeskId = String(body.serviceDeskId || '').trim();
    const requestTypeId = String(body.requestTypeId || '').trim();
    if (!/^\d+$/.test(serviceDeskId) || !/^\d+$/.test(requestTypeId)) {
      return reply(400, { ok: false, error: 'serviceDeskId and requestTypeId must be numbers' });
    }
    await store.set('config', { serviceDeskId, requestTypeId });
    return reply(200, { ok: true, configured: { serviceDeskId, requestTypeId } });
  }
  if (body.op === 'upsert') {
    const config = await store.get('config');
    if (!config) return reply(409, { ok: false, error: 'not configured: send op "configure" first' });
    if (!Array.isArray(body.cases) || !Number.isInteger(body.cursor)) {
      return reply(400, { ok: false, error: 'cases must be a list and cursor a whole number' });
    }
    const siteUrl = typeof body.site_url === 'string' && body.site_url.startsWith('https://') ? body.site_url : '';
    const results = [];
    for (const c of body.cases) {
      // One failure stops the batch WITHOUT moving the cursor, so the sender
      // repeats it; cases already done are recognised and left unchanged.
      results.push(await upsertCase(c, { jira: deps.jira, store, config, siteUrl }));
    }
    const current = (await store.get('cursor')) || 0;
    if (body.cursor > current) await store.set('cursor', body.cursor);
    return reply(200, { ok: true, results });
  }
  return reply(400, { ok: false, error: 'unknown op' });
}

/** What the Rovo agent sees for one request: no more than the request itself holds. */
function describeIssue(issue, now = new Date()) {
  const labels = issue.fields.labels || [];
  const pick = (prefix) => (labels.find((l) => l.startsWith(prefix)) || '').slice(prefix.length) || null;
  const due = issue.fields.duedate || null;
  const daysOverdue = due ? Math.floor((now - new Date(`${due}T23:59:59Z`)) / 86400000) : null;
  const step = pick('ft-step-');
  return {
    request: issue.key,
    case_number: Number(pick('ft-case-')) || null,
    clinic: (issue.fields.summary || '').split(' · ')[1] || null,
    step: STEP[step] || step,
    due,
    days_overdue: daysOverdue !== null && daysOverdue > 0 ? daysOverdue : 0,
    escalated: labels.includes('ft-escalated'),
    lost: labels.includes('ft-lost'),
  };
}

const jqlText = (value) => String(value).replace(/["\\]/g, ' ').trim();

function overdueJql(clinic) {
  const parts = ['labels = followthrough', 'statusCategory != Done', '(duedate < now() OR labels in (ft-escalated, ft-lost))'];
  if (clinic && jqlText(clinic)) parts.push(`summary ~ "\\"${jqlText(clinic)}\\""`);
  return `${parts.join(' AND ')} ORDER BY duedate ASC`;
}

module.exports = {
  STEP, caseKey, changeNote, describeIssue, descriptionFor, dueDate, handleSync, header, labelsFor, overdueJql,
  secretMatches, summaryFor, upsertCase,
};
