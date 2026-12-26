import json, os
from pathlib import Path
from sqlalchemy import JSON, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

url = os.getenv("DATABASE_URL", "sqlite:///twiggy.db")
if url.startswith("postgres"):  # hosts give postgres(ql)://, SQLAlchemy needs the driver named
    url = "postgresql+psycopg://" + url.split("://", 1)[1]
engine = create_engine(url, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase): pass

class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]; city: Mapped[str]; cuisine: Mapped[str]; description: Mapped[str]
    lat: Mapped[float]; lng: Mapped[float]; rating: Mapped[float]
    open_hours: Mapped[str]; is_open: Mapped[bool]; price_band: Mapped[int]

class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(index=True)
    name: Mapped[str]; veg_type: Mapped[str]; jain_friendly: Mapped[bool]; spice_level: Mapped[int]
    allergens: Mapped[list] = mapped_column(JSON)
    price: Mapped[int]; prep_minutes: Mapped[int]; rating: Mapped[float]

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str | None] = mapped_column(unique=True)
    password: Mapped[str | None]
    token_hash: Mapped[str] = mapped_column(index=True)
    diet: Mapped[str]; allergens: Mapped[list] = mapped_column(JSON)
    city: Mapped[str]; budget: Mapped[int]; address: Mapped[str]
    lat: Mapped[float]; lng: Mapped[float]

class Cart(Base):
    __tablename__ = "carts"
    user_id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str]
    items: Mapped[dict] = mapped_column(JSON)

class Confirmation(Base):
    __tablename__ = "confirmations"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int]; cart_hash: Mapped[str]; expires: Mapped[float]
    used: Mapped[bool] = mapped_column(default=False)
    high_value_ack: Mapped[bool] = mapped_column(default=False)

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    summary: Mapped[dict] = mapped_column(JSON)
    placed_at: Mapped[float]
    cancelled: Mapped[bool] = mapped_column(default=False)

def seed():
    Base.metadata.create_all(engine)
    root = Path(__file__).parent.parent / "data"
    with Session.begin() as s:
        if s.query(Restaurant).first(): return
        for model, f in ((Restaurant, "restaurants"), (Dish, "dishes")):
            s.add_all(model(**r) for r in json.loads((root / f"{f}.json").read_text()))
