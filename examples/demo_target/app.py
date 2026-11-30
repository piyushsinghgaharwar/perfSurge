"""Demo target: a small shop API with *deliberate* performance and reliability flaws.

perfSurge needs something realistic to test against. This service is intentionally imperfect
so that every perfSurge feature has a real problem to find:

* Dynamic values (session token, CSRF token, cart id) exercise auto-correlation.
* Known bottlenecks (see BOTTLENECKS.md -- spoilers!) exercise profiling and reporting.
* A chaos endpoint injects latency and errors to exercise reliability checks and thresholds.

Run:  uvicorn examples.demo_target.app:app --port 8000
"""

from __future__ import annotations

import asyncio
import random
import secrets
import time
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="perfSurge demo target", version="0.1.0")


# --------------------------------------------------------------------------- data


@dataclass
class Product:
    id: int
    name: str
    price_cents: int
    stock: int


@dataclass
class Cart:
    id: str
    user: str
    items: dict[int, int] = field(default_factory=dict)


@dataclass
class Session:
    user: str
    csrf: str


@dataclass
class Chaos:
    latency_ms: int = 0
    error_rate: float = 0.0


PRODUCTS: list[Product] = [
    Product(i, f"product-{i:05d}", random.Random(i).randint(100, 50_000), 1_000)
    for i in range(1, 20_001)
]
SESSIONS: dict[str, Session] = {}
CARTS: dict[str, Cart] = {}
ORDERS: dict[str, dict[str, object]] = {}
CHAOS = Chaos()
CHECKOUT_LOCK = asyncio.Lock()


# --------------------------------------------------------------------------- chaos


@app.middleware("http")
async def chaos_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    if not request.url.path.startswith(("/chaos", "/health")):
        if CHAOS.latency_ms:
            await asyncio.sleep(CHAOS.latency_ms / 1000)
        if CHAOS.error_rate and random.random() < CHAOS.error_rate:
            return JSONResponse({"detail": "injected failure"}, status_code=503)
    return await call_next(request)


class ChaosConfig(BaseModel):
    latency_ms: int = Field(0, ge=0, le=10_000)
    error_rate: float = Field(0.0, ge=0.0, le=1.0)


@app.put("/chaos")
async def set_chaos(cfg: ChaosConfig) -> ChaosConfig:
    CHAOS.latency_ms, CHAOS.error_rate = cfg.latency_ms, cfg.error_rate
    return cfg


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# --------------------------------------------------------------------------- auth


class LoginRequest(BaseModel):
    username: str
    password: str


@app.post("/auth/login")
async def login(body: LoginRequest, response: Response) -> dict[str, str]:
    if not body.password:
        raise HTTPException(401, "invalid credentials")
    token, csrf = secrets.token_urlsafe(24), secrets.token_hex(16)
    SESSIONS[token] = Session(user=body.username, csrf=csrf)
    response.headers["X-CSRF-Token"] = csrf
    return {"access_token": token, "token_type": "bearer"}


def current_session(authorization: Annotated[str | None, Header()] = None) -> Session:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    session = SESSIONS.get(authorization.removeprefix("Bearer "))
    if session is None:
        raise HTTPException(401, "invalid token")
    return session


SessionDep = Annotated[Session, Depends(current_session)]


# --------------------------------------------------------------------------- catalog


@app.get("/products")
async def search_products(q: str = "", limit: int = 20) -> list[dict[str, object]]:
    matches = [p for p in PRODUCTS if q in p.name]
    matches.sort(key=lambda p: p.price_cents)
    return [vars(p) for p in matches[:limit]]


def find_product(product_id: int) -> Product:
    for p in PRODUCTS:
        if p.id == product_id:
            return p
    raise HTTPException(404, "product not found")


@app.get("/products/{product_id}")
async def get_product(product_id: int) -> dict[str, object]:
    return vars(find_product(product_id))


# --------------------------------------------------------------------------- cart & checkout


@app.post("/carts", status_code=201)
async def create_cart(session: SessionDep) -> dict[str, str]:
    cart = Cart(id=secrets.token_hex(8), user=session.user)
    CARTS[cart.id] = cart
    return {"cart_id": cart.id}


class AddItem(BaseModel):
    product_id: int
    quantity: int = Field(1, ge=1, le=10)


@app.post("/carts/{cart_id}/items")
async def add_item(cart_id: str, body: AddItem, session: SessionDep) -> dict[str, object]:
    cart = CARTS.get(cart_id)
    if cart is None or cart.user != session.user:
        raise HTTPException(404, "cart not found")
    find_product(body.product_id)
    cart.items[body.product_id] = cart.items.get(body.product_id, 0) + body.quantity
    return {"cart_id": cart.id, "items": cart.items}


@app.post("/carts/{cart_id}/checkout")
async def checkout(
    cart_id: str,
    session: SessionDep,
    x_csrf_token: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    if x_csrf_token != session.csrf:
        raise HTTPException(403, "invalid CSRF token")
    cart = CARTS.get(cart_id)
    if cart is None or not cart.items:
        raise HTTPException(400, "cart is empty")
    async with CHECKOUT_LOCK:
        for product_id, qty in cart.items.items():
            product = find_product(product_id)
            if product.stock < qty:
                raise HTTPException(409, f"insufficient stock for {product_id}")
            await asyncio.sleep(0.005)  # simulated payment-provider call per line item
            product.stock -= qty
    order_id = secrets.token_hex(8)
    ORDERS[order_id] = {"order_id": order_id, "user": session.user, "items": dict(cart.items)}
    del CARTS[cart_id]
    return ORDERS[order_id]


@app.get("/orders/{order_id}")
async def get_order(order_id: str, session: SessionDep) -> dict[str, object]:
    order = ORDERS.get(order_id)
    if order is None or order["user"] != session.user:
        raise HTTPException(404, "order not found")
    return order


# --------------------------------------------------------------------------- reporting


@app.get("/reports/daily")
async def daily_report(session: SessionDep) -> dict[str, object]:
    time.sleep(0.2)  # noqa: ASYNC251 -- planted bottleneck #1, see BOTTLENECKS.md
    return {"orders": len(ORDERS), "user": session.user}
