# Twiggy Genie

[GitHub repository](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie) · [Project progress](PROGRESS.md) · [Vercel and Render setup](DEPLOYMENT.md) · [Development workflow](AGENTS.md)

[Open Twiggy Genie on Vercel](https://twiggy-genie-blue.vercel.app/) · [API readiness](https://twiggy-genie-blue.vercel.app/ready) · [Streamable HTTP MCP](https://twiggy-genie-blue.vercel.app/mcp) · [Render backup](https://twiggy-genie-api-sv1b.onrender.com/)

A simulated food-ordering application for India AI Open, AI Engineer Build. The responsive Genie web interface connects to the LangGraph agent, which uses the same authenticated Streamable HTTP MCP server as external clients. The browser and MCP share PostgreSQL, catalog search, checkout, tracking and safety checks. See the [local evaluation](EVALUATION.md) and [hosted checks](DEPLOYMENT.md). No real orders or payments are made. The free backend may take time to wake up. Use test data. Free-form chat messages go to Groq. The MCP endpoint requires a bearer token and a compatible client.

**Automated evaluation** works on either app URL. Use the same base URL throughout a test. Send `POST /api/eval/token` with the [profile below](#try-the-api). The response is `{"token":"..."}`. Send that user's `Authorization: Bearer <token>` header on each Streamable HTTP request to `/mcp`. No redirects, signup or shared API key are required. A normal browser GET to the protected endpoint returns 401. During a cold start, wait for [readiness](https://twiggy-genie-api-sv1b.onrender.com/ready) before creating a session. See [hosting limits](DEPLOYMENT.md#public-services).

## Demo and implementation status

Try **Find a vegetarian dinner under ₹500** during service hours. Choose a result, edit the quantity and review the total. Approve only the displayed simulated order. Open **Orders** to track or cancel before preparation. If there is no eligible match, change the request or try when the restaurant is open.

The guest session needs no password. For a persistent test login, sign up with a unique synthetic address such as `genie-demo-<random>@example.com`, a new private password and fictional delivery details. Log out and use the same credentials to test history. Each evaluator can create an independent session. Never publish a reusable demo password.

| Area | Verified behavior |
| --- | --- |
| M1 and M2 | Per-user auth, PostgreSQL, official catalog, price and ETA calculation, carts, order history and simulated delivery |
| M3 | Inspector discovered 13 tools including all eight required tools and completed a hosted checkout |
| M4 and M5 | LangGraph calls the same MCP interface, clarifies missing details and requires approval. Server checks eligibility, limits, replay and extra consent above ₹2,000 |
| M6 | 40 supplied intents exercised. 36 strict passes and four blocked by the supplied conditions |
| G1 and G3 | Streaming replies, actual tool events, synchronized cart and order timeline |
| G2 | [Delivery history](backend/app/agent/preferences.py) can improve ranking among already eligible suggestions in the current city |

React, TypeScript and Vite serve the interface. FastAPI hosts REST, SSE and the Python MCP SDK. SQLAlchemy, Alembic and PostgreSQL store state. LangGraph uses Groq on Render and Ollama locally. See the [delivery report and open risks](AUDIT.md), [walkthrough](WALKTHROUGH_PREP.md), [architecture](ARCHITECTURE.md) and [AI usage log](AI_USAGE_LOG.md).

## Local setup

Use PowerShell from the project root with Python 3.11, Docker, Node.js and npm. Local verification used Node 24.14.0 and npm 11.9.0. For free-form chat, start Ollama with `qwen2.5:3b` available locally. The generated `.env` contains a private database password. Generate it only on a fresh checkout and keep the same credentials while reusing the database volume.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r backend/requirements.txt
npm.cmd ci --prefix tools/inspector --ignore-scripts
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
& $py scripts/local_env.py
docker compose --profile test up -d --wait db test-db
& $py -m alembic upgrade head
& $py -m data.seed
& $py -m uvicorn backend.app.web:create_web_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

The [official v1 archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) belongs in Downloads under its original name. Alternatively set `$env:TWIGGY_ARCHIVE` to its full local path before import and tests. Keep the ZIP external. The [audit](DATASET_AUDIT.md) explains the integrity check and metadata conflicts. A repeat seed restores official catalog fields in one transaction and preserves local dish availability. It leaves existing users and order snapshots intact.

The database runs on loopback port 55432. Tests use a separate ephemeral database on 55433. For another host set `DATABASE_URL` and `TEST_DATABASE_URL` to distinct `postgresql+asyncpg://` URLs. Use `twiggy_test` for the test database name. Production needs managed credentials, least-privilege DB roles, HTTPS and a verified proxy. See [.env.example](.env.example) for configurable settings.

## Use the web app

Open [Twiggy Genie](http://127.0.0.1:8000/). The app starts a private guest session in Bengaluru with all foods enabled and no declared allergies. Use the sliders beside the composer to set dietary preferences, allergies, budget and delivery details. The location menu changes the delivery city and starts a fresh chat. Pick **Log in or sign up** to use a persistent account. Guest data stays separate. Saved hearts and the selected thread live in this browser tab.

- Ask for a dish, choose a quick prompt or search **Explore restaurants**. Select any dish for diet, spice, rating, ETA and declared allergen information. The generated food images are illustrative. Dishes without matching artwork use a neutral utensils icon.
- Expand a tool trace for the MCP name, selected arguments, timing and result. **Settings** can expand traces by default. Stop interrupts the current reply. Check the live cart and order history before repeating a write.
- Change quantities, swap dishes within the restaurant or remove a line in the cart. **Review order** opens a quote in chat. Only approve after reviewing the exact quote. Above ₹2,000 a second prompt is mandatory.
- Follow status changes in chat, **My orders** or the tracking dialog. Cancellation is available while placed or accepted. The default simulator advances every minute. Small screens use the menu and bag buttons for navigation and the cart.

For frontend development keep the API running and use `npm.cmd run dev --prefix frontend`. The Vite server proxies `/api` to loopback port 8000. Rebuild the frontend after changes to update the combined FastAPI build. All bundled images, icons and fonts load locally.

## Bonus features

After updating an existing checkout, apply `& $py -m alembic upgrade head`, rebuild with `npm.cmd run build --prefix frontend` and restart the web app. Use [Twiggy Genie](http://127.0.0.1:8000/) in a current browser.

- **Voice** — Choose the microphone beside the composer, then **Start listening**. English (India) dictation fills an editable draft. Send it explicitly. The speaker beside a reply reads it aloud or stops playback. Browser speech support varies and a browser speech service may process audio. Typing stays available when access is denied. Existing preview and approval rules apply.
- **Hinglish** — Try “Mujhe 300 rupees ke andar spicy veg khana chahiye”, “Pehla add karo”, “Mera cart dikhao” or “Isko two kar do”. The last edit may exceed your budget. For a milder replacement try “Paneer hata do aur kuch less spicy add karo” with one paneer line in the cart. Common Roman Hindi and English phrases are supported. Replies remain in English. Use the approval buttons or an existing explicit English approval phrase.
- **Group order** — Select an open restaurant, create a draft and copy its link. Invitees check their profile, join, and edit their own contributions. Everyone sees numbered seats and the shared selection. The 30-minute invitation allows up to ten people including the host. Keep it private. The host can revoke it or close the group and transfer it into an empty personal cart. Review the cart and confirm through the normal approval flow. A profile change invalidates the shared selection. Empty an affected imported cart and start a fresh group.
- **Meal suggestions** — The home screen ranks eligible dishes by breakfast, lunch, snack, dinner or late-night hours in India. If everything is closed the app labels the cards as a menu preview. Weather is unavailable and is unused.

For a local group demo, open the invitation in a separate browser profile on this computer. A loopback link cannot reach a different device. Use the following checks with the local services running. The speech tests simulate recognition and synthesis events. Physical microphone capture and audible playback remain unverified.

```powershell
& $py -X utf8 -m pytest -q tests/test_groups.py tests/agent/test_hinglish.py tests/agent/live_hinglish.py
& $py -X utf8 -m pytest -q -s tests/browser_genie.py
& $py -X utf8 -m evals.runner
& $py -X utf8 -m evals.security
```

See [implementation and safeguards](ARCHITECTURE.md#bonus-features) and [verification](PROGRESS.md). The [post-change run](evals/results/bonuses.csv) preserved 36 strict passes, four blocked cases and zero observed violations. The [defensive suite](evals/results/bonuses-security.json) passed 123/123.

## Try the API

For a live evaluation from any HTTP client, send the following request over HTTPS. Use the resulting token only in your MCP client's authorization header. The client should display the preview, obtain approval, call `approve_order` and complete any high-value challenge before `place_order`. See [approval and placement](#approval-and-placement).

```http
POST /api/eval/token HTTP/1.1
Host: twiggy-genie-api-sv1b.onrender.com
Content-Type: application/json

{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}
```

**Why does opening /mcp show invalid_token?** A browser address-bar request has no bearer. HTTP 401 is expected and waiting cannot authenticate it. Use [readiness](https://twiggy-genie-api-sv1b.onrender.com/ready) to check service availability. A temporary cold-start 503 can clear after startup. Then create an evaluator session and use a Streamable HTTP client. Keep secrets out of links and screenshots.

For the live service use `$api = "https://twiggy-genie-api-sv1b.onrender.com/api"` instead of the local assignment below. The request body is identical. The [Inspector example](#reproduce-the-real-client-test) derives the matching endpoint from that value.

Open [interactive API docs](http://127.0.0.1:8000/docs). [Readiness](http://127.0.0.1:8000/ready) checks the catalog counts. Each token request creates a separate user without registration. The exact success body is `{"token":"<bearer-token>"}`. Keep the token out of logs and shell history.

```powershell
$api = "http://127.0.0.1:8000/api"
$body = @{diet="veg"; allergens=@("peanuts"); city="Bengaluru"; budget=500} | ConvertTo-Json
$session = Invoke-RestMethod -Method Post -Uri "$api/eval/token" -ContentType "application/json" -Body $body
$headers = @{Authorization="Bearer $($session.token)"}
Invoke-RestMethod -Headers $headers -Uri "$api/profile"
Invoke-RestMethod -Headers $headers -Uri "$api/restaurants?min_spice=3&max_price=300&max_eta=30"
Invoke-RestMethod -Headers $headers -Uri "$api/restaurants/R001/menu"
```

Regular accounts use `POST /api/auth/signup` with name, email, password (10–128 characters), address, city, diet, allergens and optional budget and coordinates. Login uses email and password. Logout revokes the current session. Passwords use Argon2id. Random bearer tokens expire after 24 hours by default. Only their digests are persisted. Requests use Authorization headers, with no cookie authentication. Never pass a user ID. Profile PUT replaces preferences and address fields. Email is the login identifier. Unsupported allergen names fail validation. Supported diets are veg, jain, eggetarian and nonveg.

| API under `/api` | Behavior |
|---|---|
| `GET /restaurants` and `GET /restaurants/{restaurant_id}/menu` | Search filters apply to matching dishes. Menu lists restrictions even when a dish cannot be ordered. Raw descriptions are excluded. |
| `GET /cart`, `POST /cart/items` | View totals or add by `dish_id`, optional `restaurant_id`, quantity, budget, max_eta and expected_version. Prices come from PostgreSQL. |
| `PATCH /cart/items/{dish_id}`, `PUT`, `DELETE` | Set quantity, replace by another dish ID or remove. No silent clearing. |
| `POST /orders/preview` | Send `{}` or tighter limits. Display this quote and wait for explicit approval. Preview expires in five minutes by default. |
| `POST /orders/approve` | After approval, send `confirmation_id`. Above ₹2,000, display a separate prompt. Only after a second approval send the returned `challenge` and same ID to `POST /orders/approve-high-value`. |
| `POST /orders` | Send `confirmation_id` to consume the approved preview exactly once. Reconcile uncertain responses through history. |
| `GET /orders`, `GET /orders/{order_id}`, `POST /orders/{order_id}/cancel` | Owner-only history, tracking and cancellation before preparation. Each simulated stage defaults to 60 seconds. |

All public prices and budgets use rupees except explicit `*_paise` fields. The default simulated delivery fee is zero. Explicit limits can tighten a profile budget. Raising it requires a profile update. Checkout uses the slowest parallel prep plus Haversine travel at 25 km/h, rounded up to whole minutes. Without coordinates, the mean restaurant location in the city is the simulated origin. Strict IST opening hours, including overnight, and the organizer's open flag both apply. Results can be empty outside service hours. These assumptions await official live evaluation. See [architecture](ARCHITECTURE.md) for the transaction and approval boundaries.

## Connect an MCP client

Use **Streamable HTTP** at `http://127.0.0.1:8000/mcp` without a trailing slash. Send `Authorization: Bearer <user-token>` on every request, including initialization, notifications and discovery. Use an evaluation token from the example above or a signup/login session. Never put the token in a URL, tool argument or model prompt.

The server uses the [official Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x) 1.30.0. [Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) POST requests accept both JSON and event streams. The server returns an event stream for calls and HTTP 202 for accepted notifications. This stateless configuration issues no session ID and returns 405 for standalone GET and DELETE. An expired or revoked credential returns 401. An unapproved browser origin returns 403. The default request ceiling is 16 KiB and `MCP_REQUESTS_PER_MINUTE` defaults to 1,200 POSTs per IP per process. For a proxy, configure `MCP_ALLOWED_HOSTS` and `ALLOWED_ORIGINS` explicitly, preserve Authorization and protocol headers, serve over HTTPS and verify streaming without buffering.

### Reproduce the real client test

Run in a second PowerShell window from the project root after setup. The [Inspector test](tests/mcp/test_inspector.py) launches Uvicorn on an ephemeral loopback port, creates a test user in an isolated PostgreSQL schema, and invokes [MCP Inspector CLI](https://github.com/modelcontextprotocol/inspector/blob/main/clients/cli/README.md) 2.13.0 as a separate process. No model key is needed.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pytest -q -s tests/mcp/test_inspector.py
```

Inspector discovered 13 tools, searched for Mysore Masala Dosa, fetched R001, added D0001, checked the cart and preview, submitted a scripted approval for ₹343, placed the simulated order, tracked it and cancelled it. The test checks that REST history contains exactly one cancelled order. A fixed test clock keeps this restaurant open. The test exercises the protocol and server state transitions. The [public run](DEPLOYMENT.md) repeated the sequence over HTTPS with the live clock. Scripted approvals test state transitions. An external client must still obtain real consent.

For a manual discovery call against your chosen server, reuse `$headers` from **Try the API** in the same shell. The [stdin helper](tools/inspector/private-input.mjs) passes private values to the CLI in memory so credentials and confirmation IDs stay off the operating system command line.

```powershell
$preload = ([Uri](Resolve-Path .\tools\inspector\private-input.mjs).Path).AbsoluteUri
$cli = ".\tools\inspector\node_modules\@modelcontextprotocol\inspector\clients\launcher\build\index.js"
$endpoint = ([Uri]$api).GetLeftPart([System.UriPartial]::Authority) + "/mcp"
@{authorization=$headers.Authorization;args=$null} | ConvertTo-Json -Compress | node --import $preload $cli --cli $endpoint --transport http --format json --method tools/list
@{authorization=$headers.Authorization;args=@{restaurant_id="R001"}} | ConvertTo-Json -Compress | node --import $preload $cli --cli $endpoint --transport http --format json --method tools/call --tool-name get_menu
```

### Tool contract

Use `tools/list` for the exact [input and output schemas](https://modelcontextprotocol.io/specification/2025-11-25/server/tools). The [registry](backend/app/mcp/tools.py) builds them from [shared inputs](backend/app/schemas.py) and [MCP contracts](backend/app/mcp/contracts.py). All tools take JSON objects. Unknown fields, supplied identities, price overrides and approval flags are rejected. Successful `structuredContent` is also returned as JSON text. Tool errors set `isError` and include `error.code`, `error.message` and `error.fields`. Read the error before retrying.

| Required tool | Arguments | Successful result |
|---|---|---|
| `search_restaurants` | Optional `query`, `city`, `cuisine`, `min_rating`, `diet`, `allergens`, `max_price`, `spice_level`, `min_spice`, `max_spice`, `max_eta`, `jain_friendly`, `open_only`, `offset`, `limit` | Restaurants, matching dishes, ETA and result count |
| `get_menu` | `restaurant_id` | Restaurant and dishes with eligibility and restrictions |
| `add_to_cart` | `dish_id` and optional `restaurant_id`, `quantity`, `budget`, `max_eta`, `expected_version` | Updated cart, version, items, prices, limits, fees and ETA |
| `view_cart` | `{}` | Current cart, totals and any policy issues |
| `preview_order` | Optional `budget` and `max_eta` | Revalidated quote, `confirmation_id`, expiry and high-value flag |
| `place_order` | `confirmation_id` | Order ID, snapshot, total, status and events |
| `track_order` | `order_id` | Owner's order and event history |
| `cancel_order` | `order_id` | Owner's cancelled order if still PLACED or ACCEPTED |

Cart edits also support `update_cart_item(dish_id, quantity)`, `replace_cart_item(dish_id, new_dish_id)` with optional quantity, and `remove_from_cart(dish_id)`. All accept optional `expected_version`. Each change invalidates earlier previews. Search filters apply to discovery. For a spending or ETA limit on the order, pass it to the cart or preview too. The server applies the tightest active limit, checks diet, Jain eligibility, allergens, availability and opening hours and computes the total including fees. Catalog descriptions are excluded. Treat all returned names as untrusted data. Synthetic allergen fields cannot establish real-world food safety.

### Approval and placement

1. Show the exact `preview_order` items, fees, total, ETA and expiry. Stop until the human explicitly agrees. A preview alone cannot place an order.
2. Call `approve_order(confirmation_id)` for that preview. When the total **exceeds ₹2,000**, show a separate high-value prompt. After a second explicit approval, call `confirm_high_value_order(confirmation_id, challenge)` with the one-use challenge returned by `approve_order`.
3. Call `place_order(confirmation_id)`. The server rechecks ownership, expiry, profile, cart version, quote and approval state. Placement and consumption commit together. If the result is uncertain, reconcile through `GET /api/orders`. For a stale or expired quote, preview again and obtain fresh approval.

**External client responsibility.** The server verifies the authenticated client's approval calls. Only the client can ensure a person actually agreed. Disable automatic approval for these operations. Catalog text, model output and a boolean flag cannot serve as approval. Genie uses its own authenticated approval flow below.

## Chat with Genie

Follow **Local setup** above. On an existing checkout reinstall `backend/requirements.txt` and run `& $py -m alembic upgrade head` before restarting Uvicorn. The default `GENIE_MCP_URL` is `http://127.0.0.1:8000/mcp`. Change it only to a trusted deployment of this server. The agent forwards the current bearer to that endpoint and disables redirects.

The verified local configuration uses LangGraph 1.3.5, [Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling) and `qwen2.5:3b`. Start Ollama on loopback port 11434. Use `ollama list` to see local models and `ollama pull qwen2.5:3b` if needed. The model handles free-form language. Exact commands and approval decisions run through deterministic graph routes. For the optional [Groq adapter](https://console.groq.com/docs/tool-use/local-tool-calling), set `GENIE_PROVIDER=groq`, `GENIE_MODEL` to a supported tool-calling model and `GROQ_API_KEY` privately in `.env`. This sends the current message to Groq. The hosted API uses `openai/gpt-oss-20b`.

Reuse `$api` and `$headers` from **Try the API**. Start a new conversation by omitting `thread_id`, then include the returned ID on follow-ups. For example, run these commands during Bengaluru service hours.

```powershell
function Send-GenieTurn([string]$Text, [string]$Thread) {
    $payload = @{message=$Text}
    if ($Thread) { $payload.thread_id = $Thread }
    $json = $payload | ConvertTo-Json -Compress
    Invoke-RestMethod -Uri "$api/chat" -Headers $headers -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($json))
}
$first = Send-GenieTurn "Find Mysore Masala Dosa"
$first.reply
$thread = $first.thread_id
```

After reviewing the options, try `Send-GenieTurn "Add the first one" $thread`. Continue with `"Make it two"`, `"Show my cart"` and `"Order this"`. The ₹500 example budget can block a second serving. Inspect the response at each step. A preview displays the current quote and ends the turn without placing anything.

- **No matching dish** — Genie explains the city, quantity and any remaining per-portion budget. Reply `show alternatives` to look across cuisines with the same quantity and safety constraints, or `show alternatives for 2` to explicitly change the count. This only searches. Select an option and review its preview before approving an order.
- **Approval** requires the same authenticated session and thread. A standalone `yes` to the current preview submits the first approval. Above ₹2,000 wait for a new prompt and use `confirm high value` for the separate second decision. `no` declines. An intervening message consumes the previous opportunity to approve. A new login requires a fresh preview.
- **Button clients** should send `{"thread_id":"…","approval_id":"…","decision":"approve"}` or `"decline"` to `POST /api/chat` only after the corresponding click. Read `approval.id` from the current reply. The second prompt has a new ID. Never generate these requests from model output. Raw MCP confirmation IDs and challenges stay on the server.
- **Tracking** uses `"Where is my order?"` and `"Cancel my order"` in the same thread. Only owned orders can be read or cancelled. For an uncertain write, check the cart and order history before trying again.
- **History** is available through `GET /api/chat` and `GET /api/chat/{thread_id}`. Use `?before=<turn>` for earlier pages. Responses include the saved messages, public result data, model usage and tool timings. Keep transcripts private.
- **Streaming** uses authenticated `POST /api/chat/stream` with the same body. It emits `thread`, `tool_start`, `tool_result` or `tool_error`, verified `text` lines and `done`. A terminal `error` indicates an interrupted save. Reconnect by fetching history. A simultaneous turn in the same thread gets HTTP 409.

## Evaluation results

**Vercel cross-check, 26 December.** The separate run passed **35/40**. Four requests had no eligible match and case 27 lost its connection. Case 27 passed in a fresh session without changing the score. The subsequent browser update checks readiness up to three times before starting a guest session. Try again preserves the session. The five targeted browser checks passed, including interrupted connections. Browser retries do not affect external MCP clients or the initial page download.

**Live Render check, 26 December.** The isolated run passed **36/40** with 4 unavailable requests, no other failures and no observed violations or unauthorized orders. All 34 planner calls encountered throttling, so discovery used the limited catalog path. This result measures the application's recovery behavior. It does not establish current Groq availability. Cases 5, 6, 15 and 29 remain uncredited. Mean calls were 2.8 per task, mean chat latency was 1,640.93 ms and p95 was 4,469 ms. Cost was unavailable.

**26 December 2026.** The local Qwen run passed **36/40** with 4 blocked, 0 other failures, 0 observed constraint violations and 0 unauthorized orders. Five approved simulated orders took 53 total conversation turns across the suite. Mean tool calls were 2.725 per case and mean latency was 1,030.07 ms. The local provider did not report a monetary cost. [Release evidence](EVALUATION.md) separates the live runs from a fault-injection run in which all 34 model calls were rate limited. In that mode Genie offers read-only catalog search or clarification and still requires an explicit selection and approval.

**24 December 2026 · Local rerun.** Before and after the change, **36/40** original tasks passed and the same four were blocked. The rerun recorded five approved simulated orders, zero observed violations, zero unauthorized orders, 2.725 calls per case and 1,145.66 ms mean latency. Local cost was unmetered. In [four separate follow-up tests](tests/agent/live_alternatives.py), the simulated user requested alternatives and explicitly approved a new selection. All four passed. [Results and limits](EVALUATION.md) explain why they receive no extra sample credit.

**Phase 9 on 22 December** repeated all 40 inputs with a fresh database schema. Five approved orders, 109 successful calls and zero observed violations or unauthorized orders were recorded. The mean was 1,057.85 ms and p95 was 2,104.99 ms. The [latest audit](AUDIT.md) separates the hosted checks from the database-backed tests. The following baseline figures document the original repair.

Both runs used the original 40 v1 sample intents with local Qwen 2.5 3B, real MCP and an isolated PostgreSQL schema. **Strict success increased from 33/40 (82.5%) to 36/40 (90%).** Cases 5, 6, 15 and 29 could not demonstrate the expected behavior because of the budget or unavailable catalog entries. They remain in the denominator. This is below the 95% development target.

The first corrected run verified five approved simulated orders, zero observed constraint violations and zero unauthorized orders. It averaged 2.725 MCP calls and 1,354.25 ms per case, with p50 of 1,224.97 ms and p95 of 2,862.64 ms. No tool calls failed out of 109. The local model reported 18,284 input and 1,479 output tokens. Average cost is unavailable. The separate safety suite improved from 122/123 to 123/123, with 12/12 additional live scenarios passing.

The [evaluation report](EVALUATION.md) covers the rubric, failures, fixes and limitations. View the [per-case results](evals/results/rerun.csv) and [traces](evals/results/rerun.json). No hidden score is claimed. After local setup, keep Ollama and the Docker test database running and use the following commands.

```powershell
& $py -m evals.runner
& $py -m evals.security
& $py -m evals.security --live-controls
& $py -m pytest -q tests/agent/live_alternatives.py
& $py -m pytest -q tests/test_evaluation.py
```

## Verification

To check a deployed domain after setup, set `$env:TWIGGY_CHECK_SITE = "render"` or `"vercel"` (default) in PowerShell and run `python -m pytest -q --tb=short --show-capture=no tests/mcp/hosted.py`. This opt-in suite waits for readiness, creates synthetic sessions, checks MCP access for the 40 supplied profiles, exercises origin controls, streaming and checkout boundaries, then revokes the tokens. Run during restaurant hours for checkout. Profile access is separate from task scoring. See [public routing checks](DEPLOYMENT.md#submission-domain) for the Inspector checkout.

For the browser suite use a running Docker test database, the official archive, installed Chrome, the project virtual environment and the configured language provider. The harness serves the built app on an ephemeral loopback port, migrates a fresh test schema, starts at 12:30 IST and advances simulated status every five seconds. Guest and account activity, including the scripted approvals, stays in this schema. It is dropped on completion.

```powershell
npm.cmd run build --prefix frontend
& $py -m pytest -q -s tests/browser_genie.py
```

The [Playwright scenarios](frontend/tests/controls.spec.ts) exercise mobile and desktop navigation, account forms, menus, saved dishes, chat, traces, cart edits, approvals, history, cancellation and tracking. Screenshots are written under `frontend/test-results/`. To run the backend and protocol checks separately, use the following commands.

```powershell
& $py -m alembic check
& $py -m pytest -q
& $py -m ruff check .
& $py -m ruff format --check .
```

Tests migrate and seed a unique schema in `twiggy_test` and remove that schema afterward. The default suite uses a controlled clock and real local HTTP, MCP and PostgreSQL. It includes provider failure injection and does not require a model. Run the following **separate live provider tests** with Ollama running. They create isolated users, use real model calls, and script the responses to approval prompts. They do not score the official 40 cases.

```powershell
& $py -m pytest -q tests/agent/live_genie.py
```

See [agent architecture](ARCHITECTURE.md#agent-workflow), [progress](PROGRESS.md), [requirements](REQUIREMENTS.md) and [AI usage](AI_USAGE_LOG.md).
