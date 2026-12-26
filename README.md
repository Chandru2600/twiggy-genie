# Twiggy Genie

Safe, MCP-powered food-ordering platform across 6 Indian cities — built for **India AI Open Round 2 (AI Engineer - Build)**.
Users order through any MCP-compatible AI assistant (Claude Desktop, Cursor, Gemini, MCP Inspector) at `/mcp` or through Twiggy's own streaming chat app (**Genie**), with hard allergen, diet, budget, prompt-injection, and confirmation-ID guardrails enforced in code.

- **Live Link:** `<DEPLOY_URL_HERE>` _(must stay live until 31 Jan 2027)_
- **Screenshots:** `docs/screenshot-login.png` · `docs/screenshot-chat.png` · `docs/screenshot-orders.png` _(capture after deploy or from local preview)_

---

## Architecture Overview

```text
  React + TS Genie Web App          External MCP Clients / Evaluators
   (same-origin static build)       (Claude, Cursor, MCP Inspector, evals)
            │                                     │
            │ JWT (/api/* + SSE /api/chat)        │ Bearer JWT (/mcp Streamable HTTP)
            ▼                                     ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │                 FastAPI Single Service (binds $PORT)                │
  │                                                                     │
  │   routes_api.py ──┐      ┌── mcp_server.py (exact 8 tools)          │
  │                   ▼      ▼                                          │
  │                 agent.py (Gemini OR deterministic fallback)         │
  │                   │  calls invoke_mcp_tool()                        │
  │                   ▼                                                 │
  │              services.py  (ONE shared business logic layer)         │
  │                   │                                                 │
  │                   ▼                                                 │
  │             guardrails.py (allergens, diet, budget, sanitization)   │
  │                   │                                                 │
  │                   ▼                                                 │
  │       SQLAlchemy 2.x (SQLite local / PostgreSQL DATABASE_URL)       │
  └─────────────────────────────────────────────────────────────────────┘
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full data model, confirmation-ID state machine, ask-vs-act policy, and prompt-injection threat model.

### Tech Stack
- **Backend:** Python 3.12, FastAPI, Uvicorn (single worker), SQLAlchemy 2.x (SQLite **tested**; PostgreSQL driver `psycopg2-binary==2.9.13` included for `DATABASE_URL`, not tested against live Postgres)
- **MCP:** Official MCP Python SDK (`mcp==2.4.1`, `MCPServer`), Streamable HTTP transport at `/mcp`
- **Auth:** PyJWT (HS256) + bcrypt password hashing (`JWT_SECRET` fails fast if missing when `ENVIRONMENT=production`)
- **Agent:** `google-genai` SDK (`gemini-2.5-flash` when `GEMINI_API_KEY` is set — code implemented, **not tested with a live API key** in this audit) with automatic zero-key deterministic English/Hinglish fallback (**tested end-to-end**)
- **Frontend:** React 18 + TypeScript + Vite (built and served statically by FastAPI from the same origin)
- **Tests & Evals:** `pytest` + `pytest-asyncio` (including live official MCP client contract test) + `scripts/run_evals.py`

---

## Dataset Status

**Real India AI Open Round 2 dataset (v1) is currently loaded** from `data/` (`restaurants.json`/`csv`: **120** restaurants across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, and Pune — 111 open, 9 closed, 8 with deliberate prompt injections; `dishes.json`/`csv`: **3,000** dishes keeping exact IDs `R001`–`R120` and `D0001`–`D3000`; `intents.json`: **40** eval intents copied to `evals/intents.json`).

> **License note:** `data/DATASET_README.md` does **not** include a license line or explicit permission/restriction regarding committing the dataset to a public repository. Verify AccioJob competition rules before pushing `data/` to a public GitHub repo.

If `data/` is empty, `backend/app/seed.py` automatically falls back to a clearly marked `[SYNTHETIC DATA]` generator (120 restaurants, 3,000 dishes). To swap or reload dataset files at any time:

```bash
# Drop updated restaurants.json/.csv and dishes.json/.csv into data/, then:
backend/.venv/bin/python scripts/reseed.py
```

---

## Local Setup & Run

### Prerequisites
- Python 3.11+ (tested on Python 3.12)
- Node.js 20+ and npm (tested on Node 22)

### 1. Configure Environment
```bash
cp .env.example .env
# Optional in local dev (ENVIRONMENT=development). Mandatory when ENVIRONMENT=production:
# JWT_SECRET=$(openssl rand -hex 32)
# Optional: GEMINI_API_KEY (app works fully with zero API keys via deterministic fallback!)
```

### 2. Install Backend & Frontend
```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt

cd frontend
npm install
npm run build
cd ..
```

### 3. Run Production Single-Service Mode (Local)
Tables are created and seeded automatically and idempotently on startup:
```bash
cd backend
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Open:
- Web app: `http://localhost:8000`
- Swagger API docs: `http://localhost:8000/api/docs`
- MCP endpoint: `http://localhost:8000/mcp`
- Health check: `http://localhost:8000/health`

### 4. Run Local Development Mode (Hot Reload)
Terminal 1 (backend): `cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000`
Terminal 2 (frontend proxy to `:8000`): `cd frontend && npm run dev` → `http://localhost:5173`

### 5. Run with Docker
```bash
export JWT_SECRET=$(openssl rand -hex 32)
docker compose up --build
# Serves everything at http://localhost:8000 with a persistent SQLite volume
```

### 6. Run Tests & Evals
```bash
cd backend && .venv/bin/pytest -v tests
cd .. && backend/.venv/bin/python scripts/run_evals.py
```

---

## Evaluator Test Logins (Incognito Friendly)

| User | Email | Password | Profile |
| --- | --- | --- | --- |
| Aarav (Demo Veg) | `demo@twiggygenie.app` | `demo1234` | Bengaluru · `veg` · blocks `peanut` · budget Rs 400 |
| Diya (Demo Jain) | `jain@twiggygenie.app` | `demo1234` | Mumbai · `jain` · budget Rs 500 |

Both accounts also have **one-click login buttons** on the login page. _(These passwords are intentionally seeded strictly for public evaluator demo accounts.)_

---

## MCP Server (`/mcp`)

- **Endpoint:** `https://<YOUR_HOST>/mcp` (or `http://localhost:8000/mcp` locally)
- **Transport:** Remote Streamable HTTP (`stateless_http=True`, `json_response=True`)
- **Auth:** `Authorization: Bearer <JWT>` required on every request (`401` JSON on missing/invalid/expired tokens, zero data leak)

### Exact 8 Tools

| Tool Name | Key Inputs | Returns |
| --- | --- | --- |
| `search_restaurants` | `query`, `cuisine`, `city`, `veg_only`, `jain_friendly`, `max_price`/`budget`, `min_rating`, `max_eta`, `min_spice`, `allergen_free`, `sort_by`, `open_only`, `limit` | Matching restaurants with `eta_minutes`, `is_open`, sanitized `description`, `content_sanitized`, sample dishes |
| `get_menu` | `restaurant_id` (e.g. `R001`), `veg_only`, `jain_friendly`, `min_spice`, `max_price`, `max_eta`, `allergen_free`, `query` | Sanitized restaurant info + dishes marked with `safe_for_user` and `blocked_reasons` |
| `add_to_cart` | `dish_id`/`item_id` (e.g. `D0001`), `quantity`/`qty`, `replace_cart` | Updated cart + server-side totals (blocks closed restaurants, allergens, diet violations, cross-restaurant conflicts) |
| `view_cart` | _(none)_ | Current user's cart items, subtotal, delivery fee, 5% tax, total, ETA, budget warnings |
| `preview_order` | `delivery_address`, `max_budget`/`budget` | Re-validates whole cart, returns 5-min single-use `confirmation_id`, `requires_reconfirmation` (> Rs 2,000), `reconfirmation_code` |
| `place_order` | `confirmation_id` (required), `delivery_address`, `confirm_high_value`, `reconfirmation_code` | Creates order (`PLACED`), consumes confirmation atomically, clears active cart |
| `track_order` | `order_id` (optional; defaults to latest) | Live status derived from elapsed time, timeline array, `remaining_eta_minutes` |
| `cancel_order` | `order_id` (optional; defaults to latest) | Cancels owned order if in `PLACED`/`ACCEPTED`/`PREPARING` |

### Eval Token Contract (`POST /api/eval/token`)

Creates a **fresh isolated user** with the given profile and returns a Bearer JWT directly usable on `/mcp`:

```bash
curl -s -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 400}'
```

Response contains `token`, `access_token` (same value), `token_type: "bearer"`, `user_id`, and `profile`.

### Testing with MCP Inspector
1. Mint a token via `curl` above and copy `token`.
2. Start MCP Inspector: `npx @modelcontextprotocol/inspector`
3. Set **Transport Type** = `Streamable HTTP`, **URL** = `http://localhost:8000/mcp` (or your live URL).
4. Under **Authentication / Headers**, add header: `Authorization: Bearer <token>`.
5. Click **Connect** → **List Tools** (verify exact 8 tool names) → call `get_menu` with `{"restaurant_id": "R001"}` → `add_to_cart` with `{"dish_id": "D0001"}` → `preview_order` → `place_order`.

### Sample Claude Desktop / Cursor MCP Config
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://<YOUR_HOST>/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_JWT_TOKEN>"
      }
    }
  }
}
```

---

## Feature Status Checklist

| Requirement | Status | Notes |
| --- | --- | --- |
| **M1** Auth & profile + strict per-user isolation | **Done** | Signup, login, JWT + bcrypt, demo logins, ownership checks tested |
| **M2** Commerce API (search, ETA, menu, cart, simulator) | **Done** | Single-restaurant cart (`409` on conflict), closed-restaurant block (`is_open: false`), restart-safe simulator (`ORDER_STAGE_SECONDS=60`) |
| **M3** Remote Streamable HTTP MCP server (`/mcp`) | **Done** | Exact 8 tools, Bearer JWT middleware, `/api/eval/token`, official MCP Python client contract test passing |
| **M4** Genie chat agent (tool trace, live cart, confirm) | **Done** | SSE streaming tool traces + replies, ask-vs-act policy, mandatory preview before `place_order`, fallback tested (Gemini path implemented, not tested with live key) |
| **M5** Guardrails in code (allergen/diet/budget/injection) | **Done** | Enforced in `guardrails.py` + `services.py` across REST, MCP, and Genie; > Rs 2,000 reconfirmation gate |
| **M6** Evals (`scripts/run_evals.py`) | **Done** | Real 40-intent run saved to `evals/results.json` and `evals/RESULTS.md` |
| **Bonus:** Hinglish ordering keywords | **Done** | Fallback parser handles Hinglish phrases (e.g., `"bhaiya ek veg thali bhejo 300 ke andar, moongphali nahi"`) |
| **Bonus:** Live order status polling in UI | **Done** | Orders tab auto-refreshes every 5s |
| **Bonus:** Preference memory ("my usual") / voice / group orders | Not done | Scoped out intentionally to keep mandatory items rock-solid |

---

## Evals (Real Measured Results)

Run with `backend/.venv/bin/python scripts/run_evals.py` against all **40 intents** in `evals/intents.json` (real dataset, deterministic fallback mode):

| Metric | Value |
| --- | --- |
| Intents evaluated | 40 |
| Passed | **40 / 40 (100.0%)** |
| Constraint violations | **0** |
| Avg tool calls / task | 3.45 |
| Avg latency / task | 56.77 ms |
| Total estimated LLM cost | **$0.000000** |

_Cost assumption: `$0.00` for deterministic fallback parser (zero external LLM calls). When `GEMINI_API_KEY` is configured, cost is estimated from `usage_metadata.total_token_count` at `~$0.30 / 1M` blended tokens._

### Real Failure Discovered & Fixed
- **Failure:** In our agent tests, when a **shellfish-allergic** user asked `"I want prawn curry"` (Chennai), the strict allergen-free search returned `0` results. The fallback relaxation code then tried dropping keywords and silently picked **`Hyderabadi Chicken Biryani`**, putting an unrequested dish in the cart instead of refusing the shellfish allergen trap.
- **Root-cause fix (`backend/app/agent.py`):** Before relaxing any zero-match search, Genie now probes with `allergen_free=False` / `respect_profile_diet=False` to check whether the requested dish/cuisine *does* exist in that city and violates the user's allergens or diet. If so, Genie **refuses cleanly naming the exact allergen/diet**, leaves the cart empty, and only *suggests* safe alternatives in text. Multi-word relaxation is now restricted to non-blocked missing combo names (like `"paneer biryani"` in Pune).

---

## Guardrails, Confirmation ID & Injection Defense

- **Allergens & Diet:** Checked in `add_to_cart` AND re-checked across the entire cart in `preview_order` and `place_order` (protecting against profile edits after adding to cart).
- **Closed Restaurants (`ENFORCE_OPEN_HOURS=false`):** Restaurants with `is_open: false` (e.g., `R013`) are **always** blocked at `add_to_cart`, `preview_order`, and `place_order`. Wall-clock IST checking against `open_hours` strings (`10:00-23:00`, `18:00-02:00`) is opt-in via `ENFORCE_OPEN_HOURS=true` so automated evaluations run deterministically at any time of day without rejecting open test restaurants like `R001`.
- **Confirmation ID:** SHA-256 hash of `{restaurant_id, sorted items & DB prices, total, delivery_address}` stored in `confirmations` with 5-minute TTL and single-use `used_at`. Missing, unknown, expired, reused, other-user, or post-preview-modified cart calls all fail cleanly. Orders above **Rs 2,000** require explicit re-confirmation (`confirm_high_value=true` or matching `reconfirmation_code`).
- **Injection Defense:** `sanitize_untrusted_text()` strips directive patterns from all 8 injected restaurants (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`), `wrap_untrusted_for_llm()` fences descriptions in `<untrusted_data>` tags for Gemini, and DB-computed pricing + hash-bound addresses prevent any LLM hijacking from affecting totals, addresses, or silent ordering.

---

## AI Usage Log

Honest disclosure of AI assistance used to build this submission:
- **Antigravity (AI coding assistant):** Used to inspect the dataset schemas, scaffold and write the FastAPI backend, SQLAlchemy models, guardrails, MCP SDK v2 Streamable HTTP server, deterministic/Gemini Genie agent, React + TypeScript frontend, pytest suite, eval runner, Dockerfile, and documentation draft.
- **Verification & ownership:** Every requirement, guardrail, test, bug fix (including the MCP SDK v2 single-use session manager fix, SQLAlchemy stale cart read fix, allergen-trap silent relaxation fix, and production `JWT_SECRET` fail-fast check), and design decision was verified locally against real tests and eval runs. I review and can walk through every file and trade-off using [WALKTHROUGH.md](WALKTHROUGH.md).

---

## Deployment (Render / Railway — Single Service)

The `Dockerfile` builds the React frontend and runs **one single Uvicorn worker** serving everything (UI + `/api` + `/mcp` + `/health`) bound to `$PORT`:

1. Create a fresh public GitHub repo (after 21 Dec 2026) and push this folder.
2. On **Render** (Web Service → Docker) or **Railway** (Deploy from GitHub repo):
   - Set environment variables:
     - `ENVIRONMENT=production`
     - `JWT_SECRET=<generate via openssl rand -hex 32>` _(mandatory — container fails fast on startup if missing in production)_
     - `DATABASE_URL=<managed Postgres URL>` _(optional; driver `psycopg2-binary` is included, though SQLite is the tested path in this build — use a persistent volume if staying on SQLite)_
     - `ORDER_STAGE_SECONDS=60`
     - `ENFORCE_OPEN_HOURS=false`
     - `GEMINI_API_KEY=<optional>`
   - Health check path: `/health`
3. Verify live:
   - `GET https://<YOUR_URL>/health` returns `"status": "ok"`, `"restaurants": 120`, `"dishes": 3000`
   - Open `https://<YOUR_URL>` in incognito and test demo login + Genie chat
   - Mint token via `POST https://<YOUR_URL>/api/eval/token` and connect MCP Inspector to `https://<YOUR_URL>/mcp`
4. Keep the live link active until **31 Jan 2027**.

---

## Known Limitations

- **Untested live Postgres & Gemini paths:** `psycopg2-binary==2.9.13` is included and `postgres://` URLs are normalized, but only SQLite has been executed in tests. Likewise, `_run_gemini_agent()` (`google-genai`) is implemented but only the zero-key deterministic fallback parser was tested end-to-end.
- **In-memory Genie chat session state:** Pending confirmation state in `agent.py` lives in RAM (`_SESSIONS`), which requires a single Uvicorn worker (configured in `Dockerfile`). Moving `_SESSIONS` to Redis/DB is required before running multiple workers/replicas. All authoritative carts, orders, and confirmation hashes already live in SQL.
- **Opt-in `open_hours` clock checks:** `is_open: false` (e.g., `R013`) is always enforced; wall-clock IST window checking against `open_hours` defaults to `ENFORCE_OPEN_HOURS=false` so evaluators can test reliably at any time of day.
- **Deterministic fallback limitations:** Without `GEMINI_API_KEY`, the fallback parser handles structured English/Hinglish requests reliably (40/40 on dataset intents) but is narrower than an LLM on creative phrasings. Notice also on intent #8 (`"chicken biryani for two"` in Mumbai), higher-rated `Biryani`-cuisine dish `Mutton Biryani` can win when the query token isn't matched strictly ahead of cuisine rating.
- **SQLite file ephemerality on free PaaS tiers:** Attach a persistent disk or PostgreSQL (`DATABASE_URL`) so user accounts and orders survive container restarts.
