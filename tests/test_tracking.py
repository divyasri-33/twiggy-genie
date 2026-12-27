from app import service as svc
from test_rules import NOON, auth, c, pick, put  # noqa: F401

def test_tracking_stream_is_private(c, monkeypatch):
    h, other = auth(c), auth(c)
    put(c, h, pick(lambda d: True))
    cid = c.post("/api/orders/preview", headers=h).json()["confirmation_id"]
    oid = c.post(f"/api/orders/{cid}/place", headers=h).json()["order_id"]
    monkeypatch.setattr(svc, "now", lambda: NOON + 600)
    assert c.get(f"/api/orders/{oid}/stream", headers=other).status_code == 400
    assert "DELIVERED" in c.get(f"/api/orders/{oid}/stream", headers=h).text
