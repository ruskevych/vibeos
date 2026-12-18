import type { Session, StoredEvent } from '@vibeos/core';
import { truncate } from '@vibeos/core';

const AGENT_LABEL: Record<string, string> = { 'claude-code': 'Claude Code', codex: 'Codex' };

/**
 * Build the first prompt for the receiving agent of a handoff. Uses only normalized, already
 * truncated/redacted state — never transcripts — so a handoff leaks nothing new.
 */
export function composeHandoffPrompt(
  from: Session,
  events: readonly StoredEvent[],
  instruction?: string,
): string {
  const recent = events
    .filter((e) => typeof e.payload.summary === 'string' || typeof e.payload.text === 'string')
    .slice(-8)
    .map((e) => `- ${e.eventType}: ${truncate(String(e.payload.summary ?? e.payload.text), 160)}`);
  const lines = [
    `You are taking over work from a ${AGENT_LABEL[from.agent] ?? from.agent} session in project "${from.project}".`,
    `Its status is ${from.status.replaceAll('_', ' ')}.`,
  ];
  if (from.currentTask) lines.push(`Task it was working on: ${truncate(from.currentTask, 300)}`);
  if (from.lastAction) lines.push(`Its last action: ${truncate(from.lastAction, 200)}`);
  if (recent.length) lines.push('Recent activity:', ...recent);
  lines.push(
    instruction
      ? `Your instruction: ${truncate(instruction, 1000)}`
      : 'Review the current state of the working tree and continue the task.',
    'Inspect the repository yourself before changing anything; the summary above may be incomplete.',
  );
  return lines.join('\n');
}
