"""Customer self-service refund policy + mechanics, against a throwaway DB and a fake Paddle."""
import asyncio, pathlib, tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()
from app.services import paddle, refunds, billing

S = NS(PADDLE_API_KEY="k", PADDLE_CLIENT_TOKEN="t", PADDLE_ENVIRONMENT="sandbox", PADDLE_WEBHOOK_SECRET="s", FRONTEND_URL="x")
store, adjustments, fail_next = {}, [], {"on": False}

async def fake_request(settings, method, path, **kw):
    if method == "POST" and path == "/transactions":
        tid = f"txn_{len(store)+1:04d}"
        store[tid] = {"id": tid, "status": "completed", "custom_data": kw["json"]["custom_data"], "customer_id": "ctm_1"}
        return {"data": {"id": tid}}
    if method == "POST" and path == "/adjustments":
        if fail_next["on"]:
            raise billing.BillingError("provider down")
        adjustments.append({"id": f"adj_{len(adjustments)+1}", "action": "refund", "status": "pending_approval", "transaction_id": kw["json"]["transaction_id"]})
        return {"data": adjustments[-1]}
    if method == "GET" and path == "/adjustments":
        return {"data": [a for a in adjustments if a["transaction_id"] == kw["params"]["transaction_id"]]}
    raise AssertionError((method, path))
paddle._request = fake_request
run = asyncio.run
pkg = {"id": "starter", "name": "Starter", "credits": 100, "price_cents": 499}
mk = lambda email: db.user_store.create(email, f"{email}@x.com", email, None)

def buy(user, package=pkg):
    tid = run(paddle.create_transaction(S, db.user_store.get(user["id"]), package))["transaction_id"]
    paddle.fulfill(store[tid])
    return next(p for p in db.credit_store.list_purchases(user["id"]) if p["stripe_session_id"] == tid)

def req(user, p):
    return run(refunds.request_refund(S, db.user_store.get(user["id"]), p["id"]))

def refuses(user, p, snippet):
    try:
        req(user, p)
    except billing.BillingError as e:
        assert snippet.lower() in str(e).lower(), (snippet, str(e)); return
    raise SystemExit(f"expected refusal containing '{snippet}'")

bal = lambda u: db.credit_store.get_balance(u["id"])
st = lambda p: db.credit_store.get_purchase(p["id"])["status"]

# 1) happy path: unused pack -> credits held immediately, Paddle asked, status pending, can't be spent
U = mk("u"); db.credit_store.grant(U["id"], 25, reason="signup_bonus")
p = buy(U); assert bal(U) == 125 and refunds.evaluate(p) == (True, None)
res = req(U, p)
assert res["status"] == "requested" and st(p) == "refund_pending" and bal(U) == 25, (res, bal(U))
assert len(adjustments) == 1 and db.credit_store.get_purchase(p["id"])["refund_source"] == "self"
assert db.credit_store.get_purchase(p["id"])["credits_held"] == 100
print("1 request ok: 100 credits held, Paddle asked, status refund_pending")

# 2) a second click / retry cannot hold again
refuses(U, db.credit_store.get_purchase(p["id"]), "in progress")
assert bal(U) == 25 and len(adjustments) == 1
# 3) approval (webhook): refunded, and the credits are NOT taken a second time
paddle.handle_event({"event_id": "e1", "event_type": "adjustment.updated", "data": {**adjustments[0], "status": "approved"}})
assert st(p) == "refunded" and bal(U) == 25 and db.credit_store.get_purchase(p["id"])["credits_held"] == 0
assert db.credit_store.revenue_summary()["total_revenue_cents"] == 0
print("2-3 approval ok: refunded, no double deduction, revenue 0")

# 4) rejection releases the hold and the purchase is active again; can try again later
V = mk("v"); p2 = buy(V); req(V, p2); assert bal(V) == 0
paddle.handle_event({"event_id": "e2", "event_type": "adjustment.updated", "data": {**adjustments[-1], "status": "rejected"}})
assert st(p2) == "completed" and bal(V) == 100
print("4 rejection ok: credits restored, purchase active again")

# 5) Paddle unreachable at request time -> nothing lost
W = mk("w"); p3 = buy(W); fail_next["on"] = True
refuses(W, p3, "provider down")
fail_next["on"] = False
assert st(p3) == "completed" and bal(W) == 100 and db.credit_store.get_purchase(p3["id"])["credits_held"] == 0
print("5 provider failure ok: hold released")

# 6) two simultaneous clicks -> exactly one hold
X = mk("x"); p4 = buy(X)
async def both():
    return await asyncio.gather(refunds.request_refund(S, db.user_store.get(X["id"]), p4["id"]),
                                refunds.request_refund(S, db.user_store.get(X["id"]), p4["id"]), return_exceptions=True)
out = asyncio.run(both())
ok = [o for o in out if isinstance(o, dict)]; bad = [o for o in out if isinstance(o, Exception)]
assert len(ok) == 1 and len(bad) == 1 and bal(X) == 0, (out, bal(X))
print("6 race ok: one winner, one hold")

# 7) policy refusals
Y = mk("y"); p5 = buy(Y)
db.credit_store.deduct(Y["id"], 10, reason="spend")                       # used some credits after buying
refuses(Y, p5, "used")
db.credit_store.grant(Y["id"], 10, reason="refund")                       # ...but a failed job handed them back
assert refunds.evaluate(p5) == (True, None)
print("7a spent credits block it; credits returned by a failed job don't count")
Z = mk("z"); p6 = buy(Z); old = datetime.now(timezone.utc) + timedelta(days=15)
assert refunds.evaluate(p6, now=old)[0] is False and "14-day" in refunds.evaluate(p6, now=old)[1]
assert refunds.evaluate(p6, now=datetime.now(timezone.utc) + timedelta(days=13))[0] is True
print("7b 14-day window ok (day 13 yes, day 15 no)")
# someone else's purchase / unknown id
try:
    run(refunds.request_refund(S, db.user_store.get(Z["id"]), p5["id"])); raise SystemExit("cross-account refund allowed")
except billing.BillingError: pass
try:
    run(refunds.request_refund(S, db.user_store.get(Z["id"]), "nope")); raise SystemExit("unknown id accepted")
except billing.BillingError: pass
# stripe-era purchase: not self-service
sp = db.credit_store.record_purchase(Z["id"], "starter", 100, 499, "cs_1", "completed", provider="stripe")
assert refunds.evaluate(sp)[0] is False
print("7c other account / unknown id / non-Paddle purchase refused")
# lifetime limit of 2 self-service refunds
Q = mk("q")
for i in range(2):
    pp = buy(Q); req(Q, pp)
    paddle.handle_event({"event_id": f"q{i}", "event_type": "adjustment.updated", "data": {**adjustments[-1], "status": "approved"}})
p7 = buy(Q); assert refunds.evaluate(p7)[0] is False and "limit" in refunds.evaluate(p7)[1].lower()
print("7d limit of 2 self-service refunds ok")
# a refunded/pending purchase shows the right note; free credits are never part of a pack
assert refunds.evaluate(db.credit_store.get_purchase(p["id"])) == (False, "Refunded")
# 8) no webhook ever arrives: syncing asks Paddle and settles BOTH outcomes
M = mk("m"); p8 = buy(M); req(M, p8); n8 = len(adjustments) - 1
N = mk("n"); p9 = buy(N); req(N, p9); n9 = len(adjustments) - 1
adjustments[n8]["status"] = "approved"; adjustments[n9]["status"] = "rejected"
assert run(paddle.sync_pending_refunds(S)) == 2
assert st(p8) == "refunded" and bal(M) == 0, (st(p8), bal(M))          # hold made permanent, not taken twice
assert st(p9) == "completed" and bal(N) == 100, (st(p9), bal(N))        # rejected -> credits restored
assert run(paddle.sync_pending_refunds(S)) == 0                         # nothing left to settle; harmless to repeat
print("8 sync without webhook ok (approved -> refunded, rejected -> restored)")
print("ALL SELF-SERVICE REFUND CHECKS PASSED")
