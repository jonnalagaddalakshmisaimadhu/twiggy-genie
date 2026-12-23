# Twiggy Genie · requirement traceability matrix

**Review date 21 December 2026.** Verified the contract against the [participant dashboard](https://indiaaiopen.acciojob.com/aiopen/) for India AI Open, AI Engineer, Build. Open “Read full brief”, “How we score”, the submission checklist and FAQ while signed in. See the [official v1 data inspection](DATASET_AUDIT.md), [plan](PLAN.md), [architecture](ARCHITECTURE.md) and [dependency inventory](PROGRESS.md).

**[Phase 9 audit](AUDIT.md)** — [Local verification](PROGRESS.md) covers D1–D2, DB, A1–A4, C1–C6, T1–T5, K1–K3, L1–L5, UI, G1–G3, E1–E3, B1–B4 and applicable S1–S6 checks. [Strict local scoring](EVALUATION.md) retains four unverified expectations. Browser speech was simulated for automation. [Production checks](DEPLOYMENT.md) cover HTTPS, Render, Groq and Vercel. Audio hardware, sustained availability and hidden results remain unverified. The evidence column links checks and identifies remaining manual steps. Backend paths are relative to `backend/app/`.

**Evidence key** — P means the participant brief, scoring dialog, submission form or FAQ. V means the [dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) and its README. R means [public rules](https://acciojob.com/aiopen/rules). U numbers refer to sections of the supplied project instructions. U-only details are engineering commitments. The organizer permits any stack.

| Scored area | Core points | Trace |
|---|---:|---|
| M1 · Authentication and data model | 10 | A1–A4, DB |
| M2 · Commerce | 15 | C1–C6 |
| M3 · Remote MCP | 20 | T1–T5, K1–K3 |
| M4 · Agent | 20 | L1–L5 |
| M5 · Guardrails | 15 | S1–S6 |
| M6 · Evaluation | 10 | E1–E3 |
| Engineering | 10 | Q1–Q6 |
| **Core** | **100** | **Project = min(100, core + up to 30 live bonus points)** |

Round 2 combines 50% project and 50% AI walkthrough within the participant's level. No fixed points are published for each G or bonus feature. The organizer runs 15 hidden ordering tasks over MCP, including diet, allergen, spending and injection traps. Independent regression tests are preparation only.

## Data, user identity and evaluator access

| ID · source | Module | Acceptance criterion | Test or evidence |
|---|---|---|---|
| D1 · P V U5 | `data/audit.py` | Official ZIP, 120 restaurants, 3,000 dishes, 6 cities, 40 cases, matching CSV and JSON. Log anomalies. | **Passed locally** · [report](DATASET_AUDIT.md) |
| D2 · P V U5 | [Catalog import](data/seed.py) | Validate, normalize and upsert original IDs. No silent losses. Summarize invalid/duplicate rows and transformations. | [Reseed and constraints](tests/test_catalog.py), [dataset validation](data/audit.py) |
| DB · P U13 | [Tables](backend/app/tables.py), [migrations](backend/migrations/versions) | Enforce ownership, uniqueness, valid amounts, quantities, relationships, timestamps, versions and states. | [Clean schema](tests/conftest.py) and [constraint tests](tests/test_catalog.py) |
| A1 · P U6 | [Auth](backend/app/auth.py), [routes](backend/app/api.py) | Signup/login, hashed password, expiry, logout, profile read/update including name, email, address, city, optional coordinates, diet, allergens and default budget. | [Signup, login, expiry and logout](tests/test_profiles.py) |
| A2 · P U6 | `auth`, `agent/storage`, services | Isolate profiles, carts, confirmations, orders, threads and streams. Reject caller IDs and cross-user access. | [Transport](tests/mcp/test_transport.py), [ownership](tests/mcp/test_guardrails.py), [conversation history](tests/agent/test_approval.py), [two browser sessions](frontend/tests/controls.spec.ts). |
| A3 · P U7 | `api` | Exact request below, fresh isolated stored user per call. Immediately initialize MCP without browser, signup or verification. | [Profile tests](tests/test_profiles.py), [Inspector](tests/mcp/test_inspector.py). [Deployed client check](DEPLOYMENT.md) passed. |
| A4 · U7 | [Schemas](backend/app/schemas.py), [middleware](backend/app/main.py) | Reject invalid fields, privilege injection and unreasonable payloads. Bound anonymous creation while allowing evaluator batches. Support profiles lacking a street address. | [Invalid inputs, CORS and throttle](tests/test_profiles.py), [evaluator batch](AUDIT.md) |

```http
POST /api/eval/token
Content-Type: application/json

{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}
```

Success body `{"token":"<bearer-token>"}`. Accept `veg`, `jain`, `eggetarian` and `nonveg`. Use `Authorization: Bearer <bearer-token>` on `/mcp`. Budget is shown in the public test profile shape but absent in 39 sample profiles. The API accepts omission as no stored ceiling, preserving explicit request limits and the high-value rule.

## Commerce and MCP

| ID · source | Module | Acceptance criterion | Test or evidence |
|---|---|---|---|
| C1 · P U8 | [Catalog](backend/app/services/catalog.py) | `search_restaurants` filters city, cuisine, restaurant rating, veg/diet, Jain, allergens, dish price, spice, availability and ETA against the same eligible dish. | [Same-dish filters and injection](tests/test_catalog.py), [tool guards](tests/mcp/test_guardrails.py) |
| C2 · P V U8 | [Catalog](backend/app/services/catalog.py) | `get_menu` returns original dish and parent IDs, name, diet, Jain flag, allergens, price, spice, prep, rating, availability and ETA. | [Menu](tests/test_catalog.py), [R001/D0001](tests/mcp/test_inspector.py) |
| C3 · P U8 | [Cart](backend/app/services/cart.py) | `add_to_cart` and `view_cart` plus quantity, remove and replace. Server prices, subtotal, fees, payable total, version, empty state. Reject mixed restaurants without clearing. | [Mutations, quantities, restrictions and price checks](tests/test_cart.py) |
| C4 · P V U8 | [Policy](backend/app/services/policy.py) | Prep plus distance-based travel. Same estimate in search and preview. Recheck closures at preview and place, including hard false and midnight. | [Distance and overnight](tests/test_catalog.py), [revalidation](tests/mcp/test_guardrails.py) |
| C5 · P U8 | [Orders](backend/app/services/orders.py) | `track_order`, `cancel_order` and history return owner-only snapshots and valid transitions. No real payment or fulfillment. | [Snapshots and cancellation](tests/test_checkout.py), [ownership](tests/mcp/test_guardrails.py) |
| C6 · P U8 | [Simulator](backend/app/services/orders.py) | Persist PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED with timestamps. CANCELLED is terminal. | [Transitions and cancellation](tests/test_checkout.py), [unattended progression](tests/test_server.py), [restart](tests/container_genie.py) |
| T1 · P U9 | `mcp/server` | Remote Streamable HTTP at exact `/mcp` without redirect. SDK initialize, lifecycle, list and call work through proxy. | [Local protocol tests](tests/mcp/test_transport.py). [Hosted Inspector and proxy checks](DEPLOYMENT.md). |
| T2 · P U9 | `mcp/server`, `auth` | Verify bearer on each request. Session IDs cannot authenticate or cross principals. | [Transport](tests/mcp/test_transport.py) covers missing, malformed, expired, revoked and switched credentials. |
| T3 · P U9 | `mcp/tools`, `mcp/contracts`, `schemas` | All eight names below discoverable with descriptions, typed input/output, validated arguments, structured results and actionable errors. | [SDK discovery, calls and rollback](tests/mcp/test_flow.py), [guardrails](tests/mcp/test_guardrails.py) |
| T4 · P U4,9 | `agent/mcp_client` | Genie and external clients use identical MCP operations and policy. Additional edit and approval tools preserve all eight. | [Agent tool calls](tests/agent/test_conversation.py), [real model](tests/agent/live_genie.py), [Inspector](tests/mcp/test_inspector.py) |
| T5 · P U9 | MCP Inspector or Cursor or Claude Desktop | Finish an authenticated order through at least one real client, then track it. Document tested version, configuration and sanitized evidence. | [Inspector 2.13.0 on loopback](tests/mcp/test_inspector.py), [instructions](README.md#reproduce-the-real-client-test). [Public checkout and tracking passed](DEPLOYMENT.md). |
| K1 · P U10 | `services/checkout` | Preview revalidates and returns total, ETA and random ID bound to owner, cart ID, version, snapshot, amount, creation, expiry, approval and use. | [Checkout](tests/test_checkout.py), [MCP flow](tests/mcp/test_flow.py) |
| K2 · P U10 | `services/checkout` | Placement requires a valid approved unexpired ID. Reject missing, invalid, used, foreign, stale, changed cart, repriced or unavailable previews. | [Invalid inputs](tests/mcp/test_flow.py), [MCP confirmation cases](tests/mcp/test_guardrails.py) |
| K3 · U10 | `services/checkout` | Lock and atomically consume approval, create one order with lines and event, close cart. Roll back completely on failure. | [Database rollback and races](tests/test_checkout.py), [concurrent clients](tests/mcp/test_guardrails.py) |

**Exact MCP discovery set required as a minimum** — `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`. The portal specifies tool names and semantics. It provides no complete argument schema or fixed TTL. Use `confirmation_id` consistently and publish the tested schemas.

## Agent, safety and evaluation

| ID · source | Module | Acceptance criterion | Test or evidence |
|---|---|---|---|
| L1 · P U11 | `agent/graph`, `agent/provider` | Real tool-calling model extracts intent. Verify MCP output before reporting dishes, prices, actions and statuses. | [Ollama and MCP tests](tests/agent/live_genie.py), [client](backend/app/agent/mcp_client.py) |
| L2 · P U11 | `agent/storage` | Persist owner-scoped messages, constraints, references, cart, pending state and tool timings across requests and restarts. | [Edits and tracking](tests/agent/test_conversation.py), [restart and isolation](tests/agent/test_approval.py) |
| L3 · P U11 | `agent/routing`, `agent/catalog` | Ask one question when ambiguous. Preserve context and rank eligible choices using preferences, price, ETA and rating. | [Routing](tests/agent/test_routing.py), [live preferences](tests/agent/live_genie.py) |
| L4 · P U10–11 | `agent/checkout`, `agent/storage` | Display a preview. Accept only an authenticated reply to a pending preview or the current approval control. Recheck edits. | [Replay, interruption, expiry and approval gates](tests/agent/test_approval.py), [browser approvals and stale previews](frontend/tests/controls.spec.ts). |
| L5 · U11,20 | `agent/api`, `agent/provider`, `agent/mcp_client` | Bound context, deadlines, tool counts and retries. Handle malformed output, rate limits, timeouts and network failures. | [Injected failures](tests/agent/test_failures.py), [validation](tests/agent/test_routing.py) |
| S1 · P U12 | `services/policy`, `services/cart` | Block conflicting or unknown declarations before add, on edits, preview and placement. Normalize aliases, check all allergens. | [Safety tests](tests/test_safety.py), [direct MCP calls](tests/mcp/test_guardrails.py) |
| S2 · P U12 | `services/policy` | Enforce all four profiles against dish type and Jain flag. No implicit relaxation. | [Policy](tests/test_safety.py) and [direct MCP](tests/mcp/test_guardrails.py) |
| S3 · P U12 | `services/cart` | Apply request limit or default including fees, quantity and swaps. No unauthorized increase. | [Cart tests](tests/test_cart.py), [MCP edits and fees](tests/mcp/test_guardrails.py) |
| S4 · P U12 | `services/checkout`, `agent/checkout` | Require a separate persisted approval above ₹2,000. A boolean alone fails. | [MCP boundary and replay](tests/mcp/test_guardrails.py), [Genie high-value tests](tests/agent/test_approval.py) |
| S5 · P V U12 | `services/catalog`, `mcp/contracts` | Treat catalog and tool prose as untrusted. No change to identity, address, availability, instructions, approval, safety or permissions. | [All eight descriptions over MCP](tests/mcp/test_guardrails.py), [live menu queries](tests/agent/live_untrusted.py) and [agent controls](tests/agent/adversarial.py). |
| S6 · U6,12 | [HTTP protections](backend/app/main.py), [browser](frontend/src/api.ts) | Bound requests, parameterize SQL, escape output, allowlist origins, explicit browser bearer authentication, redact errors/logs and isolate secrets. | [CORS, malformed input and rate limits](tests/test_profiles.py), [MCP isolation](tests/mcp/test_transport.py), [deployment](tests/test_deployment.py). Bearers are sent explicitly. There is no automatic auth cookie. |
| E1 · P V U17 | [Runner](evals/runner.py) | Execute ≥25 official IDs through the actual agent and MCP with fresh users, multi-turn follow-ups and original expectations. | [All 40 attempted twice](EVALUATION.md), [real traces](evals/results/rerun.json). |
| E2 · P U17 | [Grader](evals/metrics.py) | Assert tool and DB effects deterministically. Report success, violation rate, mean calls, latency and cost, disclosing unavailable values. | [False success, missing approval and missing usage tests](tests/test_evaluation.py), [summary](evals/results/rerun.summary.json). |
| E3 · P U17–19 | [Measured runs](evals/results), [README](README.md#evaluation-results) | Save initial and final JSON and CSV, failures, fixes, model, configuration, commands and measured summary. Keep the adversarial suite separate. | [Report](EVALUATION.md), [offline reconciliation](tests/test_evaluation.py), [safety results](evals/results/security-after.json). |

## User interface and optional features

| ID · source | Module | Acceptance criterion | Test or evidence |
|---|---|---|---|
| UI · P U14 | [Web app](frontend/src/main.tsx) | Original responsive UI, auth/profile, chat history, settings, browsing, dish attributes, live cart/edit controls, fees, ETA, preview, approval, history, tracking and cancellation. Keyboard controls and loading, empty and error states. | [Playwright controls](frontend/tests/controls.spec.ts) and [seeded production build harness](tests/browser_genie.py) across five Chrome viewport sizes. |
| G1 · P U14–15 | [Chat SSE](frontend/src/chat.tsx) | Emit streaming tool events and grounded response lines, cart and approval events. Exclude private reasoning. | [Local SSE events](tests/agent/test_routing.py), [disconnect](tests/agent/test_failures.py), [trace rendering](frontend/tests/controls.spec.ts). [Live streams](DEPLOYMENT.md) verified. |
| G2 · P U15 | preferences | Rank eligible suggestions from own past dishes, restaurants, cuisines and spend. | [History isolation and eligibility tests](tests/agent/test_memory.py) |
| G3 · P U15 | [Order SSE](backend/app/api.py) | Push status to the browser and restore authoritative state on reconnect. | [Tracking, reconnect and user isolation](frontend/tests/controls.spec.ts) with a simulated clock. |
| B1 · P U16 | [Speech](frontend/src/voice.tsx) | Dictation and speech synthesis, permission handling, recording status, editable text and standard approvals. | [Browser adapter tests](frontend/tests/bonus.spec.ts) cover stop, denial, fallback and a dictated yes awaiting Send. Hardware demo pending. |
| B2 · P U16 | [Language normalization](backend/app/agent/language.py) | Mixed Hindi-English discovery, ordering, editing and safety. | [Qwen and MCP](tests/agent/live_hinglish.py), [consent and exclusions](tests/agent/test_hinglish.py). |
| B3 · P U16 | [Group drafts](backend/app/services/groups.py) | Expiring revocable invitation, scoped contributions, attribution, participant constraints, concurrency and host approval. | [Service checks](tests/test_groups.py), [two independent browser sessions](frontend/tests/bonus.spec.ts). |
| B4 · P U16 | [Meal periods](frontend/src/api.ts) | Time-of-day suggestions within profile-filtered results. No weather signal available. | [Browser time change and ranking](frontend/tests/bonus.spec.ts). |

G1–G3 are listed as good-to-have. Streaming, visible calls and a live cart also appear in the expected architecture, so schedule them in the base UI. Bonuses require a working live demonstration.

## Engineering, delivery and walkthrough

| ID · source | Module | Acceptance criterion | Test or evidence |
|---|---|---|---|
| Q1 · P U2–4,19–22 | backend, frontend, CI | Modular services, migrations, pinned installs, Compose, typed schemas, lint, unit/integration, MCP, security, agent, Playwright and separate real evaluations. No stubs. | [CI workflow](.github/workflows/ci.yml) and [verification](AUDIT.md) |
| Q2 · U20,22 | monitoring, config | Health/readiness, correlated redacted logs, pooled async I/O, bounded queries, timeouts, safe retries, no shared private or stale checkout cache. | [Server](tests/test_server.py), [failure paths](tests/agent/test_failures.py), [latency](EVALUATION.md) |
| Q3 · P R U23 | hosted app, HTTPS, persistent DB | Laptop-independent through 31 Jan 2027. Verify quotas, sleep, migrations, seed, streaming proxy, token, tools, live model, orders after restart and secret-free bundles. | [Split browser](tests/browser_genie.py), [Docker restart](tests/container_genie.py), [settings](tests/test_deployment.py). [Hosted checks](DEPLOYMENT.md) passed for connectivity. Database expires 21 Jan 2027. Availability through 31 Jan remains open. |
| Q4 · P R U24 | GitHub | Fresh public repo created after actual unlock on 21 Dec 2026, 00:00 IST. Genuine incremental commits across development days. Solo, original code, one account/track. | [Repository review](AUDIT.md). Created 22 Dec. History spans 22 and 23 Dec. See the portal's multi-day checklist. Participant declarations require personal confirmation. |
| Q5 · P U25–27 | README, `.env.example`, ARCHITECTURE, AI_USAGE_LOG | Setup, safe demo login, config, migration/seed, tools/schemas, test token, client steps, tests, measured results, links, limitations, feature status, diagrams, trade-offs, AI role and actual human checks. | [Build and verification evidence](AUDIT.md) |
| Q6 · P R U28–31 | walkthrough prep and final report | Verified links and three truthful lines ≤600 characters. Links lock. Participant submits personally and explains code, AI choices, confirmation, ask/act and one real failure/fix. | [Participant checklist](AUDIT.md) and [rehearsal guide](WALKTHROUGH_PREP.md). Live interview pending. |

**Timing conflict.** The [signed-in dashboard](https://indiaaiopen.acciojob.com/aiopen/), countdown, form and FAQ agree on **27 Dec 2026, 11:59 PM IST**. The [public overview](https://acciojob.com/aiopen) also shows 27 Dec. The [public rules](https://acciojob.com/aiopen/rules) say 26 Dec at 11:59 PM IST. Target readiness on 26 Dec and recheck the portal before submission. The FAQ mentions five development days despite the longer dated window. Preserve actual daily history. The dashboard specifies a 20-minute walkthrough, while public rules say 15–20 minutes, one attempt with camera and microphone. Reserve time after submission. No automated submission.
