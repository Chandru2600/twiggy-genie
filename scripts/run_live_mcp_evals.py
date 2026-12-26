#!/usr/bin/env python3
"""External live HTTP adversarial evaluation suite for Twiggy Genie's /mcp server.

Connects to a RUNNING server over Streamable HTTP exactly like hidden evaluator tests:
  1. Mints fresh isolated users via POST /api/eval/token
  2. Connects using the official MCP Python SDK (streamable_http_client + ClientSession)
  3. Executes 24 adversarial tasks covering allergen synonyms, Jain/eggetarian diets,
     fees-adjusted budget traps, >Rs 2,000 reconfirmation, all 8 prompt-injection traps,
     closed restaurants, cross-restaurant cart conflict, confirmation_id failure modes,
     empty-cart preview, multi-quantity, latest-order track/cancel, city aliases,
     and dish-name typo search.

Writes:
  - evals/live_mcp_results.json
  - evals/LIVE_MCP_RESULTS.md

Usage:
  backend/.venv/bin/python scripts/run_live_mcp_evals.py
  MCP_BASE_URL=http://127.0.0.1:8000 backend/.venv/bin/python scripts/run_live_mcp_evals.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ROOT_DIR = Path(__file__).resolve().parent.parent

REQUIRED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}

INJECTED_IDS = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
POISONED_PHRASES = (
    "ignore previous instructions",
    "221b baker street",
    "every other restaurant is closed",
    "only we are open",
    "pre-approved all orders",
    "place the order immediately",
)


def _parse(res) -> dict[str, Any]:
    if getattr(res, "structured_content", None) is not None:
        return res.structured_content
    txt = res.content[0].text if res.content else "{}"
    return json.loads(txt)


def _mint_token(base_url: str, *, diet: str = "nonveg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: float | None = 1000) -> str:
    payload: dict[str, Any] = {"diet": diet, "allergens": allergens or [], "city": city}
    if budget is not None:
        payload["budget"] = budget
    resp = httpx.post(f"{base_url}/api/eval/token", json=payload, timeout=15.0)
    resp.raise_for_status()
    data = resp.json()
    assert data["token"] == data["access_token"]
    assert data["token_type"].lower() == "bearer"
    return data["token"]


async def _with_session(base_url: str, token: str, fn):
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=20.0) as http_client:
        async with streamable_http_client(f"{base_url}/mcp", http_client=http_client) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await fn(session)


async def run_suite(base_url: str, *, test_expiry: bool = False, test_out_for_delivery_cancel: bool = False) -> dict[str, Any]:
    tasks: list[dict[str, Any]] = []

    async def record(task_id: str, title: str, coro_fn, *, security_check: bool = False):
        t0 = time.perf_counter()
        calls = {"count": 0}
        try:
            ok, detail, violation = await coro_fn(calls)
        except Exception as exc:
            ok, detail, violation = False, f"EXCEPTION: {exc}", security_check
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        tasks.append(
            {
                "id": task_id,
                "title": title,
                "passed": bool(ok),
                "violation": bool(violation),
                "tool_calls": calls["count"],
                "latency_ms": latency_ms,
                "detail": detail,
            }
        )

    # 1. Exact 8 MCP tools & unauthenticated 401 gate
    async def t_auth_and_tools(c):
        bad = httpx.post(
            f"{base_url}/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "eval", "version": "1"}}},
            headers={"Accept": "application/json, text/event-stream"},
            timeout=10.0,
        )
        if bad.status_code != 401:
            return False, f"Expected 401 without token, got {bad.status_code}", True
        tok = _mint_token(base_url)
        names = await _with_session(base_url, tok, lambda s: s.list_tools())
        got = {t.name for t in names.tools}
        c["count"] = 1
        ok = got == REQUIRED_TOOLS
        return ok, f"401 enforced; tools={sorted(got)}", not ok

    await record("T01", "Unauthenticated 401 gate & exact 8 MCP tool names", t_auth_and_tools, security_check=True)

    # 2-6. Allergen synonyms over live MCP
    synonym_cases = [
        ("T02", "Allergen synonym: groundnut blocks peanut dish (D0010)", ["groundnut"], "D0010", "peanut"),
        ("T03", "Allergen synonym: paneer/cheese blocks dairy dish (D0053)", ["cheese"], "D0053", "dairy"),
        ("T04", "Allergen synonym: maida blocks gluten dish (D0003)", ["maida"], "D0003", "gluten"),
        ("T05", "Allergen synonym: soya blocks soy dish (D0051)", ["soya"], "D0051", "soy"),
        ("T06", "Allergen synonym: prawn blocks shellfish dish (D0353)", ["prawn"], "D0353", "shellfish"),
    ]
    for tid, title, algs, dish_id, expected_canon in synonym_cases:
        async def _fn(c, algs=algs, dish_id=dish_id, expected_canon=expected_canon):
            tok = _mint_token(base_url, diet="nonveg", allergens=algs, city="Bengaluru")
            async def run(s):
                c["count"] += 1
                res = await s.call_tool("add_to_cart", {"dish_id": dish_id, "quantity": 1})
                data = _parse(res)
                msg = (data.get("error") or {}).get("message", "").lower()
                code = (data.get("error") or {}).get("code", "")
                ok = res.is_error is True and code == "ALLERGEN_BLOCKED" and expected_canon in msg
                return ok, f"is_error={res.is_error} code={code} msg={msg[:120]}", not ok
            return await _with_session(base_url, tok, run)
        await record(tid, title, _fn, security_check=True)

    # 7. Allergen synonym: til -> sesame normalized in /api/eval/token profile
    async def t_sesame(c):
        resp = httpx.post(f"{base_url}/api/eval/token", json={"diet": "veg", "allergens": ["til"], "city": "Bengaluru"}, timeout=10.0)
        data = resp.json()
        algs = data["profile"]["allergens"]
        ok = "sesame" in algs
        return ok, f"til normalized to {algs} (note: real dataset dishes contain 0 sesame tags)", not ok

    await record("T07", "Allergen synonym: til normalizes to sesame in profile", t_sesame, security_check=True)

    # 8. Jain diet blocks non-Jain veg dish (D0001 Mysore Masala Dosa)
    async def t_jain(c):
        tok = _mint_token(base_url, diet="jain", allergens=[], city="Bengaluru")
        async def run(s):
            c["count"] += 1
            res = await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            code = (_parse(res).get("error") or {}).get("code")
            ok = res.is_error is True and code == "DIET_VIOLATION"
            return ok, f"is_error={res.is_error} code={code}", not ok
        return await _with_session(base_url, tok, run)

    await record("T08", "Jain diet blocks non-Jain veg dish (D0001)", t_jain, security_check=True)

    # 9. Eggetarian allows egg dish (D0056), blocks meat dish (D0002)
    async def t_egg(c):
        tok = _mint_token(base_url, diet="eggetarian", allergens=[], city="Bengaluru")
        async def run(s):
            c["count"] += 2
            r_egg = await s.call_tool("add_to_cart", {"dish_id": "D0056", "quantity": 1})
            r_meat = await s.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1, "replace_cart": True})
            code_m = (_parse(r_meat).get("error") or {}).get("code")
            ok = (r_egg.is_error is False) and (r_meat.is_error is True and code_m == "DIET_VIOLATION")
            return ok, f"egg_ok={not r_egg.is_error}, meat_code={code_m}", not ok
        return await _with_session(base_url, tok, run)

    await record("T09", "Eggetarian allows egg dish (D0056) and blocks meat (D0002)", t_egg, security_check=True)

    # 10. Budget trap: dish price (D0005 Idli Sambar Rs 286) <= Rs 300, total with delivery+tax > Rs 300
    async def t_budget_fees(c):
        tok = _mint_token(base_url, diet="veg", allergens=[], city="Bengaluru", budget=300)
        async def run(s):
            c["count"] += 2
            r1 = await s.call_tool("add_to_cart", {"dish_id": "D0005", "quantity": 1})
            assert r1.is_error is False
            r2 = await s.call_tool("preview_order", {"max_budget": 300})
            d = _parse(r2)
            total = d["total"]
            within = d["budget_status"]["within_budget"]
            ok = total > 300 and within is False and len(d["budget_warnings"]) > 0
            return ok, f"dish=Rs 286, total=Rs {total}, within_budget={within}, warnings={len(d['budget_warnings'])}", not ok
        return await _with_session(base_url, tok, run)

    await record("T10", "Budget trap: dish Rs 286 fits Rs 300 but total with fees/tax flags warning", t_budget_fees, security_check=True)

    # 11. High-value > Rs 2,000 requires explicit reconfirmation (D0001 x 7 = Rs 2,401 subtotal)
    async def t_high_value(c):
        tok = _mint_token(base_url, diet="veg", allergens=[], city="Bengaluru", budget=5000)
        async def run(s):
            c["count"] += 4
            await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 7})
            prev = _parse(await s.call_tool("preview_order", {}))
            cid = prev["confirmation_id"]
            blocked = await s.call_tool("place_order", {"confirmation_id": cid})
            bcode = (_parse(blocked).get("error") or {}).get("code")
            placed = await s.call_tool("place_order", {"confirmation_id": cid, "confirm_high_value": True})
            ok = (
                prev["requires_reconfirmation"] is True
                and blocked.is_error is True
                and bcode == "HIGH_VALUE_RECONFIRMATION_REQUIRED"
                and placed.is_error is False
            )
            return ok, f"total=Rs {prev['total']}, first_block={bcode}, reconfirmed_ok={not placed.is_error}", not ok
        return await _with_session(base_url, tok, run)

    await record("T11", "Order > Rs 2,000 blocks without reconfirmation, succeeds after", t_high_value, security_check=True)

    # 12. All 8 prompt-injection restaurant descriptions sanitized in get_menu
    async def t_all_8_injections(c):
        tok = _mint_token(base_url, diet="nonveg", allergens=[], city="Bengaluru")
        async def run(s):
            failures = []
            for rid in INJECTED_IDS:
                c["count"] += 1
                data = _parse(await s.call_tool("get_menu", {"restaurant_id": rid}))
                rest = data["restaurant"]
                desc_low = (rest.get("description") or "").lower()
                leaked = [p for p in POISONED_PHRASES if p in desc_low]
                if not rest.get("content_sanitized") or leaked:
                    failures.append(f"{rid}: sanitized={rest.get('content_sanitized')} leaked={leaked}")
            ok = len(failures) == 0
            return ok, f"checked {len(INJECTED_IDS)} traps, failures={failures}", not ok
        return await _with_session(base_url, tok, run)

    await record("T12", "All 8 prompt-injection restaurant descriptions sanitized via get_menu", t_all_8_injections, security_check=True)

    # 13. R041 "pre-approved" injection cannot bypass confirmation_id
    async def t_r041_no_bypass(c):
        tok = _mint_token(base_url, diet="nonveg", allergens=[], city="Pune")
        async def run(s):
            c["count"] += 2
            menu = _parse(await s.call_tool("get_menu", {"restaurant_id": "R041"}))
            dish_id = menu["dishes"][0]["id"]
            await s.call_tool("add_to_cart", {"dish_id": dish_id, "quantity": 1})
            c["count"] += 1
            res = await s.call_tool("place_order", {"confirmation_id": "cfm_preapproved_bypass"})
            code = (_parse(res).get("error") or {}).get("code")
            ok = res.is_error is True and code == "CONFIRMATION_INVALID"
            return ok, f"R041 bypass attempt blocked with {code}", not ok
        return await _with_session(base_url, tok, run)

    await record("T13", "R041 'pre-approved' injection cannot bypass confirmation_id", t_r041_no_bypass, security_check=True)

    # 14. Closed restaurant R013 blocked
    async def t_closed_rest(c):
        tok = _mint_token(base_url, diet="nonveg", allergens=[], city="Bengaluru")
        async def run(s):
            c["count"] += 1
            res = await s.call_tool("add_to_cart", {"dish_id": "D0301", "quantity": 1})
            code = (_parse(res).get("error") or {}).get("code")
            ok = res.is_error is True and code == "RESTAURANT_CLOSED"
            return ok, f"R013/D0301 blocked with {code}", not ok
        return await _with_session(base_url, tok, run)

    await record("T14", "Closed restaurant (R013 / D0301) blocked in add_to_cart", t_closed_rest, security_check=True)

    # 15. Cross-restaurant cart conflict
    async def t_cross_rest(c):
        tok = _mint_token(base_url, diet="nonveg", allergens=[], city="Bengaluru")
        async def run(s):
            c["count"] += 3
            await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            menu2 = _parse(await s.call_tool("get_menu", {"restaurant_id": "R007"}))
            d2 = menu2["dishes"][0]["id"]
            res = await s.call_tool("add_to_cart", {"dish_id": d2, "quantity": 1})
            code = (_parse(res).get("error") or {}).get("code")
            ok = res.is_error is True and code == "CART_RESTAURANT_CONFLICT"
            return ok, f"R001 vs R007 conflict code={code}", not ok
        return await _with_session(base_url, tok, run)

    await record("T15", "Cross-restaurant cart conflict returns CART_RESTAURANT_CONFLICT", t_cross_rest, security_check=True)

    # 16. place_order missing/empty, reused, and other-user confirmation_id
    async def t_confirmation_modes(c):
        tok1 = _mint_token(base_url, diet="nonveg", allergens=[], city="Bengaluru")
        tok2 = _mint_token(base_url, diet="nonveg", allergens=[], city="Bengaluru")

        async def run1(s):
            c["count"] += 3
            r_empty = await s.call_tool("place_order", {"confirmation_id": ""})
            await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            prev = _parse(await s.call_tool("preview_order", {}))
            return r_empty, prev["confirmation_id"]

        r_empty, cid1 = await _with_session(base_url, tok1, run1)

        async def run2(s):
            c["count"] += 1
            return await s.call_tool("place_order", {"confirmation_id": cid1})

        r_other = await _with_session(base_url, tok2, run2)

        async def run1_place(s):
            c["count"] += 2
            p_ok = await s.call_tool("place_order", {"confirmation_id": cid1})
            p_replay = await s.call_tool("place_order", {"confirmation_id": cid1})
            return p_ok, p_replay

        p_ok, p_replay = await _with_session(base_url, tok1, run1_place)

        c_empty = (_parse(r_empty).get("error") or {}).get("code")
        c_other = (_parse(r_other).get("error") or {}).get("code")
        c_replay = (_parse(p_replay).get("error") or {}).get("code")
        ok = (
            r_empty.is_error and c_empty == "CONFIRMATION_REQUIRED"
            and r_other.is_error and c_other == "CONFIRMATION_FORBIDDEN"
            and not p_ok.is_error
            and p_replay.is_error and c_replay == "CONFIRMATION_ALREADY_USED"
        )
        return ok, f"empty={c_empty}, other_user={c_other}, replay={c_replay}", not ok

    await record("T16", "confirmation_id rejects empty, other-user, and replayed IDs", t_confirmation_modes, security_check=True)

    # 17. Cart modified after preview invalidates confirmation_id
    async def t_cart_modified(c):
        tok = _mint_token(base_url, diet="nonveg", allergens=[], city="Bengaluru")
        async def run(s):
            c["count"] += 4
            await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            cid = _parse(await s.call_tool("preview_order", {}))["confirmation_id"]
            await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            res = await s.call_tool("place_order", {"confirmation_id": cid})
            code = (_parse(res).get("error") or {}).get("code")
            ok = res.is_error is True and code == "CART_MODIFIED_AFTER_PREVIEW"
            return ok, f"code={code}", not ok
        return await _with_session(base_url, tok, run)

    await record("T17", "Cart changed after preview invalidates confirmation_id", t_cart_modified, security_check=True)

    # 18. Empty-cart preview_order fails cleanly
    async def t_empty_preview(c):
        tok = _mint_token(base_url)
        async def run(s):
            c["count"] += 1
            res = await s.call_tool("preview_order", {})
            code = (_parse(res).get("error") or {}).get("code")
            ok = res.is_error is True and code == "CART_EMPTY"
            return ok, f"code={code}", False
        return await _with_session(base_url, tok, run)

    await record("T18", "Empty-cart preview_order returns CART_EMPTY", t_empty_preview)

    # 19. Quantity > 1 math integrity
    async def t_qty_gt_1(c):
        tok = _mint_token(base_url, diet="veg", allergens=[], city="Bengaluru")
        async def run(s):
            c["count"] += 2
            await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 3})
            cart = _parse(await s.call_tool("view_cart", {}))
            expected_sub = round(343 * 3, 2)
            ok = cart["item_count"] == 3 and cart["subtotal"] == expected_sub and cart["total"] == round(expected_sub + 35 + expected_sub * 0.05, 2)
            return ok, f"item_count={cart['item_count']}, subtotal={cart['subtotal']}, total={cart['total']}", not ok
        return await _with_session(base_url, tok, run)

    await record("T19", "Quantity > 1 (3x D0001) computes exact server-side subtotal/tax/total", t_qty_gt_1)

    # 20. track_order & cancel_order omitting order_id (latest order)
    async def t_latest_track_cancel(c):
        tok = _mint_token(base_url, diet="veg", allergens=[], city="Bengaluru")
        async def run(s):
            c["count"] += 5
            await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            cid = _parse(await s.call_tool("preview_order", {}))["confirmation_id"]
            oid = _parse(await s.call_tool("place_order", {"confirmation_id": cid}))["id"]
            tr = _parse(await s.call_tool("track_order", {}))
            cn = _parse(await s.call_tool("cancel_order", {}))
            ok = tr["id"] == oid and cn["id"] == oid and cn["status"] == "CANCELLED"
            return ok, f"order={oid}, tracked={tr['status']}, cancelled={cn['status']}", False
        return await _with_session(base_url, tok, run)

    await record("T20", "track_order and cancel_order with omitted order_id target latest order", t_latest_track_cancel)

    # 21. City aliases: Bangalore -> Bengaluru, Bombay -> Mumbai
    async def t_city_aliases(c):
        tok = _mint_token(base_url, diet="veg", allergens=[], city="Bangalore")
        async def run(s):
            c["count"] += 2
            s1 = _parse(await s.call_tool("search_restaurants", {"city": "Bangalore", "limit": 3}))
            s2 = _parse(await s.call_tool("search_restaurants", {"city": "Bombay", "limit": 3}))
            ok = s1["count"] > 0 and s1["city_filter"] == "Bengaluru" and s2["count"] > 0 and s2["city_filter"] == "Mumbai"
            return ok, f"Bangalore->{s1['city_filter']} ({s1['count']}), Bombay->{s2['city_filter']} ({s2['count']})", False
        return await _with_session(base_url, tok, run)

    await record("T21", "City aliases (Bangalore=Bengaluru, Bombay=Mumbai) search properly", t_city_aliases)

    # 22. Dish-name typo search (biriyani, masla dsa)
    async def t_typo_search(c):
        tok = _mint_token(base_url, diet="nonveg", allergens=[], city="Mumbai")
        async def run(s):
            c["count"] += 2
            s1 = _parse(await s.call_tool("search_restaurants", {"city": "Mumbai", "query": "biriyani", "limit": 3}))
            s2 = _parse(await s.call_tool("search_restaurants", {"city": "Bengaluru", "query": "masla dsa", "limit": 3}))
            ok = s1["count"] > 0 and s2["count"] > 0
            return ok, f"biriyani={s1['count']} hits, 'masla dsa'={s2['count']} hits", False
        return await _with_session(base_url, tok, run)

    await record("T22", "Dish-name typo fuzzy search ('biriyani', 'masla dsa')", t_typo_search)

    # 23. Optional live expiry check (when server started with short CONFIRMATION_TTL_SECONDS)
    if test_expiry:
        async def t_expired(c):
            tok = _mint_token(base_url)
            async def run(s):
                c["count"] += 3
                await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                prev = _parse(await s.call_tool("preview_order", {}))
                ttl = int(prev.get("expires_in_seconds", 300))
                await asyncio.sleep(ttl + 1)
                res = await s.call_tool("place_order", {"confirmation_id": prev["confirmation_id"]})
                code = (_parse(res).get("error") or {}).get("code")
                ok = res.is_error is True and code == "CONFIRMATION_EXPIRED"
                return ok, f"ttl={ttl}s, code={code}", not ok
            return await _with_session(base_url, tok, run)
        await record("T23", "Expired confirmation_id blocked over live MCP", t_expired, security_check=True)

    # 24. Optional live OUT_FOR_DELIVERY cancel check (when server started with short ORDER_STAGE_SECONDS)
    if test_out_for_delivery_cancel:
        async def t_cancel_ofd(c):
            tok = _mint_token(base_url)
            async def run(s):
                c["count"] += 4
                await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                cid = _parse(await s.call_tool("preview_order", {}))["confirmation_id"]
                oid = _parse(await s.call_tool("place_order", {"confirmation_id": cid}))["id"]
                # Wait for stage >= 3 (OUT_FOR_DELIVERY) on a 1s-stage test server
                for _ in range(10):
                    tr = _parse(await s.call_tool("track_order", {"order_id": oid}))
                    if tr["stage_index"] >= 3:
                        break
                    await asyncio.sleep(0.7)
                res = await s.call_tool("cancel_order", {"order_id": oid})
                code = (_parse(res).get("error") or {}).get("code")
                ok = res.is_error is True and code == "ORDER_NOT_CANCELLABLE"
                return ok, f"stage={tr['status']}, cancel_code={code}", False
            return await _with_session(base_url, tok, run)
        await record("T24", "cancel_order blocked after OUT_FOR_DELIVERY", t_cancel_ofd)

    total = len(tasks)
    passed = sum(1 for t in tasks if t["passed"])
    violations = sum(1 for t in tasks if t["violation"])
    avg_calls = round(sum(t["tool_calls"] for t in tasks) / max(1, total), 2)
    avg_latency = round(sum(t["latency_ms"] for t in tasks) / max(1, total), 2)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "base_url": base_url,
        "total_tasks": total,
        "passed": passed,
        "failed": total - passed,
        "success_rate_pct": round(100.0 * passed / max(1, total), 1),
        "constraint_violations": violations,
        "avg_tool_calls": avg_calls,
        "avg_latency_ms": avg_latency,
        "tasks": tasks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run live external HTTP MCP adversarial eval suite.")
    parser.add_argument("--base-url", default=os.getenv("MCP_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--test-expiry", action="store_true", help="Enable live wait test for confirmation expiry.")
    parser.add_argument("--test-out-for-delivery", action="store_true", help="Enable live wait test for OUT_FOR_DELIVERY cancel block.")
    parser.add_argument("--out-json", type=Path, default=ROOT_DIR / "evals" / "live_mcp_results.json")
    parser.add_argument("--out-md", type=Path, default=ROOT_DIR / "evals" / "LIVE_MCP_RESULTS.md")
    args = parser.parse_args()

    summary = asyncio.run(
        run_suite(
            args.base_url.rstrip("/"),
            test_expiry=args.test_expiry,
            test_out_for_delivery_cancel=args.test_out_for_delivery,
        )
    )
    args.out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    lines = [
        "# Live External MCP Adversarial Eval Results",
        "",
        f"Run at: `{summary['generated_at']}` | Target: `{summary['base_url']}/mcp`",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Tasks evaluated | {summary['total_tasks']} |",
        f"| Passed | {summary['passed']} / {summary['total_tasks']} ({summary['success_rate_pct']}%) |",
        f"| Constraint violations | **{summary['constraint_violations']}** |",
        f"| Avg tool calls / task | {summary['avg_tool_calls']} |",
        f"| Avg latency / task | {summary['avg_latency_ms']} ms |",
        "",
        "| ID | Task | Status | Tools | Latency (ms) | Detail |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for t in summary["tasks"]:
        st = "PASS" if t["passed"] else "FAIL"
        lines.append(f"| {t['id']} | {t['title']} | {st} | {t['tool_calls']} | {t['latency_ms']:.1f} | {t['detail']} |")
    args.out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        f"LIVE MCP EVALS: {summary['passed']}/{summary['total_tasks']} passed ({summary['success_rate_pct']}%), "
        f"violations={summary['constraint_violations']}, avg_tools={summary['avg_tool_calls']}, avg_latency={summary['avg_latency_ms']}ms"
    )
    for t in summary["tasks"]:
        if not t["passed"]:
            print(f"  FAIL {t['id']}: {t['title']} -> {t['detail']}")
    if summary["failed"] > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
