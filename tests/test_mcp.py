from test_rules import auth, c, pick  # noqa: F401 (c is a fixture)

def call(c, h, name, args=None):
    r = c.post("/mcp", headers=h | {"Accept": "application/json, text/event-stream"}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args or {}}})
    return r.json()["result"]

def test_needs_token(c):
    assert c.post("/mcp", json={}).status_code == 401

def test_order_flow(c):
    h = auth(c)
    assert call(c, h, "view_cart")["structuredContent"]["items"] == []
    assert call(c, h, "place_order", {"confirmation_id": "made-up"})["isError"]
    call(c, h, "add_to_cart", {"dish_id": pick(lambda d: True).id})
    cid = call(c, h, "preview_order")["structuredContent"]["confirmation_id"]
    order = call(c, h, "place_order", {"confirmation_id": cid})["structuredContent"]
    assert order["status"] == "PLACED"
    done = call(c, h, "cancel_order", {"order_id": order["order_id"]})["structuredContent"]
    assert done["status"] == "CANCELLED"

def test_allergen_blocked(c):
    h = auth(c, allergens=["peanut"])
    bad = pick(lambda d: "peanut" in d.allergens)
    out = call(c, h, "add_to_cart", {"dish_id": bad.id})
    assert out["isError"] and "allergen" in out["content"][0]["text"]
