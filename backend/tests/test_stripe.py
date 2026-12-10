import pathlib, tempfile
from types import SimpleNamespace as NS
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()
from app.services import billing

calls = []
class FakeClient:
    class v1:
        class refunds:
            @staticmethod
            def create(p): calls.append(("refund", p)); return NS(id="re_1")
        class billing_portal:
            class sessions:
                @staticmethod
                def create(p): calls.append(("portal", p)); return NS(url="https://portal.example/x")
        class checkout:
            class sessions:
                @staticmethod
                def create(p): calls.append(("checkout", p)); return NS(url="https://checkout.example/x")
billing._client = lambda s: FakeClient()
settings = NS(STRIPE_SECRET_KEY="sk_test_x")

u = db.user_store.create("sub", "a@b.c", "A", None)
pkg = {"id": "popular", "name": "Popular", "credits": 550, "price_cents": 1999}

# 1) first checkout asks Stripe to create a customer + invoice; no stored customer yet
billing.create_checkout_session(settings, u, pkg, "https://app.example")
c = calls[-1][1]
assert c["customer_email"] == "a@b.c" and c["customer_creation"] == "always" and "customer" not in c
assert c["invoice_creation"] == {"enabled": True}

# 2) webhook fulfillment stores customer + payment intent
event = NS(id="evt_1", data=NS(object=NS(
    id="cs_1", customer="cus_1", payment_intent="pi_1", amount_total=1999,
    metadata={"user_id": u["id"], "package_id": "popular", "credits": "550", "price_cents": "1999", "discount_percent": "0"})))
billing.fulfill_checkout_session(event)
u2 = db.user_store.get(u["id"])
assert u2["stripe_customer_id"] == "cus_1", u2
p = db.credit_store.list_purchases(u["id"])[0]
assert p["stripe_payment_intent"] == "pi_1" and p["status"] == "completed"
balance_after_buy = db.credit_store.get_balance(u["id"])
assert balance_after_buy >= 550

# 3) second checkout reuses the customer
billing.create_checkout_session(settings, u2, pkg, "https://app.example")
c = calls[-1][1]
assert c["customer"] == "cus_1" and "customer_email" not in c

# 4) portal
assert billing.create_portal_session(settings, u2, "https://app.example") == "https://portal.example/x"
try:
    billing.create_portal_session(settings, u, "https://app.example"); raise SystemExit("portal should need a customer")
except billing.BillingError: pass

# 5) refund: user already spent 500 of the 550 -> only the remaining balance is clawed back
db.credit_store.deduct(u["id"], balance_after_buy - 50, reason="spend")
res = billing.refund_purchase(settings, p["id"])
print(res)
assert res["refunded_cents"] == 1999 and res["credits_clawed_back"] == 50
assert db.credit_store.get_balance(u["id"]) == 0
assert calls[-1] == ("refund", {"payment_intent": "pi_1"})
assert db.credit_store.get_purchase(p["id"])["status"] == "refunded"
assert db.credit_store.revenue_summary()["total_revenue_cents"] == 0

# 6) no double refund; legacy purchase without payment intent is rejected
try:
    billing.refund_purchase(settings, p["id"]); raise SystemExit("double refund")
except billing.BillingError as e: print("ok:", e)
legacy = db.credit_store.record_purchase(u["id"], "starter", 100, 499, "cs_old", "completed")
n = len(calls)
try:
    billing.refund_purchase(settings, legacy["id"]); raise SystemExit("legacy refund")
except billing.BillingError as e: print("ok:", str(e)[:60])
assert len(calls) == n, "Stripe must not be called for a legacy purchase"
print("ALL OK")
