import { z } from 'zod';

/**
 * Normalized voice actions. Every voice front end (K10 offline commands, speech-to-text +
 * rule parser, a future LLM parser) must produce one of these; nothing downstream knows how
 * the intent was detected.
 */
export const VOICE_INTENTS = [
  'GET_AGENT_STATUS',
  'GET_SESSION_DETAILS',
  'GET_ATTENTION_QUEUE',
  'SWITCH_SESSION',
  'SUMMARIZE_ACTIVITY',
  'SEND_AGENT_INSTRUCTION',
  'COMMIT_CHANGES',
  'MUTE_NOTIFICATIONS',
  'ENABLE_FOCUS_MODE',
  // Orchestration (ADR-020). Execute-level intents only ever create a pending action.
  'CHECK_SLACK',
  'CREATE_TASK',
  'LIST_TASKS',
  'HANDOFF_SESSION',
  'CONFIRM',
  'CANCEL',
] as const;
export type VoiceIntentName = (typeof VOICE_INTENTS)[number];

export const voiceIntentSchema = z.object({
  intent: z.enum(VOICE_INTENTS),
  slots: z
    .object({
      /** 'next' | 'previous' | a project or agent name. */
      target: z.string().max(80).optional(),
      /** For SEND_AGENT_INSTRUCTION (prompt) and CREATE_TASK (task title). */
      instruction: z.string().max(500).optional(),
      /** Project name for SEND_AGENT_INSTRUCTION / HANDOFF_SESSION. */
      project: z.string().max(80).optional(),
      /** Receiving agent for HANDOFF_SESSION: 'claude' | 'codex'. */
      agent: z.string().max(20).optional(),
      /** SEND_AGENT_INSTRUCTION: start a new session instead of resuming one ("start Claude on…"). */
      newSession: z.boolean().optional(),
      /** For MUTE_NOTIFICATIONS / ENABLE_FOCUS_MODE: false turns it off. Default true. */
      on: z.boolean().optional(),
    })
    .default({}),
});
export type VoiceIntent = z.infer<typeof voiceIntentSchema>;

/** Actions the device applies locally (UI state only; never agent state). */
export type DeviceAction =
  | { type: 'switch_session'; target: 'next' | 'previous' }
  | { type: 'select_session'; key: string }
  | { type: 'show_attention' }
  | { type: 'mute'; on: boolean }
  | { type: 'focus'; on: boolean }
  /** Stop any speech/audio in progress (interruption). */
  | { type: 'stop_speech' }
  /** Show a confirm screen: A confirms via POST /api/actions/:id/confirm, B cancels. */
  | { type: 'confirm_action'; actionId: string; preview: string };

export interface VoiceResponse {
  intent: VoiceIntentName;
  /** Short sentence suitable for TTS or a one-line display. */
  speech: string;
  deviceAction?: DeviceAction;
  /** False when the intent is recognized but deliberately not implemented. */
  supported: boolean;
  /** True for intents that would change agent state; such intents never execute without it. */
  requiresConfirmation: boolean;
}
