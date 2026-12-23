# Phase 9 engineering audit · 22 December 2026

[Open Genie](https://twiggy-genie-blue.vercel.app/) · [Readiness](https://twiggy-genie-blue.vercel.app/ready) · [Public repository](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie) · [Requirement-by-requirement evidence](REQUIREMENTS.md) · [Walkthrough](WALKTHROUGH_PREP.md)

**23 December update** — The [submission domain](DEPLOYMENT.md#submission-domain) now serves both the evaluator token endpoint and MCP. Inspector checkout passed through Vercel. Fresh authenticated cart access passed for all 40 profiles. The [evaluation record](EVALUATION.md) distinguishes profile access, the interrupted Vercel run and complete sample scoring.

**Status** — The application is live. Both checks of the 40 supplied intents passed 36. The most urgent open issue is database expiry on **21 January 2027**, ten days before the required availability window ends. The participant retains control of submission. No submission was made.

## A–D. Implementation and coverage

The project joins a simulated commerce backend, an authenticated remote MCP service and a streaming Genie web application. The [matrix](REQUIREMENTS.md) separates organizer criteria from the participant's additional engineering goals. The evidence below covers the numbered sections of the supplied brief. Test success does not imply a competition score.

| Area | Finding and independent evidence |
| --- | --- |
| Sections 1–5, 13 and 21 | [Architecture](ARCHITECTURE.md), [catalog inspection](DATASET_AUDIT.md) and [database setup](tests/conftest.py). Rechecked the pinned ZIP, six cities, 120 restaurants, 3,000 dishes, matching CSV/JSON and 40 distinct intents. Migrations and repeat import tested. |
| M1 · 6–7 | [Account tests](tests/test_profiles.py) cover signup, login, expiry, logout, invalid requests and distinct evaluator profiles. The public endpoint returned only a token. [MCP ownership](tests/mcp/test_transport.py) was verified independently. |
| M2 · 8 | [Search](tests/test_catalog.py), [cart](tests/test_cart.py), [checkout](tests/test_checkout.py) and [simulator](tests/test_server.py) cover availability, filters, fees, ETA, versioned edits, snapshots, owner history, cancellation and delivery. |
| M3 · 9–10 | [Inspector](tests/mcp/test_inspector.py) discovered 13 tools, including all eight required names. The public HTTPS flow exercised menu, search, cart, preview, approval, placement, tracking and cancellation. [Guardrails](tests/mcp/test_guardrails.py) checked stale, foreign, changed, expired and replayed previews. |
| M4 · 11 | [LangGraph](backend/app/agent/graph.py) invokes the [MCP client](backend/app/agent/mcp_client.py). [Conversation](tests/agent/test_conversation.py), [routing](tests/agent/test_routing.py) and [approval](tests/agent/test_approval.py) checks covered clarification, references, corrections and explicit consent. |
| M5 · 12 and 18 | [Policy](backend/app/services/policy.py), [safety](tests/test_safety.py) and [defensive suite](evals/security.py) covered declared allergens, four diets, caps, high-value challenges, injection, stale previews, concurrent placement and cross-user isolation. |
| M6 · 17 | [Local evaluation](EVALUATION.md) attempted all 40 with PostgreSQL effect checks. The public rerun used observable API results. Four expectations remain unproven. |
| UI, G1 and G3 · 14–15 | [Control tests](frontend/tests/controls.spec.ts) exercised desktop and mobile layouts, error and reconnect paths, history, cart and tracking. [Live SSE](DEPLOYMENT.md) carried real tool events followed by grounded text. |
| G2 · 15 | [Preferences](backend/app/agent/preferences.py) rank eligible choices using the last 20 same-city deliveries. [Tests](tests/agent/test_memory.py) checked cold start, cancelled and pending orders, multi-item totals, owner isolation, scoring and eligibility. |
| Bonuses · 16 | [Group ordering and voice controls](frontend/tests/bonus.spec.ts), [invitation scope](tests/test_groups.py), [Hinglish](tests/agent/live_hinglish.py) and IST meal suggestions. Browser voice adapters were simulated. Physical speech and hearing output need a device rehearsal. No weather integration. |
| Engineering · 2–4, 19–24 | [CI](.github/workflows/ci.yml), [build settings](tests/test_deployment.py), [failure handling](tests/agent/test_failures.py), [Linux restart](tests/container_genie.py) and [deployment](DEPLOYMENT.md). Continued availability and multi-day history remain open. |
| Delivery · 25–31 | [Setup and tools](README.md), [nine architecture diagrams](ARCHITECTURE.md), [AI usage](AI_USAGE_LOG.md), [walkthrough](WALKTHROUGH_PREP.md), [schedule](PLAN.md) and [actual chronology](PROGRESS.md). The planned schedule is separate from commit dates. |

## E–H. Measured results

These test sets overlap. Counts are reported separately. All orders were simulated.

| Check | Observed outcome |
| --- | --- |
| Python regression suite | 188 passed in 100.00 s. Ruff lint, formatting and Python package consistency passed. |
| Defensive suite | 129/129 passed in 84.14 s. Separate real local model controls for language, injected descriptions and Genie passed 14/14. |
| UI and browser builds | TypeScript and Vite passed in combined and Vercel modes. 11/11 Playwright scenarios passed on each of two origin configurations. Both harness runs finished in 149.81 s. |
| Linux image | Fresh PostgreSQL, API and network. The [restart test](tests/container_genie.py) passed in 18.06 s without skips. Order progress survived API restart. |
| Continuous integration | [GitHub Actions run 1](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie/actions/runs/51111140055/job/157831502585) passed on Linux in 1 min 39 s. Browser, real provider and 40-case runs are separate. |
| Fixed-clock local sample | Qwen via Ollama. 36/40 (90%), four blocked, zero other failures, 0/40 observed violations and zero unauthorized orders. Five orders verified in PostgreSQL. 109 successful calls, 2.725 per case. Mean 1,057.85 ms, p50 1,009.32 ms, p95 2,104.99 ms. Cost unavailable. |
| Hosted sample | Groq via Render, real IST schedule. 36/40, four blocked, 53 turns, 109 tool calls, five approved orders observed through REST. A paced, sequential check. No direct production SQL access was used. |
| Release and secrets | [Render release](DEPLOYMENT.md) matched GitHub backend commit `1718c25`. Vercel JS and CSS matched the rebuilt bundle. Redacted Gitleaks checks reported no findings in the source snapshot, compiled assets, staged changes or scanned Git history. Real environment files, dependencies, new local reports and the raw ZIP stay excluded. |

[Evaluation methodology and repairs](EVALUATION.md) explain the original 33/40 local result, the public planning issues and the reruns. The 95% engineering target remains unmet. Case 5 combines an unavailable Pune item and a ₹400 cap with a high-value expectation. Case 6 names an absent branch. Cases 15 and 29 request chicken biryani in cities without it. Genie asked for alternatives. These cases received no credit. Separate tests exercised high-value approval and all eight untrusted descriptions. The organizer's hidden tests remain unknown.

## I–K. Public access

1. Open the [app](https://twiggy-genie-blue.vercel.app/) and [repository](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie) signed out. The public repository creation time was 22 December 2026 at 05:16:20 UTC, after the 21 December unlock.
2. Check [API readiness](https://twiggy-genie-blue.vercel.app/ready). Send `POST /api/eval/token` with the [documented profile](REQUIREMENTS.md#data-user-identity-and-evaluator-access) to that API host. Keep the returned bearer private.
3. Use `https://twiggy-genie-blue.vercel.app/mcp` in an authenticated Streamable HTTP client. [Inspector instructions](README.md#reproduce-the-real-client-test) cover discovery and menu retrieval. Opening that address in a normal tab returns a 401 challenge. A valid token and MCP POST exchange are required.

## L–M. Remaining risks and personal checklist

- [ ] Resolve the managed database lifetime before 21 January. Back up, migrate or extend it, test restoration and verify service through 31 January. The [Render free plan](https://render.com/docs/free) can sleep after 15 idle minutes. Cold starts and Groq limits can affect evaluation. No paid change was authorized or performed.
- [ ] Recheck public URLs, genuine account login, a fresh token, tool discovery, actual orders, SSE and history before locking any links. Production checks covered reload and normal delivery. The deliberate restart test ran in Docker.
- [ ] Review the original brief, rules and account eligibility personally. Git commits span 22 and 23 December. The portal checklist mentions five days. Continue only genuine work on its actual dates. No backdating or artificial history. Solo participation and track selection require participant verification.
- [ ] Rehearse the [walkthrough](WALKTHROUGH_PREP.md) with camera and microphone. Confirm audio hardware separately. Review the [AI disclosure](AI_USAGE_LOG.md) and explain the decisions personally.
- [ ] Check the signed-in deadline. The [public rules](https://acciojob.com/aiopen/rules) list 26 December 2026 at 11:59 PM IST. The [overview](https://acciojob.com/aiopen) and earlier participant view indicated 27 December. Plan for the earlier cutoff. Only the participant submits.

## N. Three-line description

339 characters including two line breaks.

```text
Twiggy Genie is a conversational food-ordering simulator built on the official six-city catalog.
LangGraph calls authenticated MCP tools for discovery, cart edits, checkout and live tracking.
Server-side checks enforce dietary restrictions, spending limits and explicit approvals. Both local and hosted checks passed 36 of 40 sample cases.
```
