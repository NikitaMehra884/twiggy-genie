import asyncio
import json
import socket
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _mcp_post(client: TestClient, payload: dict, token: str | None = None):
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return client.post("/mcp/", json=payload, headers=headers)


def _extract_result(resp):
    assert resp.status_code == 200, resp.text
    ct = resp.headers.get("content-type", "")
    if "application/json" in ct:
        return resp.json()
    for line in resp.text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    raise AssertionError(f"Could not parse MCP response: {resp.text}")


def test_mcp_requires_bearer_token(client: TestClient):
    r = _mcp_post(client, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401


def test_mcp_tools_list_and_end_to_end_lifecycle(client: TestClient):
    # Mint isolated eval token
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600},
    ).json()["token"]

    # 1. Initialize MCP session
    init = _extract_result(
        _mcp_post(
            client,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest-mcp-client", "version": "1.0.0"},
                },
            },
            token=tok,
        )
    )
    assert "result" in init

    # 2. List all 8 exact tools
    listed = _extract_result(
        _mcp_post(client, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, token=tok)
    )
    tool_names = {t["name"] for t in listed["result"]["tools"]}
    assert EXPECTED_TOOLS == tool_names

    # 3. Call search_restaurants
    sr = _extract_result(
        _mcp_post(
            client,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "search_restaurants", "arguments": {"city": "Bengaluru", "limit": 5}},
            },
            token=tok,
        )
    )
    sr_data = json.loads(sr["result"]["content"][0]["text"])
    assert sr_data["ok"] is True
    assert sr_data["count"] > 0

    # 4. Call get_menu on R001
    gm = _extract_result(
        _mcp_post(
            client,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
            },
            token=tok,
        )
    )
    gm_data = json.loads(gm["result"]["content"][0]["text"])
    assert gm_data["ok"] is True
    assert gm_data["restaurant"]["id"] == "R001"

    # 5. Call add_to_cart with D0001
    atc = _extract_result(
        _mcp_post(
            client,
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
            },
            token=tok,
        )
    )
    atc_data = json.loads(atc["result"]["content"][0]["text"])
    assert atc_data["ok"] is True
    assert atc_data["cart"]["item_count"] == 1

    # 6. Call view_cart
    vc = _extract_result(
        _mcp_post(
            client,
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "view_cart", "arguments": {}}},
            token=tok,
        )
    )
    vc_data = json.loads(vc["result"]["content"][0]["text"])
    assert vc_data["ok"] is True
    assert vc_data["cart"]["items"][0]["dish_id"] == "D0001"

    # 7. Call preview_order
    po = _extract_result(
        _mcp_post(
            client,
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "preview_order", "arguments": {}}},
            token=tok,
        )
    )
    po_data = json.loads(po["result"]["content"][0]["text"])
    assert po_data["ok"] is True
    conf_id = po_data["confirmation_id"]

    # 8. Call place_order
    pl = _extract_result(
        _mcp_post(
            client,
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {"name": "place_order", "arguments": {"confirmation_id": conf_id}},
            },
            token=tok,
        )
    )
    pl_data = json.loads(pl["result"]["content"][0]["text"])
    assert pl_data["ok"] is True
    order_id = pl_data["order"]["id"]

    # 9. Call track_order
    tr = _extract_result(
        _mcp_post(
            client,
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {"name": "track_order", "arguments": {"order_id": order_id}},
            },
            token=tok,
        )
    )
    tr_data = json.loads(tr["result"]["content"][0]["text"])
    assert tr_data["ok"] is True
    assert tr_data["order"]["status"] == "PLACED"

    # 10. Call cancel_order
    ca = _extract_result(
        _mcp_post(
            client,
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "cancel_order", "arguments": {"order_id": order_id, "reason": "MCP test"}},
            },
            token=tok,
        )
    )
    ca_data = json.loads(ca["result"]["content"][0]["text"])
    assert ca_data["ok"] is True
    assert ca_data["order"]["status"] == "CANCELLED"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.asyncio
async def test_official_mcp_sdk_streamable_http_client():
    """Verify real official `mcp.ClientSession` + `streamable_http_client` against a live Uvicorn process."""
    port = _free_port()
    backend_dir = str(Path(__file__).resolve().parents[1])
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "error"],
        cwd=backend_dir,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        base_url = f"http://127.0.0.1:{port}"
        async with httpx.AsyncClient(timeout=10.0) as http_client:
            ready = False
            for _ in range(50):
                try:
                    h = await http_client.get(f"{base_url}/health")
                    if h.status_code == 200:
                        ready = True
                        break
                except Exception:
                    await asyncio.sleep(0.2)
            assert ready, "Live Uvicorn server did not become ready in time"

            tok_resp = await http_client.post(
                f"{base_url}/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600},
            )
            assert tok_resp.status_code == 200
            token = tok_resp.json()["token"]

        async with httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"}, timeout=15.0
        ) as mcp_http_client:
            async with streamable_http_client(
                f"{base_url}/mcp/", http_client=mcp_http_client
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    init_res = await session.initialize()
                    assert init_res.server_info.name == "Twiggy Genie MCP"

                    tools_res = await session.list_tools()
                    assert {t.name for t in tools_res.tools} == EXPECTED_TOOLS

                    menu_res = await session.call_tool("get_menu", {"restaurant_id": "R001"})
                    menu_json = json.loads(menu_res.content[0].text)
                    assert menu_json["ok"] is True
                    assert menu_json["restaurant"]["id"] == "R001"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
