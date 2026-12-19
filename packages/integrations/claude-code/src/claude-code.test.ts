import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import type { Session } from '@vibeos/core';
import { applyEvent } from '@vibeos/core';
import {
  inboxText,
  askHookAnswer,
  describeTool,
  parseAskUserQuestion,
  hasHooks,
  installHooks,
  normalizeHook,
  redact,
  splitNextPrompt,
  uninstallHooks,
  HOOK_EVENTS,
  K10_PROMPT_TEXT,
  NEXT_PROMPT_TEXT,
  parsePermissionRequest,
  permissionDetail,
  permissionHookDecision,
  settledPermission,
  settledQuestion,
} from './index.ts';

/** Real payloads captured from `claude -p` (Claude Code 2.1.170), paths/ids sanitized. */
const fixture = JSON.parse(
  readFileSync(new URL('../fixtures/headless-session.json', import.meta.url), 'utf8'),
) as Record<string, unknown>[];
const at = new Date('2026-01-01T00:00:00.000Z');
/** Docs-shaped AskUserQuestion PreToolUse payload (not captured live). */
const askFixture = JSON.parse(
  readFileSync(new URL('../fixtures/ask-user-question.from-docs.json', import.meta.url), 'utf8'),
) as Record<string, unknown>;
/** Real desktop-app PermissionRequest for AskUserQuestion (ADR-042), sanitized. */
const askDesktop = JSON.parse(
  readFileSync(
    new URL('../fixtures/ask-user-question.permission-request.desktop.json', import.meta.url),
    'utf8',
  ),
) as Record<string, unknown>;

describe('normalizeHook', () => {
  it('maps a real headless session end to end', () => {
    const events = fixture.map((raw) => normalizeHook(raw, at)!);
    expect(events.map((e) => e.eventType)).toEqual([
      'prompt.submitted',
      'tool.started',
      'tool.completed',
      'turn.completed',
      'session.ended',
    ]);
    expect(events[0]).toMatchObject({ agent: 'claude-code', project: 'demo' });
    expect(events[0]?.payload.cwd).toMatch(/\/demo$/); // for the dashboard's resume command
    expect(events[1]?.payload.summary).toBe('Bash: echo vibeos-hello');
    expect(events[1]?.id).toContain('toolu_');
    expect(events[1]?.id).not.toBe(events[2]?.id);

    const session = events.reduce<Session | undefined>(applyEvent, undefined)!;
    expect(session.currentTask).toMatch(/^Run the shell command/);
    expect(session.status).toBe('completed');
    expect(session.endedAt).not.toBeNull();
  });

  it('removes linked-session reminders before redaction and truncation', () => {
    // Sanitized sample written from observation of a Claude session started by another session.
    const hook = { hook_event_name: 'UserPromptSubmit', session_id: 'linked', cwd: '/demo' };
    const reminder = `<system-reminder>\nLinked sessions\n${'Status update. '.repeat(16)}\n</system-reminder>`;
    const prompt = `  ${reminder}\n Check API_KEY=example ${reminder} \n`;
    const task = normalizeHook({ ...hook, prompt }, at)!;
    expect(task.payload.text).toBe('Check API_KEY=***');
    const update = normalizeHook({ ...hook, prompt: `${reminder}\n${reminder}` }, at)!;
    expect(update.payload).not.toHaveProperty('text');
    expect(update.payload.cwd).toBe('/demo');
    expect(applyEvent(applyEvent(undefined, task), update).currentTask).toBe('Check API_KEY=***');
  });

  it('keeps task notifications out of the current task', () => {
    // Sanitized example written from observation of the K10 summary, not a captured hook.
    const hook = { hook_event_name: 'UserPromptSubmit', session_id: 'demo' };
    const notice = '<task-notification>\n<task-id>demo</task-id>\n</task-notification>';
    const prompt = notice + 'Review the layout<system-reminder>Internal</system-reminder>';
    const task = normalizeHook({ ...hook, prompt }, at)!;
    expect(task.payload.text).toBe('Review the layout');
    const update = normalizeHook({ ...hook, prompt: notice }, at)!;
    expect(update.payload).not.toHaveProperty('text');
    expect(applyEvent(applyEvent(undefined, task), update).currentTask).toBe('Review the layout');
  });

  it('records a VibeOS-delivered prompt as the person said it (ADR-027)', () => {
    // Shape observed on the K10 (2026-12-19): the hook reports the label VibeOS adds.
    const hook = { hook_event_name: 'UserPromptSubmit', session_id: 'demo' };
    const prompt = inboxText('Ok, can you push everything?');
    expect(normalizeHook({ ...hook, prompt }, at)!.payload.text).toBe(
      'Ok, can you push everything?',
    );
    const typed = 'Prompt from the user via VibeOS is a feature I like';
    expect(normalizeHook({ ...hook, prompt: typed }, at)!.payload.text).toBe(typed);
  });

  it('produces stable ids for identical payloads (dedup)', () => {
    expect(normalizeHook(fixture[0], at)!.id).toBe(normalizeHook(fixture[0], new Date())!.id);
  });

  it('maps attention-relevant hooks', () => {
    const base = { session_id: 's', cwd: '/x/proj' };
    const perm = normalizeHook(
      {
        ...base,
        hook_event_name: 'PermissionRequest',
        tool_name: 'Bash',
        tool_input: { command: 'rm -rf build' },
      },
      at,
    );
    expect(perm).toMatchObject({
      eventType: 'approval.requested',
      payload: { summary: 'Bash: rm -rf build' },
    });
    const ask = normalizeHook(
      {
        ...base,
        hook_event_name: 'Notification',
        notification_type: 'elicitation_dialog',
        message: 'Pick one',
      },
      at,
    );
    expect(ask?.eventType).toBe('input.requested');
    const idle = normalizeHook(
      {
        ...base,
        hook_event_name: 'Notification',
        notification_type: 'idle_prompt',
        message: 'waiting',
      },
      at,
    );
    expect(idle?.eventType).toBe('notification');
    const fail = normalizeHook(
      { ...base, hook_event_name: 'StopFailure', error: 'rate_limit' },
      at,
    );
    expect(fail).toMatchObject({ eventType: 'turn.failed', payload: { summary: 'rate_limit' } });
    const intr = normalizeHook(
      {
        ...base,
        hook_event_name: 'PostToolUseFailure',
        tool_name: 'Bash',
        is_interrupt: true,
        tool_use_id: 't1',
      },
      at,
    );
    expect(intr?.eventType).toBe('turn.interrupted');
  });

  it('carries a trailing Next: line as the suggested prompt (ADR-036)', () => {
    const base = { session_id: 's', cwd: '/x/demo', hook_event_name: 'Stop' };
    const stop = normalizeHook(
      {
        ...base,
        last_assistant_message: 'Fixed the checkout test.\n\n**Next:** `Run the full CI suite`  \n',
      },
      at,
    );
    expect(stop).toMatchObject({
      eventType: 'turn.completed',
      payload: { summary: 'Fixed the checkout test.', next: 'Run the full CI suite' },
    });
    const plain = normalizeHook({ ...base, last_assistant_message: 'All done.' }, at);
    expect(plain?.payload).not.toHaveProperty('next');
    expect(plain?.payload.summary).toBe('All done.');
    const only = normalizeHook({ ...base, last_assistant_message: 'Next: commit it' }, at);
    expect(only?.payload).toMatchObject({ summary: 'Turn completed', next: 'commit it' });
    const secret = normalizeHook(
      { ...base, last_assistant_message: 'ok\nNext: export API_KEY=abc and deploy' },
      at,
    );
    expect(secret?.payload.next).toBe('export API_KEY=*** and deploy');
  });

  it('takes only the last line, and only a non-empty Next:', () => {
    expect(splitNextPrompt('Next: a\nthen more text')).toEqual({ text: 'Next: a\nthen more text' });
    expect(splitNextPrompt('Done.\nNext:   ').next).toBeUndefined();
    expect(splitNextPrompt('Done.\nnext: "Ship it"').next).toBe('Ship it');
    expect(splitNextPrompt('The next step: tests').next).toBeUndefined();
  });

  it('rejects invalid input and redacts secrets', () => {
    expect(normalizeHook({ hook_event_name: 'Stop' }, at)).toBeNull();
    expect(normalizeHook('nope', at)).toBeNull();
    expect(redact('API_KEY=abc123 GITHUB_TOKEN=xyz ok=1')).toBe(
      'API_KEY=*** GITHUB_TOKEN=*** ok=1',
    );
    expect(describeTool('Bash', { command: 'export OPENAI_API_KEY=sk-1' })).toBe(
      'Bash: export OPENAI_API_KEY=***',
    );
  });
});

describe('AskUserQuestion (docs-shaped)', () => {
  it('maps the question to input attention, not tool activity', () => {
    const ev = normalizeHook(askFixture, at)!;
    expect(ev).toMatchObject({
      eventType: 'input.requested',
      payload: { tool: 'AskUserQuestion', summary: 'Question: Which framework?' },
    });
    expect(ev.id).toBe(
      'claude-code:11111111-2222-3333-4444-555555555555:PreToolUse:toolu_01AskFromDocs000000000000',
    );
  });

  it('parses questions and builds the documented allow + updatedInput answer', () => {
    const req = parseAskUserQuestion(askFixture)!;
    expect(req.project).toBe('demo');
    expect(req.questions.map((q) => [q.id, q.multiSelect, q.options.length])).toEqual([
      ['q0', false, 2],
      ['q1', true, 2],
    ]);
    const body = askHookAnswer(req, [
      { questionId: 'q0', labels: ['Vue'], text: null },
      { questionId: 'q1', labels: ['Tests', 'Lint'], text: null },
    ]);
    expect(body.hookSpecificOutput).toMatchObject({
      hookEventName: 'PreToolUse',
      permissionDecision: 'allow',
    });
    const input = body.hookSpecificOutput.updatedInput as Record<string, unknown>;
    // updatedInput replaces the whole input: original questions must be echoed unchanged.
    expect(input.questions).toEqual((askFixture.tool_input as { questions: unknown }).questions);
    expect(input.answers).toEqual({ 'Which framework?': 'Vue', 'Which extras?': 'Tests, Lint' });
    const custom = askHookAnswer(req, [
      { questionId: 'q0', labels: [], text: 'Svelte' },
      { questionId: 'q1', labels: ['Lint'], text: null },
    ]).hookSpecificOutput as { updatedInput: Record<string, unknown> };
    expect(custom.updatedInput.answers).toEqual({
      'Which framework?': 'Svelte',
      'Which extras?': 'Lint',
    });
    expect(() => askHookAnswer(req, [])).toThrow();
  });

  it('answers a real desktop PermissionRequest with allow + updatedInput (ADR-042)', () => {
    expect(normalizeHook(askDesktop, at)).toMatchObject({
      eventType: 'input.requested',
      payload: { summary: 'Question: Which fallback should we build for the suggested answer?' },
    });
    const req = parseAskUserQuestion(askDesktop)!;
    expect(req).toMatchObject({ event: 'PermissionRequest', project: 'demo', toolUseId: null });
    const body = askHookAnswer(req, [
      { questionId: 'q0', labels: ['Ask a small model'], text: null },
    ]);
    const input = askDesktop.tool_input as { questions: unknown };
    expect(body).toEqual({
      hookSpecificOutput: {
        hookEventName: 'PermissionRequest',
        decision: {
          behavior: 'allow',
          updatedInput: {
            questions: input.questions,
            answers: {
              'Which fallback should we build for the suggested answer?': 'Ask a small model',
            },
          },
        },
      },
    });
    // Never a rule, mode change or interrupt (AGENTS.md security).
    expect(JSON.stringify(body)).not.toMatch(/updatedPermissions|interrupt|setMode/);
  });

  it('ends a held question when its dialog answered first or the turn ended', () => {
    const session_id = askDesktop.session_id as string;
    const post = { session_id, hook_event_name: 'PostToolUse', tool_name: 'AskUserQuestion' };
    expect(settledQuestion(post)).toEqual({ sessionId: session_id });
    expect(settledQuestion({ ...post, hook_event_name: 'PostToolUseFailure' })).toEqual({
      sessionId: session_id,
    });
    expect(settledQuestion({ session_id, hook_event_name: 'Stop' })).toEqual({
      sessionId: session_id,
    });
    expect(settledQuestion({ ...post, tool_name: 'Bash' })).toBeNull();
    expect(settledQuestion({ ...post, hook_event_name: 'PreToolUse' })).toBeNull();
    expect(settledQuestion(askDesktop)).toBeNull();
    expect(settledQuestion({ hook_event_name: 'Stop' })).toBeNull();
  });

  it('ignores other tools and ambiguous question sets', () => {
    expect(parseAskUserQuestion(fixture[1])).toBeNull();
    expect(parseAskUserQuestion({ ...askFixture, hook_event_name: 'PostToolUse' })).toBeNull();
    const dup = structuredClone(askFixture) as {
      tool_input: { questions: { question: string }[] };
    };
    dup.tool_input.questions[1]!.question = 'Which framework?';
    expect(parseAskUserQuestion(dup)).toBeNull();
  });
});

describe('settings merge', () => {
  const url = 'http://127.0.0.1:7420/hooks/claude-code';
  const existing = {
    model: 'opus',
    hooks: {
      PreToolUse: [{ matcher: 'Agent', hooks: [{ type: 'command', command: 'other-tool pre' }] }],
    },
  };

  it('adds hooks without touching existing config, idempotently', () => {
    const once = installHooks(existing, url);
    const twice = installHooks(once, url);
    expect(twice).toEqual(once);
    expect(once.model).toBe('opus');
    const hooks = once.hooks as Record<string, unknown[]>;
    expect(Object.keys(hooks).sort()).toEqual([...HOOK_EVENTS].sort());
    expect(hooks.PreToolUse).toHaveLength(2);
    expect(hooks.PreToolUse?.[0]).toEqual(existing.hooks.PreToolUse[0]);
    expect(hasHooks(once)).toBe(true);
  });

  it('updates the url and uninstalls cleanly', () => {
    const moved = installHooks(
      installHooks(existing, url),
      'http://127.0.0.1:9999/hooks/claude-code',
    );
    expect(JSON.stringify(moved)).not.toContain(':7420');
    expect(uninstallHooks(moved)).toEqual(existing);
    expect(uninstallHooks(installHooks({}, url))).toEqual({});
    expect(hasHooks(existing)).toBe(false);
  });

  it('adds the AskUserQuestion answer hook only when asked, and removes it otherwise', () => {
    const withAsk = installHooks(existing, url, { answers: true });
    const hooks = withAsk.hooks as Record<string, { matcher?: string; hooks: unknown[] }[]>;
    // PermissionRequest, not PreToolUse: Claude's dialog stays answerable while held (ADR-042).
    expect(hooks.PreToolUse).toHaveLength(2);
    const pre = hooks.PermissionRequest!;
    expect(pre).toHaveLength(2);
    expect(pre[1]).toEqual({
      matcher: 'AskUserQuestion',
      hooks: [{ type: 'http', url: `${url}/ask`, timeout: 300 }],
    });
    expect(installHooks(withAsk, url)).toEqual(installHooks(existing, url));
    expect(uninstallHooks(withAsk)).toEqual(existing);
    expect(() => installHooks({}, `${url}/ask`)).toThrow();
  });

  it('adds the next-prompt SessionStart instruction only when asked (ADR-036)', () => {
    const withNext = installHooks(existing, url, { nextPrompt: true });
    const start = (withNext.hooks as Record<string, { hooks: Record<string, unknown>[] }[]>)
      .SessionStart!;
    expect(start).toHaveLength(3);
    const handler = start[2]!.hooks[0]!;
    expect(handler.type).toBe('command');
    expect(handler.command).toBe(`echo '${NEXT_PROMPT_TEXT}' # vibeos-next-prompt`);
    expect(NEXT_PROMPT_TEXT).not.toContain("'"); // stays inside the single-quoted echo
    // ADR-045: a decision sent as a K10 suggestion would be asked twice; it goes to the dialog.
    expect(NEXT_PROMPT_TEXT).toContain('Never put a decision in it');
    expect(NEXT_PROMPT_TEXT).toContain('AskUserQuestion');
    expect(installHooks(withNext, url, { nextPrompt: true })).toEqual(withNext);
    expect(installHooks(withNext, url)).toEqual(installHooks(existing, url));
    expect(uninstallHooks(withNext)).toEqual(existing);
  });
});

describe('K10 prompt instruction (ADR-044)', () => {
  const url = 'http://127.0.0.1:7420/hooks/claude-code';

  it('is always installed as a SessionStart echo, once, and removed on uninstall', () => {
    const mine = {
      hooks: { SessionStart: [{ hooks: [{ type: 'command', command: 'echo hi' }] }] },
    };
    const once = installHooks(mine, url);
    const start = (once.hooks as Record<string, { hooks: Record<string, unknown>[] }[]>)
      .SessionStart!;
    const ours = start.flatMap((g) => g.hooks).filter((h) => h.type === 'command');
    expect(ours.map((h) => h.command)).toEqual([
      'echo hi',
      `echo '${K10_PROMPT_TEXT}' # vibeos-k10-prompts`,
    ]);
    expect(K10_PROMPT_TEXT).not.toContain("'"); // stays inside the single-quoted echo
    expect(K10_PROMPT_TEXT).toContain('Prompt from the user via VibeOS'); // matches inbox.ts
    expect(K10_PROMPT_TEXT).toContain('AskUserQuestion');
    expect(installHooks(once, url)).toEqual(once);
    expect(uninstallHooks(once)).toEqual(mine);
  });
});

describe('permission prompts (ADR-040, real payloads)', () => {
  const load = (name: string) => {
    const raw = JSON.parse(
      readFileSync(new URL(`../fixtures/${name}`, import.meta.url), 'utf8'),
    ) as Record<string, unknown>;
    delete raw._note;
    return raw;
  };
  const cli = load('permission-request.cli.json');
  const desktop = load('permission-request.desktop.json');
  const url = 'http://127.0.0.1:7420/hooks/claude-code';

  it('parses the captured CLI and desktop payloads', () => {
    expect(parsePermissionRequest(cli)).toMatchObject({
      sessionId: cli.session_id,
      project: 'proj',
      tool: 'Bash',
      detail: 'touch six.txt',
      complete: true,
    });
    const d = parsePermissionRequest(desktop)!;
    expect(d.project).toBe('fix-migration');
    expect(d.detail).toBe((desktop.tool_input as { command: string }).command);
    expect(d.preview.startsWith('Bash: sed -n 96,130p')).toBe(true);
    // The observation hook still maps it to an approval request.
    expect(normalizeHook(desktop, at)?.eventType).toBe('approval.requested');
  });

  it('never decides AskUserQuestion or ExitPlanMode, nor anything malformed', () => {
    expect(parsePermissionRequest({ ...cli, tool_name: 'AskUserQuestion' })).toBeNull();
    expect(parsePermissionRequest({ ...cli, tool_name: 'ExitPlanMode' })).toBeNull();
    expect(parsePermissionRequest({ ...cli, hook_event_name: 'PreToolUse' })).toBeNull();
    expect(parsePermissionRequest({ ...cli, tool_input: 'rm -rf /' })).toBeNull();
  });

  it('shows file tools as path and new text, others as JSON', () => {
    expect(permissionDetail('Write', { file_path: '/a.txt', content: 'hi' })).toBe('/a.txt\nhi');
    expect(permissionDetail('Edit', { file_path: '/a.ts', old_string: 'x', new_string: 'y' })).toBe(
      '/a.ts\n- x\n+ y',
    );
    expect(permissionDetail('WebFetch', { url: 'https://x.dev' })).toBe(
      '{\n "url": "https://x.dev"\n}',
    );
  });

  it('builds only allow or deny bodies', () => {
    expect(permissionHookDecision('allow')).toEqual({
      hookSpecificOutput: { hookEventName: 'PermissionRequest', decision: { behavior: 'allow' } },
    });
    expect(permissionHookDecision('deny').hookSpecificOutput.decision).toEqual({
      behavior: 'deny',
      message: 'Denied by the user in VibeOS',
    });
  });

  it('recognizes the same call settling regardless of key order, and turn ends', () => {
    const key = parsePermissionRequest(cli)!.callKey;
    const post = {
      session_id: cli.session_id,
      hook_event_name: 'PostToolUse',
      tool_name: 'Bash',
      tool_input: { description: 'Create an empty file named six.txt', command: 'touch six.txt' },
    };
    expect(settledPermission(post)).toEqual({ sessionId: cli.session_id, callKey: key });
    expect(settledPermission({ session_id: 's', hook_event_name: 'Stop' })).toEqual({
      sessionId: 's',
      callKey: null,
    });
    expect(settledPermission({ ...post, hook_event_name: 'PreToolUse' })).toBeNull();
    expect(settledPermission({ ...post, hook_event_name: 'Notification' })).toBeNull();
  });

  it('adds the permission hook only with --approvals, and removes it otherwise', () => {
    const withApprovals = installHooks({}, url, { approvals: true });
    const groups = (withApprovals.hooks as Record<string, unknown[]>).PermissionRequest!;
    expect(groups).toHaveLength(2);
    expect(groups[1]).toEqual({
      hooks: [{ type: 'http', url: `${url}/permission`, timeout: 600 }],
    });
    expect(installHooks(withApprovals, url, { approvals: true })).toEqual(withApprovals);
    expect(installHooks(withApprovals, url)).toEqual(installHooks({}, url));
    expect(uninstallHooks(withApprovals)).toEqual({});
  });
});
