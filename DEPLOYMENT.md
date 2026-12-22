# Vercel and Render readiness

Local checks exercise the split frontend and API. No cloud resources were created. The examples use fictitious domains. Replace both with the assigned origins before release. Keep automatic Git deployments disabled until release approval.

## Settings

| Location | Setting | Value |
|---|---|---|
| [Vercel](https://vercel.com/docs/frameworks/frontend/vite) | Root directory and runtime | `frontend`, Node 24. [vercel.json](frontend/vercel.json) installs with `npm ci`, builds with `npm run build:vercel` and serves `dist`. [Git deployments](https://vercel.com/docs/project-configuration/git-configuration) are disabled in the file. |
| Vercel | `VITE_API_ORIGIN` | Public build value such as `https://genie-example.onrender.com`. Omit paths including `/api`. Rebuild after changing it. Only this public value belongs on the frontend. |
| [Render](https://render.com/docs/blueprint-spec) | Web service | Repository root, [render.yaml](render.yaml), [Dockerfile](Dockerfile), one always-on instance, health check `/ready`. Automatic deployments are off. The blueprint does not create a database. |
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

## Release checks still pending

After authorization, confirm the assigned domains, trusted origins, hosting costs, database lifetime, model quota and service uptime. Check `/health` and `/ready` for 120 restaurants and 3,000 dishes. From the public UI verify login, streaming first events, cancellation, reconnect, approval and logout. Confirm a disallowed origin fails preflight. Use `POST /api/eval/token` and a real remote MCP client to initialize, list 13 tools and complete a simulated order. Check that no order exists before approval and that a restart preserves history and delivery progress. Verify public HTTPS, proxy timeouts, provider output and capacity before announcing availability.
