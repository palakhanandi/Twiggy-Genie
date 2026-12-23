"""Group orders, preference memory, recommendations."""
import collections, os, re, secrets, time
from datetime import datetime, timedelta, timezone
import httpx
from sqlalchemy import ForeignKey, select, update
from sqlalchemy.orm import Mapped, mapped_column as col
import core
from core import Refused

class Group(core.Base):
    __tablename__ = "group_orders"
    id: Mapped[str] = col(primary_key=True)
    owner_id: Mapped[int] = col(ForeignKey("users.id"))
    closed: Mapped[bool] = col(default=False)
class GroupItem(core.Base):
    __tablename__ = "group_items"
    group_id: Mapped[str] = col(ForeignKey("group_orders.id"), primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"), primary_key=True)
    dish_id: Mapped[str] = col(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]

def create(db, u):
    g = Group(id=secrets.token_urlsafe(16), owner_id=u.id)
    db.add(g)
    return {"group_id": g.id}

def find(db, gid):
    g = db.get(Group, gid)
    if not g or g.closed: raise Refused("group not found or already ordered")
    return g

def show(db, u, gid):
    g = find(db, gid)
    rows = db.scalars(select(GroupItem).where(GroupItem.group_id == gid)
                      .order_by(GroupItem.user_id, GroupItem.dish_id)).all()
    items = [dict(participant=r.user_id, mine=r.user_id == u.id, dish_id=r.dish_id, quantity=r.quantity,
                  name=(d := db.get(core.Dish, r.dish_id)).name, price=d.price) for r in rows]
    return core.priced(items) | {"organizer": g.owner_id == u.id}

def set_item(db, u, gid, dish_id, quantity):
    """Participants can only ever change their own rows."""
    find(db, gid)
    d = db.get(core.Dish, dish_id)
    if not d or not 0 <= quantity <= 20: raise Refused("unknown dish or bad quantity")
    mine = db.get(GroupItem, (gid, u.id, dish_id))
    if quantity == 0:
        if mine: db.delete(mine)
    else:
        if why := core.unsafe(u, d): raise Refused(why)
        other = db.scalars(select(core.Dish).join(GroupItem).where(GroupItem.group_id == gid)).all()
        if any(o.restaurant_id != d.restaurant_id for o in other):
            raise Refused("A group order can include dishes from one restaurant only. Choose a dish from the restaurant already in this group.")
        if mine: mine.quantity = quantity
        else: db.add(GroupItem(group_id=gid, user_id=u.id, dish_id=dish_id, quantity=quantity))
    db.flush()
    return show(db, u, gid)

def checked(db, u, gid):
    """Organizer only. Every participant's diet, allergens and budget apply to their own items."""
    if find(db, gid).owner_id != u.id: raise Refused("only the organizer can order")
    rows = db.scalars(select(GroupItem).where(GroupItem.group_id == gid)).all()
    if not rows: raise Refused("group cart is empty")
    spend = collections.Counter()
    for r in rows:
        person, d = db.get(core.User, r.user_id), db.get(core.Dish, r.dish_id)
        if why := core.unsafe(person, d): raise Refused(why)
        restaurant = db.get(core.Restaurant, d.restaurant_id)
        if restaurant.city.casefold() != person.city.casefold(): raise Refused("restaurant is outside a participant's delivery city")
        if not core.is_open(restaurant): raise Refused("restaurant is closed")
        spend[person] += d.price * r.quantity
    if any(total > person.budget for person, total in spend.items()): raise Refused("a participant is over budget")
    return show(db, u, gid) | {"group_id": gid}

def preview(db, u, gid):
    c = checked(db, u, gid)
    cid = secrets.token_urlsafe(24)
    db.add(core.Confirmation(id=cid, user_id=u.id, snapshot=core.digest(c), expires=time.time() + 300))
    return c | {"confirmation_id": cid}

def place(db, u, gid, cid, high=False):
    c = checked(db, u, gid)
    conf = db.get(core.Confirmation, cid)
    if not conf or conf.user_id != u.id or conf.used or conf.expires < time.time(): raise Refused("invalid confirmation")
    if conf.snapshot != core.digest(c): raise Refused("group cart changed; preview again")
    if c["total"] > 2000 and not high: raise Refused("over ₹2000: explicit confirmation required")
    for model, key, flag in ((core.Confirmation, cid, "used"), (Group, gid, "closed")):
        done = db.execute(update(model).where(model.id == key, getattr(model, flag).is_(False)).values({flag: True}))
        if done.rowcount != 1: raise Refused("already ordered")
    o = core.Order(user_id=u.id, items=c["items"], total=c["total"], placed=time.time(), timeline={"PLACED": time.time()})
    db.add(o); db.flush()
    return core.view(o)

def usuals(db, u):
    counts = collections.Counter()
    for o in db.scalars(select(core.Order).where(core.Order.user_id == u.id, core.Order.status != "CANCELLED",
                                                  core.Order.placed > u.memory_since)):
        for i in o.items:
            if i.get("participant", u.id) == u.id: counts[i["dish_id"]] += i["quantity"]
    grouped = {}
    for key, n in counts.items():
        d = db.get(core.Dish, key)
        if not d or core.unsafe(u, d): continue
        r = db.get(core.Restaurant, d.restaurant_id)
        normalized = " ".join(d.name.casefold().split())
        group_key = (r.id, normalized)
        if group_key not in grouped:
            grouped[group_key] = dict(dish_id=d.id, name=d.name, price=d.price, times=0, restaurant=r.name)
        item = grouped[group_key]
        item["times"] += n
        if d.price < item["price"]:
            item["dish_id"], item["price"] = d.id, d.price
    return sorted(grouped.values(), key=lambda i: (-i["times"], i["price"], i["name"]))[:5]

def forget(db, u): u.memory_since = time.time()

MEALS = [(11, "breakfast", "dosa idli paratha poha upma"), (16, "lunch", "biryani thali rice meal"),
         (19, "evening snack", "chaat samosa sandwich roll vada"), (24, "dinner", "curry paneer naan roti dal")]

def weather(city):
    if not (key := os.getenv("WEATHER_API_KEY")): return None
    try:
        r = httpx.get("https://api.openweathermap.org/data/2.5/weather", timeout=5,
                      params={"q": f"{city},IN", "units": "metric", "appid": key}).raise_for_status().json()
        return {"temp": r["main"]["temp"], "sky": r["weather"][0]["main"]}
    except (httpx.HTTPError, KeyError): return None

def recommend(db, u, hour=None, sky=None):
    hour = datetime.now(timezone(timedelta(hours=5, minutes=30))).hour if hour is None else hour
    _, meal, words = next(m for m in MEALS if hour < m[0])
    sky = sky or weather(u.city)
    if sky and (sky["sky"] == "Rain" or sky["temp"] < 20): words += " soup chai pakora"
    elif sky and sky["temp"] > 30: words += " lassi juice salad"
    candidates = []
    for r in core.search(db, u)[:20]:
        for d in core.menu(db, u, r["id"]):
            if d["price"] <= u.budget and any(w in d["name"].lower() for w in words.split()):
                candidates.append((r["rating"], d["eta_minutes"], d["price"], d["name"].casefold(),
                d | {"restaurant": r["name"], "restaurant_rating": r["rating"],
                         "reason": f"Fits your {u.diet} profile and ₹{u.budget} budget for {meal}."}))

    # Add actual repeat orders when available; the stored order history remains
    # the source of these suggestions, and each dish is still rechecked for safety.
    for usual in usuals(db, u):
        d = db.get(core.Dish, usual["dish_id"])
        restaurant = db.get(core.Restaurant, d.restaurant_id) if d else None
        if d and restaurant and d.price <= u.budget and not core.unsafe(u, d):
            candidates.append((restaurant.rating, 0, d.price, d.name.casefold(),
                {"id": d.id, "dish_id": d.id, "name": d.name, "price": d.price,
                 "eta_minutes": core.eta(u, restaurant, d.prep_minutes), "restaurant": restaurant.name,
                 "restaurant_rating": restaurant.rating,
                 "reason": f"A dish you have ordered before, within your ₹{u.budget} budget."}))

    candidates.sort(key=lambda c: (-c[0], c[1], c[2], c[3]))
    picks, seen, family_counts = [], set(), collections.Counter()
    for _, _, _, _, dish in candidates:
        key = re.sub(r"[^a-z0-9]+", " ", dish["name"].casefold()).strip()
        if key in seen: continue
        rice_family = bool(re.search(r"\b(rice|biryani|pulao)\b", key))
        if rice_family and family_counts["rice"] >= 3: continue
        seen.add(key)
        if rice_family: family_counts["rice"] += 1
        picks.append(dish)
        if len(picks) == 8: break
    return {"meal": meal, "weather": sky, "dishes": picks}
