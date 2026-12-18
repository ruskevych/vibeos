import type { Task, TaskInput, TaskPriority } from '@vibeos/core';
import { findDuplicate, redact, truncate } from '@vibeos/core';
import type { SlackMessage } from './reader.ts';

// Chat text also carries `name: value` secrets and bare tokens, which core's `NAME=value` rule
// does not cover.
const SECRET_COLON =
  /\b([A-Za-z0-9_]*(?:token|secret|password|passwd|api[_-]?key)[A-Za-z0-9_]*)\s*:\s*\S+/gi;
const TOKEN_LIKE =
  /\b(xox[abposr]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b/g;

/** Redact secrets before Slack text is stored (ADR-012): core `redact` plus chat-specific rules. */
export function redactSlackText(text: string): string {
  return redact(text).replace(SECRET_COLON, '$1: ***').replace(TOKEN_LIKE, '***');
}

/**
 * Rule-based extraction of potential tasks from Slack messages. Deterministic and explainable:
 * every candidate carries the signals that matched. An LLM extractor can replace it later behind
 * the same output (TaskInput[]).
 */
export interface ExtractOptions {
  /** The connected user's Slack id; mentions of it boost a message. */
  selfUserId?: string;
  /** Known project names, matched in the text to set `project`. */
  projects?: string[];
  /** Agent suggested for code work. */
  preferredAgent?: 'claude-code' | 'codex';
}

export interface Candidate {
  input: TaskInput;
  score: number;
  signals: string[];
}

const SIGNALS: [name: string, re: RegExp, weight: number][] = [
  ['request', /\b(can|could|would) (you|someone|anyone|we|u)\b|\bplease\b|\bpls\b/i, 2],
  ['obligation', /\b(need(s)? to|has to|have to|must|should)\b/i, 2],
  ['work', /\b(review|fix|deploy|investigate|update|upgrade|migrate|test|release)\b/i, 1],
  ['todo', /\b(todo|to-do|action item|follow[- ]up|ticket)\b/i, 2],
  [
    'problem',
    /\b(bug|broken|fail(s|ing|ed)?|error|crash(es|ing)?|regression|exception|500|timeout)\b/i,
    2,
  ],
  [
    'imperative',
    /^(fix|deploy|review|update|add|remove|investigate|check|look into|upgrade|ship|merge|write|migrate)\b/i,
    2,
  ],
  ['question', /\?\s*$/, 1],
];
const URGENT =
  /\b(urgent|asap|blocker|blocking|outage|down in prod|prod(uction)? is down|p0|p1|critical|hotfix)\b/i;
const LOW = /\b(no rush|when you have time|low priority|nice to have|eventually|someday)\b/i;
const NOISE = /^(thanks|thank you|thx|ty|lgtm|\+1|ok|okay|done|sounds good|nice|great)[.! ]*$/i;
const CODE_WORK =
  /\b(bug|fix|test|deploy|build|pr|pull request|merge|refactor|migrat|api|endpoint|crash|error|ci)\b/i;

/** Slack markup → plain text: `<@U1>` → `@user`, `<url|label>` → label, `<#C1|name>` → #name. */
export function plainText(text: string): string {
  return text
    .replace(
      /<@([A-Z0-9]+)(\|[^>]+)?>/g,
      (_, id: string, label?: string) => `@${label?.slice(1) ?? id}`,
    )
    .replace(/<#[A-Z0-9]+\|([^>]+)>/g, '#$1')
    .replace(/<(https?:[^|>]+)\|([^>]+)>/g, '$2')
    .replace(/<(https?:[^>]+)>/g, '$1')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&');
}

function titleFrom(text: string): string {
  const first = (text.split(/(?<=[.!?])\s|\n/)[0] ?? text)
    .replace(/^((hey|hi|hello|folks|team|all)\b[,!:]?\s*|@\S+\s*)+/i, '')
    .trim();
  const t = truncate(first || text, 120);
  return t.charAt(0).toUpperCase() + t.slice(1);
}

function suggestedAction(signals: string[], isQuestion: boolean): string {
  if (signals.includes('problem')) return 'Investigate and fix';
  if (/review/i.test(signals.join(' '))) return 'Review';
  if (isQuestion) return 'Answer in the thread';
  return 'Do the requested work';
}

export function scoreMessage(m: SlackMessage, opts: ExtractOptions = {}): Candidate | null {
  if (m.isBot) return null;
  const text = plainText(m.text).trim();
  if (text.length < 15 || NOISE.test(text)) return null;
  const signals: string[] = [];
  let score = 0;
  for (const [name, re, weight] of SIGNALS) {
    if (re.test(text)) {
      signals.push(name);
      score += weight;
    }
  }
  if (opts.selfUserId && m.text.includes(`<@${opts.selfUserId}>`)) {
    signals.push('mentions-me');
    score += 2;
  }
  if (URGENT.test(text)) {
    signals.push('urgent');
    score += 1;
  }
  if (score < 3) return null;

  const priority: TaskPriority = URGENT.test(text) ? 'high' : LOW.test(text) ? 'low' : 'normal';
  const lower = text.toLowerCase();
  const project = opts.projects?.find((p) => lower.includes(p.toLowerCase())) ?? null;
  const isCode = CODE_WORK.test(text);
  const ref = `${m.channelId}:${m.threadTs ?? m.ts}`;
  const at = new Date(Number(m.ts.split('.')[0]) * 1000);
  return {
    score,
    signals,
    input: {
      title: titleFrom(text),
      description: truncate(redactSlackText(text), 1000),
      priority,
      project,
      suggestedAgent: isCode ? (opts.preferredAgent ?? 'claude-code') : null,
      suggestedAction: suggestedAction(signals, signals.includes('question')),
      source: {
        integration: 'slack',
        ref,
        url: m.permalink,
        author: m.userName ?? m.userId,
        channel: m.channelName ?? m.channelId,
        excerpt: truncate(redactSlackText(text), 280),
        at: Number.isFinite(at.getTime()) ? at.toISOString() : undefined,
      },
    },
  };
}

/**
 * Extract task candidates, one per thread (the strongest message wins), excluding duplicates of
 * existing tasks and of each other. Returns kept candidates and the duplicates found.
 */
export function extractTasks(
  messages: readonly SlackMessage[],
  existing: readonly Task[],
  opts: ExtractOptions = {},
): { candidates: Candidate[]; duplicates: { candidate: Candidate; of: string }[] } {
  const byThread = new Map<string, Candidate>();
  for (const m of messages) {
    const c = scoreMessage(m, opts);
    if (!c) continue;
    const key = c.input.source.ref!;
    const prev = byThread.get(key);
    if (!prev || c.score > prev.score) byThread.set(key, c);
  }
  const candidates: Candidate[] = [];
  const duplicates: { candidate: Candidate; of: string }[] = [];
  const seen: Task[] = [...existing];
  for (const c of [...byThread.values()].sort((a, b) => b.score - a.score)) {
    const dup = findDuplicate({ title: c.input.title, source: c.input.source }, seen);
    if (dup) {
      duplicates.push({ candidate: c, of: dup.id });
      continue;
    }
    candidates.push(c);
    // Treat accepted candidates as existing for in-batch dedup.
    seen.push({
      id: `candidate:${c.input.source.ref}`,
      title: c.input.title,
      source: c.input.source,
      dedupKey: `slack:${c.input.source.ref}`,
      approvalStatus: 'proposed',
      executionStatus: 'not_started',
    } as Task);
  }
  return { candidates, duplicates };
}
