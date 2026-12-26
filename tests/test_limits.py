from app.genie import limits
from test_mcp import call
from test_rules import auth, c, pick  # noqa: F401

def test_reads_stated_limits():
    got = limits(["spicy under ₹300 in 30 minutes, no peanuts, I am vegetarian"])
    assert got == {"avoid_allergens": ["peanut"], "diet": "veg", "max_total": 300}
    assert limits(["I am allergic to soy and eggs"])["avoid_allergens"] == ["egg", "soy"]
    assert limits(["egg fried rice, non veg, under 30 minutes"]) == {"avoid_allergens": [], "diet": None, "max_total": None}

def test_server_enforces_stated_limits(c):
    h, d = auth(c), pick(lambda d: "dairy" in d.allergens)
    for extra, code in (({"avoid_allergens": ["milk"]}, "allergen"), ({"max_total": d.price - 1}, "over_limit")):
        out = call(c, h, "add_to_cart", {"dish_id": d.id} | extra)
        assert out["isError"] and code in out["content"][0]["text"]

def test_search_by_restaurant_name(c):
    h = auth(c)
    name = call(c, h, "search_restaurants")["structuredContent"]["result"][0]["name"]
    found = call(c, h, "search_restaurants", {"query": name})["structuredContent"]["result"]
    assert name in [r["name"] for r in found]
