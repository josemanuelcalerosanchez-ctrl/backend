"""Backend API tests for Volaria temporal car insurance."""
import os
import pytest
import requests
from pathlib import Path
from dotenv import load_dotenv

# Load frontend .env to pick REACT_APP_BACKEND_URL
load_dotenv(Path(__file__).resolve().parents[2] / "frontend" / ".env")

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------- ROOT & PLANS ----------
def test_root(client):
    r = client.get(f"{API}/")
    assert r.status_code == 200
    assert r.json().get("status") == "ok"


def test_plans(client):
    r = client.get(f"{API}/plans")
    assert r.status_code == 200
    data = r.json()
    assert "plans" in data
    days = [p["days"] for p in data["plans"]]
    assert days == [1, 3, 7, 15, 30]
    # popular flag on 7 days
    seven = next(p for p in data["plans"] if p["days"] == 7)
    assert seven["popular"] is True


# ---------- QUOTE ----------
VALID_QUOTE = {
    "brand": "Toyota",
    "model": "Corolla",
    "year": 2020,
    "license_plate": "abc123",
    "driver_age": 30,
    "days": 7,
    "car_category": "standard",
    "coverage": "third_party_plus",
    "email": "test@example.com",
}


def test_create_quote_valid(client):
    r = client.post(f"{API}/quote", json=VALID_QUOTE)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "id" in data
    assert data["total_price"] > 0
    assert data["base_price"] > 0
    assert data["price_per_day"] > 0
    assert data["license_plate"] == "ABC123"  # uppercased
    assert "breakdown" in data
    bd = data["breakdown"]
    for k in ("base_per_day", "category_multiplier", "coverage_multiplier",
              "driver_age_factor", "vehicle_age_factor", "duration_discount_pct",
              "discount_amount", "subtotal"):
        assert k in bd, f"missing {k}"


def test_get_quote_by_id(client):
    r = client.post(f"{API}/quote", json=VALID_QUOTE)
    qid = r.json()["id"]
    g = client.get(f"{API}/quote/{qid}")
    assert g.status_code == 200
    assert g.json()["id"] == qid
    assert g.json()["brand"] == "Toyota"


def test_get_quote_not_found(client):
    r = client.get(f"{API}/quote/nonexistent-id-xxx")
    assert r.status_code == 404


@pytest.mark.parametrize("field,value", [
    ("driver_age", 17),
    ("year", 1970),
    ("days", 31),
    ("days", 0),
    ("driver_age", 100),
])
def test_quote_validation_fails(client, field, value):
    payload = {**VALID_QUOTE, field: value}
    r = client.post(f"{API}/quote", json=payload)
    assert r.status_code == 422, f"Expected 422 for {field}={value}, got {r.status_code}"


def test_quote_missing_required(client):
    payload = {k: v for k, v in VALID_QUOTE.items() if k != "brand"}
    r = client.post(f"{API}/quote", json=payload)
    assert r.status_code == 422


# ---------- PRICING LOGIC ----------
def test_duration_30_days_discount(client):
    payload = {**VALID_QUOTE, "days": 30}
    r = client.post(f"{API}/quote", json=payload)
    assert r.status_code == 200
    assert r.json()["breakdown"]["duration_discount_pct"] == 22.0


def test_young_driver_surcharge(client):
    young = client.post(f"{API}/quote", json={**VALID_QUOTE, "driver_age": 22}).json()
    adult = client.post(f"{API}/quote", json={**VALID_QUOTE, "driver_age": 30}).json()
    assert young["breakdown"]["driver_age_factor"] == 1.30
    assert adult["breakdown"]["driver_age_factor"] == 1.0
    assert young["total_price"] > adult["total_price"]


def test_allrisk_greater_than_basic(client):
    basic = client.post(f"{API}/quote", json={**VALID_QUOTE, "coverage": "basic"}).json()
    allr = client.post(f"{API}/quote", json={**VALID_QUOTE, "coverage": "all_risk"}).json()
    assert allr["total_price"] > basic["total_price"]


# ---------- LEADS ----------
def test_create_lead_valid(client):
    payload = {
        "name": "TEST_John",
        "email": "TEST_john@example.com",
        "phone": "+34 600000000",
        "message": "Hello",
    }
    r = client.post(f"{API}/leads", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == payload["name"]
    assert data["email"] == payload["email"]
    assert "id" in data


def test_lead_missing_email(client):
    r = client.post(f"{API}/leads", json={"name": "X"})
    assert r.status_code == 422


def test_lead_invalid_email(client):
    r = client.post(f"{API}/leads", json={"name": "X", "email": "notanemail"})
    assert r.status_code == 422


# ---------- PAYMENTS: BANK INFO ----------
def test_bank_info(client):
    r = client.get(f"{API}/payments/bank-info")
    assert r.status_code == 200
    data = r.json()
    for k in ("iban", "beneficiary", "bic"):
        assert k in data and data[k]


# ---------- PAYMENTS: STRIPE CHECKOUT ----------
@pytest.fixture(scope="module")
def quote_id(client):
    r = client.post(f"{API}/quote", json=VALID_QUOTE)
    assert r.status_code == 200
    return r.json()["id"]


def test_checkout_session_valid(client, quote_id):
    payload = {"quote_id": quote_id, "origin_url": BASE_URL}
    r = client.post(f"{API}/checkout/session", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "url" in data and "session_id" in data
    assert "checkout.stripe.com" in data["url"]
    assert data["currency"] == "eur"
    assert data["amount"] > 0
    # store for next test
    pytest.session_id = data["session_id"]
    pytest.checkout_amount = data["amount"]


def test_checkout_session_amount_from_backend(client, quote_id):
    """Security: amount from quote, frontend cannot manipulate."""
    q = client.get(f"{API}/quote/{quote_id}").json()
    assert pytest.checkout_amount == q["total_price"]


def test_checkout_session_quote_not_found(client):
    payload = {"quote_id": "does-not-exist-xxx", "origin_url": BASE_URL}
    r = client.post(f"{API}/checkout/session", json=payload)
    assert r.status_code == 404


def test_checkout_status(client):
    sid = getattr(pytest, "session_id", None)
    assert sid, "session_id should be set by previous test"
    r = client.get(f"{API}/checkout/status/{sid}")
    assert r.status_code == 200
    data = r.json()
    assert "payment_status" in data
    assert "status" in data
    # Unpaid is OK
    assert data["payment_status"] in ("unpaid", "pending", "paid")


def test_checkout_status_not_found(client):
    r = client.get(f"{API}/checkout/status/cs_invalid_xxxx")
    assert r.status_code == 404


# ---------- PAYMENTS: BANK TRANSFER ----------
import re


def test_bank_transfer_valid(client, quote_id):
    payload = {
        "quote_id": quote_id,
        "holder_name": "TEST_Holder",
        "email": "test_holder@example.com",
        "phone": "+34600111222",
    }
    r = client.post(f"{API}/payments/bank-transfer", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert re.match(r"^VOL-[0-9A-F]{8}$", data["reference"]), data["reference"]
    assert data["currency"] == "eur"
    assert data["amount"] > 0
    assert data["status"] == "awaiting_transfer"
    for k in ("iban", "beneficiary", "bic"):
        assert data[k]


def test_bank_transfer_invalid_email(client, quote_id):
    payload = {"quote_id": quote_id, "holder_name": "X", "email": "notanemail"}
    r = client.post(f"{API}/payments/bank-transfer", json=payload)
    assert r.status_code == 422


def test_bank_transfer_quote_not_found(client):
    payload = {"quote_id": "no-such-quote", "holder_name": "X", "email": "x@y.com"}
    r = client.post(f"{API}/payments/bank-transfer", json=payload)
    assert r.status_code == 404


# ---------- AUTH ----------
ADMIN_EMAIL = "admin@volaria.com"
ADMIN_PASSWORD = "VolariaAdmin!2026"


@pytest.fixture(scope="module")
def admin_token(client):
    r = client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    data = r.json()
    assert "token" in data and data["token"]
    assert data["user"]["role"] == "admin"
    assert data["user"]["email"] == ADMIN_EMAIL
    # cookie set
    assert "access_token" in r.cookies or any("access_token" in c for c in r.headers.get("set-cookie", ""))
    return data["token"]


@pytest.fixture(scope="module")
def admin_client(admin_token):
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json", "Authorization": f"Bearer {admin_token}"})
    return s


def test_auth_login_success(client):
    r = client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    data = r.json()
    assert data["user"]["role"] == "admin"
    assert isinstance(data["token"], str) and len(data["token"]) > 10


def test_auth_login_wrong_password(client):
    r = client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": "WRONG_XXX"})
    assert r.status_code == 401


def test_auth_me_requires_token(client):
    s = requests.Session()  # fresh, no cookies
    r = s.get(f"{API}/auth/me")
    assert r.status_code == 401


def test_auth_me_with_bearer(admin_client):
    r = admin_client.get(f"{API}/auth/me")
    assert r.status_code == 200
    me = r.json()
    assert me["email"] == ADMIN_EMAIL
    assert me["role"] == "admin"
    assert "password_hash" not in me


def test_auth_logout_deletes_cookie(client):
    # login first to get cookie
    client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    r = client.post(f"{API}/auth/logout")
    assert r.status_code == 200
    # response should ask to clear cookie
    set_cookie = r.headers.get("set-cookie", "")
    assert "access_token" in set_cookie


# ---------- ADMIN ----------
def test_admin_stats_requires_auth(client):
    s = requests.Session()
    r = s.get(f"{API}/admin/stats")
    assert r.status_code == 401


def test_admin_stats(admin_client):
    r = admin_client.get(f"{API}/admin/stats")
    assert r.status_code == 200
    data = r.json()
    for k in ("policies_total", "policies_active", "policies_pending",
              "leads_total", "quotes_total", "revenue_eur"):
        assert k in data
    assert isinstance(data["policies_total"], int)
    assert isinstance(data["revenue_eur"], (int, float))


def test_admin_policies_list(admin_client):
    r = admin_client.get(f"{API}/admin/policies?status=pending_payment")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_admin_policies_no_auth(client):
    s = requests.Session()
    r = s.get(f"{API}/admin/policies")
    assert r.status_code == 401


def _create_pending_policy(client):
    # fresh quote
    q = client.post(f"{API}/quote", json=VALID_QUOTE).json()
    bt = client.post(f"{API}/payments/bank-transfer", json={
        "quote_id": q["id"],
        "holder_name": "TEST_AdminFlow",
        "email": "test_adminflow@example.com",
        "phone": "+34600333444",
    }).json()
    return bt["reference"], q["id"]


def test_admin_confirm_policy(client, admin_client):
    ref, _ = _create_pending_policy(client)
    # find policy id by reference
    listed = admin_client.get(f"{API}/admin/policies?status=pending_payment").json()
    policy = next((p for p in listed if p["reference"] == ref), None)
    assert policy, f"Policy {ref} not found in pending list"
    pid = policy["id"]
    # hydration
    assert "vehicle" in policy and "Toyota" in policy["vehicle"]
    assert policy.get("license_plate") == "ABC123"
    assert policy.get("days") == 7

    r = admin_client.post(f"{API}/admin/policies/{pid}/confirm")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "active"
    assert data.get("activated_at")

    # idempotent
    r2 = admin_client.post(f"{API}/admin/policies/{pid}/confirm")
    assert r2.status_code == 200
    assert r2.json()["status"] == "active"


def test_admin_confirm_policy_not_found(admin_client):
    r = admin_client.post(f"{API}/admin/policies/nonexistent-xxx/confirm")
    assert r.status_code == 404


def test_admin_cancel_policy(client, admin_client):
    ref, _ = _create_pending_policy(client)
    listed = admin_client.get(f"{API}/admin/policies?status=pending_payment").json()
    policy = next((p for p in listed if p["reference"] == ref), None)
    assert policy
    pid = policy["id"]
    r = admin_client.post(f"{API}/admin/policies/{pid}/cancel", json={"reason": "TEST_cancel_reason"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "cancelled"
    assert data.get("cancel_reason") == "TEST_cancel_reason"


def test_admin_confirm_no_auth(client):
    s = requests.Session()
    r = s.post(f"{API}/admin/policies/anything/confirm")
    assert r.status_code == 401


# ---------- Email graceful no-op ----------
def test_bank_transfer_does_not_raise_with_disabled_email(client):
    """When RESEND_API_KEY empty, bank-transfer still returns 200."""
    q = client.post(f"{API}/quote", json=VALID_QUOTE).json()
    r = client.post(f"{API}/payments/bank-transfer", json={
        "quote_id": q["id"],
        "holder_name": "TEST_EmailDisabled",
        "email": "test_emaildisabled@example.com",
    })
    assert r.status_code == 200



# ---------- Public certificate ----------
def test_policy_certificate_html(client):
    """Create a bank-transfer policy and fetch its HTML certificate."""
    q = client.post(f"{API}/quote", json=VALID_QUOTE).json()
    bt = client.post(f"{API}/payments/bank-transfer", json={
        "quote_id": q["id"],
        "holder_name": "TEST_Cert Holder",
        "email": "test_cert@example.com",
    }).json()
    ref = bt["reference"]
    r = client.get(f"{API}/policies/{ref}/certificate")
    assert r.status_code == 200
    assert "text/html" in r.headers.get("content-type", "")
    assert ref in r.text
    assert VALID_QUOTE["brand"] in r.text
    assert VALID_QUOTE["license_plate"].upper() in r.text


def test_policy_certificate_not_found(client):
    r = client.get(f"{API}/policies/VOL-NOTEXIST/certificate")
    assert r.status_code == 404
