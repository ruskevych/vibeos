import { z } from 'zod';

/**
 * Permission levels for everything VibeOS can do (ADR-017).
 * - read:    no side effects (status, Slack search, listing tasks).
 * - prepare: VibeOS-local drafts only (proposed tasks, pending actions). Nothing leaves the Mac,
 *            no agent state changes.
 * - execute: changes agent or external state. Never runs directly: it becomes a pending action
 *            that a user confirms on a trusted surface.
 */
export const PERMISSION_LEVELS = ['read', 'prepare', 'execute'] as const;
export type PermissionLevel = (typeof PERMISSION_LEVELS)[number];
export const permissionLevelSchema = z.enum(PERMISSION_LEVELS);

/** True when a surface granted `granted` may perform something that needs `required`. */
export function permits(granted: PermissionLevel, required: PermissionLevel): boolean {
  return PERMISSION_LEVELS.indexOf(granted) >= PERMISSION_LEVELS.indexOf(required);
}

/** Execute-level work always needs an explicit, per-action user confirmation. */
export function requiresConfirmation(level: PermissionLevel): boolean {
  return level === 'execute';
}

/**
 * Where a confirmation came from. Only these count; a voice "yes" is deliberately absent
 * (misrecognition risk, ADR-017).
 */
export const CONFIRMATION_SURFACES = ['dashboard', 'device-button'] as const;
export type ConfirmationSurface = (typeof CONFIRMATION_SURFACES)[number];

export const ACTION_STATUSES = [
  'pending',
  'cancelled',
  'expired',
  'running',
  'succeeded',
  'failed',
] as const;
export type ActionStatus = (typeof ACTION_STATUSES)[number];

/**
 * An execute-level request waiting for (or past) user confirmation. Stored as an audit record;
 * `params` hold the validated input for the capability, `preview` the one-line human summary that
 * the user confirms.
 */
export interface PendingAction {
  id: string;
  capability: string;
  params: Record<string, unknown>;
  preview: string;
  /** Who asked: 'voice', 'dashboard', 'api', 'workflow:<id>'. */
  requestedBy: string;
  status: ActionStatus;
  createdAt: string;
  expiresAt: string;
  confirmedBy: ConfirmationSurface | null;
  confirmedAt: string | null;
  finishedAt: string | null;
  result: Record<string, unknown> | null;
  error: string | null;
}

/** How long an unconfirmed action stays valid. */
export const ACTION_TTL_MS = 2 * 60 * 1000;

export function isExpired(action: PendingAction, now: Date): boolean {
  return action.status === 'pending' && Date.parse(action.expiresAt) <= now.getTime();
}

/**
 * Pure transition check for confirming an action. Returns an error string, or null when the
 * confirmation is allowed.
 */
export function confirmError(action: PendingAction, surface: string, now: Date): string | null {
  if (!(CONFIRMATION_SURFACES as readonly string[]).includes(surface))
    return 'confirmation must come from the dashboard or a device button';
  if (action.status !== 'pending') return `action is ${action.status}`;
  if (isExpired(action, now)) return 'action expired';
  return null;
}
