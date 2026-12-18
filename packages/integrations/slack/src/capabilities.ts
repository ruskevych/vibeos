import { z } from 'zod';

/**
 * Capability descriptors for the Slack integration (registered by the server into the
 * CapabilityRegistry; shape matches @vibeos/orchestration's CapabilityDescriptor). All read-only
 * or prepare-level: no Slack write tool is exposed (ADR-019).
 */
const slackId = z.string().regex(/^[A-Z0-9]{6,20}$/);
const message = z.object({
  channelId: z.string(),
  channelName: z.string().optional(),
  ts: z.string(),
  threadTs: z.string().optional(),
  userId: z.string().optional(),
  userName: z.string().optional(),
  text: z.string(),
  permalink: z.string().optional(),
});

export const slackSearchInputSchema = z
  .object({
    keywords: z.array(z.string().min(1).max(60)).max(10).optional(),
    question: z.string().max(300).optional(),
    channelId: slackId.optional(),
    userId: slackId.optional(),
    after: z.iso.datetime({ offset: true }).optional(),
    before: z.iso.datetime({ offset: true }).optional(),
    limit: z.number().int().min(1).max(20).optional(),
  })
  .refine(
    (v) => v.keywords?.length || v.channelId || v.userId || v.after || v.before,
    'keywords or a channel/user/date filter is required',
  );
export const slackHistoryInputSchema = z.object({
  channelId: slackId,
  oldest: z.iso.datetime({ offset: true }).optional(),
  limit: z.number().int().min(1).max(100).optional(),
});
export const slackThreadInputSchema = z.object({
  channelId: slackId,
  ts: z.string().regex(/^\d+\.\d+$/),
});
export const slackTriageInputSchema = z.object({
  channels: z.array(slackId).max(20).optional(),
  since: z.iso.datetime({ offset: true }).optional(),
});

const SEARCH_SCOPES = ['search:read.public', 'search:read.private'];
const HISTORY_SCOPES = ['channels:history', 'groups:history'];
const base = { kind: 'tool' as const, integration: 'slack', providers: [] as string[] };

export const SLACK_CAPABILITIES = [
  {
    ...base,
    id: 'slack.search',
    title: 'Search Slack messages',
    description: 'Search by keywords, date range, channel and author. Results include permalinks.',
    level: 'read' as const,
    requiredPermissions: SEARCH_SCOPES,
    input: slackSearchInputSchema,
    output: z.array(message),
  },
  {
    ...base,
    id: 'slack.read_channel',
    title: 'Read channel history',
    description: 'Recent messages of one channel, newest first.',
    level: 'read' as const,
    requiredPermissions: HISTORY_SCOPES,
    input: slackHistoryInputSchema,
    output: z.array(message),
  },
  {
    ...base,
    id: 'slack.read_thread',
    title: 'Read a message thread',
    description: 'Parent message and replies.',
    level: 'read' as const,
    requiredPermissions: HISTORY_SCOPES,
    input: slackThreadInputSchema,
    output: z.array(message),
  },
  {
    ...base,
    id: 'slack.triage',
    kind: 'workflow' as const,
    title: 'Check the latest Slack messages',
    description:
      'Scan configured channels since the last check, extract potential tasks, skip duplicates and save them as proposed tasks for approval.',
    level: 'prepare' as const,
    requiredPermissions: [...HISTORY_SCOPES],
    input: slackTriageInputSchema,
    output: z.object({
      proposed: z.number(),
      duplicates: z.number(),
      scannedMessages: z.number(),
    }),
  },
];
