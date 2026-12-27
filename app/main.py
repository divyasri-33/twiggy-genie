import asyncio, hashlib, json, secrets
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Route
from pydantic import BaseModel, Field
from . import service as svc
from .genie import router as genie_router
from .db import Session, User, seed
from .mcp_server import create_mcp, find_user

@asynccontextmanager
async def lifespan(app):
    seed()
    mcp = create_mcp()  # a session manager can only run once, so build it per startup
    app.state.mcp = mcp.streamable_http_app()
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)

@app.exception_handler(svc.Rejected)
def rejected(_, e): return JSONResponse({"error": e.code, "message": str(e)}, 400)

def db():
    with Session.begin() as s: yield s

def user(authorization: str = Header(""), s=Depends(db, scope="function")):
    u = s.query(User).filter_by(token_hash=svc.digest(authorization.removeprefix("Bearer "))).first()
    if not u: raise HTTPException(401, "Invalid token")
    return u

DB = Depends(db, scope="function")

class Profile(BaseModel):
    diet: str
    allergens: list[str] = []
    city: str
    budget: int = Field(500, gt=0)

class Login(BaseModel):
    email: str
    password: str = Field(min_length=8)

class Signup(Profile, Login):
    address: str
    lat: float | None = None
    lng: float | None = None

class Item(BaseModel):
    dish_id: str
    quantity: int = 1

def hashed(pw, salt): return salt + "$" + hashlib.scrypt(pw.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()

@app.post("/api/eval/token")
def eval_token(p: Profile, s=DB): return {"token": svc.create_user(s, **p.model_dump())}

@app.post("/api/signup")
def signup(p: Signup, s=DB):
    if s.query(User).filter_by(email=p.email).first(): raise HTTPException(409, "Email taken")
    data = p.model_dump() | {"password": hashed(p.password, secrets.token_hex(16))}
    return {"token": svc.create_user(s, **data)}

@app.post("/api/login")
def login(p: Login, s=DB):
    u = s.query(User).filter_by(email=p.email).first()
    if not u or not secrets.compare_digest(u.password, hashed(p.password, u.password.split("$")[0])):
        raise HTTPException(401, "Wrong email or password")
    token = secrets.token_urlsafe(32); u.token_hash = svc.digest(token)
    return {"token": token}

@app.get("/api/restaurants")
def restaurants(cuisine: str | None = None, veg: bool = False, max_price: int | None = None,
                min_rating: float | None = None, max_eta: int | None = None, min_spice: int | None = None,
                query: str | None = None, u=Depends(user, scope="function"), s=DB):
    return svc.search(s, u, cuisine, veg, max_price, min_rating, max_eta, min_spice, query)

U = Depends(user, scope="function")

@app.get("/api/restaurants/{rid}/menu")
def menu(rid: str, u=U, s=DB): return svc.menu(s, u, rid)
@app.put("/api/cart")
def add(i: Item, u=U, s=DB): return svc.set_item(s, u, i.dish_id, i.quantity)
@app.get("/api/cart")
def cart(u=U, s=DB): return svc.price_cart(s, u)
@app.post("/api/orders/preview")
def preview(u=U, s=DB): return svc.preview(s, u)
@app.post("/api/orders/{cid}/place")
def place(cid: str, u=U, s=DB): return svc.place(s, u, cid)
@app.get("/api/orders/{oid}")
def track(oid: str, u=U, s=DB): return svc.track(s, u, oid)
@app.get("/api/orders/{oid}/stream")
def stream_order(oid: str, u=U, s=DB):
    svc.own_order(s, u, oid)  # refuse other users before streaming starts
    async def events():
        last = None
        while last not in ("DELIVERED", "CANCELLED"):
            with Session() as session: status = svc.track(session, u, oid)["status"]
            if status != last:
                last = status
                yield f"data: {json.dumps({'status': status})}\n\n"
            else:
                await asyncio.sleep(3)
    return StreamingResponse(events(), media_type="text/event-stream")
@app.post("/api/orders/{oid}/cancel")
def cancel(oid: str, u=U, s=DB): return svc.cancel(s, u, oid)

class MCPEndpoint:
    async def __call__(self, scope, receive, send):
        headers = {k.decode(): v.decode("latin-1") for k, v in scope["headers"]}
        with Session() as s: ok = find_user(s, headers) is not None
        target = scope["app"].state.mcp if ok else JSONResponse(
            {"error": "unauthorized"}, 401, {"WWW-Authenticate": "Bearer"})
        await target(scope, receive, send)

app.router.routes.append(Route("/mcp", MCPEndpoint()))

app.include_router(genie_router)

@app.get("/", include_in_schema=False)
def home(): return FileResponse(Path(__file__).parent / "static" / "index.html")
