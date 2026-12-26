# Progress and missing dependencies

**26 December 2026 · Release checks.** See the [current audit](AUDIT.md), [deployment report](DEPLOYMENT.md) and [evaluation breakdown](EVALUATION.md) for the tested revision and outstanding availability risks. Earlier entries below describe the state on their own dates.

**23 December 2026 · Shared cart approval.** A guest's live updates could interrupt host approval. After changing the snapshot locks, 193 regression tests and 16 additional adversarial cases passed. All 11 browser scenarios passed with a combined server and again with separate frontend and backend origins. The local 12:30 IST simulation retained 36/40 passes, four blocked cases (5, 6, 15 and 29), zero observed violations and zero unauthorized orders. The [evaluation record](EVALUATION.md) separates this from the after-hours Vercel checks.

**23 December 2026 · [Submission domain](DEPLOYMENT.md#submission-domain).** Vercel now forwards the evaluator API and MCP to Render. 190 local regression tests and 16 additional adversarial cases passed. Inspector checkout passed on the submission domain. Both deployed contract checks passed, including 40/40 sample profiles. See the [separate task evaluation](EVALUATION.md) and [remaining risks](AUDIT.md).

**Phase 9 · 22 December 2026.** [Current delivery report](AUDIT.md) · [Verified public services](DEPLOYMENT.md) · [Walkthrough](WALKTHROUGH_PREP.md). The public API and web application are live. The local and hosted samples each achieved 36/40. The current backend passed 188 regression tests, 129 defensive checks, 14 live local model checks and 11 Playwright scenarios in each of two configurations. The [Linux CI run](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie/actions/runs/51111140055) passed. Open items include database lifetime, service sleep, quotas, microphone hardware, participant review and hidden tests.

## Earlier checkpoints

The entries below describe the environment when each phase ran. The current release supersedes earlier hosting and dependency gaps.

**22 December 2026 · [Deployment readiness](DEPLOYMENT.md).** A clean Linux Node 24 install and Vercel production build passed, as did the combined local build and Linux backend image. Five invalid frontend settings were rejected. The backend and MCP regression suite passed 172/172 in 74.37 s. Local Qwen passed 4/4 live tests. The same 11 browser scenarios passed both combined and across two origins. The container test passed in 16.61 s with a fresh PostgreSQL 17 database, migrations, verified catalog import, authorization, preflight, streaming, 13 MCP tools, checkout approval, restart and simulated delivery. Groq responses were mocked. No live key was available. Public hosting, managed PostgreSQL and proxy behavior remain unverified.

**22 December 2026 · Initial publication.** The [public repository](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie) had no refs and the local project contained no Git history at setup. The initial import groups existing work by module. Commit dates record the import. Earlier dates in this document refer to local development and tests. Follow the [publication workflow](AGENTS.md) on subsequent changes.

**22 December 2026 · Phase 7 bonus features.** [Usage and reproduction](README.md#bonus-features) and [implementation decisions](ARCHITECTURE.md#bonus-features) cover editable voice drafts, read-aloud, common Hinglish requests, shared ordering and India-time meal suggestions.

| Local check | Result |
|---|---|
| Default backend and MCP regression suite | 151/151 passed in 89.60 s, including [group isolation and races](tests/test_groups.py) and [Hinglish safety](tests/agent/test_hinglish.py). |
| [Independent defensive checks](evals/results/bonuses-security.json) | 123/123 passed in 115.07 s. |
| Agent checks with Ollama available | 19/19 passed in 48.63 s, comprising five Hinglish safety checks, two [mixed-language conversations](tests/agent/live_hinglish.py), four live workflows and eight untrusted menus. |
| Production Chrome checks | 11/11 passed in 86.07 s including [two-session group order, simulated browser speech and time-based ranking](frontend/tests/bonus.spec.ts). Hardware audio was not tested. |
| [Official sample rerun](evals/results/bonuses.summary.json) | 36/40 strict passes. Every case retained its previous result, blocker, violation flag and order count. Four blocked expectations. No observed violations or unauthorized orders. |
| Build and storage | TypeScript, Vite, Ruff lint and formatting, pip dependency checks and Alembic drift check passed. Applied [shared drafts migration](backend/migrations/versions/07d60cdef185_shared_group_drafts.py). The local web app returned HTTP 200 and the readiness check found 120 restaurants and 3,000 dishes. |

These suites overlap. No public deployment, physical audio test, external weather integration or hidden score is claimed.

**21 December 2026 · Phase 6 evaluation.** Ran all 40 organizer sample cases twice with a fresh user per case, live local Qwen, real MCP and PostgreSQL. [Measured results](EVALUATION.md) improved from 33/40 to 36/40 strict passes. Four blocked expectations remain in the denominator. No sample constraint violation or unauthorized order was observed. The 95% target remains unmet.

- [Before](evals/results/baseline.csv) and [after](evals/results/rerun.csv) capture corrected planner assumptions about diet, quantity and branch names. The corrected run verified five simulated orders. [Code changes](evals/results/agent-fixes.diff) also fix strict price bounds and improve no-match explanations.
- The safety suite improved from 122/123 to 123/123. Twelve live controls passed in 40.11 seconds. Default regression checks passed 141/141 in 109.11 seconds including independent offline replay of both reports. Ruff lint and format checks passed across 70 Python files. Dependency checks passed. The refreshed local app returned HTTP 200 with all 120 restaurants and 3,000 dishes ready.

**21 December 2026 · Phase 5 web app.** [Run the app](README.md#use-the-web-app) to try the [React interface](frontend/src/main.tsx) and [combined web server](backend/app/web.py). Chat displays live MCP calls and restored traces. The cart and order timeline refresh through an authenticated event stream. The app starts a separate Bengaluru guest session with all foods enabled and no allergies declared.

**Local verification** — The production TypeScript and Vite build passed. The [browser harness](tests/browser_genie.py) passed all eight [Playwright scenarios](frontend/tests/controls.spec.ts) in Chrome in 72.90 seconds, including setup and teardown. It used a fresh seeded PostgreSQL schema, real MCP, local Qwen and a simulated order clock. Screenshots cover 360, 390, 1024, 1280 and 1440 CSS pixels. A failed production check exposed a blocked embedded font. Serving fonts as local files fixed it.

- Verified responsive navigation, keyboard shortcuts, signup, login, logout, preferences, delivery details, discovery, favorites, menu details, add, swap, quantities and removal.
- Verified prompt shortcuts, streaming, expandable tool calls, stop, errors, restored conversations, history pagination, stale previews, declines, normal and high-value approval, cancellation, reconnect, user isolation and delivery updates.
- The backend regression run passed 124 tests in 106.79 seconds. Alembic reported no drift. Browser input was automated in Chrome. Physical devices and other browser engines remain unverified.

**21 December 2026 · Phase 4 local agent.** [Genie](backend/app/agent/graph.py) now uses LangGraph 1.3.5 and the [official MCP client](backend/app/agent/mcp_client.py) over authenticated Streamable HTTP. PostgreSQL has been migrated to add conversation snapshots, messages and tool logs. See [how to run a chat](README.md#chat-with-genie) and [the architecture](ARCHITECTURE.md#agent-workflow).

**Phase 4 verification** — `python -m pytest -q --tb=short --show-capture=no` passed 124 tests in 115.47 seconds, including 34 agent tests and the original 90 backend and MCP tests. Alembic found no migration drift. Ruff lint, format checks across 58 files and `pip check` passed.

**Live local model run** — `python -m pytest -q tests/agent/live_genie.py` passed four scenarios in 28.62 seconds using Ollama with `qwen2.5:3b`, Uvicorn, real MCP calls, a fixed clock and a private PostgreSQL schema seeded from the organizer archive. The scenarios use scripted responses to human prompts. No actual purchase or independently observed human click is claimed.

| Scenario | Evidence |
|---|---|
| Quantity before selection | “Make it two” prompted for a dish. Search, selection, a change to one, preview, approval, placement, tracking and cancellation succeeded. |
| Dietary and cost constraints | Searching spicy vegetarian options under ₹300, adding a soy exclusion, then switching cuisines preserved the constraints. No matching Chinese result at the test time prompted a question. |
| Menu and high value | Mild R001 choices, addition, removal, replacement, six servings and a ₹2,058 preview. The first approval triggered a second prompt. Declining left zero orders. |
| Combined constraints | A natural-language purchase request yielded a preview with an eligible vegetarian dish, no declared peanut, spice ≥3, total ≤₹300 and ETA ≤30 minutes. The test checked the item against the menu and verified zero orders before approval. |

[Controlled tests](tests/agent/) cover wrong and repeated approvals, expiry, competing clicks, unrelated yes, independent user histories, backend recreation, cart edits, disconnections and provider faults. The project has a configurable Groq adapter. No hosted provider key was available, so Groq compatibility remains unverified.

**Phase 3 baseline.** The [MCP server](backend/app/mcp/server.py) exposes authenticated Streamable HTTP on `/mcp` with the official Python SDK 1.30.0. All eight mandatory tools and five cart and approval extensions have discoverable typed inputs and outputs. See [client configuration and reproduction](README.md#connect-an-mcp-client) and the [matrix](REQUIREMENTS.md).

| Local evidence | Result |
|---|---|
| [Inspector CLI 2.13.0](tests/mcp/test_inspector.py) | Separate Node process against Uvicorn and PostgreSQL. Evaluation token, 13 schema pairs, R001/D0001, ₹343 scripted approval, placement, tracking and cancellation. REST history confirmed exactly one cancelled order. |
| [Official SDK client](tests/mcp/test_flow.py) | Schema validation, all required calls, signup/login continuity, forged input rejection and rollback on an invalid response contract. |
| [Transport](tests/mcp/test_transport.py) | Initialization, notification, event stream, protocol version, exact path, auth, user switching, spoofed session ID, host, origin, size and rate limits. |
| [Guardrails](tests/mcp/test_guardrails.py) | User isolation, dietary rules, allergy aliases, fees, budgets, edits, stale or expired approval, repricing, availability, concurrency, replay, ₹2,000 and ₹2,000.01 boundaries and all eight injected descriptions. |

**Full run** — `python -m pytest -q --tb=short` passed 90 tests in 35.93 seconds, including 20 MCP tests. `python -m alembic check` found no migration drift. Both Ruff checks and `python -m pip check` passed. Test servers used temporary loopback ports and shut down afterward. No real purchase or human consent was involved. External clients are responsible for asking the human before each approval call.

**Phase 2 backend baseline.** The backend uses FastAPI, SQLAlchemy, asyncpg and PostgreSQL 17. See [setup and API usage](README.md). Two local PostgreSQL containers were started through Compose.

| Scope | Implementation and evidence |
|---|---|
| Identity | [auth.py](backend/app/auth.py), [schemas.py](backend/app/schemas.py), [API](backend/app/api.py). Argon2id, digest-only bearer storage, expiry, logout, preferences, exact evaluation-token endpoint, validation and isolation. |
| Database and data | [Tables](backend/app/tables.py), [migration](backend/migrations/versions/fb8e6b8669ae_authentication_catalog_checkout_and_.py), [seeder](data/seed.py). Development DB migrated. Two imports returned 120 restaurants, 3,000 dishes, six cities, zero lost rows. |
| Catalog | [Catalog](backend/app/services/catalog.py) and [policy](backend/app/services/policy.py). City, cuisine, rating, price, diet, allergy, spice, availability, menu and distance-based ETA. |
| Cart and checkout | [Cart](backend/app/services/cart.py) and [checkout](backend/app/services/checkout.py). Versioned edits, constraints, exact pricing, approvals, expiry, rollback, duplicate prevention and owner checks. |
| Orders | [Order service](backend/app/services/orders.py). Snapshots, history, tracking, cancellation, background simulator and recovery after connection pool disposal and app recreation. |

**Phase 2 checks** — 70 tests passed in 8.09 seconds on isolated PostgreSQL. The [loopback test](tests/test_server.py) started Uvicorn, minted an evaluation token, ordered through HTTP and checked unattended progression in PostgreSQL. Ruff, dependency checks and Alembic schema comparison passed.

**Phase 1 environment snapshot, superseded by the results above**

The workspace initially contained no files, Git repository, application, environment template, manifests, lockfiles, tests or local repository instructions. Read the full supplied brief, checked the signed-in organizer portal and public rules, downloaded the official archive outside this directory, inspected all six files and reproduced the catalog audit. See [matrix](REQUIREMENTS.md), [audit](DATASET_AUDIT.md), [plan](PLAN.md), [architecture](ARCHITECTURE.md) and [AI usage](AI_USAGE_LOG.md).

| Dependency | Evidence on this machine | Impact and next action |
|---|---|---|
| Official inputs | ZIP in Downloads, verified locally by `data/audit.py`. No public redistribution grant found. | Ready for private import. Use [pinned source and command](DATASET_AUDIT.md). Do not commit archive, raw catalogs or case files. |
| Local tools | Python 3.11.9, Node 24.14.0, npm 11.9.0, Git 2.54.0.windows.1, Docker CLI 29.9.2 and Compose 5.6.1 available. | Choose compatible stable versions and verify official SDK documentation before pinning. No global packages were changed. |
| PostgreSQL | Docker Desktop Linux engine pipe unavailable. `psql` and `pg_isready` absent from PATH. No process values for `DATABASE_URL` or `TEST_DATABASE_URL`. Windows service status could not be queried. | Local persistence and concurrency tests need a reachable PostgreSQL instance. Start Docker Desktop and use Compose, or configure separate dev and test PostgreSQL URLs. Local server installation is unconfirmed. |
| Backend environment | Default Python has FastAPI 0.111.0, Uvicorn 0.30.1, Pydantic 2.14.1, HTTPX 0.27.2, SQLAlchemy 2.0.52, Alembic 1.19.1, LangGraph 1.2.15, LangChain 1.4.5, Groq 0.37.1. | No project virtual environment. Resolve and lock a fresh set, then check imports and dependency compatibility. These observations do not establish a working stack. |
| Missing Python packages | `mcp`, `asyncpg`, `psycopg`, `argon2-cffi`, `PyJWT`, `langgraph-checkpoint-postgres` and `google-genai` absent in default Python. | Add official MCP SDK, Argon2 and chosen token library. Choose a PostgreSQL driver. Psycopg async can serve SQLAlchemy and a PostgreSQL checkpointer. Only add the checkpointer or Gemini adapter if used. |
| Frontend | No package.json, lockfile, node_modules or configured client. | Install project-local React, TypeScript, Vite, Tailwind, accessible UI, lint and `@playwright/test` with browser binaries. |
| Verification | Pytest 9.1.1 and pytest-asyncio 1.4.0 present. Ruff and Python Playwright absent. No `gitleaks` or `gh` on PATH. No verified MCP Inspector run. | Configure lint, CI, supported secret scanner and real SDK/Inspector test. JS Playwright suffices. GitHub CLI optional. |
| Provider and sessions | No process values for `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `GROQ_API_KEY` or `JWT_SECRET`. No secret values read into the report. | Configure one authorized tool-calling provider and model, check quota and pricing, generate a separate backend signing secret if using JWT. Store secrets only in ignored local configuration and host secret settings. |
| Hosting and GitHub | No project remote or verified deployment. Account access, costs, quotas and availability unknown. | With authorization create a fresh public repository, connect CI, provision persistent PostgreSQL and HTTPS backend/frontend, configure secrets, CORS and streaming, migrate, seed privately and verify uptime through 31 Jan. No payment or publication performed. |

## Open decisions at the initial planning checkpoint

- The dashboard date differs from the public rules. Use the [earlier readiness target](PLAN.md). Keep honest commit history across the working days.
- Verify defaults for schedule, missing coordinates, budget, high-value acknowledgement and unavailable matches against actual outcomes. The [architecture](ARCHITECTURE.md) identifies proposals. The organizer gives no full tool argument schemas.
- **Local sample results only.** Hidden evaluator performance, public HTTPS hosting, proxy streaming, Cursor and Claude Desktop and the walkthrough remain unverified. Rate limits are process-local. Set deployment-specific settings and a retention policy before launch.
- Next milestones include deployment verification and walkthrough preparation. Recheck the public history, links, ignore rules and secret scans before final submission.
