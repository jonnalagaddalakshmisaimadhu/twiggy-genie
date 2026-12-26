# Twiggy Genie · architecture and implementation boundaries

The [contract](REQUIREMENTS.md) guides the design. The [web server](backend/app/web.py) serves the built React interface, commerce API, MCP server and LangGraph Genie chat API from one origin. PostgreSQL stores the imported catalog and commerce state. The deployment diagram describes future hosting. See [progress](PROGRESS.md) for verification status.

## System

```mermaid
flowchart LR
    Web[React Genie] --> API[FastAPI chat and approval]
    API --> Graph[LangGraph]
    Graph --> LLM[Tool-calling provider]
    Graph --> Client[Official MCP client]
    Client -->|Streamable HTTP| MCP[Remote /mcp]
    External[Inspector or external assistant] -->|Bearer| MCP
    MCP --> Commerce[Commerce services and guardrails]
    REST[Commerce API] --> Commerce
    Commerce --> DB[(PostgreSQL)]
    Graph --> State[Thread store]
    State --> DB
    Simulator --> DB
    DB --> Events[Authenticated SSE]
    Events --> Web
```

The REST and MCP adapters share commerce services. The [Genie client](backend/app/agent/mcp_client.py) initializes the official Python SDK against the configured network address on every turn, verifies discovery and reuses a single authenticated session for the turn. It validates arguments and structured results against the same typed contracts as the server. It never dispatches commerce handlers in process. A bounded SQL query can filter one city's 500 dishes without a vector store.

## Authentication

```mermaid
flowchart LR
    Login[Signup or login] --> Auth[Argon2 verification and session issuance]
    Eval[POST /api/eval/token] --> New[Validate and persist fresh ordinary user]
    New --> Token[Scoped bearer]
    Auth --> Token
    Token --> Verify[Verify digest, expiry, revocation and owner]
    Verify --> Scoped[Owner-scoped services]
    Verify -->|invalid| Reject[Reject]
```

The [browser client](frontend/src/api.ts) sends opaque bearer tokens in the Authorization header, including when reading event streams with fetch. The current tab uses session storage. The backend persists only token digests. Sessions expire and can be revoked. The combined web server restricts assets to the same origin. Keep bearer values out of prompts, telemetry and traces.

[Chat](frontend/src/chat.tsx) consumes `/api/chat/stream`. The agent records tool timing, a restricted set of arguments and result summaries for rendering during a turn and when restoring history. Approval controls reference the current preview. The server verifies ownership, session, thread and cart state before acting.

## MCP requests

```mermaid
sequenceDiagram
    participant C as MCP client
    participant M as /mcp
    participant S as Services
    C->>M: initialize with bearer
    M-->>C: Capabilities
    C->>M: notifications/initialized
    C->>M: tools/list
    M-->>C: Typed tool schemas
    C->>M: tools/call
    M->>S: Verified principal and validated args
    S-->>M: Authoritative result or domain error
    M-->>C: Structured response
```

The [ASGI endpoint](backend/app/mcp/server.py) authenticates each request before the SDK receives it and releases the connection before streaming. Each tool transaction resolves the bearer again. The SDK's request context supplies identity per call. No session ID, metadata or tool argument can select a user. Stateless transport allows successive Inspector invocations to share a cart through PostgreSQL.

REST cart reads, live snapshots and MCP `view_cart` use PostgreSQL `FOR SHARE` on the owner row. A guest can view their cart while the host checks group preferences. Writes still use `FOR UPDATE`. Checkout rejects a locked participant with `GROUP_BUSY` and rejects a changed profile version with `GROUP_CHANGED`. The [concurrent request tests](tests/test_groups.py) overlap guest reads with host approval and check that an exclusive lock still blocks approval.

The [tool registry](backend/app/mcp/tools.py) generates discovery schemas and selects handlers. Strict validation rejects unknown fields before dispatch. The server validates and serializes the service result before committing. Validation failure rolls the transaction back. The adapter logs tool name, error status and elapsed time without recording arguments or credentials. Keep client timeouts bounded and check stored results after an uncertain write. See the [client guide](README.md#connect-an-mcp-client).

## Agent workflow

```mermaid
flowchart TD
    Start[Load owner profile and thread] --> Intent[Extract intent and constraints]
    Intent --> Decision{Clear and allowed?}
    Decision -->|Ambiguous| Ask[Ask one question and save state]
    Decision -->|Blocked| Refuse[Explain or suggest eligible alternatives]
    Decision -->|Yes| Call[Call verified MCP tool]
    Call --> Check[Validate and persist result]
    Check -->|Preview| Pause[Pause for authenticated approval]
    Pause -->|Approved and gates met| Place[Call place_order via MCP]
    Pause -->|Declined or changed| Stop[Invalidate approval]
    Check -->|Other result| Reply[Grounded reply or error]
    Place --> Reply
```

The [LangGraph StateGraph](https://docs.langchain.com/oss/python/langgraph/graph-api) makes the decision points explicit. The [graph](backend/app/agent/graph.py) loads current cart data through MCP, resolves references against prior choices, handles ambiguity, selects actions, and formats replies from verified results. A preview ends the graph invocation. A new authenticated turn resumes from persisted application state. No graph worker waits on a person.

The [router](backend/app/agent/routing.py) recognizes exact controls, quantities, ordinals, order references and approval phrases. For language requests the [provider](backend/app/agent/provider.py) gets a typed planning function and the current message only, capped at 1,200 characters. It sees no token, raw catalog, approval code, previous transcript or SQL handle. The model can propose a search or edit. Code checks intent and carries forward filters. An exact approval response with an active preview or a matching authenticated button event bypasses the model. Placement and cancellation are absent from the planner schema.

The [ranking code](backend/app/agent/catalog.py) filters on availability, profile restrictions, accumulated allergies, diet, spice, ETA, budget including fee and quantity, and restaurant compatibility with the cart. Spicy means at least 3 and mild at most 2. The default score is `10 × dish rating − ETA in minutes − price in rupees / 20`. Ties favor price, ETA and stable ID. Display at most three choices. A request for the cheapest result prioritizes price. Validate a new selection against live tools. For ambiguous cart changes, keep the requested operation while asking which line to edit.

A turn has a 120-second default deadline, ten commerce calls, a ten-second per-call timeout and a nine-step graph recursion limit. One malformed model proposal can be retried once before tool execution. Writes are never retried automatically. Tool events contain names, error codes and durations. Streaming sends verified text lines, with authoritative history available for recovery.

[Order preferences](backend/app/agent/preferences.py) are read from up to 20 delivered orders in the authenticated user's current city. Limit orders before joining their lines. Count each restaurant, cuisine and spend once per order. Search and menu rank eligible choices with up to two points each for dish and restaurant frequency, one for a known cuisine and one for a price within 25% of median order spend. A single dish price only approximates total spend. Cold starts receive zero. The aggregate stays outside the model, conversation history and write paths. Cancelled or unfinished orders do not contribute.

## Data relationships

```mermaid
erDiagram
    USERS ||--|| USER_PROFILES : has
    USERS ||--o{ CARTS : owns
    USERS ||--o{ ORDERS : owns
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ MESSAGES : contains
    MESSAGES ||--o{ TOOL_CALL_LOGS : records
    RESTAURANTS ||--o{ DISHES : lists
    DISHES ||--o{ DISH_ALLERGENS : declares
    CARTS ||--o{ CART_ITEMS : holds
    DISHES ||--o{ CART_ITEMS : references
    CARTS ||--o{ ORDER_CONFIRMATIONS : previews
    ORDER_CONFIRMATIONS ||--o| ORDERS : authorizes
    ORDERS ||--|{ ORDER_ITEMS : snapshots
    ORDERS ||--|{ ORDER_EVENTS : records
```

The [schema](backend/app/tables.py) uses inline user profiles, session digests, PostgreSQL allergen arrays, integer paise and UTC timestamps. The ER diagram shows logical relationships. A partial unique index limits each user to one active cart. Composite foreign keys bind confirmations and orders to owners. A unique order per cart prevents a second preview creating a duplicate order.

The [agent migration](backend/migrations/versions/ee2dcbd33c53_durable_agent_conversations_messages_.py) adds conversations, messages and tool logs. [Storage](backend/app/agent/storage.py) checks ownership, locks the conversation briefly, claims a time-limited lease and consumes any pending approval reply opportunity. It releases the DB connection before calling an LLM or MCP. A matching lease is required to commit the new JSONB snapshot, both messages and sanitized tool timings. The snapshot includes filters, last references, cart version, clarification state and a short history. A disconnect releases the lease. After a worker crash the lease expires after the turn deadline plus 30 seconds. Commerce commits independently, so check cart or order history if a reply is lost.

Transcripts contain user-supplied text and public results. PostgreSQL keeps them until operator cleanup. Set a deletion policy before public deployment. A separate encrypted column holds the live MCP confirmation and challenge. Its Fernet key derives from the high-entropy bearer and thread ID. Changing sessions leaves conversation history readable to the same owner and requires a fresh preview.

## Cart and pricing decisions

```mermaid
flowchart LR
    Item[Dish ID and quantity] --> Lookup[Load catalog and owner]
    Lookup --> Policy[Diet, allergens, city, hours and budget]
    Policy -->|Invalid| Error[No mutation]
    Policy -->|Valid| Cart[Update cart and bump version]
    Cart --> Reset[Invalidate older previews]
    Reset --> Preview[Recheck and calculate preview]
    Preview --> Approval[Explicit approval]
    Approval --> Final[Revalidate and commit once]
```

Simulation defaults used in the [sample evaluation](EVALUATION.md)

- Veg allows veg. Jain requires veg plus `jain_friendly`. Eggetarian allows veg and egg. Nonveg allows all three types. Allergens override all preferences. Unknown safety metadata blocks affected selections. Use stricter stated constraints and require a separate authenticated change before relaxing a stored limit.
- One restaurant per cart. Reject cross-restaurant additions without discarding contents. Start with ₹0 simulated fees because v1 supplies none. Test nonzero fees separately. Apply budget and high-value rules to the whole payable amount.
- For coordinates, use Haversine distance in km and `max(prep_minutes) + ceil(60 × distance_km / 25)` minutes. The 25 km/h assumption is simulated. For city-only profiles, use the arithmetic mean of that city's supplied restaurant coordinates as a labeled simulation origin, never as the real user address. Reuse this calculation for filters and preview. Revalidate delivery limits at checkout.
- Reject `is_open=false` always. Require current Asia/Kolkata time in the opening interval, start inclusive and end exclusive, with midnight wrap. V1 provides no evaluator clock. The sample runner uses 12:30 IST. An after-hours live run may yield no matches. Derive dish availability from the parent and any later explicit dish flag.

## Confirmation and concurrency

```mermaid
sequenceDiagram
    participant U as User
    participant C as Client
    participant S as Checkout
    participant D as PostgreSQL
    C->>S: preview_order
    S->>D: Save owner, cart, version, snapshot, total and expiry
    S-->>C: Preview and random confirmation_id
    C-->>U: Show items, fees, total and ETA
    U->>C: Approve current preview
    C->>S: approve_order with confirmation_id
    S->>D: Record approval and conditional challenge digest
    opt Payable above INR 2000
        S-->>C: Second approval required and fresh challenge
        C-->>U: Ask again
        U->>C: Separate approval
        C->>S: confirm_high_value_order with confirmation_id and challenge
        S->>D: Consume challenge and record second approval
    end
    C->>S: place_order with confirmation_id
    S->>D: Lock cart and confirmation, recheck owner and eligibility
    alt Valid and unused
        S->>D: Insert order, lines and event, consume ID, close cart, commit
        S-->>C: Persisted order
    else Invalid or failure
        S->>D: Roll back
        S-->>C: Actionable error
    end
```

Checkout generates random 256-bit confirmation IDs and challenges, keeps digests in the checkout tables and enforces a configurable five-minute preview lifetime. Genie displays the exact quote and a separate random public prompt ID. An authenticated reply is bound to the active thread, session and approval stage. An intervening turn, declined preview or reused button cannot approve. A plain repeated yes cannot satisfy the second stage. External MCP clients remain responsible for obtaining genuine human consent. The server verifies the client's authenticated requests and cannot observe a human click in a third-party app. The [checkout service](backend/app/services/checkout.py) rechecks profile, price, quantity, schedule, availability, policy and snapshot in the transaction.

## Simulator

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED
    CANCELLED --> [*]
    DELIVERED --> [*]
```

The simulator accepts cancellation only in PLACED and ACCEPTED. It persists due times, uses an injectable clock, locks due rows with SKIP LOCKED and writes each transition once. Tracking and history also catch up missed transitions under a lock. The [live stream](backend/app/api.py) returns the user's cart and latest 20 orders on connection. It rechecks authorization and state every two seconds, releases the database connection between reads and sends changed snapshots. Older orders use paginated requests.

## Bonus features

[Speech controls](frontend/src/voice.tsx) request browser recognition only after a deliberate start. Completed recognition updates text locally and never invokes chat or approval. Discarded sessions cannot publish late results. The ordinary Send action submits the draft to the existing stream endpoint. Playback uses browser synthesis on demand. No application audio upload or audio storage was added. The browser’s own speech service may process audio.

[Hinglish normalization](backend/app/agent/language.py) handles common Roman Hindi phrasing for numbers, amounts, exclusions, references, replacements and navigation. Approval matching runs on the original message before normalization. Negation stops the action. An unsupported exclusion in the recognized Hindi forms stops planning. Normalized requests reuse the typed planner and deterministic commands, real MCP calls and unchanged commerce rules. A milder swap uses one replacement operation, keeping the original line if the edit fails.

[Group ordering](backend/app/services/groups.py) uses an [additive schema](backend/migrations/versions/07d60cdef185_shared_group_drafts.py) and the same authenticated request context as private commerce. Drafts carry a restaurant, expiry, version and up to ten participant seats. The share link uses a 32-byte random value in a URL fragment. The [browser](frontend/src/main.tsx) removes the fragment from the address and uses tab storage. Joining requires an authenticated POST. PostgreSQL keeps the invite digest. Seats expose contribution counts and dishes, with no participant account IDs or raw profiles in responses. Filtering a shared menu can indirectly reveal restrictions.

| Operation | Authorization and effect |
|---|---|
| `POST /api/groups` and `POST /api/groups/join` | Create for a restaurant in the host city or join using the unexpired invite. Membership changes increment the version. |
| `GET /api/groups/{id}` and `PUT /api/groups/{id}` | Members read the draft or set only their own per-dish quantity. Zero removes their entry. Row locks and required versions reject racing or stale edits. The panel refreshes every three seconds. |
| `DELETE /api/groups/{id}` | Only the host can revoke the invitation and close access for everyone. |
| `POST /api/groups/{id}/import` | Only the host may close a reviewed version and copy the quantities into an empty host cart. Transfer, revalidation and link closure share a transaction. The host budget, delivery location, fees and checkout controls apply. Import grants no approval. |

The shared menu checks every participant’s diet and declared allergens. Edits, preview, approval and placement recheck imported cart lines through [Cart.quote](backend/app/services/cart.py) and lock participant profiles during strict validation. Changed profile versions stop checkout. Removing all lines releases the group association. A participant’s ordinary MCP tools still act on that participant’s personal cart. Private account data, order history and checkout credentials never become group permissions. Expiry and revocation deny access without erasing stored draft history. Retention cleanup remains a deployment task.

[Meal suggestions](frontend/src/api.ts) use the clock synchronized by the live snapshot, with Indian local time and meal boundaries at 05:00, 11:00, 16:00, 19:00 and 23:00. The client refreshes the catalog on hour changes and ranks available food families within the filtered catalog. The signal is a time heuristic. No location was sent to a weather provider.

## Evaluation

The [runner](evals/runner.py) uses the real HTTP app with a disposable test schema, one user and empty thread per intent. The [capture layer](evals/capture.py) sends the original request and scripts follow-ups for checkout. It reads tool logs, cart lines, order items and confirmation state after each turn. The language model never sees expected outcomes. The [grader](evals/metrics.py) checks eligibility and ETA independently against the pinned archive and compares persisted state to the response. [Offline replay](tests/test_evaluation.py) verifies both reports. Independent security checks use [a separate command](evals/security.py).

The [agent](backend/app/agent/routing.py) distinguishes strict spending caps from inclusive limits. The commerce interface accepts whole-rupee caps, so “under ₹343” becomes a conservative maximum of ₹342. When fees include paise this can exclude otherwise affordable totals between ₹342 and ₹343. Explicit dietary restrictions carry forward and account rules remain active. Exact restaurant names take precedence over partial planner output. [Results and known gaps](EVALUATION.md) include blocked approvals and exposure checks.

## Deployment

```mermaid
flowchart LR
    Browser --> Frontend[Vercel static React build]
    Browser --> Proxy[Render HTTPS ingress]
    Evaluator --> Routes[Vercel API and MCP rewrites] --> Proxy
    Proxy --> Backend[Render FastAPI and MCP]
    Backend --> Static[Same-origin React build]
    Backend --> PG[(Managed PostgreSQL)]
    Backend --> Provider[Groq tool calling]
    Backend --> Startup[Startup migration and catalog check] --> PG
    Monitor[Readiness and uptime checks] --> Proxy
```

The [Docker build](Dockerfile) compiles a second copy of the same React source with relative API paths. The runtime contains only the compiled frontend alongside the Python service. REST and MCP routes are registered before static files. An evaluator who cannot reach the Vercel edge can open the Render site directly. Sessions are scoped to each browser origin. Both paths depend on the same Render process and database, so a database outage affects both.

When the planner returns HTTP 429, [routing](backend/app/agent/routing.py) can extract a literal catalog search with the existing price, ETA, diet and exclusion rules. That turn can only search or ask for clarification. The response flags the limited mode, and metrics retain the provider error. Quantity and constraints survive an explicit follow-up selection. The standard approval checks still apply, including the second step above ₹2,000.

The [hosting configuration](DEPLOYMENT.md#submission-domain) routes evaluator calls from the public app domain to Render. The browser continues streaming directly from Render. The agent uses loopback for MCP. Local checks cover cross-origin access, streams and restart durability. [Hosted verification](DEPLOYMENT.md) covers SSE, Inspector, CORS and a full delivery. The free instance can sleep. Sustained throughput, quota and availability through the evaluation window remain open. Model calls and MCP traffic share one backend worker.
