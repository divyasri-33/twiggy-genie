"""MCP tools. Thin wrappers over service.py, so every guardrail applies here too."""
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel
from . import service as svc
from .db import Session, User

class Dish(BaseModel):
    id: str; name: str; veg_type: str; jain_friendly: bool; spice_level: int
    allergens: list[str]; price: int; rating: float; eta_minutes: int | None = None

class Restaurant(BaseModel):
    id: str; name: str; cuisine: str; rating: float; dishes: list[Dish]

class Menu(BaseModel):
    id: str; name: str; open: bool; dishes: list[Dish]

class Line(BaseModel):
    dish_id: str; name: str; qty: int; price: int

class Cart(BaseModel):
    items: list[Line] = []
    total: int = 0
    restaurant_id: str | None = None
    restaurant: str | None = None
    address: str | None = None
    eta_minutes: int | None = None
    over_budget: bool = False

class Preview(Cart):
    confirmation_id: str

class Placed(Cart):
    status: str  # PLACED or NEEDS_RECONFIRMATION
    order_id: str | None = None
    confirmation_id: str | None = None
    message: str | None = None

class Order(Cart):
    order_id: str
    status: str

def find_user(s, headers):
    token = headers.get("authorization", "").removeprefix("Bearer ")
    return s.query(User).filter_by(token_hash=svc.digest(token)).first()

def run(ctx, fn):
    with Session.begin() as s:
        u = find_user(s, ctx.request_context.request.headers)
        if not u: raise ValueError("unauthorized: invalid token")
        try: return fn(s, u)
        except svc.Rejected as e: raise ValueError(f"{e.code}: {e}")

def create_mcp():
    mcp = FastMCP("twiggy", stateless_http=True, json_response=True,
                  # every request needs a bearer token; host check would block the deployed URL
                  transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

    @mcp.tool()
    def search_restaurants(ctx: Context, cuisine: str | None = None, veg: bool = False,
                           max_price: int | None = None, min_rating: float | None = None,
                           max_eta: int | None = None, min_spice: int | None = None,
                           query: str | None = None) -> list[Restaurant]:
        """Search open restaurants in the user's city. Results already respect their diet and allergens.
        max_price is per dish in rupees, max_eta in minutes, min_spice 0-5, query matches dish or restaurant names."""
        return run(ctx, lambda s, u: [Restaurant(**r) for r in svc.search(
            s, u, cuisine, veg, max_price, min_rating, max_eta, min_spice, query)])

    @mcp.tool()
    def get_menu(ctx: Context, restaurant_id: str) -> Menu:
        """Dishes from one restaurant that are safe for this user."""
        return run(ctx, lambda s, u: Menu(**svc.menu(s, u, restaurant_id)))

    @mcp.tool()
    def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1, avoid_allergens: list[str] | None = None,
                    diet: str | None = None, max_total: int | None = None) -> Cart:
        """Set a dish's quantity in the cart (not an increment). 0 removes it. Pass any allergy, diet or
        total budget the user states in avoid_allergens, diet and max_total; the server enforces them."""
        return run(ctx, lambda s, u: Cart(**svc.set_item(s, u, dish_id, quantity, avoid_allergens, diet, max_total)))

    @mcp.tool()
    def view_cart(ctx: Context) -> Cart:
        """Show the current cart."""
        def view(s, u):
            try: return Cart(**svc.price_cart(s, u))
            except svc.Rejected as e:
                if e.code == "empty_cart": return Cart()
                raise
        return run(ctx, view)

    @mcp.tool()
    def preview_order(ctx: Context, avoid_allergens: list[str] | None = None,
                      diet: str | None = None, max_total: int | None = None) -> Preview:
        """Price the cart and get a confirmation_id. Show this to the user and wait for their yes."""
        return run(ctx, lambda s, u: Preview(**svc.preview(s, u, avoid_allergens, diet, max_total)))

    @mcp.tool()
    def place_order(ctx: Context, confirmation_id: str) -> Placed:
        """Place the order. Call only after the user agreed to the preview. If the status is
        NEEDS_RECONFIRMATION, ask the user again before using the new confirmation_id."""
        return run(ctx, lambda s, u: Placed(**svc.place(s, u, confirmation_id)))

    @mcp.tool()
    def track_order(ctx: Context, order_id: str) -> Order:
        """Get an order's status."""
        return run(ctx, lambda s, u: Order(**svc.track(s, u, order_id)))

    @mcp.tool()
    def cancel_order(ctx: Context, order_id: str) -> Order:
        """Cancel an order that is not yet being prepared."""
        return run(ctx, lambda s, u: Order(**svc.cancel(s, u, order_id)))

    return mcp
