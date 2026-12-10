"""Paddle billing logic against a throwaway DB with Paddle's HTTP API replaced by a fake. Covers: checkout body,
referral discount, fulfillment idempotency + race, ownership check on browser-confirm, webhook signature
(valid / forged / tampered / stale), webhook idempotency, refund approval (webhook + re-check), clawback cap,
portal, and that Stripe-only code refuses Paddle purchases."""
import asyncio, hashlib, hmac, json, pathlib, tempfile, time
from types import SimpleNamespace as NS
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()
from app.services import paddle, billing

S = NS(PADDLE_API_KEY="pdl_sdbx_apikey_x", PADDLE_CLIENT_TOKEN="test_tok", PADDLE_ENVIRONMENT="sandbox",
       PADDLE_WEBHOOK_SECRET="pdl_ntfset_secret", FRONTEND_URL="http://localhost:5174")

calls = []
store = {}      # fake Paddle: transactions by id
adjustments = []  # fake Paddle: refund adjustments

async def fake_request(settings, method, path, **kw):
    calls.append((method, path, kw))
    if method == "POST" and path == "/transactions":
        tid = f"txn_{len(store)+1:04d}"
        store[tid] = {"id": tid, "status": "ready", "custom_data": kw["json"]["custom_data"], "customer_id": None}
        return {"data": {"id": tid}}
    if method == "GET" and path.startswith("/transactions/"):
        return {"data": store[path.rsplit("/", 1)[1]]}
    if method == "POST" and path == "/adjustments":
        adjustments.append({"id": f"adj_{len(adjustments)+1}", "action": "refund", "status": "pending_approval", "transaction_id": kw["json"]["transaction_id"]})
        return {"data": adjustments[-1]}
    if method == "GET" and path == "/adjustments":
        return {"data": [a for a in adjustments if a["transaction_id"] == kw["params"]["transaction_id"]]}
    if method == "POST" and path.endswith("/portal-sessions"):
        return {"data": {"urls": {"general": {"overview": "https://sandbox-customer-portal.paddle.com/x"}}}}
    raise AssertionError((method, path))
paddle._request = fake_request
run = asyncio.run

# users: A (referred by R), R (referrer), B (other)
R = db.user_store.create("r", "r@x.com", "R", None)
A = db.user_store.create("a", "a@x.com", "A", None, referred_by=R["id"])
B = db.user_store.create("b", "b@x.com", "B", None)
for u_ in (R, A, B):
    db.credit_store.grant(u_["id"], 25, reason="signup_bonus")   # the OAuth callback does this on first login
pkg = {"id": "popular", "name": "Popular", "credits": 550, "price_cents": 1999}

# 1) checkout body: referred first-time buyer gets the discount; server-set custom_data; non-catalog price
out = run(paddle.create_transaction(S, db.user_store.get(A["id"]), pkg))
body = calls[-1][2]["json"]
assert out["provider"] == "paddle" and out["transaction_id"].startswith("txn_") and out["client_token"] == "test_tok" and out["environment"] == "sandbox"
assert body["items"][0]["price"]["unit_price"] == {"amount": str(round(1999 * 0.85)), "currency_code": "USD"}, body
assert body["custom_data"]["user_id"] == A["id"] and body["custom_data"]["credits"] == "550"
print("checkout ok: referral price", body["items"][0]["price"]["unit_price"]["amount"])
tid = out["transaction_id"]

# 2) not paid yet -> nothing credited
assert paddle.fulfill(store[tid]) is False and db.credit_store.get_balance(A["id"]) == 25
# 3) browser-confirm refuses someone else's transaction
store[tid]["status"] = "paid"; store[tid]["customer_id"] = "ctm_A"
try:
    run(paddle.confirm_transaction(S, db.user_store.get(B["id"]), tid)); raise SystemExit("ownership not enforced")
except billing.BillingError: pass
try:
    run(paddle.confirm_transaction(S, db.user_store.get(A["id"]), "not-a-txn")); raise SystemExit("bad id accepted")
except billing.BillingError: pass
print("ownership/validation ok")

# 4) confirm credits once; webhook for the same transaction does not double-credit (race-safe)
r1 = run(paddle.confirm_transaction(S, db.user_store.get(A["id"]), tid))
assert r1["credited"] is True and db.credit_store.get_balance(A["id"]) == 25 + 550, db.credit_store.get_balance(A["id"])
event = {"event_id": "evt_1", "event_type": "transaction.completed", "data": {**store[tid], "status": "completed"}}
paddle.handle_event(event); paddle.handle_event(event)               # duplicate delivery
r2 = run(paddle.confirm_transaction(S, db.user_store.get(A["id"]), tid))  # browser asks again
assert db.credit_store.get_balance(A["id"]) == 575, "double credit!"
assert len(db.credit_store.list_purchases(A["id"])) == 1
p = db.credit_store.list_purchases(A["id"])[0]
assert p["provider"] == "paddle" and p["stripe_session_id"] == tid and p["status"] == "completed"
assert db.user_store.get(A["id"])["paddle_customer_id"] == "ctm_A"
assert db.credit_store.get_balance(R["id"]) > 25, "referrer bonus not paid"
print("fulfillment idempotent ok; balance", db.credit_store.get_balance(A["id"]), "| referrer", db.credit_store.get_balance(R["id"]))

# 5) webhook signature
body_bytes = json.dumps(event).encode()
def sign(secret, ts, raw): return f"ts={ts};h1=" + hmac.new(secret.encode(), str(ts).encode() + b":" + raw, hashlib.sha256).hexdigest()
now = int(time.time())
assert paddle.verify_webhook(S, body_bytes, sign(S.PADDLE_WEBHOOK_SECRET, now, body_bytes)) is True
assert paddle.verify_webhook(S, body_bytes, sign("wrong-secret", now, body_bytes)) is False
assert paddle.verify_webhook(S, body_bytes + b" ", sign(S.PADDLE_WEBHOOK_SECRET, now, body_bytes)) is False   # tampered body
assert paddle.verify_webhook(S, body_bytes, sign(S.PADDLE_WEBHOOK_SECRET, now - 3600, body_bytes)) is False   # replayed/stale
assert paddle.verify_webhook(S, body_bytes, "garbage") is False and paddle.verify_webhook(S, body_bytes, "") is False
assert paddle.verify_webhook(NS(**{**S.__dict__, "PADDLE_WEBHOOK_SECRET": ""}), body_bytes, sign("", now, body_bytes)) is False
print("webhook signature ok (valid / forged / tampered / stale / empty)")

# 6) Stripe-only code must refuse a Paddle purchase
try:
    billing.refund_purchase(NS(STRIPE_SECRET_KEY="sk_test_x"), p["id"]); raise SystemExit("stripe refunded a paddle purchase")
except billing.BillingError: pass

# 7) refund: user spent most credits -> only the remaining balance is clawed back; approval seen via re-check
db.credit_store.deduct(A["id"], 500, reason="spend")           # 75 left
res = run(paddle.refund_purchase(S, db.credit_store.get_purchase(p["id"])))
assert res["refund_status"] == "pending_approval" and db.credit_store.get_purchase(p["id"])["status"] == "refund_pending"
assert db.credit_store.get_balance(A["id"]) == 75, "credits taken before approval"
res = run(paddle.refund_purchase(S, db.credit_store.get_purchase(p["id"])))      # still pending
assert res["credits_clawed_back"] == 0 and db.credit_store.get_purchase(p["id"])["status"] == "refund_pending"
adjustments[0]["status"] = "approved"                                             # Paddle approves
res = run(paddle.refund_purchase(S, db.credit_store.get_purchase(p["id"])))
assert res["credits_clawed_back"] == 75 and db.credit_store.get_balance(A["id"]) == 0, res
assert db.credit_store.get_purchase(p["id"])["status"] == "refunded"
assert db.credit_store.revenue_summary()["total_revenue_cents"] == 0
# the late webhook for the same approval must not claw back twice
paddle.handle_event({"event_id": "evt_2", "event_type": "adjustment.updated", "data": {**adjustments[0], "action": "refund", "status": "approved"}})
assert db.credit_store.get_balance(A["id"]) == 0
try:
    run(paddle.refund_purchase(S, db.credit_store.get_purchase(p["id"]))); raise SystemExit("double refund")
except billing.BillingError: pass
print("refund flow ok (pending -> approved, capped clawback, no double)")

# 8) refund finished by the WEBHOOK path alone
out2 = run(paddle.create_transaction(S, db.user_store.get(B["id"]), pkg)); t2 = out2["transaction_id"]
store[t2]["status"] = "completed"; paddle.fulfill(store[t2])
p2 = db.credit_store.list_purchases(B["id"])[0]
run(paddle.refund_purchase(S, p2))
paddle.handle_event({"event_id": "evt_3", "event_type": "adjustment.updated", "data": {"id": "adj_x", "action": "refund", "status": "approved", "transaction_id": t2}})
assert db.credit_store.get_purchase(p2["id"])["status"] == "refunded" and db.credit_store.get_balance(B["id"]) == 25
print("refund via webhook ok")

# 9) portal needs a customer
try:
    run(paddle.create_portal_session(S, db.user_store.get(B["id"]))); raise SystemExit("portal without customer")
except billing.BillingError: pass
assert run(paddle.create_portal_session(S, db.user_store.get(A["id"]))).startswith("https://")
print("portal ok")

# 10) chargeback (customer disputes with their bank) -> credits taken back, capped, once
C = db.user_store.create("c", "c@x.com", "C", None); db.credit_store.grant(C["id"], 25, reason="signup_bonus")
t3 = run(paddle.create_transaction(S, db.user_store.get(C["id"]), pkg))["transaction_id"]
store[t3]["status"] = "completed"; paddle.fulfill(store[t3])
assert db.credit_store.get_balance(C["id"]) == 575
db.credit_store.deduct(C["id"], 500, reason="spend")   # customer already used most of it, then disputes
cb = {"id": "adj_cb", "action": "chargeback", "status": "approved", "transaction_id": t3}
paddle.handle_event({"event_id": "evt_cb", "event_type": "adjustment.created", "data": cb})
paddle.handle_event({"event_id": "evt_cb2", "event_type": "adjustment.updated", "data": cb})   # delivered again
pc = db.credit_store.list_purchases(C["id"])[0]
assert pc["status"] == "refunded" and db.credit_store.get_balance(C["id"]) == 0, (pc["status"], db.credit_store.get_balance(C["id"]))
assert db.credit_store.revenue_summary()["total_revenue_cents"] == 0
print("chargeback ok (credits clawed back to the balance cap, once)")

# 11) refund issued from Paddle's own dashboard (we never asked) is picked up by the webhook
D = db.user_store.create("d", "d@x.com", "D", None)
t4 = run(paddle.create_transaction(S, db.user_store.get(D["id"]), pkg))["transaction_id"]
store[t4]["status"] = "completed"; paddle.fulfill(store[t4])
paddle.handle_event({"event_id": "evt_dash", "event_type": "adjustment.updated", "data": {"action": "refund", "status": "approved", "transaction_id": t4}})
assert db.credit_store.list_purchases(D["id"])[0]["status"] == "refunded" and db.credit_store.get_balance(D["id"]) == 0
# a pending or rejected adjustment must NOT touch credits
E = db.user_store.create("e", "e@x.com", "E", None)
t5 = run(paddle.create_transaction(S, db.user_store.get(E["id"]), pkg))["transaction_id"]
store[t5]["status"] = "completed"; paddle.fulfill(store[t5])
for st in ("pending_approval", "rejected"):
    paddle.handle_event({"event_id": f"evt_{st}", "event_type": "adjustment.updated", "data": {"action": "refund", "status": st, "transaction_id": t5}})
assert db.credit_store.list_purchases(E["id"])[0]["status"] == "completed" and db.credit_store.get_balance(E["id"]) == 550
print("dashboard refund ok; pending/rejected adjustments change nothing")
print("ALL PADDLE LOGIC CHECKS PASSED")
