# Security policy

VibeOS runs on your own machine, watches your coding agents and can start, message or interrupt
them after you confirm. Bugs that weaken that boundary matter, so please report them privately.

## Reporting a vulnerability

Use GitHub's private reporting: on the repository page open **Security → Report a
vulnerability** ([direct link](https://github.com/ruskevych/vibeos/security/advisories/new)).
Please do not open a public issue or pull request for it.

Include what you can: the affected route or component, steps to reproduce, the impact, and the
commit you tested. You should hear back within a week. This is a small volunteer project, so there
is no bug bounty.

Only the latest `main` is supported; there are no maintained release branches yet.

## Security model in short

The full model is in
[`docs/ARCHITECTURE.md#security-model`](docs/ARCHITECTURE.md#security-model). These are the
promises a report would show to be broken:

- The trust boundary is your local user account. The server binds `127.0.0.1` by default;
  non-loopback requests need `Authorization: Bearer $VIBEOS_DEVICE_TOKEN`, and the server refuses
  to bind to the network without a strong token.
- The `Host` header is checked (DNS rebinding), no CORS headers are sent, and write routes reject
  cross-site browser requests.
- Observation hook endpoints are loopback-only and always answer an empty `204`, so they cannot
  steer an agent. The one opt-in exception returns an `AskUserQuestion` answer that a person chose.
- No API runs arbitrary commands. Agent actions are only proposed; they run after a confirmation
  on the local dashboard or a held K10 button, expire after 2 minutes, and have their parameters
  fixed when proposed. A spoken "yes" never confirms.
- Agents start only inside `VIBEOS_PROJECT_ROOTS`, never with `bypassPermissions`, and never
  inherit `VIBEOS_*` or `SLACK_*` environment variables.
- External integrations are read-only. OAuth tokens stay in `data/secrets/` (mode 0600) and are
  never returned by an API or sent to the K10.
- Stored payloads are truncated and redacted; tool output is never stored.

## Out of scope

- Attacks that already need your user account or root on the machine running VibeOS.
- Running with `VIBEOS_HOST` set to a non-loopback address on an untrusted network: the bearer
  token is sent in clear over HTTP. Use it only on a network you trust.
- Weaknesses in Claude Code, Codex, Slack or the K10 firmware themselves; report those upstream.
