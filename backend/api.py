"""REST: accounts, profile and commerce. All rules live in core."""
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
import asyncio, json, jwt, core, extras, os, smtplib, ssl
from email.message import EmailMessage
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api")
City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
Diet = Literal["veg", "nonveg", "jain", "eggetarian"]

class Profile(BaseModel):
    diet: Diet; allergens: list[str]; city: City
    budget: int = Field(gt=0)
    address: str = Field("", max_length=300)
    name: str = Field("", max_length=100)
class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
class ResetRequest(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
class ResetFinish(BaseModel):
    token: str = Field(min_length=30, max_length=200)
    password: str = Field(min_length=8, max_length=128)

def send_reset_email(recipient: str, link: str) -> None:
    host = os.getenv("SMTP_HOST", "").strip()
    try: port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError as exc: raise HTTPException(503, "Password reset email is not configured correctly.") from exc
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    sender = os.getenv("SMTP_FROM_EMAIL", "").strip()
    frontend = os.getenv("FRONTEND_URL", "").strip()
    if not all((host, username, password, sender, frontend)) or not 1 <= port <= 65535:
        raise HTTPException(503, "Password reset email is not configured. Contact the site administrator.")
    message = EmailMessage()
    message["Subject"] = "Reset your Twiggy Genie password"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(f"Use this link within 30 minutes to reset your Twiggy Genie password:\n\n{link}\n\nIf you did not request this, you can ignore this email.")
    try:
        with smtplib.SMTP(host, port, timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(username, password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise HTTPException(503, "Password reset email could not be delivered. Please try again later.") from exc
class Signup(Profile, Credentials): pass
class Item(BaseModel):
    dish_id: str; quantity: int
class Place(BaseModel):
    confirmation_id: str; confirm_high_value: bool = False

def auth(authorization: str = Header("")):
    try: return core.user_id(authorization)
    except (jwt.InvalidTokenError, ValueError): raise HTTPException(401, "unauthorized")

@router.post("/register")
def register(s: Signup):
    try:
        return {"token": core.new_token(s.diet, s.allergens, s.city, s.budget, address=s.address,
                name=s.name.strip(), email=s.email.lower(), password=core.hash_password(s.password))}
    except IntegrityError: raise HTTPException(409, "email already registered")

@router.post("/login")
def login(c: Credentials): return {"token": core.login(c.email, c.password)}

@router.post("/password/forgot")
def forgot_password(p: ResetRequest):
    # Check configuration before looking up the address so missing mail setup
    # produces the same response for registered and unregistered accounts.
    if not all(os.getenv(k, "").strip() for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM_EMAIL", "FRONTEND_URL")):
        raise HTTPException(503, "Password reset email is not configured. Contact the site administrator.")
    if not core.allow_password_reset_request(p.email):
        raise HTTPException(429, "Please wait before requesting another password reset email.")
    frontend = os.getenv("FRONTEND_URL", "http://localhost:5173")
    link = core.create_password_reset(p.email, frontend)
    if link: send_reset_email(p.email, link)
    return {"message": "If an account exists for that email, a password reset link has been sent."}

@router.post("/password/reset")
def reset_password(p: ResetFinish):
    try: core.finish_password_reset(p.token, p.password)
    except core.Refused as exc: raise HTTPException(400, str(exc)) from exc
    return {"message": "Password updated. You can now log in with your new password."}

def logout_(db, u): u.token_version += 1
@router.post("/logout")
def logout(uid=Depends(auth)): core.run(uid, logout_)

def profile_(db, u, new=None):
    if new:
        for k, v in new.model_dump().items(): setattr(u, k, v)
        u.allergens = sorted({core.norm(a) for a in new.allergens})
    return {k: getattr(u, k) for k in Profile.model_fields}
@router.get("/profile")
def get_profile(uid=Depends(auth)):
    return core.run(uid, lambda db, u: profile_(db, u) | {"email": u.email})
@router.put("/profile")
def put_profile(p: Profile, uid=Depends(auth)): return core.run(uid, profile_, p)

@router.get("/restaurants")
def restaurants(cuisine: str | None = None, min_rating: float = 0, max_price: int | None = None,
                max_eta: int | None = None, uid=Depends(auth)):
    return core.run(uid, core.search, cuisine, min_rating, max_price, max_eta)

def detail_(db, u, rid):
    r = db.get(core.Restaurant, rid)
    if not r: raise core.Refused("restaurant not found")
    return dict(id=r.id, name=r.name, city=r.city, cuisine=r.cuisine, rating=r.rating, is_open=core.is_open(r))
@router.get("/restaurants/{rid}")
def detail(rid: str, uid=Depends(auth)): return core.run(uid, detail_, rid)
@router.get("/restaurants/{rid}/menu")
def menu(rid: str, uid=Depends(auth)): return core.run(uid, core.menu, rid)
@router.get("/cart")
def cart(uid=Depends(auth)): return core.run(uid, core.cart)
@router.put("/cart")
def set_item(i: Item, uid=Depends(auth)): return core.run(uid, core.add, i.dish_id, i.quantity)
@router.post("/orders/preview")
def preview(uid=Depends(auth)): return core.run(uid, core.preview)
@router.post("/orders")
def place(p: Place, uid=Depends(auth)): return core.run(uid, core.place, p.confirmation_id, p.confirm_high_value)

def history_(db, u):
    q = select(core.Order).where(core.Order.user_id == u.id).order_by(core.Order.id.desc())
    return [core.view(o) | {"items": o.items, "timeline": o.timeline, "placed": o.placed} for o in db.scalars(q)]
@router.get("/orders")
def history(uid=Depends(auth)): return core.run(uid, history_)
@router.get("/orders/{oid}")
def track(oid: int, uid=Depends(auth)): return core.run(uid, core.order, oid)
@router.post("/orders/{oid}/cancel")
def cancel(oid: int, uid=Depends(auth)): return core.run(uid, core.order, oid, True)

@router.post("/groups")
def group_new(uid=Depends(auth)): return core.run(uid, extras.create)
@router.get("/groups/{gid}")
def group_show(gid: str, uid=Depends(auth)): return core.run(uid, extras.show, gid)
@router.put("/groups/{gid}/items")
def group_item(gid: str, i: Item, uid=Depends(auth)): return core.run(uid, extras.set_item, gid, i.dish_id, i.quantity)
@router.post("/groups/{gid}/preview")
def group_preview(gid: str, uid=Depends(auth)): return core.run(uid, extras.preview, gid)
@router.post("/groups/{gid}/order")
def group_order(gid: str, p: Place, uid=Depends(auth)):
    return core.run(uid, extras.place, gid, p.confirmation_id, p.confirm_high_value)
@router.get("/preferences")
def preferences(uid=Depends(auth)): return core.run(uid, extras.usuals)
@router.delete("/preferences")
def clear_preferences(uid=Depends(auth)): core.run(uid, extras.forget)
@router.get("/recommendations")
def recommendations(uid=Depends(auth)): return core.run(uid, extras.recommend)

@router.get("/orders/{oid}/events")
def events(oid: int, uid=Depends(auth)):
    first = core.run(uid, core.order, oid)  # ownership is checked before streaming
    async def stream():
        state, last = first, None
        while True:
            if state["status"] != last:
                last = state["status"]
                yield f"data: {json.dumps(state)}\n\n"
            if last in ("DELIVERED", "CANCELLED"): return
            await asyncio.sleep(1)
            state = await asyncio.to_thread(core.run, uid, core.order, oid)
    return StreamingResponse(stream(), media_type="text/event-stream")
