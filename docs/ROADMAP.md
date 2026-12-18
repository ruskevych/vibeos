# Roadmap

Milestones are independently shippable. Task-level detail lives in `docs/BACKLOG.md`.

| #   | Milestone               | Outcome                                                                                                                                                        | Status                                                                 |
| --- | ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| M0  | Foundation              | Monorepo, TS, lint/format, CI, AI-native docs, health check                                                                                                    | done                                                                   |
| M1  | Backend foundation      | Fastify, SQLite, normalized events, session registry, WS, tests                                                                                                | done                                                                   |
| M2  | Claude Code integration | Hook installer, ingestion, lifecycle, permission/notification detection, e2e                                                                                   | mostly done — interactive payload capture pending (VOS-011)            |
| M3  | Codex integration       | Hooks adapter for user sessions (ADR-014), app-server client for VibeOS-run threads, capability doc, e2e                                                       | in progress — verified mapper + strategy; VOS-013, VOS-014             |
| M4  | Dashboard               | Overview, sessions, detail, attention queue, timeline                                                                                                          | basic version done; polish in backlog                                  |
| M5  | UNIHIKER K10            | Connectivity, screens, navigation, LEDs, notifications                                                                                                         | code drafted, not run on hardware (VOS-020)                            |
| M6  | Reliability             | Retention, run-at-login service, integration health, stale-session handling                                                                                    | todo                                                                   |
| M7  | Safe agent control      | Confirmed actions (ADR-017), provider adapters for Claude Code + Codex, capability registry, handoffs, approval relay, unified tasks, Slack (read-only MCP)    | built — Claude verified live; Codex + Slack mocked only (VOS-048..050) |
| M8  | Voice                   | Intents + responses, conversation context, voice gateway (STT/TTS on the Mac), K10 confirm screen; on-device ASR/audio transport blocked on firmware (VOS-022) | server side built; device audio open (VOS-024..026)                    |

Principles for ordering: read-only before control; real payloads before mappings; the K10 is the
product, the dashboard is the debugger.
