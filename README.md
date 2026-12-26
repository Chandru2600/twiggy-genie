# Twiggy Genie

[![CI](https://github.com/Chandru2600/twiggy-genie/actions/workflows/ci.yml/badge.svg)](https://github.com/Chandru2600/twiggy-genie/actions/workflows/ci.yml)

Safe, MCP-powered food-ordering platform across 6 Indian cities — built for **India AI Open Round 2 (AI Engineer - Build)**.
Users order through any MCP-compatible AI assistant (Claude Desktop, Cursor, Gemini, MCP Inspector) at `/mcp` or through Twiggy's own chat app (**Genie**), with hard allergen, diet, budget, prompt-injection, and confirmation-ID guardrails enforced in code.

- **Repository:** https://github.com/Chandru2600/twiggy-genie
- **Live Link:** `https://twiggy-genie-production-5530b226.up.railway.app` _(live until 31 Jan 2027)_

### Screenshots (Real Local Production Build)

| Login & One-Click Demos | Genie Chat (Tool Trace + Live Cart) |
| --- | --- |
| ![Twiggy Genie Login](docs/screenshot-login.png) | ![Twiggy Genie Chat with MCP tool trace and live cart](docs/screenshot-chat.png) |

| Orders Status Timeline | Mobile View (`390×844`) |
| --- | --- |
| ![Twiggy Genie Orders timeline](docs/screenshot-orders.png) | ![Twiggy Genie Mobile view with Your Usual card](docs/screenshot-mobile.png) |

---

## Architecture Overview

```text
  React + TS Genie Web App          External MCP Clients / Evaluators
   (same-origin static build)       (Claude, Cursor, MCP Inspector, evals)
            │                                     │
            │ JWT (/api/* + SSE /api/chat)        │ Bearer JWT (/mcp Streamable HTTP)
            ▼                                     ▼
  ┌──────────────────────────────────────────────────────────────────────┐
  │       FastAPI Single Service (binds $PORT, security middleware)      │
  │                                                                      │
  │   _SecurityAndLimitsMiddleware (headers, 1 MB cap, rate limits)      │
  │                                                                      │
  │   routes_api.py ──┐      ┌── mcp_server.py (exact 8 tools + JSON log)│
  │                   ▼      ▼                                           │
  │                 agent.py (Gemini 8s timeout OR deterministic fallback)│
  │                   │  calls invoke_mcp_tool()                         │
  │                   ▼                                                  │
  │              services.py  (ONE shared business logic layer)          │
  │                   │                                                  │
  │                   ▼                                                  │
  │             guardrails.py (allergens, diet, budget, sanitization)    │
  │                   │                                                  │
  │                   ▼                                                  │
  │    SQLAlchemy 2.x (SQLite + PostgreSQL 16 verified, incl. sessions)  │
  └──────────────────────────────────────────────────────────────────────┘
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full 10-table data model, confirmation-ID state machine, DB session persistence, ask-vs-act policy, rate limits, and threat model.

### Tech Stack
- **Backend:** Python 3.12, FastAPI, Uvicorn (single worker), SQLAlchemy 2.x (**SQLite and PostgreSQL 16 both verified** — `database.py` normalizes `postgres://` and `postgresql://` to `postgresql+psycopg2://` using `psycopg2-binary==2.9.13`)
- **MCP:** Official MCP Python SDK (`mcp==2.4.1`, `MCPServer`), Streamable HTTP transport at `/mcp` with privacy-safe structured JSON tool logs (hashed user ID, no tokens/PII)
- **Auth & Protection:** PyJWT (HS256) + bcrypt (`JWT_SECRET` fails fast if unset when `ENVIRONMENT=production`), per-IP rate limits (`/api/eval/token`: 60/min, login/signup: 20/min), 1 MB body limit, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`)
- **Agent:** `google-genai` SDK (`gemini-2.5-flash` when `GEMINI_API_KEY` is set, 8s timeout — code implemented and harness ready in `scripts/test_gemini_agent.py`, **remains untested with a real API key**) with automatic zero-key deterministic English/Hinglish fallback (**tested end-to-end**)
- **Frontend:** React 18 + TypeScript + Vite (static build served same-origin by FastAPI), Web Speech API voice input, one-tap demo chips, live cart sidebar, in-chat order polling, and `"Your usual"` reorder card
- **Tests, Evals & CI:** `pytest` + `pytest-asyncio` (**35 tests**), `scripts/run_evals.py` (`provided-40` + `unseen-30`), `scripts/run_live_mcp_evals.py` (24 external HTTP Streamable MCP adversarial tasks), GitHub Actions CI

---

## Dataset Status

**Real India AI Open Round 2 dataset (v1) is loaded** from `data/`:
- `restaurants.json`/`.csv`: **120** restaurants across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, and Pune (111 open, 9 closed including `R013`, 8 with deliberate prompt injections: `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`).
- `dishes.json`/`.csv`: **3,000** dishes preserving exact IDs `R001`–`R120` and `D0001`–`D3000`.
- `intents.json`: **40** eval intents copied to `evals/intents.json` (plus **30** authored unseen intents in `evals/unseen_intents.json`).

> **Dataset license note:** No license line was provided in `data/DATASET_README.md`.

If `data/` is empty, `backend/app/seed.py` falls back to a clearly labeled `[SYNTHETIC DATA]` generator. To reload dataset files:

```bash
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
npm ci
npm run build
cd ..
```

### 3. Run Production Single-Service Mode (Local)
Tables are created and seeded automatically and idempotently on startup:
```bash
cd backend
ENVIRONMENT=production JWT_SECRET="$(openssl rand -hex 32)" .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Open:
- Web app: `http://localhost:8000`
- Swagger API docs: `http://localhost:8000/api/docs`
- MCP endpoint: `http://localhost:8000/mcp`
- Health check: `http://localhost:8000/health`

### 4. Run Local Development Mode (Hot Reload)
- Terminal 1 (backend): `cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000`
- Terminal 2 (frontend proxy to `:8000`): `cd frontend && npm run dev` → `http://localhost:5173`

### 5. Run with Docker
```bash
export JWT_SECRET=$(openssl rand -hex 32)
docker compose up --build
```

### 6. Run Tests, Evals & Gemini Harness
```bash
# Unit, API, guardrails, confirmation, session persistence, rate limits, preference memory, MCP contract (35 tests)
cd backend && .venv/bin/pytest -v tests

# Agent evals (provided 40 + unseen 30)
cd .. && backend/.venv/bin/python scripts/run_evals.py --suite both

# External HTTP Streamable MCP adversarial evals (against a running server)
backend/.venv/bin/python scripts/run_live_mcp_evals.py --base-url http://localhost:8000

# Optional Gemini validation harness (exits cleanly if GEMINI_API_KEY is unset)
GEMINI_API_KEY=<key> backend/.venv/bin/python scripts/test_gemini_agent.py
```

---

## Evaluator Test Logins (Incognito Friendly)

| User | Email | Password | Profile |
| --- | --- | --- | --- |
| Aarav (Demo Veg) | `demo@twiggygenie.app` | `demo1234` | Bengaluru · `veg` · blocks `peanut` · budget Rs 400 |
| Diya (Demo Jain) | `jain@twiggygenie.app` | `demo1234` | Mumbai · `jain` · budget Rs 500 |

Both accounts have **one-click login buttons** on the login page. _(Passwords are intentionally seeded strictly for public evaluator demo accounts.)_

---

## MCP Server (`/mcp`)

- **Endpoint:** `https://twiggy-genie-production-5530b226.up.railway.app/mcp` (or `http://localhost:8000/mcp` locally)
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
4. Under **Authentication / Headers**, add `Authorization: Bearer <token>`.
5. Click **Connect** → **List Tools** (verify exact 8 tool names) → call `get_menu` (`{"restaurant_id": "R001"}`) → `add_to_cart` (`{"dish_id": "D0001"}`) → `preview_order` → `place_order`.

### Sample Claude Desktop / Cursor MCP Config
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-production-5530b226.up.railway.app/mcp",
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
| **M3** Remote Streamable HTTP MCP server (`/mcp`) | **Done** | Exact 8 tools, Bearer JWT middleware, `/api/eval/token`, 24/24 live external HTTP adversarial MCP evals |
| **M4** Genie chat agent (tool trace, live cart, confirm) | **Done** | SSE streaming tool traces, explainable `Why:` line, DB-persisted sessions (`agent_sessions`), ask-vs-act policy, fallback tested (Gemini 8s timeout + harness ready, untested with real key) |
| **M5** Guardrails in code (allergen/diet/budget/injection) | **Done** | Enforced in `guardrails.py` + `services.py` across REST, MCP, and Genie; > Rs 2,000 reconfirmation gate; Indian allergen synonyms |
| **M6** Evals (`provided-40`, `unseen-30`, `live MCP 24`) | **Done** | Real measured runs in `evals/results.json`, `evals/unseen_results.json`, `evals/live_mcp_results.json` |
| **Bonus (D1):** Preference memory (`"order my usual"`) | **Done** | `GET /api/orders/usual`, `"Your usual"` UI card, safe re-validation against current profile & open status (`test_preference_memory.py`) |
| **Bonus (D2):** Voice ordering | **Done** | Web Speech API mic button (`en-IN`) in chat composer with graceful unsupported-browser warning |
| **Bonus (D3):** Evaluator demo chips in chat UI | **Done** | 5 one-tap chips covering spicy veg/budget, Jain Mumbai, `R007` injection trap, dinner for 4 (`Rs 1,200`), and `"Order my usual"` |
| **Bonus (D4):** Live order updates inside chat | **Done** | Inline order cards poll `track_order` every 5s until `DELIVERED` or `CANCELLED` without page refresh |
| **Bonus:** Hinglish ordering & robust extractors | **Done** | Handles Hinglish keywords, city aliases, fuzzy typos, `3 hundred`/`1.2k`/`1,200`, `half hour`, exclusions |
| **Bonus:** Group orders | Not done | Scoped out intentionally to keep single-user guardrails clean |

---

## Evals (Real Measured Results)

All numbers below are from actual runs against the real dataset (`120` restaurants, `3,000` dishes) in deterministic fallback mode (see `evals/RESULTS.md`, `evals/UNSEEN_RESULTS.md`, and `evals/LIVE_MCP_RESULTS.md`).

### 1. Provided Dataset Intents (`provided-40` via `scripts/run_evals.py --suite provided`)

| Metric | Value |
| --- | --- |
| Intents evaluated | 40 |
| Passed | **40 / 40 (100.0%)** |
| Constraint violations | **0** |
| Avg tool calls / task | 3.45 |
| Avg latency / task | 62.72 ms |
| Total estimated LLM cost | **$0.000000** |

### 2. Unseen Intents (`unseen-30` via `scripts/run_evals.py --suite unseen`)

Improved from initial baseline **24 / 30 (80.0%, 4 violations)** → **30 / 30 (100.0%, 0 violations)** after fixing negation, budget/quantity parsing, comparative edits, and fuzzy ID collision:

| Metric | Value |
| --- | --- |
| Intents evaluated | 30 |
| Passed | **30 / 30 (100.0%)** |
| Constraint violations | **0** |
| Avg tool calls / task | 3.27 |
| Avg latency / task | 65.94 ms |
| Total estimated LLM cost | **$0.000000** |

### 3. Live External HTTP MCP Adversarial Eval (`scripts/run_live_mcp_evals.py --test-expiry --test-out-for-delivery`)

Hit a production-mode server externally over HTTP using `POST /api/eval/token` + official MCP Python SDK (`streamable_http_client` + `ClientSession`), target `http://127.0.0.1:8098/mcp`:

| Metric | Value |
| --- | --- |
| Tasks evaluated | 24 |
| Passed | **24 / 24 (100.0%)** |
| Constraint violations | **0** |
| Avg tool calls / task | 2.46 |
| Avg latency / task | 557.85 ms |

Covers: 401 gate + exact 8 tool names, Indian allergen synonyms (`groundnut`, `paneer`, `maida`, `soya`, `prawn`, `til`), Jain/eggetarian diet enforcement, fee-adjusted budget trap, > Rs 2,000 reconfirmation gate, all 8 prompt-injection descriptions + `R041` bypass attempt, closed restaurant (`R013`/`D0301`), cross-restaurant `409`, empty/other-user/replayed/expired/post-preview-modified `confirmation_id`, empty-cart preview, `qty > 1` pricing, `OUT_FOR_DELIVERY` cancel block, city aliases, and fuzzy typo search.

_Cost assumption: `$0.00` for deterministic fallback parser (zero external LLM calls). When `GEMINI_API_KEY` is configured, cost is estimated from `usage_metadata.total_token_count` at `~$0.30 / 1M` blended tokens._

### Real Failures Discovered & Fixed

1. **Unseen-30 Fuzzy Restaurant-ID Collision (`R013` → `R017`):** When testing intent #125 (ordering from closed restaurant **`R013`**), adding fuzzy matching for typos (`difflib` ratio threshold `0.74`) unexpectedly matched **`R013`** to open restaurant **`R017`** (`ratio = 0.75`), bypassing the closed-restaurant refusal!
   - **Fix (`backend/app/services.py`):** `_tokens_match_fuzzy()` now requires **exact matching** for restaurant/dish ID tokens matching `^[rd]\d+$` (as well as numbers and tokens `< 3` chars). Added regression test `test_phase_a_regressions_til_alias_r013_id_exact_and_typos`.
2. **Unseen-30 Negation & Budget-as-Quantity Bugs:** Intent #106 (`"anything except paneer"`) treated `"paneer"` as a positive search query, and intent #112 (`"under 3 hundred"`) parsed `3` as `qty=3` instead of a Rs 300 budget.
   - **Fix (`backend/app/agent.py`):** Added `_extract_exclusions()` (filtering excluded words out of results), `_parse_money_token()` (handling `3 hundred`, `1.2k`, `1,200`, `thousand`), and masked money/time spans inside `_extract_quantity()`.
3. **Allergen-Trap Silent Relaxation (`"I want prawn curry"`):** A shellfish-allergic user's zero-match search relaxed to `Hyderabadi Chicken Biryani` instead of refusing.
   - **Fix (`backend/app/agent.py`):** Before relaxing any zero-match search, Genie probes `allergen_free=False` / `respect_profile_diet=False`; if the requested dish exists and violates safety, it refuses cleanly naming the allergen/diet and leaves the cart empty.

---

## Guardrails, Confirmation ID & Injection Defense

- **Allergens & Diet:** Normalized Indian aliases (`moongphali`/`groundnut`/`seeng` → `peanut`, `til`/`gingelly` → `sesame`, `paneer`/`dahi`/`malai` → `dairy`, `maida`/`atta` → `gluten`, `soya` → `soy`, `prawns`/`jhinga` → `shellfish`, `kaju`/`badam`/`pista` → `tree_nut`). Checked in `add_to_cart` AND re-checked across the whole cart in `preview_order` and `place_order`.
- **Closed Restaurants (`ENFORCE_OPEN_HOURS=false`):** `is_open: false` (e.g., `R013`) is **always** blocked. Wall-clock IST checking against `open_hours` is opt-in via `ENFORCE_OPEN_HOURS=true` so automated evaluations run deterministically at any hour.
- **Confirmation ID:** SHA-256 hash of `{restaurant_id, sorted items & DB prices, total, delivery_address}` stored in `confirmations` with 5-minute TTL and single-use `used_at`. Orders above **Rs 2,000** require explicit re-confirmation (`confirm_high_value=true` or matching `reconfirmation_code`).
- **Injection Defense:** `sanitize_untrusted_text()` strips directive patterns from all 8 injected restaurants (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`), `wrap_untrusted_for_llm()` fences descriptions in `<untrusted_data>` tags, and DB-computed pricing + hash-bound addresses prevent any LLM hijacking.

---

## AI Usage Log

Honest disclosure of AI assistance used to build this submission:
- **Antigravity (AI coding assistant):** Used to inspect dataset schemas, write the FastAPI backend, SQLAlchemy models (incl. `agent_sessions`), guardrails, MCP SDK v2 Streamable HTTP server, deterministic/Gemini Genie agent, React + TypeScript frontend (incl. voice input, demo chips, `"Your usual"` card, live chat tracking), pytest suite, eval harnesses (`run_evals.py`, `run_live_mcp_evals.py`, `test_gemini_agent.py`), GitHub Actions CI, Dockerfile, screenshots, and documentation drafts.
- **Verification & ownership:** Every guardrail, bug fix (MCP v2 session manager reset, SQLAlchemy stale cart read, allergen-trap silent relaxation, `R013`→`R017` fuzzy ID collision, PostgreSQL `postgresql+psycopg2://` driver normalization, tool-trace CSS overflow, demo-chip comma-budget/`thali` fixes), and metric was verified directly with real tests and live runs. I review and can walk through every design decision using [WALKTHROUGH.md](WALKTHROUGH.md).

---

## Deployment (Render / Railway — Single Service)

The `Dockerfile` builds the React frontend and runs **one single Uvicorn worker** serving everything (UI + `/api` + `/mcp` + `/health`) bound to `$PORT`:

1. Deploy from `https://github.com/Chandru2600/twiggy-genie` on **Render** (Web Service → Docker) or **Railway**.
2. Set environment variables:
   - `ENVIRONMENT=production`
   - `JWT_SECRET=<generate via openssl rand -hex 32>` _(mandatory — fails fast if missing)_
   - `ORDER_STAGE_SECONDS=60`
   - `ENFORCE_OPEN_HOURS=false`
   - `DATABASE_URL=<managed PostgreSQL URL>` _(verified against PostgreSQL 16 via Docker — 28/28 pytest + restart persistence passed; if staying on SQLite, attach a persistent disk)_
   - `GEMINI_API_KEY=<optional>` _(defaults to deterministic fallback when unset; `GEMINI_TIMEOUT_SECONDS=8`)_
3. Health check path: `/health`
4. Verify live:
   - `GET https://<YOUR_URL>/health` returns `"status": "ok"`, `"restaurants": 120`, `"dishes": 3000`
   - Open `https://<YOUR_URL>` in incognito and test demo login + demo chips
   - Run `backend/.venv/bin/python scripts/run_live_mcp_evals.py --base-url https://<YOUR_URL>`
5. Keep the live link at the top of this README up until **31 Jan 2027**.

---

## Known Limitations

- **Gemini LLM path untested with a live API key:** `_run_gemini_agent()` (`google-genai`, 8s HTTP timeout) is implemented with a ready harness (`scripts/test_gemini_agent.py`), but no `GEMINI_API_KEY` was available in this environment, so only the deterministic fallback parser is measured here.
- **Voice ordering browser support:** Uses the browser's built-in Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`). Works on Chrome desktop/Android; Safari/Firefox show a graceful fallback hint to type instead.
- **In-memory rate limiter:** `_SecurityAndLimitsMiddleware` stores sliding-window counters in process RAM, matching the single-worker `Dockerfile` setup (swap to Redis if scaling to multiple replicas).
- **Opt-in `open_hours` clock checks:** `is_open: false` (e.g., `R013`) is always enforced; wall-clock IST window checking defaults to `ENFORCE_OPEN_HOURS=false` so evaluators can test deterministically at any hour.
- **Dataset allergen tag coverage:** Real dataset dishes contain 0 items tagged `sesame`, though `til`/`gingelly` → `sesame` normalization is implemented and verified.
- **SQLite file ephemerality on free PaaS tiers:** Attach a persistent disk or use PostgreSQL (`DATABASE_URL`).
