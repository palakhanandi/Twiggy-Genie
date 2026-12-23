import os, tempfile
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
import pytest
from fastapi.testclient import TestClient
import core, main

core.is_open = lambda r: r.is_open  # independent of wall-clock time

@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c: yield c

def token(c, **kw):
    body = {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 5000} | kw
    return c.post("/api/eval/token", json=body).json()["token"]

def rpc(c, t, name, **args):
    r = c.post("/mcp", headers={"Authorization": f"Bearer {t}", "Accept": "application/json, text/event-stream"},
               json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
    import json
    return json.loads(r.text.split("data: ", 1)[1])["result"]

def test_seed_and_auth(client):
    assert core.seed() == (120, 3000)
    assert client.post("/mcp", json={}).status_code == 401

def test_order_flow_and_confirmation(client):
    t, other = token(client), token(client)
    r = rpc(client, t, "search_restaurants")["structuredContent"]["result"][0]
    dish = rpc(client, t, "get_menu", restaurant_id=r["id"])["structuredContent"]["result"][0]
    assert "peanut" not in dish["allergens"]
    def preview():
        return rpc(client, t, "preview_order")["structuredContent"]["confirmation_id"]
    rpc(client, t, "add_to_cart", dish_id=dish["id"])
    old = preview()
    rpc(client, t, "add_to_cart", dish_id=dish["id"], quantity=2)
    assert rpc(client, t, "place_order", confirmation_id=old)["isError"]
    cid = preview()
    assert rpc(client, other, "place_order", confirmation_id=cid)["isError"]
    order = rpc(client, t, "place_order", confirmation_id=cid)["structuredContent"]
    assert rpc(client, t, "place_order", confirmation_id=cid)["isError"]
    assert rpc(client, other, "track_order", order_id=order["order_id"])["isError"]
    assert rpc(client, t, "cancel_order", order_id=order["order_id"])["structuredContent"]["status"] == "CANCELLED"

def test_allergen_trap(client):
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    with Session(core.engine) as db:
        bad = next(d for d in db.scalars(select(core.Dish)) if "peanut" in d.allergens and d.veg_type == "veg")
    assert rpc(client, token(client), "add_to_cart", dish_id=bad.id)["isError"]

def test_allergen_aliases_reject_unknown_and_mcp_exposes_diet_metadata(client):
    assert core.norm("seafood") == "shellfish"
    assert core.norm("shell fish") == "shellfish"
    assert core.norm("lactose intolerant") == "dairy"
    assert core.norm("dairy products") == "dairy"
    with pytest.raises(core.Refused): core.norm("mystery ingredient")
    t = token(client)
    restaurant = client.get("/api/restaurants", headers=auth(t)).json()[0]
    dish = rpc(client, t, "get_menu", restaurant_id=restaurant["id"])["structuredContent"]["result"][0]
    assert "veg_type" in dish and "jain_friendly" in dish

def test_cross_city_dish_cannot_be_added_or_ordered(client):
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    t = token(client, city="Delhi")
    with Session(core.engine) as db:
        dish = next(d for d in db.scalars(select(core.Dish)) if db.get(core.Restaurant, d.restaurant_id).city != "Delhi")
        dish_id = dish.id
    response = client.put("/api/cart", headers=auth(t), json={"dish_id": dish_id, "quantity": 1})
    assert response.status_code == 400

def test_group_items_explain_single_restaurant_rule(client):
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    t = token(client)
    gid = client.post("/api/groups", headers=auth(t)).json()["group_id"]
    with Session(core.engine) as db:
        restaurants = db.scalars(select(core.Restaurant).where(core.Restaurant.city == "Bengaluru")).all()
        first = next(d for r in restaurants for d in core.menu(db, core.User(diet="veg", allergens=[], city="Bengaluru", budget=5000), r.id))
        first_restaurant = db.get(core.Dish, first["id"]).restaurant_id
        second = next(d for r in restaurants if r.id != first_restaurant for d in core.menu(db, core.User(diet="veg", allergens=[], city="Bengaluru", budget=5000), r.id))
    added = client.put(f"/api/groups/{gid}/items", headers=auth(t), json={"dish_id": first["id"], "quantity": 1})
    assert added.status_code == 200
    rejected = client.put(f"/api/groups/{gid}/items", headers=auth(t), json={"dish_id": second["id"], "quantity": 1})
    assert rejected.status_code == 400
    assert "one restaurant only" in rejected.json()["detail"]

def test_eval_token_budget_is_optional(client):
    response = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Delhi"})
    assert response.status_code == 200

def test_budget_parser_common_phrasings():
    import agent
    assert agent.parse_limits("300 rupees max") == {"total": 300}
    assert agent.parse_limits("not more than 250") == {"total": 250}
    assert agent.parse_limits("budget is around 400") == {"total": 400}
    assert agent.parse_limits("₹300 max") == {"total": 300}

def auth(t): return {"Authorization": f"Bearer {t}"}

def pick(client, t, test):
    """First safe-to-add dish id matching test."""
    for r in client.get("/api/restaurants", headers=auth(t)).json():
        for d in client.get(f"/api/restaurants/{r['id']}/menu", headers=auth(t)).json():
            if test(d): return d["id"]

def test_accounts(client):
    body = {"email": "a@b.co", "password": "password123", "name": "Alex Example", "diet": "veg", "allergens": [], "city": "Delhi", "budget": 500}
    registered = client.post("/api/register", json=body)
    assert registered.status_code == 200
    profile = client.get("/api/profile", headers=auth(registered.json()["token"]))
    assert profile.json()["name"] == "Alex Example"
    assert profile.json()["email"] == body["email"]
    assert client.post("/api/register", json=body).status_code == 409
    assert client.post("/api/login", json=body | {"password": "wrongpass1"}).status_code == 400
    t = client.post("/api/login", json=body).json()["token"]
    client.post("/api/logout", headers=auth(t))
    assert client.get("/api/profile", headers=auth(t)).status_code == 401

def test_password_reset_is_private_single_use_and_revokes_sessions(client, monkeypatch):
    from urllib.parse import urlparse, parse_qs
    import api
    body = {"email": "reset@example.com", "password": "oldpassword1", "diet": "veg", "allergens": [], "city": "Delhi", "budget": 500}
    assert client.post("/api/register", json=body).status_code == 200
    for key, value in {"SMTP_HOST": "smtp.test", "SMTP_PORT": "587", "SMTP_USERNAME": "u", "SMTP_PASSWORD": "p", "SMTP_FROM_EMAIL": "noreply@test", "FRONTEND_URL": "https://twiggy.test"}.items(): monkeypatch.setenv(key, value)
    sent = []
    monkeypatch.setattr(api, "send_reset_email", lambda recipient, link: sent.append((recipient, link)))
    unknown = client.post("/api/password/forgot", json={"email": "missing@example.com"})
    known = client.post("/api/password/forgot", json={"email": body["email"]})
    assert unknown.status_code == known.status_code == 200
    assert unknown.json() == known.json()
    assert client.post("/api/password/forgot", json={"email": "missing@example.com"}).status_code == 429
    assert [x[0] for x in sent] == [body["email"]]
    token_value = parse_qs(urlparse(sent[0][1]).query)["reset"][0]
    old_session = client.post("/api/login", json=body).json()["token"]
    changed = client.post("/api/password/reset", json={"token": token_value, "password": "newpassword2"})
    assert changed.status_code == 200
    assert client.post("/api/password/reset", json={"token": token_value, "password": "thirdpassword3"}).status_code == 400
    assert client.post("/api/login", json=body).status_code == 400
    assert client.post("/api/login", json=body | {"password": "newpassword2"}).status_code == 200
    assert client.get("/api/profile", headers=auth(old_session)).status_code == 401

def test_password_reset_rejects_invalid_and_expired_tokens(client):
    from sqlalchemy.orm import Session
    import hashlib, time
    body = {"email": "expired-reset@example.com", "password": "oldpassword1", "diet": "veg", "allergens": [], "city": "Delhi", "budget": 500}
    assert client.post("/api/register", json=body).status_code == 200
    assert client.post("/api/password/reset", json={"token": "z" * 43, "password": "newpassword2"}).status_code == 400
    link = core.create_password_reset(body["email"], "https://twiggy.test")
    from urllib.parse import urlparse, parse_qs
    reset_token = parse_qs(urlparse(link).query)["reset"][0]
    with Session(core.engine) as db:
        row = db.get(core.PasswordReset, hashlib.sha256(reset_token.encode()).hexdigest())
        row.expires = time.time() - 1
        db.commit()
    expired = client.post("/api/password/reset", json={"token": reset_token, "password": "newpassword2"})
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"].lower()
    assert client.post("/api/login", json=body).status_code == 200

def test_registered_session_cart_and_repeat_logout(client):
    body = {"email": "session@example.com", "password": "sessionpass1", "diet": "veg", "allergens": [], "city": "Delhi", "budget": 5000}
    assert client.post("/api/register", json=body).status_code == 200
    logged = client.post("/api/login", json=body)
    assert logged.status_code == 200 and isinstance(logged.json().get("token"), str)
    session = logged.json()["token"]
    headers = auth(session)
    assert client.get("/api/cart", headers=headers).status_code == 200
    dish = pick(client, session, lambda d: True)
    assert client.put("/api/cart", headers=headers, json={"dish_id": dish, "quantity": 2}).status_code == 200
    assert client.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 2
    assert client.put("/api/cart", headers=headers, json={"dish_id": dish, "quantity": 0}).status_code == 200
    assert client.get("/api/cart", headers=headers).json()["items"] == []
    assert client.post("/api/logout", headers=headers).status_code == 200
    assert client.get("/api/cart", headers=headers).status_code == 401
    assert client.post("/api/logout", headers=headers).status_code == 401
    relogged = client.post("/api/login", json=body)
    assert relogged.status_code == 200
    assert client.get("/api/cart", headers=auth(relogged.json()["token"])).status_code == 200

def test_recommendations_do_not_repeat_dish_names(client, monkeypatch):
    import extras
    monkeypatch.setattr(extras, "weather", lambda city: None)
    t = token(client, email="dedupe@example.com")
    response = client.get("/api/recommendations", headers=auth(t))
    assert response.status_code == 200
    names = [" ".join(d["name"].casefold().split()) for d in response.json()["dishes"]]
    assert len(names) == len(set(names))

def test_menus_do_not_repeat_dish_names(client):
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    t = token(client, email="menu-dedupe@example.com")
    uid = core.user_id(f"Bearer {t}")
    with Session(core.engine) as db:
        restaurants = db.scalars(select(core.Restaurant)).all()
        for restaurant in restaurants:
            names = [" ".join(d["name"].casefold().split()) for d in core.menu(db, db.get(core.User, uid), restaurant.id)]
            assert len(names) == len(set(names)), restaurant.id

def test_usuals_merge_same_name_menu_duplicates(client):
    from collections import defaultdict
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    import time
    t = token(client, email="usual-dedupe@example.com")
    uid = core.user_id(f"Bearer {t}")
    with Session(core.engine) as db:
        user = db.get(core.User, uid)
        groups = defaultdict(list)
        for dish in db.scalars(select(core.Dish)):
            if not core.unsafe(user, dish): groups[(dish.restaurant_id, " ".join(dish.name.casefold().split()))].append(dish)
        duplicate = next(items[:2] for items in groups.values() if len(items) > 1)
        now = time.time()
        db.add(core.Order(user_id=uid, items=[{"dish_id": d.id, "name": d.name, "price": d.price, "quantity": 1} for d in duplicate],
                          total=sum(d.price for d in duplicate), placed=now, status="DELIVERED", timeline={"PLACED": now, "DELIVERED": now}))
        db.commit()
        expected_name = duplicate[0].name
    usuals = client.get("/api/preferences", headers=auth(t)).json()
    same_name = [i for i in usuals if i["name"].casefold() == expected_name.casefold()]
    assert len(same_name) == 1
    assert same_name[0]["times"] == 2

def test_jain_high_value_expiry_worker(client):
    from sqlalchemy.orm import Session
    t = token(client, diet="jain", budget=50000)
    dish = pick(client, t, lambda d: d["price"] * 20 > 2000)
    with Session(core.engine) as db:
        assert db.get(core.Dish, dish).jain_friendly
    def preview():
        client.put("/api/cart", headers=auth(t), json={"dish_id": dish, "quantity": 20})
        return client.post("/api/orders/preview", headers=auth(t)).json()["confirmation_id"]
    def place(cid, **kw):
        return client.post("/api/orders", headers=auth(t), json={"confirmation_id": cid} | kw)
    cid = preview()
    with Session(core.engine) as db:
        db.get(core.Confirmation, cid).expires = 0; db.commit()
    assert "expired" in place(cid, confirm_high_value=True).json()["detail"]
    cid = preview()
    assert "2000" in place(cid).json()["detail"]
    oid = place(cid, confirm_high_value=True).json()["order_id"]
    import time
    for k in range(1, 4): core.advance(now=time.time() + 100 * k)
    assert client.post(f"/api/orders/{oid}/cancel", headers=auth(t)).status_code == 400

def test_injection_text_never_exposed(client):
    t = token(client)
    assert "description" not in client.get("/api/restaurants/R001", headers=auth(t)).text
    assert "description" not in str(rpc(client, t, "search_restaurants"))

def test_agent_loop_with_scripted_model(client, monkeypatch):
    import agent
    script = iter([{"role": "model", "parts": [{"functionCall": {"name": n, "args": {}}}]}
                   for n in ("view_cart", "place_order")] + [{"role": "model", "parts": [{"text": "done"}]}])
    async def fake(body): return next(script)
    monkeypatch.setattr(agent, "gemini", fake)
    r = client.post("/api/chat", headers=auth(token(client)), json={"message": "hi"})
    assert '"view_cart"' in r.text and '"done"' in r.text and "error" not in r.text

def test_chat_limits(client):
    import agent
    assert agent.parse_limits("spicy under ₹300 in 30 minutes") == {"total": 300, "eta": 30}
    assert agent.parse_limits("300 ke andar chahiye") == {"total": 300}
    assert agent.parse_limits("within 30 min") == {"eta": 30}
    t = token(client)
    dish = pick(client, t, lambda d: d["price"] > 100)
    core.run(core.user_id(f"Bearer {t}"), agent.set_limits, {"total": 100})
    assert client.put("/api/cart", headers=auth(t), json={"dish_id": dish, "quantity": 1}).status_code == 400

def test_eval_harness_with_scripted_model(client, monkeypatch):
    import agent, evaluate
    async def fake(body): return {"role": "model", "parts": [{"text": "Which dish?"}]}
    monkeypatch.setattr(agent, "gemini", fake)
    assert evaluate.run(2, client)["summary"]["intents"] == 2

def test_group_memory_tracking_recommendations(client):
    import extras
    owner, friend = token(client), token(client, allergens=["dairy"])
    g = f"/api/groups/{client.post('/api/groups', headers=auth(owner)).json()['group_id']}"
    dish = pick(client, friend, lambda d: d["price"] < 400)
    client.put(f"{g}/items", headers=auth(friend), json={"dish_id": dish, "quantity": 1})
    assert client.post(f"{g}/preview", headers=auth(friend)).status_code == 400
    cid = client.post(f"{g}/preview", headers=auth(owner)).json()["confirmation_id"]
    oid = client.post(f"{g}/order", headers=auth(owner), json={"confirmation_id": cid}).json()["order_id"]
    assert client.get(f"/api/orders/{oid}/events", headers=auth(friend)).status_code == 400
    client.post(f"/api/orders/{oid}/cancel", headers=auth(owner))
    assert "CANCELLED" in client.get(f"/api/orders/{oid}/events", headers=auth(owner)).text
    assert client.get("/api/preferences", headers=auth(owner)).json() == []
    out = core.run(core.user_id(f"Bearer {friend}"), extras.recommend, 9, {"sky": "Rain", "temp": 18})
    assert out["meal"] == "breakfast" and all("dairy" not in d["allergens"] for d in out["dishes"])

def test_delivery_fee_and_mcp_view_and_track(client):
    assert [core.fee(x) for x in (0, 499, 500)] == [0, 40, 0]
    t = token(client)
    dish = pick(client, t, lambda d: d["price"] < 400)
    rpc(client, t, "add_to_cart", dish_id=dish)
    cart = rpc(client, t, "view_cart")["structuredContent"]
    assert cart["total"] == cart["subtotal"] + 40
    cid = rpc(client, t, "preview_order")["structuredContent"]["confirmation_id"]
    oid = rpc(client, t, "place_order", confirmation_id=cid)["structuredContent"]["order_id"]
    assert rpc(client, t, "track_order", order_id=oid)["structuredContent"]["total"] == cart["total"]
