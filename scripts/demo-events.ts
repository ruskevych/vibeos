/**
 * Post a set of fake normalized events to a running server, for dashboard/K10 development
 * without real agents.   pnpm demo [--port 7420]
 */
import { parseArgs } from 'node:util';
import type { AgentEvent, EventType } from '@vibeos/core';

const { values } = parseArgs({ options: { port: { type: 'string', default: '7420' } } });
const base = `http://127.0.0.1:${values.port}`;
const run = Date.now().toString(36);
let i = 0;

function ev(
  agent: string,
  sessionId: string,
  project: string,
  eventType: EventType,
  payload = {},
): AgentEvent {
  i += 1;
  return {
    id: `demo-${run}-${i}`,
    agent,
    sessionId: `${sessionId}-${run}`,
    project,
    eventType,
    timestamp: new Date(Date.now() - (20 - i) * 15_000).toISOString(),
    payload,
  };
}

const events: AgentEvent[] = [
  ev('claude-code', 'a', 'vibeos', 'session.started'),
  ev('claude-code', 'a', 'vibeos', 'prompt.submitted', {
    text: 'Add WebSocket reconnect to the dashboard',
  }),
  ev('claude-code', 'a', 'vibeos', 'tool.started', {
    tool: 'Edit',
    summary: 'Edit: apps/dashboard/public/app.js',
  }),
  ev('codex', 'b', 'billing-api', 'session.started'),
  ev('codex', 'b', 'billing-api', 'prompt.submitted', {
    text: 'Migrate invoices table to UUID keys',
  }),
  ev('codex', 'b', 'billing-api', 'approval.requested', {
    summary: 'Run: pnpm db:migrate --force',
  }),
  ev('claude-code', 'c', 'website', 'prompt.submitted', {
    text: 'Fix the broken hero layout on mobile',
  }),
  ev('claude-code', 'c', 'website', 'turn.completed', {
    summary: 'Fixed flex wrapping; please review.',
  }),
  ev('claude-code', 'd', 'infra', 'prompt.submitted', { text: 'Bump Terraform providers' }),
  ev('claude-code', 'd', 'infra', 'turn.failed', { summary: 'rate_limit' }),
  ev('claude-code', 'a', 'vibeos', 'tool.completed', {
    tool: 'Edit',
    summary: 'Edit: apps/dashboard/public/app.js',
  }),
];

for (const e of events) {
  const res = await fetch(`${base}/api/events`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(e),
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
}
console.log(`Posted ${events.length} demo events to ${base}`);
