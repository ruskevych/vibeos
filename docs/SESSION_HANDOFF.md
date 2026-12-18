# Session handoff — 2026-12-18 (VOS-062 community files)

On `main`. The repository is public (VOS-060); history was rewritten before that, so local
worktree branches still hold the old history: never push them.

## What changed

- `CONTRIBUTING.md`: what helps most, setup, tests and real sanitized fixtures, commits/PRs,
  agent-written PRs; points to `AGENTS.md` rather than repeating it.
- `SECURITY.md`: private reporting via GitHub "Report a vulnerability" (private vulnerability
  reporting enabled on the repo with `gh api -X PUT …/private-vulnerability-reporting`), the
  security model in short (full one in `docs/ARCHITECTURE.md`), out of scope (incl. bearer token
  over plain HTTP when bound to the network).
- `CODE_OF_CONDUCT.md`: adopts Contributor Covenant 2.1 by link; reports by email to the
  maintainer via their GitHub profile (no address in the repo, by the user's choice).
- `.github/ISSUE_TEMPLATE/` (bug and feature forms, security contact link), PR template.
- `package.json`: `repository`, `homepage`, `bugs`. README links the new files. Render notes no
  longer name an internal branch.

## Tested

`pnpm typecheck` ✅ · `pnpm lint` (eslint + prettier) ✅ · `pnpm test` 144 ✅ · `pnpm test:k10` ✅.
Docs and config only; the issue forms were not previewed on GitHub.

## Exact next step

Back to product work: see `docs/STATE.md` "Next recommended task".
