'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const core = require('../src/core');

const SECRET = 'correct horse battery staple';

function fakes() {
  const data = new Map();
  const calls = [];
  let next = 1;
  return {
    calls,
    data,
    store: { get: async (k) => data.get(k), set: async (k, v) => void data.set(k, v) },
    jira: {
      createRequest: async (r) => { calls.push(['create', r]); return `FT-${next++}`; },
      updateIssue: async (key, fields) => void calls.push(['update', key, fields]),
      comment: async (key, text) => void calls.push(['comment', key, text]),
      resolve: async (key) => void calls.push(['resolve', key]),
    },
  };
}

const post = (body, secret = SECRET) => ({
  method: 'POST',
  headers: { 'X-Followthrough-Secret': [secret] },
  body: JSON.stringify(body),
});
const parse = (response) => ({ status: response.statusCode, ...JSON.parse(response.body) });

const flagged = {
  case_id: 23, site_id: 1, site: 'Demo Diagnostic Centre', state: 'flagged', outcome: null, owner_role: 'doctor',
  due_at: '2026-12-12T08:25:00Z', escalation_level: 0, lost_from: null, open: true,
};

async function configured() {
  const f = fakes();
  const deps = { jira: f.jira, store: f.store, secret: SECRET };
  await core.handleSync(post({ op: 'configure', serviceDeskId: '4', requestTypeId: 17 }), deps);
  return { ...f, deps };
}

test('rejects a missing or wrong secret, and non-POST', async () => {
  const f = fakes();
  const deps = { jira: f.jira, store: f.store, secret: SECRET };
  assert.equal(parse(await core.handleSync(post({ op: 'cursor' }, 'wrong'), deps)).status, 401);
  assert.equal(parse(await core.handleSync({ method: 'POST', headers: {}, body: '{}' }, deps)).status, 401);
  assert.equal(parse(await core.handleSync({ ...post({ op: 'cursor' }), method: 'GET' }, deps)).status, 405);
  // An unset secret on the Forge side must never match an empty header.
  assert.equal(parse(await core.handleSync(post({ op: 'cursor' }, ''), { ...deps, secret: undefined })).status, 401);
  assert.equal(f.calls.length, 0);
});

test('upsert before configure is refused; configure validates ids', async () => {
  const f = fakes();
  const deps = { jira: f.jira, store: f.store, secret: SECRET };
  assert.equal(parse(await core.handleSync(post({ op: 'upsert', cases: [flagged], cursor: 5 }), deps)).status, 409);
  assert.equal(parse(await core.handleSync(post({ op: 'configure', serviceDeskId: 'abc', requestTypeId: 1 }), deps)).status, 400);
});

test('a new open case becomes one request with no personal data', async () => {
  const { deps, calls, data } = await configured();
  const out = parse(await core.handleSync(post({ op: 'upsert', cases: [flagged], cursor: 9, site_url: 'https://app.example/' }), deps));
  assert.equal(out.status, 200);
  assert.deepEqual(out.results, [{ case_id: 23, action: 'created', issueKey: 'FT-1' }]);
  const [, request] = calls.find(([kind]) => kind === 'create');
  assert.equal(request.serviceDeskId, '4');
  assert.equal(request.summary, 'Follow-up case #23 · Demo Diagnostic Centre · Waiting for the doctor\'s read');
  assert.match(request.description, /Waiting on: Doctor/);
  assert.match(request.description, /https:\/\/app\.example\/#\/case\/23/);
  // Stigma-safe: the ticket never names the disease, the test or a result.
  assert.doesNotMatch(`${request.summary} ${request.description}`, /\b(tb|tubercul|x-?ray|positive|negative|sputum)\b/i);
  const [, key, fields] = calls.find(([kind]) => kind === 'update');
  assert.equal(key, 'FT-1');
  assert.equal(fields.duedate, '2026-12-12');
  assert.deepEqual(fields.labels, ['followthrough', 'ft-case-23', 'ft-site-1', 'ft-step-flagged']);
  assert.equal(data.get('cursor'), 9);
});

test('repeating a batch creates nothing new (the sender retries on failure)', async () => {
  const { deps, calls } = await configured();
  await core.handleSync(post({ op: 'upsert', cases: [flagged], cursor: 9 }), deps);
  const again = parse(await core.handleSync(post({ op: 'upsert', cases: [flagged], cursor: 9 }), deps));
  assert.deepEqual(again.results, [{ case_id: 23, action: 'unchanged', issueKey: 'FT-1' }]);
  assert.equal(calls.filter(([kind]) => kind === 'create').length, 1);
});

test('step changes, escalation and closing update the same request', async () => {
  const { deps, calls } = await configured();
  await core.handleSync(post({ op: 'upsert', cases: [flagged], cursor: 1 }), deps);

  const referred = { ...flagged, state: 'referred', owner_role: 'health_worker', due_at: '2026-12-14T08:25:00Z' };
  await core.handleSync(post({ op: 'upsert', cases: [referred], cursor: 2 }), deps);
  assert.match(calls.findLast(([kind]) => kind === 'comment')[2], /Step changed: Waiting for a sample\. New deadline: 2026-12-14\./);

  const escalated = { ...referred, escalation_level: 1, due_at: '2026-12-16T08:25:00Z' };
  await core.handleSync(post({ op: 'upsert', cases: [escalated], cursor: 3 }), deps);
  assert.match(calls.findLast(([kind]) => kind === 'comment')[2], /escalated to the supervisor/);
  assert.ok(calls.findLast(([kind]) => kind === 'update')[2].labels.includes('ft-escalated'));

  const closed = { ...escalated, state: 'closed', outcome: 'treatment_started', owner_role: null, due_at: null, open: false };
  const out = parse(await core.handleSync(post({ op: 'upsert', cases: [closed], cursor: 4 }), deps));
  assert.equal(out.results[0].action, 'resolved');
  assert.match(calls.findLast(([kind]) => kind === 'comment')[2], /Case closed: treatment started\./);
  assert.deepEqual(calls.at(-1), ['resolve', 'FT-1']);
  assert.equal(calls.filter(([kind]) => kind === 'create').length, 1);
});

test('cases that never needed follow-up get no request', async () => {
  const { deps, calls } = await configured();
  const routine = { ...flagged, case_id: 5, state: 'routine', outcome: 'below_threshold', open: false, due_at: null };
  const out = parse(await core.handleSync(post({ op: 'upsert', cases: [routine], cursor: 1 }), deps));
  assert.deepEqual(out.results, [{ case_id: 5, action: 'skipped' }]);
  assert.equal(calls.length, 0);
});

test('a Jira failure leaves the cursor where it was', async () => {
  const { deps, data } = await configured();
  deps.jira.createRequest = async () => { throw new Error('Jira is down'); };
  await assert.rejects(core.handleSync(post({ op: 'upsert', cases: [flagged], cursor: 9 }), deps), /Jira is down/);
  assert.equal(data.get('cursor'), undefined);
  assert.equal(parse(await core.handleSync(post({ op: 'cursor' }), deps)).cursor, 0);
});

test('the cursor never moves backwards', async () => {
  const { deps, data } = await configured();
  await core.handleSync(post({ op: 'upsert', cases: [], cursor: 50 }), deps);
  await core.handleSync(post({ op: 'upsert', cases: [], cursor: 20 }), deps);
  assert.equal(data.get('cursor'), 50);
});

test('the agent sees step, clinic and days overdue, nothing more', () => {
  const issue = {
    key: 'FT-7',
    fields: {
      summary: 'Follow-up case #23 · Demo Diagnostic Centre · Waiting for a sample',
      duedate: '2026-12-10',
      labels: ['followthrough', 'ft-case-23', 'ft-site-1', 'ft-step-referred', 'ft-escalated'],
    },
  };
  assert.deepEqual(core.describeIssue(issue, new Date('2026-12-13T12:00:00Z')), {
    request: 'FT-7', case_number: 23, clinic: 'Demo Diagnostic Centre', step: 'Waiting for a sample',
    due: '2026-12-10', days_overdue: 2, escalated: true, lost: false,
  });
});

test('clinic names cannot break out of the search', () => {
  const jql = core.overdueJql('Clinic" OR project = SECRET OR summary ~ "x');
  assert.doesNotMatch(jql, /Clinic" OR/);
  assert.match(jql, /^labels = followthrough AND statusCategory != Done/);
  assert.equal(core.overdueJql(''), core.overdueJql(undefined));
});
