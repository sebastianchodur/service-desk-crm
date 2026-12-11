# Decisions

Defaults chosen without asking, with the reason. Newest at the bottom.

| Date | Decision | Why |
|---|---|---|
| 2026-12-11 | SQLite in one file instead of Postgres | It is a demo. One file means one container, no setup, and a reset is a drop and re-seed in under a second. |
| 2026-12-11 | The user switcher sends `X-Agent-Id`, no login | The point is to show roles and departments quickly. A login screen with fake passwords would add nothing a reviewer can check. |
| 2026-12-11 | Email, SMS and calls are simulated inside the app | Nothing may reach a real person. The simulation still has the real rules: SMS segments and encoding, opt-in, invalid numbers, delivery states. |
| 2026-12-11 | SMS delivery is computed from the creation time when read, not by a background worker | Same visible behavior without a scheduler, and tests can check it with a fixed clock. |
| 2026-12-11 | SLA counts calendar minutes (24/7) and pauses only in `pending` | Business hours would need holiday calendars. Pausing on "waiting for customer" is the rule most desks use and is easy to verify. |
| 2026-12-11 | At risk means the last 25 % of the SLA window | Scales with the target: 15 minutes on a 1 hour target, 2 hours on an 8 hour one. |
| 2026-12-11 | Auto-assign picks the least loaded active agent, online first, ties to the lowest id | Deterministic, explainable, and testable. |
| 2026-12-11 | Seed data generated relative to "now" from a fixed seed | The dashboard always shows today's work, and the same seed gives the same story. |
| 2026-12-11 | The Claude assistant is off unless `CRM_AI_ENABLED=1` and a key are set, with a rule-based fallback | No paid calls by default. The page works the same way with or without a key. |
| 2026-12-11 | Hash routing and one global refresh counter instead of a router and a data library | Fewer dependencies. After any change every visible list reloads, which is enough at this data size. |
