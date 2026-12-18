# Session handoff — 2026-12-18 (VOS-063 K10 release + setup guide)

On `main`. The repository is public; local worktree branches still hold pre-rewrite history:
never push them.

## What changed

- `scripts/lib/k10.ts` (+ tests): device file list, `config.py` renderer and validation, LAN
  address choice, mpremote arguments, a reproducible zip writer (Node built-ins only).
- `pnpm k10:bundle` (`scripts/k10-bundle.ts`): `dist/vibeos-k10-v<version>.zip` (gitignored) with
  the device files, `config.example.py`, the K10 README, LICENSE and `INSTALL.txt`. No config.
- `pnpm k10:install` (`scripts/k10-install.ts`): asks Wi-Fi (password hidden), token/port from
  `.env`, suggests the Mac's LAN IP, writes `apps/k10/config.py` (0600), uploads with mpremote
  (`uvx mpremote` fallback) and resets. Reuses an existing config, refuses a token mismatch;
  `--reconfigure`, `--device`, `--host`, `--dry-run`.
- `docs/SETUP.md`: server, Claude Code, Codex, K10 (flash, install, check), troubleshooting,
  removal. README, `apps/k10/README.md` and `AGENTS.md` point to it and the new commands.

## Tested

`pnpm typecheck` ✅ · `pnpm lint` ✅ · `pnpm test` 154 ✅ · `pnpm test:k10` 70 ✅. Zip: `unzip -t`,
`ditto -x -k`, `py_compile` of every file, byte-identical rebuild. Installer: driven through
`expect` (prompts, hidden password, dry run, config write + 0600, reuse, token mismatch) with a
fake `mpremote`. **Not run against a real K10 or a real mpremote.**

## Exact next step

Release v0.1.0: tag, `pnpm k10:bundle`, `gh release create v0.1.0 dist/vibeos-k10-v0.1.0.zip`.
Then VOS-020 with the device (also proves `pnpm k10:install` end to end).
