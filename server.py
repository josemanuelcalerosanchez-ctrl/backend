from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends
from fastapi.responses import HTMLResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import secrets
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from typing import List, Optional, Literal
import uuid
from datetime import datetime, timezone
from emergentintegrations.payments.stripe.checkout import (
    StripeCheckout,
    CheckoutSessionRequest,
)

import auth as auth_svc
import email_service
from templates import policy_certificate_html


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI(title="Volaria - Seguros Temporales API")
api_router = APIRouter(prefix="/api")


# ----------------------- MODELS -----------------------

CarCategory = Literal["economy", "standard", "premium", "suv"]
Coverage = Literal["basic", "third_party_plus", "all_risk"]


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    brand: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=80)
    year: int = Field(ge=1980, le=2030)
    license_plate: str = Field(min_length=2, max_length=20)
    driver_age: int = Field(ge=18, le=99)
    days: int = Field(ge=1, le=30)
    car_category: CarCategory = "standard"
    coverage: Coverage = "third_party_plus"
    email: Optional[EmailStr] = None


class QuoteResponse(BaseModel):
    id: str
    brand: str
    model: str
    year: int
    license_plate: str
    driver_age: int
    days: int
    car_category: str
    coverage: str
    base_price: float
    total_price: float
    price_per_day: float
    breakdown: dict
    created_at: datetime


class LeadRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: Optional[str] = Field(default=None, max_length=30)
    message: Optional[str] = Field(default=None, max_length=2000)


class LeadResponse(BaseModel):
    id: str
    name: str
    email: str
    phone: Optional[str] = None
    message: Optional[str] = None
    created_at: datetime


# ----------------------- PRICING -----------------------

CATEGORY_MULTIPLIER = {
    "economy": 1.0,
    "standard": 1.2,
    "premium": 1.6,
    "suv": 1.5,
}

COVERAGE_MULTIPLIER = {
    "basic": 1.0,
    "third_party_plus": 1.35,
    "all_risk": 1.85,
}

DURATION_DISCOUNT = {
    1: 0.0,
    3: 0.05,
    7: 0.10,
    15: 0.15,
    30: 0.22,
}


def _duration_discount(days: int) -> float:
    # Pick nearest lower bracket discount
    brackets = sorted(DURATION_DISCOUNT.keys())
    discount = 0.0
    for b in brackets:
        if days >= b:
            discount = DURATION_DISCOUNT[b]
    return discount


def _age_factor(age: int) -> float:
    if age < 25:
        return 1.30
    if age > 70:
        return 1.20
    return 1.0


def _vehicle_age_factor(year: int) -> float:
    current = datetime.now(timezone.utc).year
    diff = current - year
    if diff <= 3:
        return 1.0
    if diff <= 8:
        return 1.05
    if diff <= 15:
        return 1.15
    return 1.25


def calculate_quote(req: QuoteRequest) -> dict:
    base_per_day = 9.90
    cat_mult = CATEGORY_MULTIPLIER[req.car_category]
    cov_mult = COVERAGE_MULTIPLIER[req.coverage]
    age_f = _age_factor(req.driver_age)
    veh_f = _vehicle_age_factor(req.year)
    discount = _duration_discount(req.days)

    raw_per_day = base_per_day * cat_mult * cov_mult * age_f * veh_f
    price_per_day = round(raw_per_day, 2)
    base_total = price_per_day * req.days
    discount_amount = round(base_total * discount, 2)
    total = round(base_total - discount_amount, 2)

    breakdown = {
        "base_per_day": base_per_day,
        "category_multiplier": cat_mult,
        "coverage_multiplier": cov_mult,
        "driver_age_factor": age_f,
        "vehicle_age_factor": veh_f,
        "duration_discount_pct": round(discount * 100, 2),
        "discount_amount": discount_amount,
        "subtotal": round(base_total, 2),
    }

    return {
        "price_per_day": price_per_day,
        "base_price": round(base_total, 2),
        "total_price": total,
        "breakdown": breakdown,
    }


# ----------------------- ROUTES -----------------------

@api_router.get("/")
async def root():
    return {"message": "Volaria API", "status": "ok"}


@api_router.post("/quote", response_model=QuoteResponse)
async def create_quote(req: QuoteRequest):
    pricing = calculate_quote(req)
    quote_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    doc = {
        "id": quote_id,
        "brand": req.brand,
        "model": req.model,
        "year": req.year,
        "license_plate": req.license_plate.upper(),
        "driver_age": req.driver_age,
        "days": req.days,
        "car_category": req.car_category,
        "coverage": req.coverage,
        "email": req.email,
        "base_price": pricing["base_price"],
        "total_price": pricing["total_price"],
        "price_per_day": pricing["price_per_day"],
        "breakdown": pricing["breakdown"],
        "created_at": now.isoformat(),
    }
    await db.quotes.insert_one(doc.copy())

    return QuoteResponse(
        id=quote_id,
        brand=req.brand,
        model=req.model,
        year=req.year,
        license_plate=doc["license_plate"],
        driver_age=req.driver_age,
        days=req.days,
        car_category=req.car_category,
        coverage=req.coverage,
        base_price=pricing["base_price"],
        total_price=pricing["total_price"],
        price_per_day=pricing["price_per_day"],
        breakdown=pricing["breakdown"],
        created_at=now,
    )


@api_router.get("/quote/{quote_id}", response_model=QuoteResponse)
async def get_quote(quote_id: str):
    doc = await db.quotes.find_one({"id": quote_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Quote not found")
    if isinstance(doc.get("created_at"), str):
        doc["created_at"] = datetime.fromisoformat(doc["created_at"])
    return QuoteResponse(**doc)


@api_router.post("/leads", response_model=LeadResponse)
async def create_lead(req: LeadRequest):
    lead_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    doc = {
        "id": lead_id,
        "name": req.name,
        "email": req.email,
        "phone": req.phone,
        "message": req.message,
        "created_at": now.isoformat(),
    }
    await db.leads.insert_one(doc.copy())
    return LeadResponse(
        id=lead_id,
        name=req.name,
        email=req.email,
        phone=req.phone,
        message=req.message,
        created_at=now,
    )


@api_router.get("/plans")
async def get_plans():
    """Static plan info for the comparison section."""
    return {
        "plans": [
            {"days": 1, "label_es": "1 día", "label_en": "1 day", "popular": False},
            {"days": 3, "label_es": "3 días", "label_en": "3 days", "popular": False},
            {"days": 7, "label_es": "7 días", "label_en": "7 days", "popular": True},
            {"days": 15, "label_es": "15 días", "label_en": "15 days", "popular": False},
            {"days": 30, "label_es": "30 días", "label_en": "30 days", "popular": False},
        ]
    }


# ----------------------- PAYMENTS -----------------------

STRIPE_API_KEY = os.environ.get("STRIPE_API_KEY", "")


class CheckoutSessionCreate(BaseModel):
    quote_id: str
    origin_url: str
    customer_email: Optional[EmailStr] = None


class BankTransferCreate(BaseModel):
    quote_id: str
    holder_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: Optional[str] = Field(default=None, max_length=30)


def _bank_info() -> dict:
    return {
        "iban": os.environ.get("BANK_IBAN", ""),
        "beneficiary": os.environ.get("BANK_BENEFICIARY", ""),
        "bic": os.environ.get("BANK_BIC", ""),
    }


def _gen_reference() -> str:
    return "VOL-" + secrets.token_hex(4).upper()


@api_router.get("/payments/bank-info")
async def bank_info():
    return _bank_info()


@api_router.post("/checkout/session")
async def create_checkout_session(req: CheckoutSessionCreate, request: Request):
    quote = await db.quotes.find_one({"id": req.quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")

    amount = float(quote["total_price"])  # backend-defined amount
    currency = "eur"

    host_url = str(request.base_url).rstrip("/")
    webhook_url = f"{host_url}/api/webhook/stripe"
    stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)

    origin = req.origin_url.rstrip("/")
    success_url = f"{origin}/?session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{origin}/?cancelled=1"

    metadata = {
        "quote_id": req.quote_id,
        "brand": str(quote.get("brand", "")),
        "model": str(quote.get("model", "")),
        "days": str(quote.get("days", "")),
        "source": "volaria_web",
    }

    checkout_request = CheckoutSessionRequest(
        amount=amount,
        currency=currency,
        success_url=success_url,
        cancel_url=cancel_url,
        metadata=metadata,
    )

    try:
        session = await stripe_checkout.create_checkout_session(checkout_request)
    except Exception as e:
        logger.exception("Stripe checkout creation failed")
        raise HTTPException(status_code=500, detail=f"Payment provider error: {e}")

    now = datetime.now(timezone.utc)
    txn_doc = {
        "id": str(uuid.uuid4()),
        "session_id": session.session_id,
        "quote_id": req.quote_id,
        "amount": amount,
        "currency": currency,
        "method": "card",
        "status": "initiated",
        "payment_status": "pending",
        "metadata": metadata,
        "customer_email": req.customer_email,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    await db.payment_transactions.insert_one(txn_doc.copy())

    return {"url": session.url, "session_id": session.session_id, "amount": amount, "currency": currency}


@api_router.get("/checkout/status/{session_id}")
async def checkout_status(session_id: str, request: Request):
    txn = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    # If already finalized, just return
    if txn.get("payment_status") == "paid":
        return {
            "status": txn.get("status"),
            "payment_status": txn.get("payment_status"),
            "amount_total": int(round(txn["amount"] * 100)),
            "currency": txn["currency"],
            "metadata": txn.get("metadata", {}),
        }

    host_url = str(request.base_url).rstrip("/")
    webhook_url = f"{host_url}/api/webhook/stripe"
    stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)

    try:
        stripe_status = await stripe_checkout.get_checkout_status(session_id)
    except Exception as e:
        # Stripe API transient error or unfinalized session: return stored state
        logger.warning("Stripe status fetch failed for %s: %s", session_id, e)
        return {
            "status": txn.get("status", "pending"),
            "payment_status": txn.get("payment_status", "pending"),
            "amount_total": int(round(txn["amount"] * 100)),
            "currency": txn["currency"],
            "metadata": txn.get("metadata", {}),
        }

    new_status = stripe_status.status
    new_payment_status = stripe_status.payment_status

    # Update only if change AND not already paid
    if txn.get("payment_status") != "paid":
        await db.payment_transactions.update_one(
            {"session_id": session_id},
            {"$set": {
                "status": new_status,
                "payment_status": new_payment_status,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }},
        )

        if new_payment_status == "paid":
            # Create policy once
            existing = await db.policies.find_one({"session_id": session_id}, {"_id": 0})
            if not existing:
                policy = {
                    "id": str(uuid.uuid4()),
                    "reference": _gen_reference(),
                    "quote_id": txn["quote_id"],
                    "session_id": session_id,
                    "amount": txn["amount"],
                    "currency": txn["currency"],
                    "method": "card",
                    "status": "active",
                    "email": txn.get("customer_email"),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                await db.policies.insert_one(policy.copy())

                recipient = txn.get("customer_email")
                if recipient:
                    quote = await db.quotes.find_one({"id": txn["quote_id"]}, {"_id": 0}) or {}
                    html = email_service.policy_confirmation_html(policy, quote)
                    await email_service.send_email(recipient, "Tu póliza está activa · Volaria", html)

    return {
        "status": new_status,
        "payment_status": new_payment_status,
        "amount_total": stripe_status.amount_total,
        "currency": stripe_status.currency,
        "metadata": stripe_status.metadata,
    }


@api_router.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    body = await request.body()
    signature = request.headers.get("Stripe-Signature", "")
    host_url = str(request.base_url).rstrip("/")
    webhook_url = f"{host_url}/api/webhook/stripe"
    stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)

    try:
        event = await stripe_checkout.handle_webhook(body, signature)
    except Exception as e:
        logger.exception("Stripe webhook parse error")
        raise HTTPException(status_code=400, detail=f"Webhook error: {e}")

    if event and getattr(event, "session_id", None):
        await db.payment_transactions.update_one(
            {"session_id": event.session_id},
            {"$set": {
                "payment_status": event.payment_status,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }},
        )
        if event.payment_status == "paid":
            txn = await db.payment_transactions.find_one({"session_id": event.session_id}, {"_id": 0})
            if txn:
                existing = await db.policies.find_one({"session_id": event.session_id}, {"_id": 0})
                if not existing:
                    policy = {
                        "id": str(uuid.uuid4()),
                        "reference": _gen_reference(),
                        "quote_id": txn["quote_id"],
                        "session_id": event.session_id,
                        "amount": txn["amount"],
                        "currency": txn["currency"],
                        "method": "card",
                        "status": "active",
                        "email": txn.get("customer_email"),
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                    await db.policies.insert_one(policy.copy())

                    recipient = txn.get("customer_email")
                    if recipient:
                        quote = await db.quotes.find_one({"id": txn["quote_id"]}, {"_id": 0}) or {}
                        html = email_service.policy_confirmation_html(policy, quote)
                        await email_service.send_email(recipient, "Tu póliza está activa · Volaria", html)

    return {"received": True}


@api_router.post("/payments/bank-transfer")
async def create_bank_transfer(req: BankTransferCreate):
    quote = await db.quotes.find_one({"id": req.quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")

    reference = _gen_reference()
    now = datetime.now(timezone.utc)
    amount = float(quote["total_price"])
    bank = _bank_info()

    txn_doc = {
        "id": str(uuid.uuid4()),
        "session_id": None,
        "quote_id": req.quote_id,
        "amount": amount,
        "currency": "eur",
        "method": "bank_transfer",
        "status": "awaiting_transfer",
        "payment_status": "pending",
        "reference": reference,
        "metadata": {
            "holder_name": req.holder_name,
            "email": req.email,
            "phone": req.phone,
            "quote_id": req.quote_id,
        },
        "customer_email": req.email,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    await db.payment_transactions.insert_one(txn_doc.copy())

    pending_policy = {
        "id": str(uuid.uuid4()),
        "reference": reference,
        "quote_id": req.quote_id,
        "session_id": None,
        "amount": amount,
        "currency": "eur",
        "method": "bank_transfer",
        "status": "pending_payment",
        "holder_name": req.holder_name,
        "email": req.email,
        "phone": req.phone,
        "created_at": now.isoformat(),
    }
    await db.policies.insert_one(pending_policy.copy())

    # Email bank instructions
    html = email_service.bank_instructions_html(pending_policy, quote, bank)
    await email_service.send_email(req.email, f"Datos de transferencia {reference} · Volaria", html)

    return {
        "reference": reference,
        "amount": amount,
        "currency": "eur",
        "iban": bank["iban"],
        "beneficiary": bank["beneficiary"],
        "bic": bank["bic"],
        "status": "awaiting_transfer",
    }


# ----------------------- AUTH -----------------------


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


async def admin_required(request: Request) -> dict:
    return await auth_svc.get_current_admin(request, db)


def _set_access_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=60 * 60 * 8,
        path="/",
    )


@api_router.post("/auth/login")
async def admin_login(req: AdminLoginRequest, response: Response):
    email = req.email.lower().strip()
    user = await db.users.find_one({"email": email}, {"_id": 0})
    if not user or not auth_svc.verify_password(req.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    token = auth_svc.create_access_token(user["id"], email, user["role"])
    _set_access_cookie(response, token)
    return {
        "token": token,
        "user": {"id": user["id"], "email": email, "name": user.get("name", "Admin"), "role": user["role"]},
    }


@api_router.post("/auth/logout")
async def admin_logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}


@api_router.get("/auth/me")
async def auth_me(current=Depends(admin_required)):
    return current


# ----------------------- ADMIN DASHBOARD -----------------------


@api_router.get("/admin/stats")
async def admin_stats(current=Depends(admin_required)):
    total_policies = await db.policies.count_documents({})
    active_policies = await db.policies.count_documents({"status": "active"})
    pending_policies = await db.policies.count_documents({"status": "pending_payment"})
    total_leads = await db.leads.count_documents({})
    total_quotes = await db.quotes.count_documents({})
    pipeline = [
        {"$match": {"status": "active"}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}}},
    ]
    revenue_agg = await db.policies.aggregate(pipeline).to_list(1)
    revenue = revenue_agg[0]["total"] if revenue_agg else 0.0
    return {
        "policies_total": total_policies,
        "policies_active": active_policies,
        "policies_pending": pending_policies,
        "leads_total": total_leads,
        "quotes_total": total_quotes,
        "revenue_eur": round(float(revenue), 2),
    }


async def _hydrate_policy(policy: dict) -> dict:
    q = None
    if policy.get("quote_id"):
        q = await db.quotes.find_one({"id": policy["quote_id"]}, {"_id": 0})
    if q:
        policy["vehicle"] = f"{q.get('brand','')} {q.get('model','')}".strip()
        policy["license_plate"] = q.get("license_plate", "")
        policy["days"] = q.get("days", 0)
    return policy


@api_router.get("/admin/policies")
async def admin_policies(status: Optional[str] = None, current=Depends(admin_required)):
    query = {}
    if status:
        query["status"] = status
    docs = await db.policies.find(query, {"_id": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        await _hydrate_policy(d)
    return docs


@api_router.post("/admin/policies/{policy_id}/confirm")
async def admin_confirm_policy(policy_id: str, current=Depends(admin_required)):
    policy = await db.policies.find_one({"id": policy_id}, {"_id": 0})
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    if policy.get("status") == "active":
        return policy

    now = datetime.now(timezone.utc).isoformat()
    await db.policies.update_one(
        {"id": policy_id},
        {"$set": {"status": "active", "activated_at": now, "activated_by": current.get("email")}},
    )
    if policy.get("method") == "bank_transfer":
        await db.payment_transactions.update_one(
            {"reference": policy.get("reference")},
            {"$set": {"status": "complete", "payment_status": "paid", "updated_at": now}},
        )

    # Send confirmation email
    recipient = policy.get("email") or policy.get("customer_email")
    if recipient and policy.get("quote_id"):
        quote = await db.quotes.find_one({"id": policy["quote_id"]}, {"_id": 0}) or {}
        html = email_service.policy_confirmation_html(policy, quote)
        await email_service.send_email(recipient, "Tu póliza está activa · Volaria", html)

    updated = await db.policies.find_one({"id": policy_id}, {"_id": 0})
    return await _hydrate_policy(updated)


class PolicyCancelRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)


@api_router.post("/admin/policies/{policy_id}/cancel")
async def admin_cancel_policy(policy_id: str, body: PolicyCancelRequest, current=Depends(admin_required)):
    policy = await db.policies.find_one({"id": policy_id}, {"_id": 0})
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    now = datetime.now(timezone.utc).isoformat()
    await db.policies.update_one(
        {"id": policy_id},
        {"$set": {
            "status": "cancelled",
            "cancelled_at": now,
            "cancelled_by": current.get("email"),
            "cancel_reason": body.reason,
        }},
    )
    updated = await db.policies.find_one({"id": policy_id}, {"_id": 0})
    return await _hydrate_policy(updated)


@api_router.get("/admin/leads")
async def admin_leads(current=Depends(admin_required)):
    docs = await db.leads.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


# ----------------------- PUBLIC CERTIFICATE -----------------------


@api_router.get("/policies/{reference}/certificate", response_class=HTMLResponse)
async def policy_certificate(reference: str):
    policy = await db.policies.find_one({"reference": reference.upper()}, {"_id": 0})
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    quote = {}
    if policy.get("quote_id"):
        quote = await db.quotes.find_one({"id": policy["quote_id"]}, {"_id": 0}) or {}
    html = policy_certificate_html(policy, quote)
    return HTMLResponse(content=html, status_code=200)


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)


async def seed_admin():
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@volaria.com").lower().strip()
    admin_password = os.environ.get("ADMIN_PASSWORD", "admin123")
    existing = await db.users.find_one({"email": admin_email}, {"_id": 0})
    if not existing:
        await db.users.insert_one({
            "id": str(uuid.uuid4()),
            "email": admin_email,
            "name": "Admin",
            "role": "admin",
            "password_hash": auth_svc.hash_password(admin_password),
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        logger.info("Seeded admin user: %s", admin_email)
    elif not auth_svc.verify_password(admin_password, existing.get("password_hash", "")):
        await db.users.update_one(
            {"email": admin_email},
            {"$set": {"password_hash": auth_svc.hash_password(admin_password)}},
        )
        logger.info("Updated admin password for %s", admin_email)


@app.on_event("startup")
async def _startup():
    try:
        await db.users.create_index("email", unique=True)
        await db.policies.create_index("reference")
        await db.policies.create_index("status")
        await db.payment_transactions.create_index("session_id")
        await seed_admin()
    except Exception as e:
        logger.exception("Startup init failed: %s", e)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
