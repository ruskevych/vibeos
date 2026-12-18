# Roadmap

Milestones are independently shippable. Task-level detail lives in `docs/BACKLOG.md`.

| #   | Milestone               | Outcome                                                                                                                        | Status                                                      |
| --- | ----------------------- | ------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------- |
| M0  | Foundation              | Monorepo, TS, lint/format, CI, AI-native docs, health check                                                                    | done                                                        |
| M1  | Backend foundation      | Fastify, SQLite, normalized events, session registry, WS, tests                                                                | done                                                        |
| M2  | Claude Code integration | Hook installer, ingestion, lifecycle, permission/notification detection, e2e                                                   | mostly done — interactive payload capture pending (VOS-011) |
| M3  | Codex integration       | app-server client, discovery, streaming, lifecycle, capability doc, e2e                                                        | started — docs + mapper only (VOS-012, VOS-013)             |
| M4  | Dashboard               | Overview, sessions, detail, attention queue, timeline                                                                          | basic version done; polish in backlog                       |
| M5  | UNIHIKER K10            | Connectivity, screens, navigation, LEDs, notifications                                                                         | code drafted, not run on hardware (VOS-020)                 |
| M6  | Reliability             | Retention, run-at-login service, integration health, stale-session handling                                                    | todo                                                        |
| M7  | Safe agent control      | ADR + design for approve/deny/interrupt with explicit confirmation; then implementation                                        | todo — design first (VOS-030)                               |
| M8  | Voice                   | Intents + responses (done), K10 offline commands (blocked: no documented MicroPython ASR), natural-language Mode B via Mac STT | started — see docs/integrations/voice.md                    |

Principles for ordering: read-only before control; real payloads before mappings; the K10 is the
product, the dashboard is the debugger.
