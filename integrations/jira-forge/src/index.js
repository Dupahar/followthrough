'use strict';
// Forge entry points: wires the real Jira API and Forge storage into core.js.

const api = require('@forge/api');
const { kvs } = require('@forge/kvs');
const core = require('./core');

const { route } = api;
const jiraApi = () => api.asApp();

async function call(response, what) {
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`${what} failed (${response.status}): ${text.slice(0, 300)}`);
  }
  return response.status === 204 ? null : response.json();
}

const json = (method, body) => ({
  method,
  headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

const adf = (text) => ({
  type: 'doc',
  version: 1,
  content: [{ type: 'paragraph', content: [{ type: 'text', text }] }],
});

const jira = {
  async createRequest({ serviceDeskId, requestTypeId, summary, description }) {
    const body = { serviceDeskId, requestTypeId, requestFieldValues: { summary, description } };
    const created = await call(
      await jiraApi().requestJira(route`/rest/servicedeskapi/request`, json('POST', body)),
      'creating the request',
    );
    return created.issueKey;
  },
  async updateIssue(issueKey, fields) {
    // Due date and labels are set after creation: a request type may not show
    // them on its form, but the issue behind it accepts them.
    const clean = Object.fromEntries(Object.entries(fields).filter(([, v]) => v !== undefined));
    await call(
      await jiraApi().requestJira(route`/rest/api/3/issue/${issueKey}`, json('PUT', { fields: clean })),
      `updating ${issueKey}`,
    );
  },
  async comment(issueKey, text) {
    await call(
      await jiraApi().requestJira(route`/rest/api/3/issue/${issueKey}/comment`, json('POST', { body: adf(text) })),
      `commenting on ${issueKey}`,
    );
  },
  async resolve(issueKey) {
    // Workflows differ between projects: take the first transition that ends in a "done" status.
    const found = await call(
      await jiraApi().requestJira(route`/rest/api/3/issue/${issueKey}/transitions`),
      `reading transitions of ${issueKey}`,
    );
    const done = (found.transitions || []).find((t) => t.to && t.to.statusCategory && t.to.statusCategory.key === 'done');
    if (!done) return; // nothing to do; the comment already says the case is closed
    await call(
      await jiraApi().requestJira(route`/rest/api/3/issue/${issueKey}/transitions`, json('POST', { transition: { id: done.id } })),
      `resolving ${issueKey}`,
    );
  },
  async search(jql) {
    const body = { jql, maxResults: 100, fields: ['summary', 'duedate', 'labels', 'status'] };
    const found = await call(await jiraApi().requestJira(route`/rest/api/3/search/jql`, json('POST', body)), 'searching');
    return found.issues || [];
  },
};

const store = { get: (key) => kvs.get(key), set: (key, value) => kvs.set(key, value) };

exports.sync = async (event) => {
  try {
    return await core.handleSync(event, { jira, store, secret: process.env.FOLLOWTHROUGH_SECRET });
  } catch (error) {
    console.error('sync failed', error);
    // A 500 makes the sender stop and repeat this batch on its next run.
    return { statusCode: 500, headers: { 'Content-Type': ['application/json'] }, body: JSON.stringify({ ok: false, error: String(error.message || error) }) };
  }
};

exports.overdue = async (payload) => {
  const issues = await jira.search(core.overdueJql(payload && payload.clinic));
  const cases = issues.map((issue) => core.describeIssue(issue));
  return { count: cases.length, cases };
};

exports.caseStatus = async (payload) => {
  const number = Number(payload && payload.caseNumber);
  if (!Number.isInteger(number) || number <= 0) return { found: false, reason: 'caseNumber must be a positive whole number' };
  const issues = await jira.search(`labels = followthrough AND labels = ft-case-${number} ORDER BY created DESC`);
  if (!issues.length) return { found: false, reason: `no follow-up request for case ${number}` };
  return { found: true, cases: issues.map((issue) => ({ ...core.describeIssue(issue), status: issue.fields.status && issue.fields.status.name })) };
};
