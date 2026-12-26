"""All business rules. REST and MCP must both call this, never the tables directly."""
import hashlib, json, math, os, secrets, time
from datetime import datetime
from zoneinfo import ZoneInfo
from sqlalchemy import func, update
from .db import Cart, Confirmation, Dish, Order, Restaurant, User

LIMIT, TTL = 2000, 300
STEP = int(os.getenv("STATUS_STEP_SECONDS", "60"))
STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
DIETS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}
ALIASES = {"peanuts": "peanut", "milk": "dairy", "lactose": "dairy", "wheat": "gluten",
           "eggs": "egg", "soya": "soy", "nuts": "tree_nut"}

class Rejected(Exception):
    def __init__(self, code, message):
        super().__init__(message); self.code = code

def _offset():
    """EVAL_TIME=12:30 starts the clock at that IST time, so evals don't depend on opening hours."""
    if not (at := os.getenv("EVAL_TIME")): return 0
    real = datetime.now(ZoneInfo("Asia/Kolkata"))
    hour, minute = map(int, at.split(":"))
    return (real.replace(hour=hour, minute=minute) - real).total_seconds()

OFFSET = _offset()

def now(): return time.time() + OFFSET
def digest(t): return hashlib.sha256(t.encode()).hexdigest()

def allergen(a):
    a = a.strip().lower().replace(" ", "_")
    return ALIASES.get(a, a)

def create_user(s, diet, allergens, city, budget, email=None, password=None, address="", lat=None, lng=None):
    if diet not in DIETS: raise Rejected("bad_diet", f"diet must be one of {list(DIETS)}")
    known = {a for (row,) in s.query(Dish.allergens) for a in row}
    allergens = [allergen(a) for a in allergens]
    if unknown := set(allergens) - known:
        raise Rejected("unknown_allergen", f"Unknown {sorted(unknown)}; known: {sorted(known)}")
    centre = s.query(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).filter_by(city=city).one()
    if centre[0] is None: raise Rejected("bad_city", "We don't deliver in that city")
    token = secrets.token_urlsafe(32)
    s.add(User(email=email, password=password, token_hash=digest(token), diet=diet, allergens=allergens,
               city=city, budget=budget, address=address or f"Central {city}",
               lat=centre[0] if lat is None else lat, lng=centre[1] if lng is None else lng))
    return token

def is_open(r):
    start, end = r.open_hours.split("-")
    t = datetime.fromtimestamp(now(), ZoneInfo("Asia/Kolkata")).strftime("%H:%M")
    inside = start <= t < end if start < end else (t >= start or t < end)
    return r.is_open and inside

def travel_minutes(u, r):
    p1, p2 = math.radians(u.lat), math.radians(r.lat)
    h = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(r.lng-u.lng)/2)**2
    return math.ceil(12742 * math.asin(math.sqrt(h)) * 3)  # 20 km/h

def unsafe(u, d):
    if hit := set(u.allergens) & {allergen(a) for a in d.allergens}:
        return "allergen", f"{d.name} contains {', '.join(sorted(hit))}"
    if d.veg_type not in DIETS[u.diet] or (u.diet == "jain" and not d.jain_friendly):
        return "diet", f"{d.name} does not fit a {u.diet} diet"

def search(s, u, cuisine=None, veg=None, max_price=None, min_rating=None, max_eta=None,
           min_spice=None, query=None, limit=10):
    out = []
    for r in s.query(Restaurant).filter_by(city=u.city):
        if not is_open(r) or (cuisine and r.cuisine.lower() != cuisine.lower()): continue
        if min_rating and r.rating < min_rating: continue
        travel, dishes = travel_minutes(u, r), []
        named = bool(query) and query.lower() in r.name.lower()
        for d in s.query(Dish).filter_by(restaurant_id=r.id):
            eta = d.prep_minutes + travel
            if (unsafe(u, d) or (veg and d.veg_type != "veg") or (max_price and d.price > max_price)
                    or (max_eta and eta > max_eta) or (min_spice and d.spice_level < min_spice)
                    or (query and not named and query.lower() not in d.name.lower())): continue
            dishes.append(dish_view(d) | {"eta_minutes": eta})
        if dishes:
            dishes.sort(key=lambda x: -x["rating"])
            out.append({"id": r.id, "name": r.name, "cuisine": r.cuisine, "rating": r.rating, "dishes": dishes[:3]})
    return sorted(out, key=lambda x: -x["rating"])[:limit]

def dish_view(d):
    return {k: getattr(d, k) for k in ("id", "name", "veg_type", "jain_friendly", "spice_level", "allergens", "price", "rating")}

def menu(s, u, restaurant_id):
    r = s.get(Restaurant, restaurant_id)
    if not r: raise Rejected("not_found", "No such restaurant")
    # description is deliberately never returned: it is untrusted text
    return {"id": r.id, "name": r.name, "open": is_open(r),
            "dishes": [dish_view(d) for d in s.query(Dish).filter_by(restaurant_id=r.id) if not unsafe(u, d)]}

def within(d, total, avoid, diet, max_total):
    """Limits the user stated for this order. They can only tighten the profile, never loosen it."""
    if hit := {allergen(a) for a in avoid or []} & set(d.allergens):
        raise Rejected("allergen", f"{d.name} contains {', '.join(sorted(hit))}")
    if diet in DIETS and (d.veg_type not in DIETS[diet] or (diet == "jain" and not d.jain_friendly)):
        raise Rejected("diet", f"{d.name} does not fit a {diet} diet")
    if max_total and total > max_total:
        raise Rejected("over_limit", f"Total ₹{total} is above the ₹{max_total} you asked for")

def price_cart(s, u, avoid=None, diet=None, max_total=None):
    """Re-validates everything; used by view, preview and place."""
    c = s.get(Cart, u.id)
    if not c or not c.items: raise Rejected("empty_cart", "Cart is empty")
    r = s.get(Restaurant, c.restaurant_id)
    if not is_open(r) or r.city != u.city: raise Rejected("closed", f"{r.name} can't take this order")
    lines, prep = [], 0
    for dish_id, qty in sorted(c.items.items()):
        d = s.get(Dish, dish_id)
        if bad := unsafe(u, d): raise Rejected(*bad)
        lines.append({"dish_id": d.id, "name": d.name, "qty": qty, "price": d.price})
        prep = max(prep, d.prep_minutes)
    total = sum(x["qty"] * x["price"] for x in lines)
    for line in lines:
        within(s.get(Dish, line["dish_id"]), total, avoid, diet, max_total)
    return {"restaurant_id": r.id, "restaurant": r.name, "items": lines, "total": total,
            "address": u.address, "eta_minutes": prep + travel_minutes(u, r), "over_budget": total > u.budget}

def set_item(s, u, dish_id, quantity=1, avoid=None, diet=None, max_total=None):
    """Sets the quantity; 0 removes."""
    d = s.get(Dish, dish_id)
    if not d or not 0 <= quantity <= 20: raise Rejected("bad_item", "Unknown dish or quantity")
    c = s.get(Cart, u.id)
    items = dict(c.items) if c else {}
    if quantity:
        if bad := unsafe(u, d): raise Rejected(*bad)
        r = s.get(Restaurant, d.restaurant_id)
        if not is_open(r) or r.city != u.city: raise Rejected("closed", f"{r.name} can't take this order")
        if items and c.restaurant_id != d.restaurant_id:
            raise Rejected("other_restaurant", "Empty the cart before switching restaurants")
        total = sum(s.get(Dish, i).price * q for i, q in (items | {dish_id: quantity}).items())
        within(d, total, avoid, diet, max_total)
        items[dish_id] = quantity
    else: items.pop(dish_id, None)
    if c: c.restaurant_id, c.items = (d.restaurant_id if quantity else c.restaurant_id), items
    else: s.add(Cart(user_id=u.id, restaurant_id=d.restaurant_id, items=items))
    s.flush()
    return price_cart(s, u) if items else {"items": [], "total": 0}

def fingerprint(p):
    return digest(json.dumps([p["restaurant_id"], p["items"], p["address"]], sort_keys=True))

def new_confirmation(s, u, p, ack=False):
    cid = secrets.token_urlsafe(16)
    s.add(Confirmation(id=cid, user_id=u.id, cart_hash=fingerprint(p), expires=now() + TTL, high_value_ack=ack))
    return cid

def preview(s, u, avoid=None, diet=None, max_total=None):
    p = price_cart(s, u, avoid, diet, max_total)
    return p | {"confirmation_id": new_confirmation(s, u, p)}

def place(s, u, confirmation_id):
    conf = s.get(Confirmation, confirmation_id)
    if not conf or conf.user_id != u.id or conf.used or conf.expires < now():
        raise Rejected("bad_confirmation", "Preview the order again")
    p = price_cart(s, u)
    if conf.cart_hash != fingerprint(p): raise Rejected("cart_changed", "Preview the order again")
    claimed = s.execute(update(Confirmation).where(Confirmation.id == conf.id, Confirmation.used.is_(False)).values(used=True))
    if claimed.rowcount != 1: raise Rejected("bad_confirmation", "Already used")
    if p["total"] > LIMIT and not conf.high_value_ack:
        return {"status": "NEEDS_RECONFIRMATION", "total": p["total"],
                "message": f"Order is above ₹{LIMIT}. Ask the user again.",
                "confirmation_id": new_confirmation(s, u, p, ack=True)}
    oid = "O" + secrets.token_hex(6)
    s.add(Order(id=oid, user_id=u.id, summary=p, placed_at=now()))
    s.delete(s.get(Cart, u.id))
    return {"status": "PLACED", "order_id": oid, **p}

def own_order(s, u, order_id):
    o = s.get(Order, order_id)
    if not o or o.user_id != u.id: raise Rejected("not_found", "No such order")
    return o

def track(s, u, order_id):
    o = own_order(s, u, order_id)
    status = "CANCELLED" if o.cancelled else STATUSES[min(int((now() - o.placed_at) // STEP), 4)]
    return {"order_id": o.id, "status": status, **o.summary}

def cancel(s, u, order_id):
    if track(s, u, order_id)["status"] not in STATUSES[:2]:
        raise Rejected("too_late", "This order can no longer be cancelled")
    own_order(s, u, order_id).cancelled = True
    return track(s, u, order_id)
