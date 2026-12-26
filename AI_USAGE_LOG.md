# AI usage log

## 25–26 December 2026 · Interface and release verification

Codex added bounded browser startup retries and session-preserving manual recovery for the Vercel frontend. Five focused browser tests passed on a separate frontend origin, including simulated interruptions and a check that an uncertain token request was sent only once.

The participant reported using Antigravity for the responsive layout, accessibility and interaction changes in `e79fa65`. Codex reviewed that revision, rebuilt the site and checked the live Vercel files. It used synthetic accounts for hosted API, Inspector and browser checks.

After connection timeouts and Groq rate limits, Codex added a same-origin Render build, a read-only search path for throttled turns, provider error reporting and hosted checkout tests. It tested regular planning and injected rate limits separately. See [evaluation evidence](EVALUATION.md) for measured outcomes. The participant handles the declaration and submission.

## 21 December 2026 · Requirements and data inspection

- The participant supplied the project instructions and requested the inspection and planning phase.
- OpenAI Codex reviewed the signed-in India AI Open AI Engineer Build brief, scoring dialog, checklist, FAQs and public rules. It retrieved the organizer's v1 ZIP and inspected the README, both catalog formats and all 40 sample intents.
- Codex wrote the read-only Python audit and planning documents. It ran the audit locally, compared JSON and CSV fields, checked relationships and reviewed anomalies including injected descriptions, spice zeroes and unavailable requests. See [inspection results](DATASET_AUDIT.md).
- Codex proposed the technical design and interim defaults in [ARCHITECTURE.md](ARCHITECTURE.md). The deadline discrepancy, data redistribution terms and evaluation edge cases remain documented. No human implementation or independent review is claimed.
- No application or live evaluation was produced during phase 1.

## 21 December 2026 · Local commerce backend

- Codex generated the FastAPI adapters, Pydantic validation, PostgreSQL schema and Alembic migration, private data importer, authentication and commerce services, simulator, Docker Compose setup, pinned Python environment, tests and updated documentation. The user requested the backend and test pass.
- Windows Application Control rejected the psycopg binary. Codex chose asyncpg, checked loopback connectivity and used the existing PostgreSQL 17 Docker image. No security settings were changed. The project uses revocable opaque tokens. No JWT secret or model credentials are needed for these services.
- Codex checked the official catalog twice against development storage. During review it corrected event ordering for cancellation at the same instant as acceptance, serialized cart reads against edits, made rate-limit tests deterministic, and measured duplicate attribute groups and spice-zero counts from PostgreSQL.
- The final run passed 70 tests in 8.09 seconds, including real local HTTP, cross-user denial, simultaneous checkout, forced rollback and persisted lifecycle progression. Ruff, dependency checks and Alembic schema comparison passed. No official agent cases, external client tests or deployment verification were run. No independent human code review is claimed.

## 21 December 2026 · Authenticated MCP and client verification

- The user requested the eight mandatory tools, Streamable HTTP, per-user auth, secure checkout and deterministic guardrails. Codex reviewed the MCP SDK, transport, tool and Inspector documentation and wrote the server adapter, typed schemas, tool registry, client tests, setup instructions and traceability updates.
- Codex connected the existing PostgreSQL services to the official Python SDK, pinned the Inspector CLI, and used private stdin for its credential and argument flags. The local workflow included an evaluation token, discovery, all eight required tools, scripted approval of one expected simulated preview, and REST history verification.
- Codex tested direct protocol requests, expiry and revocation, session spoofing, cross-user and concurrent calls, rollback, stale previews, second approval, diet, allergens, pricing, injected descriptions and the POST limit. The [phase 3 run](PROGRESS.md) passed 90 tests, including 20 MCP tests. This phase did not use a language provider.

## 21 December 2026 · LangGraph Genie

- The user requested Genie with real MCP tools, multi-turn context, clarifications, cart modifications and human approval. OpenAI Codex implemented the [graph](backend/app/agent/graph.py), MCP client, native function-calling adapters, deterministic controls, PostgreSQL migration, API, server-sent events, tests and documentation. It reviewed the LangGraph, Ollama and Groq documentation.
- No hosted key was configured. Codex tried the installed Qwen 3 4B model and observed timeouts and missing function calls. It switched to local Qwen 2.5 3B through Ollama. Tests exposed missing optional arguments, blank strings and invented filters. Codex limited model context, normalized blank optional text fields, validated constraints and bounded planning retries. It also updated stream handling to release interrupted turns.
- Codex inspected the catalog when a test expected an unavailable Chinese dish. The test now verifies a no-match response before switching cuisine while preserving allergy, diet, spice and spending constraints. The live tests use genuine local model responses and an isolated PostgreSQL schema. Fault tests inject provider failures separately. See [run evidence](PROGRESS.md).
- Authentication and approval transitions were exercised with scripted chat and button input. A human click, hosted Groq call, public deployment, independent human review and the official evaluation suite remain unverified.
## 21 December 2026 · Responsive Genie web app

- The user requested streaming chat, real tool traces, a live cart, order tracking and verification of interactive controls. OpenAI Codex implemented the React and TypeScript interface, event stream, tool metadata, static hosting, browser checks and documentation. OpenAI image generation produced the chef mascot, empty basket and illustrative dish photos. Prices, ratings and restaurant data come from the catalog.
- Codex inspected desktop and mobile screenshots and tested the production build using Chrome and Playwright against the local application, PostgreSQL, MCP and Ollama. A production browser run caught an embedded font blocked by the content security policy. Codex changed the build to serve local font files and reran all eight scenarios successfully.
- Tests used scripted user actions and an accelerated simulator. No real purchase, public deployment, physical device test or independent human review was performed. See [verification details](PROGRESS.md).
## 21 December 2026 · Official sample and safety evaluation

- The participant requested live runs of the supplied 40 cases, adversarial checks, fixes and a measured rerun. Codex built the [runner](evals/runner.py), [capture](evals/capture.py), [independent grader](evals/metrics.py), [security command](evals/security.py), tests and [report](EVALUATION.md). Codex used the existing pinned ZIP, an isolated test schema, real HTTP MCP and local Ollama. The model in Genie was Qwen 2.5 3B.
- Codex examined failed tool arguments and observed a spurious diet, branch number ambiguity and empty optional enum. It corrected grounding, quantity handling, no-match prompts and a separately observed strict spending boundary. The agent received no expected results or case IDs. Both saved runs were checked by the same grader. Strict completion rose from 33/40 to 36/40 and the independent safety suite improved from 122/123 to 123/123.
- Codex chose a conservative scoring convention for unexercised positive requirements. Cases 5, 6, 15 and 29 remain in the denominator. Approval replies were scripted. The tests provide local evidence only. No participant approval click, independent human review, real purchase, hidden evaluation, publication or deployment is claimed.

## 22 December 2026 · Bonus features

- The participant requested feasible bonus features with regression checks. OpenAI Codex implemented browser speech controls, Roman Hindi normalization, shared ordering with scoped membership, an Alembic migration, time-based suggestions and automated checks. It chose a separate versioned draft to keep access to personal carts and approval credentials private.
- Codex ran the local model, real MCP and isolated PostgreSQL for Hinglish and repeated the supplied 40-case evaluation. The strict result remained 36/40. The independent defensive suite passed 123/123. Chrome automation used two isolated sessions and injected speech events. A Windows console encoding failure was resolved by removing a diagnostic print and using UTF-8.
- Voice testing used simulated browser events. The time-based ranking uses no external weather provider. Audio hardware, a public demonstration and hidden competition tasks remain unverified. No real orders, external invitations or payments were sent.

## 22 December 2026 · Repository preparation

- The participant authorized publishing to the named GitHub repository and requested the same test, scan, commit, push and verification process for subsequent phases. Codex verified the account and remote, reviewed the proposed files, expanded ignore rules and removed the unused example database URL from Alembic configuration.
- Codex used Gitleaks with redaction and checked for local configuration values. An additional pattern check flagged the variable placeholder in the local environment generator. Review confirmed that the password is generated at runtime. The initial import uses current module commits because no previous local or remote commits existed.

## 22 December 2026 · Deployment verification

- The participant requested compatibility checks for Vercel and Render. Codex reviewed platform documentation, configured direct API and stream access, added runtime checks and built a Linux container with transactional migration and catalog bootstrap.
- Codex tested production builds, both browser layouts, fresh PostgreSQL, restart recovery, MCP and local model calls. Groq tests used an offline response fixture. The [release checklist](DEPLOYMENT.md) separates local results from pending public checks. No service was deployed.

## 22 December 2026 · Live release and final audit

- The participant selected the public repository and hosting services, handled private credential and sign-in steps, authorized publication and retained responsibility for submission. No manual authorship of AI-written changes is attributed to the participant.
- Codex checked the public UI, API and authenticated Inspector flow. A normal browser GET received a bearer challenge. Codex preserved authentication and documented the client setup. It also saw a transient 503 during startup.
- Codex diagnosed Groq planner failures, lost dessert constraints and redundant questions. It adjusted model settings and read-only routing, added regression coverage and tested the deployed changes. Hosted passes rose from 18 through 25 to 36 out of 40. Request spacing changed too. See [evaluation details](EVALUATION.md).
- Codex implemented recent delivered-order preference weighting, owner isolation tests, a GitHub Actions workflow, private report exclusions and [walkthrough notes](WALKTHROUGH_PREP.md). A test initially counted two portions of the second dish when it had ordered one. The fixture expectation was corrected to ₹343 + ₹286. The full regression and security suites then passed.
- Codex checked the deployed commit and bundle, reran the sample and reviewed redacted secret scans. The [delivery report](AUDIT.md) records limitations. No organizer grading, participant interview, paid plan change or submission was performed.

## 22–23 December 2026 · Submission domain verification

The split-origin browser suite exposed an intermittent group checkout rejection. Codex reproduced it with overlapping requests, changed the lock for cart snapshots, and added regression tests for live updates, REST and MCP. Profile changes still prevent approval.

The participant asked Codex to fix both 404 responses on the single live URL. Codex added Vercel project rewrites, verified the actual nested API path and corrected an initial wildcard mismatch with a regex capture. It added repeatable packaging and hosted checks, ran Inspector checkout and SDK safety checks, and documented the interrupted Vercel task run separately from profile checks and local scoring. The participant retains control of the submission form. No links were locked and no submission was made.

## 24 December 2026 · Unavailable orders

Codex checked the four blocked requests against the archive and implemented a read-only search for alternatives after explicit user input. It added tests for portion limits, existing carts, corrected restaurant IDs, allergens and new approvals. Both 40-case runs scored 36/40. The [four follow-up conversations](EVALUATION.md) use changed requests and are scored separately. The grader and source data were unchanged.
