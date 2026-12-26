import os, tempfile
from datetime import datetime
from zoneinfo import ZoneInfo
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
import pytest
from fastapi.testclient import TestClient
from app import service as svc
from app.db import Dish, Restaurant, Session
from app.main import app

NOON = datetime(2026, 12, 23, 12, tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()

@pytest.fixture
def c(monkeypatch):
    monkeypatch.setattr(svc, "now", lambda: NOON)
    with TestClient(app) as client: yield client

def auth(c, diet="nonveg", allergens=()):
    r = c.post("/api/eval/token", json={"diet": diet, "allergens": list(allergens), "city": "Pune", "budget": 500})
    return {"Authorization": f"Bearer {r.json()['token']}"}

def pick(cond):
    with Session() as s:
        ids = [r.id for r in s.query(Restaurant).filter_by(city="Pune", is_open=True, open_hours="10:00-23:00")]
        return next(d for d in s.query(Dish).filter(Dish.restaurant_id.in_(ids)) if cond(d))

def put(c, h, d, q=1): return c.put("/api/cart", headers=h, json={"dish_id": d.id, "quantity": q})

def test_allergen_and_diet_blocked(c):
    assert put(c, auth(c, allergens=["peanuts"]), pick(lambda d: "peanut" in d.allergens)).json()["error"] == "allergen"
    assert put(c, auth(c, "veg"), pick(lambda d: d.veg_type == "egg")).json()["error"] == "diet"
    assert put(c, auth(c, "jain"), pick(lambda d: d.veg_type == "veg" and not d.jain_friendly)).json()["error"] == "diet"

def test_confirmation_single_use_and_private(c):
    a, b, d = auth(c), auth(c), pick(lambda d: True)
    put(c, a, d)
    cid = c.post("/api/orders/preview", headers=a).json()["confirmation_id"]
    assert c.post(f"/api/orders/{cid}/place", headers=b).status_code == 400
    order = c.post(f"/api/orders/{cid}/place", headers=a).json()
    assert order["status"] == "PLACED"
    assert c.post(f"/api/orders/{cid}/place", headers=a).status_code == 400
    assert c.get(f"/api/orders/{order['order_id']}", headers=b).status_code == 400

def test_changed_cart_and_high_value(c):
    h, d = auth(c), pick(lambda d: d.price * 20 > 2000)
    put(c, h, d)
    old = c.post("/api/orders/preview", headers=h).json()["confirmation_id"]
    put(c, h, d, 20)
    assert c.post(f"/api/orders/{old}/place", headers=h).json()["error"] == "cart_changed"
    cid = c.post("/api/orders/preview", headers=h).json()["confirmation_id"]
    again = c.post(f"/api/orders/{cid}/place", headers=h).json()
    assert again["status"] == "NEEDS_RECONFIRMATION"
    assert c.post(f"/api/orders/{again['confirmation_id']}/place", headers=h).json()["status"] == "PLACED"

def test_closed_and_expired(c, monkeypatch):
    h, d = auth(c), pick(lambda d: True)
    put(c, h, d)
    cid = c.post("/api/orders/preview", headers=h).json()["confirmation_id"]
    monkeypatch.setattr(svc, "now", lambda: NOON + 301)
    assert c.post(f"/api/orders/{cid}/place", headers=h).json()["error"] == "bad_confirmation"
    monkeypatch.setattr(svc, "now", lambda: NOON + 12 * 3600)
    assert put(c, h, d).json()["error"] == "closed"
