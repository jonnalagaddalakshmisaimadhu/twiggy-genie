# Vercel and Render deployment

## Public services

[Open Twiggy Genie](https://twiggy-genie-blue.vercel.app/) or check [API health](https://twiggy-genie-api-sv1b.onrender.com/health) and [catalog readiness](https://twiggy-genie-api-sv1b.onrender.com/ready). Connect a Streamable HTTP client to `https://twiggy-genie-api-sv1b.onrender.com/mcp` with the user's bearer. Use `POST https://twiggy-genie-api-sv1b.onrender.com/api/eval/token` for isolated simulated evaluation sessions. See [the token contract](REQUIREMENTS.md). Avoid sending personal data or credentials in chat.

The first public release used the Vercel Hobby plan and a free Docker web service with PostgreSQL 17 in Singapore. The production browser origin is `https://twiggy-genie-blue.vercel.app`. Render accepts this exact origin. The example domains below are for a separate installation.

**Availability risk.** The free database expires **21 January 2027**, ten days before the required end date. Arrange a backed-up migration or approve an upgrade before expiry. The [free web service](https://render.com/docs/free) sleeps after idle periods. Model quotas and cold starts can delay or interrupt requests. Continuous availability through 31 January has not been established.

## Releasing changes

The deployed frontend is a [Vercel Drop](https://vercel.com/changelog/vercel-drop) upload of the production build from `efa934b`. The existing GitHub integration lacked access to this repository. No duplicate repository or extra permissions were created. Build in `frontend` using `VITE_API_ORIGIN=https://twiggy-genie-api-sv1b.onrender.com` and `npm run build:vercel`. For a static upload, copy only the compiled files into a clean staging directory and include a `vercel.json` with the `headers` section from [the source configuration](frontend/vercel.json). Scan the staged files, then upload them to the **existing** Vercel project. The public API origin is embedded during build.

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

On 22 December 2026 Render marked [1718c25](https://github.com/jonnalagaddalakshmisaimadhu/twiggy-genie/commit/1718c257cdfa0f8e7f7ed67403b833bfd2b32945) deployed. The public Vercel page returned 200. Its main JS and CSS matched the local Vercel build byte for byte. Both health endpoints passed. Readiness reported 120 restaurants and 3,000 dishes. Preflight for chat streaming returned 200 for the production UI and 400 with no allow-origin header for an unrelated origin.

The production browser check exercised signup, incorrect and correct login, guest separation, chat, cart, approval, cancellation, reload and mobile layout. A simulated order progressed through all five states over four minutes. A ₹2,058 checkout required a separate approval. Foreign and stale confirmations were rejected. After the backend update a separate authenticated SSE menu request delivered a thread event at 272 ms, first tool start at 565 ms and completion at 1,069 ms. It carried two tool starts, two results and four text chunks. These are one client's measurements. The chunks are grounded response text. The model's private reasoning is never streamed.

### Checking MCP

- An unauthenticated browser GET to `/mcp` returned **401**, `WWW-Authenticate: Bearer` and `{"error":"invalid_token"}`. Even an authenticated GET returned 405. This stateless transport uses POST for MCP messages. Do not disable authentication or put tokens in query strings.
- A first cold request also returned 503 once. Check [readiness](https://twiggy-genie-api-sv1b.onrender.com/ready) until ready, then initialize a client with a fresh token using the [documented steps](README.md#try-the-api). If a write times out, inspect the cart and order history before retrying.
- The [Inspector sequence](tests/mcp/test_inspector.py) was exercised against public HTTPS using a new evaluator identity. It listed 13 tools, searched, fetched a menu, added and read a cart, previewed, approved, placed, tracked and cancelled one simulated order. Logout returned 204 and the revoked session received 401 on cart access. [Sample outcomes](EVALUATION.md) include the hosted model after this release.

### Before the evaluation window

Recheck the public links in a signed-out session. Check Render's expiry notice, arrange storage through 31 January, test restore and review Groq and web-service capacity. No paid change was made. The free service cannot guarantee continuous uptime. A passing check today does not establish future availability.
