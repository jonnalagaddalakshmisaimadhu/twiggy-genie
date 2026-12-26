# Vercel and Render deployment

## Public services

The [Render site](https://twiggy-genie-api-sv1b.onrender.com/) serves the frontend, REST API, SSE and MCP together. The [Vercel frontend](https://twiggy-genie-blue.vercel.app/) remains available. For an automated task, keep the same host for token issuance and MCP. In a browser, opening a different host starts a separate session.

On 26 December some connections to Vercel timed out before HTTP, even on the static root. Render remained reachable during those checks. After a separate idle period, both readiness requests exceeded a short nine-second deadline and later returned 200. The [hosted tests](tests/mcp/hosted.py) now allow a bounded warm-up for read-only readiness. They never retry a cart change or purchase after an ambiguous response. The combined Render site avoids a dependency on the Vercel connection. Both sites still rely on one database.

[Open Twiggy Genie](https://twiggy-genie-blue.vercel.app/) · [API health](https://twiggy-genie-blue.vercel.app/health) · [catalog readiness](https://twiggy-genie-blue.vercel.app/ready). The submission host serves both `POST /api/eval/token` and Streamable HTTP at `/mcp`. See [the request and response](README.md#try-the-api). Avoid sending personal data or credentials in chat.

The first public release used the Vercel Hobby plan and a free Docker web service with PostgreSQL 17 in Singapore. The configured browser origin is `https://twiggy-genie-blue.vercel.app`. Render also accepts its own exact HTTPS origin derived from the validated platform hostname. The example domains below are for a separate installation.

**Availability risk.** The free database expires **21 January 2027**, ten days before the required end date. Arrange a backed-up migration or approve an upgrade before expiry. The [free web service](https://render.com/docs/free) sleeps after idle periods. Model quotas and cold starts can delay or interrupt requests. Continuous availability through 31 January has not been established.

## Submission domain

Vercel serves the UI and forwards the evaluator's paths to the same Render instance used by Genie. The initial static upload returned 404 for both endpoints. On 22 December, four [project routing rules](https://vercel.com/docs/routing/project-routing-rules) were published on the existing project without changing the UI files. The dashboard's first wildcard rule failed on nested paths. The following four **rewrites** are active. The dashboard uses regex capture syntax for the API rule. The [deployment file](frontend/vercel.json) uses Vercel's named rewrite syntax for a fresh build.

| Match | Request path | Destination |
| --- | --- | --- |
| Equals | `/mcp` | `https://twiggy-genie-api-sv1b.onrender.com/mcp` |
| Regex | `^/api/(.*)$` | `https://twiggy-genie-api-sv1b.onrender.com/api/$1` |
| Equals | `/ready` | `https://twiggy-genie-api-sv1b.onrender.com/ready` |
| Equals | `/health` | `https://twiggy-genie-api-sv1b.onrender.com/health` |

Project rules take precedence over file rules. If changing backends, update the dashboard, deployment file and public frontend build origin together. Recheck the exact submission URL after every release. Preserve POST bodies, authorization, event streams, query parameters and upstream cache controls. Do not use a redirect or add credentials to a destination.

- On 22 December the official Inspector listed 13 tools via Vercel, searched the catalog, read R001, added D0001, checked the cart, previewed and approved ₹343, placed, tracked and cancelled a simulated order. The revoked bearer received 401. Python SDK checks covered replay, malicious descriptions, isolation, stale confirmation, edits, typed errors and separate approval of ₹2,058.
- One loopback assertion expected HTTP 421 for an unknown Host. The Vercel edge rejects an unrecognized hostname with 404 before it reaches the application. The deployed origin checks separately verified 403 for an unrelated Origin and 200 with SSE for the production Origin and a valid bearer.
- On 23 December the [opt-in hosted suite](tests/mcp/hosted.py) passed both checks in 32.67 s, including token, profile, MCP cart and logout for 40/40 profiles. Before opening time R001 still exposed 25 menu entries and rejected cart additions. A real menu request via Inspector and two streamed chat turns passed. A cold readiness request took approximately 28 seconds. The static JS and CSS matched the rebuilt files.

## Releasing changes

The Vercel frontend uses [Vercel Drop](https://vercel.com/docs/drop). Automatic deployment is off. From the repository root build the static application and package only its public files and the headers and rewrites from [the source configuration](frontend/vercel.json).

```powershell
$env:VITE_API_ORIGIN = "https://twiggy-genie-api-sv1b.onrender.com"
npm.cmd run build:vercel --prefix frontend
$zip = & .\.venv\Scripts\python.exe scripts/package_vercel.py
gitleaks dir --redact --max-archive-depth=1 $zip
```

After confirming a clean scan, upload the resulting ZIP to the **existing** Vercel project for UI updates. The project-level routing release required no new UI upload. Run the hosted suite in [Verification](README.md#verification) and check a simulated checkout when Bengaluru restaurants are open.

Render pulls the public GitHub repository. Automatic deployment is off. After verifying GitHub `main`, use Manual Deploy and check that the expected commit went live. Do not assume that a push releases either service.

## Settings

| Location | Setting | Value |
|---|---|---|
| [Vercel](https://vercel.com/docs/frameworks/frontend/vite) | Root directory and runtime | `frontend`, Node 24. [vercel.json](frontend/vercel.json) installs with `npm ci`, builds with `npm run build:vercel` and serves `dist`. [Git deployments](https://vercel.com/docs/project-configuration/git-configuration) are disabled in the file. |
| Vercel | `VITE_API_ORIGIN` | Public build value such as `https://genie-example.onrender.com`. Omit paths including `/api`. Rebuild after changing it. Only this public value belongs on the frontend. |
| [Render](https://render.com/docs/blueprint-spec) | Web service | Repository root, [render.yaml](render.yaml), [Dockerfile](Dockerfile), one instance (choose always-on for continuous service), health check `/ready`. Automatic deployments are off. The blueprint does not create a database. |
| Render | `DATABASE_URL` | Private [PostgreSQL internal URL](https://render.com/docs/postgresql-creating-connecting) for a dedicated database in the same region. Use persistent storage, backups and a user with migration permissions. The application handles `postgres://`, `postgresql://` and `postgresql+asyncpg://`. |
| Render | `ALLOWED_ORIGINS` | Exact JSON array such as `["https://genie-example.vercel.app"]`. Add only trusted origins. Preview URLs require explicit approval. |
| Render | `GENIE_PROVIDER`, `GENIE_MODEL`, `GROQ_API_KEY` | Blueprint selects `groq`. Supply an available [tool-calling model](https://console.groq.com/docs/tool-use/local-tool-calling) supporting required tool choice and a private key. Only the backend calls the provider. Free-form messages can be sent to Groq. |
| Render | [Platform variables](https://render.com/docs/environment-variables) | Keep `PORT` and `RENDER_EXTERNAL_HOSTNAME` platform-managed. Leave `GENIE_MCP_URL` unset. The agent sends the current bearer to loopback on the service port. For a custom API domain add the exact hostname to `MCP_ALLOWED_HOSTS` while retaining the loopback entries from [.env.example](.env.example). |

[Startup](backend/app/serve.py) checks hosted settings, locks the migration transaction, upgrades Alembic and seeds an empty database from the [official ZIP](DATASET_AUDIT.md). The first start requires outbound HTTPS to the archive or a private file mounted at `TWIGGY_ARCHIVE`. It verifies the checksum before import. Unexpected catalog counts stop startup. Subsequent starts reuse the data. The [web service](https://render.com/docs/web-services) binds `0.0.0.0` on the assigned port. The simulator runs in the same worker and persists order transitions in PostgreSQL. Rate limits are per process. Check proxy address handling before relying on per-client throttling.

The browser sends bearer-authenticated requests directly to Render, including `POST /api/chat/stream` and `GET /api/live`. Avoid buffering or caching either stream. External MCP clients use `https://genie-example.onrender.com/mcp` with a user bearer and no trailing slash. Keep tokens out of URLs, build variables, logs and source control.

## Reproduce locally

After [local setup](README.md#local-setup), use Chrome, Docker and the local model. Run from the repository root in PowerShell. Keep `VITE_API_ORIGIN` unset for the combined browser test.

```powershell
$py = ".\.venv\Scripts\python.exe"
docker compose --profile test up -d --wait db test-db
& $py -X utf8 -m pytest -q
& $py -X utf8 -m pytest -q tests/agent/live_genie.py
npm.cmd run build --prefix frontend
& $py -X utf8 -m pytest -qs tests/browser_genie.py
docker build -t twiggy-genie:verify .
& $py -X utf8 -m pytest -q -rs tests/container_genie.py
```

The browser suite runs twice, first combined and then with separate loopback origins. The Docker test creates disposable PostgreSQL and API containers. It checks the real clock, so run it when Bengaluru restaurants are open. A skipped checkout requires a rerun. The [configuration tests](tests/test_deployment.py) exercise hosted validation and mock Groq responses. The live local test uses the configured model.

## Verified release and remaining operations

On 26 December Render deployed [0c37fc9](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie/commit/0c37fc996147af24d51f2dcb793861eb7e528e4a). [GitHub Actions](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie/actions/runs/51934849169) passed. The Vercel bundle had already been deployed from the same frontend sources. Its 20 public files matched the local build. The Render build uses relative API paths, so its JavaScript filename differs. Both hosts reported 120 restaurants and 3,000 dishes. Inspector discovered 13 typed tools and completed a ₹343 simulated purchase, tracking, cancellation and token revocation on each host.

The Vercel browser check used Chrome Incognito to add and remove a ₹272 item. The combined Render app displayed the live cart and restaurant search calls for a vegetarian meal under ₹300. Separate HTTPS checks exercised signup, invalid and valid login, logout, group invitations, guest restrictions and shared cart updates.

The final hosted suite passed all three tests in 39.77 s on Render and 59.50 s via Vercel. Each run verified 40/40 supplied profiles. A separate ₹2,058 simulated checkout on Render required two approvals. Foreign, stale and replayed confirmations failed. SSE delivered PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED at 0, 61, 120, 181 and 240 seconds. MCP confirmed delivery. Both test sessions were revoked.

On 22 December 2026 Render marked [1718c25](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie/commit/1718c257cdfa0f8e7f7ed67403b833bfd2b32945) deployed. The public Vercel page returned 200. Its main JS and CSS matched the local Vercel build byte for byte. Both health endpoints passed. Readiness reported 120 restaurants and 3,000 dishes. Preflight for chat streaming returned 200 for the production UI and 400 with no allow-origin header for an unrelated origin.

The production browser check exercised signup, incorrect and correct login, guest separation, chat, cart, approval, cancellation, reload and mobile layout. A simulated order progressed through all five states over four minutes. A ₹2,058 checkout required a separate approval. Foreign and stale confirmations were rejected. After the backend update a separate authenticated SSE menu request delivered a thread event at 272 ms, first tool start at 565 ms and completion at 1,069 ms. It carried two tool starts, two results and four text chunks. These are one client's measurements. The chunks are grounded response text. The model's private reasoning is never streamed.

### Checking MCP

- An unauthenticated browser GET to `/mcp` returned **401**, `WWW-Authenticate: Bearer` and `{"error":"invalid_token"}`. Even an authenticated GET returned 405. This stateless transport uses POST for MCP messages. Do not disable authentication or put tokens in query strings.
- A first cold request also returned 503 once. Check [readiness](https://twiggy-genie-api-sv1b.onrender.com/ready) until ready, then initialize a client with a fresh token using the [documented steps](README.md#try-the-api). If a write times out, inspect the cart and order history before retrying.
- The [Inspector sequence](tests/mcp/test_inspector.py) was exercised against public HTTPS using a new evaluator identity. It listed 13 tools, searched, fetched a menu, added and read a cart, previewed, approved, placed, tracked and cancelled one simulated order. Logout returned 204 and the revoked session received 401 on cart access. [Sample outcomes](EVALUATION.md) include the hosted model after this release.

### Before the evaluation window

Recheck the public links in a signed-out session. Check Render's expiry notice, arrange storage through 31 January, test restore and review Groq and web-service capacity. No paid change was made. The free service cannot guarantee continuous uptime. A passing check today does not establish future availability.
