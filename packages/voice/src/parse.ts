import type { VoiceIntent } from './intents.ts';

export const COMMIT_PROMPT = 'Commit the changes';

/** The only shortcut shared with otherwise verbatim session dictation (ADR-039). */
export function isCommitCommand(text: string): boolean {
  return /^yes[\s,.!?]+commit[.!?,]*$/i.test(text.trim());
}

/**
 * Deterministic text → intent parser (the default, provider-free "rules" parser).
 * Input is a transcript from any speech-to-text engine. Returns null when nothing matches;
 * callers then answer "Sorry, I didn't get that." An LLM-based parser may be added later, but it
 * must emit the same VoiceIntent schema (see docs/integrations/voice.md).
 */
export function parseIntent(transcript: string): VoiceIntent | null {
  if (isCommitCommand(transcript)) return { intent: 'COMMIT_CHANGES', slots: {} };
  // `o` keeps the speaker's casing for free-text slots (prompts, task titles: "getUserID");
  // `t` is the lowercased form used for keyword matching. Punctuation is dropped in both.
  const o = transcript
    .replace(/[^\p{L}\p{N}\s'-]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^(hey |ok |okay )?vibe(os)?\s*/i, '');
  const t = o.toLowerCase();
  if (!t) return null;

  if (/^(cancel( that| it)?|stop( it| that| talking)?|never ?mind|abort|forget it)$/.test(t))
    return { intent: 'CANCEL', slots: {} };
  if (/^(yes|yeah|yep|confirm|confirmed|do it|go ahead|sure)( please| do it)?$/.test(t))
    return { intent: 'CONFIRM', slots: {} };

  const start =
    /^start (claude|codex)(?: (?:in|on|for) (?:the )?([\w-]+?)(?: project)?)?(?: (?:to|and))? (.+)$/i.exec(
      o,
    );
  if (start) {
    return {
      intent: 'SEND_AGENT_INSTRUCTION',
      slots: {
        target: start[1]!.toLowerCase(),
        instruction: start[3],
        newSession: true,
        ...(start[2] ? { project: start[2].toLowerCase() } : {}),
      },
    };
  }
  const instruct =
    /^(?:tell|ask|instruct|have) (claude|codex)(?: (?:in|on|for) (?:the )?([\w-]+?)(?: project)?)?(?: to)? (.+)$/i.exec(
      o,
    );
  if (instruct) {
    return {
      intent: 'SEND_AGENT_INSTRUCTION',
      slots: {
        target: instruct[1]!.toLowerCase(),
        instruction: instruct[3],
        ...(instruct[2] ? { project: instruct[2].toLowerCase() } : {}),
      },
    };
  }
  const handoff =
    /^(?:hand ?off|hand over|handover|pass) (?:the )?(.+?)(?: session| project)? (?:over )?to (claude|codex)$/.exec(
      t,
    );
  if (handoff)
    return { intent: 'HANDOFF_SESSION', slots: { target: handoff[1], agent: handoff[2] } };
  const task = /^(?:create|add|make|new) (?:a )?task(?: to| for)? (.+)$|^remind me to (.+)$/i.exec(
    o,
  );
  if (task) return { intent: 'CREATE_TASK', slots: { instruction: (task[1] ?? task[2])! } };
  if (/\bslack\b/.test(t) && /\b(check|read|scan|latest|new|messages|anything|what)\b/.test(t))
    return { intent: 'CHECK_SLACK', slots: {} };
  if (/\b(list|show|read|what are|any)?\s*(my |the |open |pending )?tasks\b/.test(t))
    return { intent: 'LIST_TASKS', slots: {} };
  if (/\bunmute\b/.test(t)) return { intent: 'MUTE_NOTIFICATIONS', slots: { on: false } };
  if (/\b(mute|silence|quiet)\b/.test(t))
    return { intent: 'MUTE_NOTIFICATIONS', slots: { on: true } };
  if (/\bfocus\b/.test(t)) {
    return {
      intent: 'ENABLE_FOCUS_MODE',
      slots: { on: !/\b(off|disable|stop|end|exit)\b/.test(t) },
    };
  }
  if (/\bnext\b.*\bsession\b|^next$/.test(t))
    return { intent: 'SWITCH_SESSION', slots: { target: 'next' } };
  if (/\b(previous|prior)\b.*\bsession\b|^(previous|go back|back)$/.test(t)) {
    return { intent: 'SWITCH_SESSION', slots: { target: 'previous' } };
  }
  const switchTo = /^(?:switch|go|jump) to (.+)$/.exec(t);
  if (switchTo) return { intent: 'SWITCH_SESSION', slots: { target: switchTo[1] } };
  if (/\b(attention|needs? me|pending|approvals?|waiting on me)\b/.test(t)) {
    return { intent: 'GET_ATTENTION_QUEUE', slots: {} };
  }
  if (/\b(summar\w*|recap|what happened|catch me up)\b/.test(t))
    return { intent: 'SUMMARIZE_ACTIVITY', slots: {} };
  const details =
    /^(?:what(?:'s| is) (.+?) (?:doing|working on)|details? (?:for|on|of) (.+)|status of (.+))$/.exec(
      t,
    );
  if (details) {
    const target = (details[1] ?? details[2] ?? details[3])!.replace(/^the /, '');
    if (!/^(my )?agents?$/.test(target))
      return { intent: 'GET_SESSION_DETAILS', slots: { target } };
  }
  if (/\b(status|what are (my )?agents doing|how are (my )?agents|agents doing)\b/.test(t)) {
    return { intent: 'GET_AGENT_STATUS', slots: {} };
  }
  return null;
}
