import type { Task } from '@vibeos/core';
import type { Candidate, ExtractOptions } from './extract.ts';
import { extractTasks } from './extract.ts';
import type { SlackMessage, SlackReader } from './reader.ts';

export interface TriageOptions extends ExtractOptions {
  /** Channel ids to scan (VIBEOS_SLACK_CHANNELS). */
  channels: string[];
  /** Only messages after this time (last check, default: 24h ago). */
  since: Date;
  /** Read at most this many threads with replies per run (each is one tool call). */
  maxThreads?: number;
  perChannelLimit?: number;
}

export interface TriageResult {
  scannedMessages: number;
  channels: number;
  candidates: Candidate[];
  duplicates: { candidate: Candidate; of: string }[];
  errors: string[];
}

/**
 * "Check the latest Slack messages": read configured channels since the last check, expand
 * active threads, extract potential tasks, drop duplicates. Read-only — it returns proposals;
 * persisting them as `proposed` tasks (prepare level) is the caller's job.
 */
export async function runSlackTriage(
  reader: SlackReader,
  existing: readonly Task[],
  opts: TriageOptions,
): Promise<TriageResult> {
  const messages: SlackMessage[] = [];
  const errors: string[] = [];
  let threadBudget = opts.maxThreads ?? 10;
  for (const channel of opts.channels) {
    try {
      const history = await reader.channelHistory(channel, {
        oldest: opts.since,
        limit: opts.perChannelLimit ?? 50,
      });
      messages.push(...history);
      for (const m of history) {
        if (threadBudget <= 0 || !m.replyCount) continue;
        threadBudget -= 1;
        const replies = await reader.thread(m.channelId, m.ts);
        messages.push(...replies.filter((r) => r.ts !== m.ts));
      }
    } catch (err) {
      errors.push(`${channel}: ${(err as Error).message}`);
    }
  }
  const { candidates, duplicates } = extractTasks(messages, existing, opts);
  return {
    scannedMessages: messages.length,
    channels: opts.channels.length,
    candidates,
    duplicates,
    errors,
  };
}
