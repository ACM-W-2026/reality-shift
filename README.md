# Reality Shift

An investigative escape-room competition for individual participants from the SSN ACM-W Student Chapter. The backend includes the core game engine and an explicitly synthetic rehearsal pack for Sets A, B and C. See the [core engine handoff](docs/CORE_ENGINE.md) for provisioning, evaluator integration and private content.

## Local setup

Requires Node 24 LTS, npm, Python 3.13 and PostgreSQL. Run the commands from the repository root unless a command changes directories.

```sh
docker compose up -d --wait db
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
python3.13 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
(cd backend && .venv/bin/alembic upgrade head)
```

An external or native local PostgreSQL instance also works. Create an empty database and set `DATABASE_URL` in `backend/.env`. Compose uses port 55432. The sample credential is local-only. Keep event credentials outside Git. See [the assets pipeline](assets_pipeline/README.md) for private content.

Run each command in its own terminal.

```sh
cd backend && .venv/bin/uvicorn app.main:app --reload
```

```sh
npm --prefix frontend run dev
```

Open the [connectivity screen](http://127.0.0.1:5173/dev). The API exposes [liveness](http://127.0.0.1:8000/health/live), [database readiness](http://127.0.0.1:8000/health/ready), and the development-only SSE smoke check.

```sh
curl -N http://127.0.0.1:8000/dev/stream
```

## Checks

For PostgreSQL integration tests, set `TEST_DATABASE_URL` to a dedicated database whose name ends in `_test`. Use the environment or ignored `backend/.env.test`. Without it, only the database-independent tests run.

```sh
(cd backend && .venv/bin/ruff check app migrations tests ../scripts)
(cd backend && .venv/bin/pytest)
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend test
VITE_API_ORIGIN=https://api.example.com npm --prefix frontend run build
./scripts/contracts.sh
```

For the full Chromium rehearsal, configure a dedicated synthetic database and a fresh, closed event as described in [Organiser operations](docs/OPERATIONS.md#rehearsal). Playwright starts Vite and FastAPI on ports 5173 and 8000 by default. Use `PLAYWRIGHT_FRONTEND_PORT`, `PLAYWRIGHT_BACKEND_PORT`, `VITE_API_ORIGIN` and `CORS_ORIGINS` together to test on isolated ports.

```sh
(cd frontend && npx playwright install chromium && npm run test:e2e -- --workers=1)
```

## Branches and deployment

`main` is production, `preview` is integration, and feature branches use isolated worktrees. Use the feature owner boundaries and merge order in [Workstreams](docs/WORKSTREAMS.md). Open feature PRs into `preview` once publication is authorised. Release `preview` to `main` after approval and verification.

```sh
git worktree add -b feature/round-1 ../reality-shift-round-1 preview
```

Configure Vercel with root directory `frontend`, Node 24, and an HTTPS `VITE_API_ORIGIN` for each enabled environment. The static SPA calls Render directly. The build emits a CSP tied to that origin and omits source maps. Configure each stable frontend origin in Render's JSON `CORS_ORIGINS` array. Set `DATABASE_URL` to the PostgreSQL service connection string. The Render baseline uses one worker, an external database, manual deploys and the free web plan for initial smoke checks. Hosting plan, capacity and availability need event-day rehearsal. Deploy configuration is checked in for later use. [Vercel static configuration](https://vercel.com/docs/project-configuration/vercel-json) · [Render Blueprint reference](https://render.com/docs/blueprint-spec)

## Contracts

- [Product specification](docs/PRODUCT_SPEC.md)
- [Architecture and streams](docs/ARCHITECTURE.md)
- [API contracts](docs/API_CONTRACTS.md)
- [Puzzle lifecycle](docs/PUZZLE_CONTRACT.md)
- [Workstream ownership and integration](docs/WORKSTREAMS.md)
- [Organiser console and leaderboard rehearsal](docs/OPERATIONS.md)
