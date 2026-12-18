import type { VoiceIntent } from './intents.ts';

/**
 * Deterministic text → intent parser (the default, provider-free "rules" parser).
 * Input is a transcript from any speech-to-text engine. Returns null when nothing matches;
 * callers then answer "Sorry, I didn't get that." An LLM-based parser may be added later, but it
 * must emit the same VoiceIntent schema (see docs/integrations/voice.md).
 */
export function parseIntent(transcript: string): VoiceIntent | null {
  const t = transcript
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s'-]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^(hey |ok |okay )?vibe(os)?\s*/, '');
  if (!t) return null;

  const instruct = /^(?:tell|ask|instruct) (claude|codex)(?: to)? (.+)$/.exec(t);
  if (instruct) {
    return {
      intent: 'SEND_AGENT_INSTRUCTION',
      slots: { target: instruct[1], instruction: instruct[2] },
    };
  }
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
