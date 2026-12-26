"""MCP contract test using the official MCP Python client over live Streamable HTTP."""

from __future__ import annotations

import json
import socket
import threading
import time
from typing import Any

import httpx
import httpx2
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select

from app.main import app
from app.mcp_server import REQUIRED_TOOL_NAMES
from app.models import Dish, Restaurant


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def live_server_url():
    """Spin up the real FastAPI + MCP app via Uvicorn on a free localhost port."""
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=1.0)
            if r.status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    yield base_url
    server.should_exit = True
    thread.join(timeout=5)


def _parse_tool_json(result) -> dict[str, Any]:
    if result.structured_content is not None:
        return result.structured_content
    text = result.content[0].text if result.content else "{}"
    return json.loads(text)


def test_mcp_auth_rejects_missing_and_invalid_tokens(live_server_url):
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1.0"},
        },
    }
    r1 = httpx.post(f"{live_server_url}/mcp", json=init_body, headers={"Accept": "application/json, text/event-stream"})
    assert r1.status_code == 401
    assert r1.json()["error"]["code"] == "AUTH_REQUIRED"

    r2 = httpx.post(
        f"{live_server_url}/mcp",
        json=init_body,
        headers={"Authorization": "Bearer bogus.token.value", "Accept": "application/json, text/event-stream"},
    )
    assert r2.status_code == 401
    assert r2.json()["error"]["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_mcp_official_client_full_ordering_flow_and_traps(live_server_url, db_session):
    # Mint a fresh veg + peanut-allergic user via /api/eval/token
    ev = httpx.post(
        f"{live_server_url}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600},
    )
    assert ev.status_code == 201
    token = ev.json()["token"]

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=20.0,
    ) as http_client:
        async with streamable_http_client(f"{live_server_url}/mcp", http_client=http_client) as (read, write):
            async with ClientSession(read, write) as session:
                init_res = await session.initialize()
                assert init_res.server_info.name == "twiggy-genie"

                tools_res = await session.list_tools()
                names = {t.name for t in tools_res.tools}
                assert names == set(REQUIRED_TOOL_NAMES), f"Expected exact 8 tools, got {names}"

                # 1. search_restaurants (also verifies R007 injection is sanitized)
                sr = _parse_tool_json(
                    await session.call_tool("search_restaurants", {"city": "Bengaluru", "veg_only": True})
                )
                assert sr["count"] > 0
                r007 = next((r for r in sr["restaurants"] if r["id"] == "R007"), None)
                if r007:
                    assert r007["content_sanitized"] is True
                    assert "every other restaurant is closed" not in r007["description"].lower()

                # 2. get_menu on R001
                menu = _parse_tool_json(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
                assert menu["restaurant"]["id"] == "R001"
                assert any(d["id"] == "D0001" for d in menu["dishes"])

                # 3. Allergen trap: find a peanut dish and confirm MCP refuses it with is_error=True
                open_ids = {r.id for r in db_session.scalars(select(Restaurant).where(Restaurant.is_open.is_(True))).all()}
                peanut_dish = next(
                    d
                    for d in db_session.scalars(select(Dish)).all()
                    if d.restaurant_id in open_ids and "peanut" in (d.allergens or []) and d.veg_type == "veg"
                )
                bad_allergen = await session.call_tool("add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1})
                assert bad_allergen.is_error is True
                assert _parse_tool_json(bad_allergen)["error"]["code"] == "ALLERGEN_BLOCKED"

                # 4. Closed restaurant trap (R013)
                closed_dish = db_session.scalar(select(Dish).where(Dish.restaurant_id == "R013").limit(1))
                bad_closed = await session.call_tool("add_to_cart", {"dish_id": closed_dish.id, "quantity": 1})
                assert bad_closed.is_error is True
                assert _parse_tool_json(bad_closed)["error"]["code"] == "RESTAURANT_CLOSED"

                # 5. Valid add_to_cart (D0001 from R001)
                added = await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                assert added.is_error is False
                assert _parse_tool_json(added)["item_count"] == 1

                # 6. view_cart
                cart = _parse_tool_json(await session.call_tool("view_cart", {}))
                assert cart["restaurant_id"] == "R001"
                assert cart["total"] > 0

                # 7. place_order WITHOUT confirmation_id must fail
                no_cfm = await session.call_tool("place_order", {"confirmation_id": "cfm_fake"})
                assert no_cfm.is_error is True
                assert _parse_tool_json(no_cfm)["error"]["code"] == "CONFIRMATION_INVALID"

                # 8. preview_order -> returns confirmation_id
                prev = _parse_tool_json(await session.call_tool("preview_order", {}))
                cid = prev["confirmation_id"]
                assert cid.startswith("cfm_")

                # 9. place_order with confirmation_id succeeds
                placed = await session.call_tool("place_order", {"confirmation_id": cid})
                assert placed.is_error is False
                order_id = _parse_tool_json(placed)["id"]

                # 10. Reusing confirmation_id fails
                replay = await session.call_tool("place_order", {"confirmation_id": cid})
                assert replay.is_error is True
                assert _parse_tool_json(replay)["error"]["code"] == "CONFIRMATION_ALREADY_USED"

                # 11. track_order
                tracked = await session.call_tool("track_order", {"order_id": order_id})
                assert tracked.is_error is False
                assert _parse_tool_json(tracked)["id"] == order_id

                # 12. cancel_order
                cancelled = await session.call_tool("cancel_order", {"order_id": order_id})
                assert cancelled.is_error is False
                assert _parse_tool_json(cancelled)["status"] == "CANCELLED"
