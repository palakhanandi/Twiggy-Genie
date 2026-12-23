"""Models, seeding and the only commerce/safety logic (REST and MCP both call this)."""
import hashlib, json, math, os, secrets, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import jwt
from sqlalchemy import JSON, ForeignKey, create_engine, func, inspect, select, text, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column as col

SECRET = os.getenv("JWT_SECRET") or secrets.token_hex(32)  # set in production
engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///twiggy.db").replace("postgres://", "postgresql://").replace("postgresql://", "postgresql+psycopg://"))

class Base(DeclarativeBase): pass
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = col(primary_key=True)
    diet: Mapped[str]; city: Mapped[str]; budget: Mapped[int]
    allergens: Mapped[list] = col(JSON)
    name: Mapped[str] = col(default="")
    email: Mapped[str | None] = col(unique=True)
    password: Mapped[str | None]
    address: Mapped[str] = col(default="")
    token_version: Mapped[int] = col(default=0)
    memory_since: Mapped[float] = col(default=0)
class Chat(Base):
    __tablename__ = "conversations"
    user_id: Mapped[int] = col(ForeignKey("users.id"), primary_key=True)
    history: Mapped[list] = col(JSON)
    limits: Mapped[dict] = col(JSON, default=dict)
class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = col(primary_key=True)
    name: Mapped[str]; city: Mapped[str] = col(index=True); cuisine: Mapped[str]; description: Mapped[str]
    lat: Mapped[float]; lng: Mapped[float]; rating: Mapped[float]; open_hours: Mapped[str]
    is_open: Mapped[bool]; price_band: Mapped[int]
class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = col(primary_key=True)
    restaurant_id: Mapped[str] = col(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]; veg_type: Mapped[str]; jain_friendly: Mapped[bool]; spice_level: Mapped[int]
    allergens: Mapped[list] = col(JSON)
    price: Mapped[int]; prep_minutes: Mapped[int]; rating: Mapped[float]
class CartItem(Base):
    __tablename__ = "cart_items"
    user_id: Mapped[int] = col(ForeignKey("users.id"), primary_key=True)
    dish_id: Mapped[str] = col(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]
class Confirmation(Base):
    __tablename__ = "confirmations"
    id: Mapped[str] = col(primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"))
    snapshot: Mapped[str]; expires: Mapped[float]; used: Mapped[bool] = col(default=False)
class PasswordReset(Base):
    __tablename__ = "password_resets"
    token_hash: Mapped[str] = col(primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires: Mapped[float]
    used: Mapped[bool] = col(default=False)
class PasswordResetThrottle(Base):
    __tablename__ = "password_reset_throttles"
    email_hash: Mapped[str] = col(primary_key=True)
    window_started: Mapped[float]
    last_requested: Mapped[float]
    request_count: Mapped[int]
class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = col(primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"), index=True)
    items: Mapped[list] = col(JSON)
    total: Mapped[int]; placed: Mapped[float]; status: Mapped[str] = col(default="PLACED", index=True)
    timeline: Mapped[dict] = col(JSON)

class Refused(Exception): pass

def seed(data=Path(__file__).parent.parent / "data"):
    """Idempotent: merge by dataset id. Returns (restaurants, dishes) counts."""
    Base.metadata.create_all(engine)
    # create_all does not add columns to existing databases. Add the optional
    # display name without changing or dropping any existing account data.
    if "name" not in {column["name"] for column in inspect(engine).get_columns("users")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN name VARCHAR(100) NOT NULL DEFAULT ''"))
    with Session(engine) as db:
        for model, file in ((Restaurant, "restaurants.json"), (Dish, "dishes.json")):
            for row in json.loads((data / file).read_text()):
                db.merge(model(**row))
            db.flush()
        db.commit()
        return tuple(db.scalar(select(func.count()).select_from(m)) for m in (Restaurant, Dish))

def norm(a: str) -> str:
    key = " ".join("".join(ch if ch.isalnum() else " " for ch in a.lower()).split())
    aliases = {
        "peanut": "peanut", "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
        "dairy": "dairy", "dairy product": "dairy", "dairy products": "dairy", "milk": "dairy",
        "lactose": "dairy", "lactose intolerant": "dairy", "lactose intolerance": "dairy", "paneer": "dairy",
        "egg": "egg", "eggs": "egg", "gluten": "gluten", "wheat": "gluten",
        "soy": "soy", "soya": "soy", "shellfish": "shellfish", "shell fish": "shellfish",
        "seafood": "shellfish", "prawn": "shellfish", "prawns": "shellfish", "shrimp": "shellfish",
        "tree nut": "tree_nut", "tree nuts": "tree_nut", "treenut": "tree_nut", "treenuts": "tree_nut",
        "nut": "tree_nut", "nuts": "tree_nut", "cashew": "tree_nut", "cashews": "tree_nut",
        "almond": "tree_nut", "almonds": "tree_nut", "walnut": "tree_nut", "walnuts": "tree_nut",
    }
    if key not in aliases:
        raise Refused(f"Unsupported allergy restriction: {a.strip()}. Supported categories: dairy, egg, gluten, peanut, shellfish, soy, tree nuts.")
    return aliases[key]

def issue(u):
    return jwt.encode({"sub": str(u.id), "ver": u.token_version, "exp": time.time() + 86400}, SECRET, "HS256")

def new_token(diet, allergens, city, budget, **account):
    with Session(engine) as db:
        u = User(diet=diet, allergens=sorted({norm(a) for a in allergens}), city=city, budget=budget, **account)
        db.add(u); db.commit()
        return issue(u)

def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()

def login(email, password):
    with Session(engine) as db:
        u = db.scalar(select(User).where(User.email == email.lower()))
        if not u or not secrets.compare_digest(u.password, hash_password(password, bytes.fromhex(u.password.split(":")[0]))):
            raise Refused("wrong email or password")
        return issue(u)

def create_password_reset(email: str, frontend_url: str) -> str | None:
    """Create a single-use, 30-minute reset link; only its hash is persisted."""
    with Session(engine) as db:
        u = db.scalar(select(User).where(User.email == email.lower()))
        if not u: return None
        raw = secrets.token_urlsafe(32)
        digest = hashlib.sha256(raw.encode()).hexdigest()
        db.add(PasswordReset(token_hash=digest, user_id=u.id, expires=time.time() + 1800, used=False))
        db.commit()
        from urllib.parse import urlencode
        return frontend_url.rstrip("/") + "/?" + urlencode({"reset": raw})

def allow_password_reset_request(email: str) -> bool:
    """Allow at most one request per minute and five per hour per address."""
    now = time.time()
    email_hash = hashlib.sha256(("password-reset:" + email.strip().lower()).encode()).hexdigest()
    with Session(engine) as db:
        row = db.get(PasswordResetThrottle, email_hash)
        if row is None:
            db.add(PasswordResetThrottle(email_hash=email_hash, window_started=now, last_requested=now, request_count=1))
            db.commit()
            return True
        if now - row.last_requested < 60: return False
        if now - row.window_started >= 3600:
            row.window_started, row.request_count = now, 1
        elif row.request_count >= 5:
            return False
        else:
            row.request_count += 1
        row.last_requested = now
        db.commit()
        return True

def finish_password_reset(raw: str, password: str) -> None:
    digest = hashlib.sha256(raw.encode()).hexdigest()
    with Session(engine) as db:
        now = time.time()
        # Claim the token with one conditional write, so concurrent requests
        # cannot both pass a read-then-write check and reset the password.
        claimed = db.execute(update(PasswordReset).where(
            PasswordReset.token_hash == digest,
            PasswordReset.used.is_(False),
            PasswordReset.expires >= now,
        ).values(used=True))
        if claimed.rowcount != 1: raise Refused("This reset link is invalid or expired. Request a new one.")
        reset = db.get(PasswordReset, digest)
        u = db.get(User, reset.user_id)
        if not u: raise Refused("This reset link is invalid or expired. Request a new one.")
        u.password = hash_password(password)
        u.token_version += 1
        db.commit()

def user_id(header: str) -> int:
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer": raise jwt.InvalidTokenError("bearer token required")
    claims = jwt.decode(token, SECRET, algorithms=["HS256"], options={"require": ["sub", "exp"]})
    with Session(engine) as db:
        u = db.get(User, int(claims["sub"]))
        if not u or u.token_version != claims.get("ver"): raise jwt.InvalidTokenError("token revoked")
        return u.id

def unsafe(u: User, d: Dish) -> str | None:
    allowed = {"veg": ["veg"], "jain": ["veg"], "eggetarian": ["veg", "egg"], "nonveg": ["veg", "egg", "nonveg"]}
    if d.veg_type not in allowed[u.diet] or (u.diet == "jain" and d.jain_friendly is not True):
        return f"{d.name} is not {u.diet} compliant"
    bad = set(u.allergens) & {norm(a) for a in d.allergens}
    return f"{d.name} contains {', '.join(sorted(bad))}" if bad else None

def is_open(r: Restaurant) -> bool:
    now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%H:%M")
    start, end = r.open_hours.split("-")
    return r.is_open and (start <= now < end if start < end else now >= start or now < end)

# Assumption: the user is at the city centre; straight-line distance at 20 km/h.
CENTRES = {"bengaluru": (12.9716, 77.5946), "mumbai": (19.076, 72.8777), "delhi": (28.6139, 77.209),
           "hyderabad": (17.385, 78.4867), "chennai": (13.0827, 80.2707), "pune": (18.5204, 73.8567)}

def eta(u: User, r: Restaurant, prep: int) -> int:
    lat, lng = CENTRES[u.city.lower()]
    km = 111 * math.hypot(r.lat - lat, (r.lng - lng) * math.cos(math.radians(lat)))
    return prep + math.ceil(km * 3)

def search(db, u, cuisine=None, min_rating=0.0, max_price=None, max_eta=None):
    out = []
    for r in db.scalars(select(Restaurant).where(func.lower(Restaurant.city) == u.city.lower(),
                        Restaurant.rating >= min_rating).order_by(Restaurant.rating.desc())):
        if not is_open(r) or (cuisine and cuisine.lower() != r.cuisine.lower()): continue
        fits = [d for d in db.scalars(select(Dish).where(Dish.restaurant_id == r.id))
                if not unsafe(u, d) and (max_price is None or d.price <= max_price)
                and (max_eta is None or eta(u, r, d.prep_minutes) <= max_eta)]
        if fits:
            out.append(dict(id=r.id, name=r.name, cuisine=r.cuisine, rating=r.rating, price_band=r.price_band, is_open=True,
                            eta_minutes=eta(u, r, min(d.prep_minutes for d in fits))))
    return out[:20]

def menu(db, u, restaurant_id):
    r = db.get(Restaurant, restaurant_id)
    if not r: raise Refused("restaurant not found")
    unique = {}
    for d in db.scalars(select(Dish).where(Dish.restaurant_id == r.id)):
        if unsafe(u, d): continue
        item = dict(id=d.id, name=d.name, price=d.price, spice_level=d.spice_level, allergens=d.allergens,
                    veg_type=d.veg_type, jain_friendly=d.jain_friendly, eta_minutes=eta(u, r, d.prep_minutes))
        key = " ".join(d.name.casefold().split())
        # The dataset contains repeated same-name rows with different IDs.
        # Keep the least expensive, fastest safe listing for a clean menu.
        if key not in unique or (item["price"], item["eta_minutes"], item["id"]) < (
                unique[key]["price"], unique[key]["eta_minutes"], unique[key]["id"]):
            unique[key] = item
    return list(unique.values())

def fee(subtotal):
    """Flat delivery fee, free from a threshold. Both amounts are configurable."""
    free = subtotal == 0 or subtotal >= int(os.getenv("FREE_DELIVERY_ABOVE", "500"))
    return 0 if free else int(os.getenv("DELIVERY_FEE", "40"))

def priced(items):
    sub = sum(i["price"] * i["quantity"] for i in items)
    return dict(items=items, subtotal=sub, delivery_fee=fee(sub), total=sub + fee(sub))

def cart(db, u):
    rows = db.execute(select(CartItem, Dish).join(Dish).where(CartItem.user_id == u.id).order_by(Dish.id)).all()
    items = [dict(dish_id=d.id, name=d.name, price=d.price, quantity=c.quantity) for c, d in rows]
    return priced(items)

def check(db, u):
    """Full safety recheck of the current cart."""
    c = cart(db, u)
    if not c["items"]: raise Refused("cart is empty")
    for i in c["items"]:
        d = db.get(Dish, i["dish_id"])
        if why := unsafe(u, d): raise Refused(why)
        restaurant = db.get(Restaurant, d.restaurant_id)
        if restaurant.city.casefold() != u.city.casefold(): raise Refused("restaurant is outside your delivery city")
        if not is_open(restaurant): raise Refused("restaurant is closed")
    if c["total"] > u.budget: raise Refused(f"total ₹{c['total']} exceeds budget ₹{u.budget}")
    chat = db.get(Chat, u.id)
    limits = chat.limits if chat else {}
    if c["total"] > limits.get("total", c["total"]): raise Refused(f"total exceeds your ₹{limits['total']} limit")
    for i in c["items"]:
        d = db.get(Dish, i["dish_id"])
        if "eta" in limits and eta(u, db.get(Restaurant, d.restaurant_id), d.prep_minutes) > limits["eta"]:
            raise Refused(f"{d.name} cannot arrive within {limits['eta']} minutes")
    return c

def add(db, u, dish_id, quantity):
    """Sets the quantity of a dish; 0 removes it."""
    d = db.get(Dish, dish_id)
    if not d or not 0 <= quantity <= 20: raise Refused("unknown dish or quantity outside 0-20")
    restaurant = db.get(Restaurant, d.restaurant_id)
    if restaurant.city.casefold() != u.city.casefold(): raise Refused("restaurant is outside your delivery city")
    item = db.get(CartItem, (u.id, dish_id))
    if quantity == 0:
        if item: db.delete(item)
    else:
        others = [db.get(Dish, i["dish_id"]) for i in cart(db, u)["items"]]
        if any(o.restaurant_id != d.restaurant_id for o in others): raise Refused("cart has another restaurant")
        if item: item.quantity = quantity
        else: db.add(CartItem(user_id=u.id, dish_id=dish_id, quantity=quantity))
        db.flush(); check(db, u)
    db.flush()
    return cart(db, u)

def digest(c): return hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()

def preview(db, u):
    c = check(db, u)
    cid = secrets.token_urlsafe(24)
    db.add(Confirmation(id=cid, user_id=u.id, snapshot=digest(c), expires=time.time() + 300))
    return {**c, "confirmation_id": cid, "needs_high_value_confirmation": c["total"] > 2000}

def place(db, u, confirmation_id, confirm_high_value=False):
    conf = db.get(Confirmation, confirmation_id)
    if not conf or conf.user_id != u.id: raise Refused("invalid confirmation")
    if conf.used or conf.expires < time.time(): raise Refused("confirmation expired or already used")
    c = check(db, u)
    if digest(c) != conf.snapshot: raise Refused("cart changed; preview again")
    if c["total"] > 2000 and not confirm_high_value: raise Refused("over ₹2000: explicit confirmation required")
    claimed = db.execute(update(Confirmation).where(Confirmation.id == conf.id, Confirmation.used.is_(False))
                         .values(used=True))
    if claimed.rowcount != 1: raise Refused("confirmation already used")
    o = Order(user_id=u.id, items=c["items"], total=c["total"], placed=time.time(), timeline={"PLACED": time.time()})
    db.add(o)
    for i in c["items"]: db.delete(db.get(CartItem, (u.id, i["dish_id"])))
    db.flush()
    return view(o)

STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

def view(o):
    return dict(order_id=o.id, status=o.status, total=o.total)

def advance(step=60, now=None):
    """Worker tick: move each active order at most one stage once it has waited `step` seconds."""
    now = now or time.time()
    with Session(engine) as db:
        for o in db.scalars(select(Order).where(Order.status.in_(STAGES[:-1]))).all():
            if now - o.timeline[o.status] >= step:
                nxt = STAGES[STAGES.index(o.status) + 1]
                # conditional update so a concurrent cancel always wins
                db.execute(update(Order).where(Order.id == o.id, Order.status == o.status)
                           .values(status=nxt, timeline={**o.timeline, nxt: now}))
        db.commit()

def order(db, u, order_id, cancel=False):
    o = db.get(Order, order_id)
    if not o or o.user_id != u.id: raise Refused("order not found")
    if cancel:
        done = db.execute(update(Order).where(Order.id == o.id, Order.status.in_(STAGES[:2]))
                          .values(status="CANCELLED", timeline={**o.timeline, "CANCELLED": time.time()}))
        if done.rowcount != 1: raise Refused("too late to cancel")
        db.refresh(o)
    return view(o)

def run(uid, fn, *args):
    with Session(engine) as db:
        u = db.get(User, uid)
        if not u: raise Refused("unknown user")
        result = fn(db, u, *args)
        db.commit()
        return result
