"""The go-live cleanup removes only test money, keeps real-looking activity, and leaves balances consistent."""
import os, pathlib, subprocess, sys, tempfile
import app.db as db
tmp = pathlib.Path(tempfile.mkdtemp()); db.DB_PATH = tmp / "t.db"; db.init_db()
u = db.user_store.create("s1", "a@example.com", "A", None)
db.credit_store.grant(u["id"], 15, reason="signup_bonus")
db.credit_store.record_purchase(u["id"], None, 550, 1999, "s1", "completed", provider="paddle")
db.credit_store.grant(u["id"], 550, reason="purchase", reference="s1")
db.credit_store.deduct(u["id"], 10, reason="spend", reference="video")
db.credit_store.grant(u["id"], 5, reason="admin_adjustment", reference="admin:test")
assert db.credit_store.get_balance(u["id"]) == 560
script = pathlib.Path(__file__).resolve().parents[2] / "deploy" / "golive_cleanup.py"
env = {**os.environ, "QV_DB": str(db.DB_PATH)}
dry = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True)
assert "DRY RUN" in dry.stdout and db.credit_store.get_balance(u["id"]) == 560 and len(db.credit_store.list_purchases()) == 1, dry.stdout + dry.stderr
real = subprocess.run([sys.executable, str(script), "--apply"], env=env, capture_output=True, text=True)
assert "DONE" in real.stdout, real.stdout + real.stderr
assert db.credit_store.list_purchases() == [] and db.credit_store.get_balance(u["id"]) == 5      # 15 bonus - 10 spent
tx = db.credit_store.list_transactions(u["id"])
assert [t["reason"] for t in tx][::-1] == ["signup_bonus", "spend"] and tx[0]["balance_after"] == 5, tx
assert list(tmp.glob("t.db.before-golive-*")), "a backup copy must be made first"
print("go-live cleanup: dry run changes nothing; apply removes test money, fixes balances, keeps a backup")
