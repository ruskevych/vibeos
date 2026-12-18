# Session handoff — 2026-12-18 (VOS-031/032: answer agent questions from K10/dashboard)

## Implemented

- Research → `docs/integrations/claude-code.md`, `codex.md` ("Answering questions"). Claude: a
  PreToolUse hook answers `AskUserQuestion` with `allow` + `updatedInput {questions, answers}`
  (documented). Codex: no hook can answer anything for questions; app-server
  `item/tool/requestUserInput` can (experimental), only for VibeOS-run threads.
- ADR-015 (supersedes ADR-006's always-204 for `/hooks/claude-code/ask` only). AGENTS.md security
  rule and ARCHITECTURE updated in the same change.
- Core `questions.ts` (question shape, `resolveAnswers`); claude-code `ask.ts`
  (`parseAskUserQuestion`, `askHookAnswer`); PreToolUse(AskUserQuestion) now maps to
  `input.requested`; installer `--answers` adds the matcher hook (timeout 300).
- Server: `QuestionBroker` (`apps/server/src/questions.ts`, in memory), `/hooks/claude-code/ask`
  (held ≤ `VIBEOS_ANSWER_WINDOW_SECONDS`, default 60), `/api/questions`, `/:id`, `/:id/answer`,
  `/:id/release`, WS `{type:'questions'}`, device summary `questions` + per-session `q`.
- K10 `ui.py` question screen + `main.py` network calls; dashboard answer box (radio/checkbox +
  free text, "Answer in terminal").

## Tested

- Per stage: typecheck, eslint + prettier, vitest (incl. new `questions.test.ts` files), K10 unittest — see
  the commit for counts. Dashboard checked in the browser pane against a scratch server (port 7431):
  live WS form, answer sent, hook returned the answer body.
- Live: `claude -p --model haiku --setting-sources local --settings <temp>` (2.1.170) — option
  answer and free-text answer both reached Claude as the tool result. User settings untouched.
- NOT tested: K10 hardware; interactive terminal behavior while the hook is held (VOS-034); Codex.

## Outstanding

- Both live runs ended with a synthetic "Prompt is too long" on the next haiku turn, after the tool
  result was recorded. Not investigated; looks unrelated to hooks.
- The user's real VibeOS server is running on 7420 from the main checkout; it does not have this
  change until merged and restarted. `--answers` is not installed in the user's settings.

## Exact next step

VOS-034 with the user (interactive check, decide the default window), then merge. Without the
user: VOS-014 → VOS-033.
