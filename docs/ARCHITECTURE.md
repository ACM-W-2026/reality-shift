# Architecture

Vercel serves a static Vite SPA. The browser talks directly to FastAPI on Render over HTTPS. PostgreSQL owns team state and durable events. Use one FastAPI worker on one Render instance for the initial event. TanStack Query holds server snapshots. Component state owns temporary drafts, selection and presentation. Tokens stay in memory. Use Zustand only if later UI requirements justify it.

## Trust boundaries

- FastAPI owns session identity, set assignment, puzzle gates, evaluations, timers, scoring, hints, decisions and asset authorization. The React bundle contains public UI and types. The engine projects validated public question views from server-only content.
- Keep confidential documents outside the checkout. Read private content from a backend-only mount via `PRIVATE_DATA_DIR`. Validate manifests at startup, scope IDs to event/set, and prevent path traversal. Once a gate is earned, grant short-lived access bound to the team/session. Check the gate and capability at delivery, send private cache controls, and avoid logging capability URLs. The restored crop is first unlocked once and remains accessible to the entitled team through a fresh grant.
- Configure exact CORS origins for each environment and HTTPS in production. Phase 1 supplies security headers, sanitized errors, disabled production docs and development routes, and omitted sourcemaps. Before event deployment add body limits, login and submit rate limits by identity/IP, secure credential hashing, revocation, role enforcement and audited organiser actions. Trust forwarded client IP only from verified proxy hops.
- Use parameterized SQLAlchemy queries and Alembic migrations. Use one transaction for each game mutation. Track policy version, revision, audit and recovery. Readiness performs a bounded database query. Liveness stays independent of PostgreSQL.

## Server-Sent Events

See the [API contract](API_CONTRACTS.md) for the wire envelope. Authenticate bearer headers before subscribing. Team audience matches the active session's team, board depends on visibility and audience permission, and admin requires organiser permissions. Vercel never proxies streams. Send `text/event-stream`, `Cache-Control: no-store, no-transform` and a heartbeat comment every 15–20 seconds. Publish committed state changes and periodic clock synchronization, with no one-second ticks. Ship revision and server time. Fetch absolute deadlines from state and estimate visual countdown from a monotonic local baseline.

Use per-subscriber bounded queues and a single-process fan-out indexed by audience and identity. Start with configurable budgets such as 16 frames per queue, 2 streams per session/audience and 150 total streams. Set a configurable per-IP cap after rehearsal to accommodate shared campus NAT. Coalesce invalidations and close connections whose queue stays full or whose writes time out. Release queue and cap reservations in `finally` after disconnect, timeout or cancellation. Never hold a database connection while waiting to write.

Takeover, logout and admin revoke close affected streams immediately via local signaling. Recheck durable session expiry/generation during heartbeat intervals as a backstop. The client aborts on logout and stops retrying on 401/403. Retry transient errors with jittered exponential backoff (initial 0.5 s, max 30 s), honor Retry-After, and refetch the audience snapshot after each reconnect. Subscribe before taking the snapshot and treat revisioned events during the fetch as invalidations when newer than the returned snapshot. Refetch on gaps or lost wakeups. No replay guarantee is required for v1. PostgreSQL is durable even if the worker restarts or notification fails.

Team, organiser and board streams share the authenticated broadcaster. The [operations handoff](OPERATIONS.md) describes snapshot revisions, coalesced refreshes and board visibility. The finite smoke stream remains available only in development.
