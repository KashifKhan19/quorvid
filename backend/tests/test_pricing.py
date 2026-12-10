"""Length-based pricing + the free daily credit pool, against a throwaway DB. No provider is called:
the render queue and the audio/translation workers are stubbed, and settings are a stand-in."""
import pathlib, tempfile
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()

from fastapi.testclient import TestClient
from app.main import app
from app.deps import current_user, current_user_with_quota
import app.config as config
import app.routers.videos as vr, app.routers.billing as br, app.routers.audio as ar, app.routers.translate as tr
from app.services import pricing

real = config.get_settings()
state = {"eleven": True, "stability": True}
class S:
    def __getattr__(self, k): return getattr(real, k)
    billing_configured = True
    payment_provider = "paddle"
    @property
    def elevenlabs_configured(self): return state["eleven"]
    @property
    def STABILITY_API_KEY(self): return "x" if state["stability"] else ""
for mod in (vr, br, ar, tr):
    mod.get_settings = lambda: S()
async def _noop(*a, **k): return None
vr.enqueue = _noop
ar._run_audio_job = _noop
tr.run_translation_job = _noop
tr.run_translation_from_upload = _noop

mk = lambda email, **kw: db.user_store.create(email, f"{email}@x.com", email, None)
who = {"u": mk("u")}
live = lambda: db.user_store.get(who["u"]["id"])
app.dependency_overrides[current_user] = live
app.dependency_overrides[current_user_with_quota] = live
client = TestClient(app)
bal = lambda: db.credit_store.get_balance(who["u"]["id"])
left = lambda: db.credit_store.free_pool_left(who["u"]["id"], pricing.pool_size())
S_ = S()
POOL = pricing.pool_size()
assert POOL == 6, POOL

# ---- 1) price migration -----------------------------------------------------------------------------------
with db._connect() as c:
    c.execute("UPDATE credit_costs SET cost = 10 WHERE feature_key = 'video'")        # an old default
    c.execute("UPDATE credit_costs SET cost = 7 WHERE feature_key = 'image'")         # admin changed it on purpose
    c.execute("UPDATE site_config SET value = '25' WHERE key = 'signup_bonus_credits'")
db.init_db()
assert db.credit_store.get_cost("video") == 2 and db.credit_store.get_cost("image") == 7
assert db.credit_store.get_config_int("signup_bonus_credits", 0) == 15
db.credit_store.set_cost("image", 3)
print("1 migration ok: old default moved, admin-edited value left alone, signup bonus 25 -> 15, pool = 6/day")

# ---- 2) video quotes --------------------------------------------------------------------------------------
V = lambda **kw: pricing.video_quote(S_, {"mode": "prompt", "target_duration_seconds": 60, "voice": "auto",
                                          "narration_quality": "best", "visual_source": "auto", "video_type": "explainer", **kw})
assert V().credits == 2 + 12 and not V().free_eligible
assert V(narration_quality="fast").credits == 2 + 6
q = V(voice="en-US-GuyNeural"); assert q.credits == 2 and q.free_eligible
assert not V(voice="en-US-GuyNeural", target_duration_seconds=180).free_eligible          # too long for the free pool
assert V(voice="en-US-GuyNeural", target_duration_seconds=180).credits == 2
assert V(target_duration_seconds=180).credits == 2 + 36
assert V(target_duration_seconds=180, visual_source="ai").credits == 2 + 36 + 18 * 2
assert V(video_type="movie_explainer").credits == 2 + 12 + 6 * 2
assert V(voice="elevenlabs:abc").credits == 14
assert pricing.video_seconds({"mode": "script", "script": "x" * 900}) == 60
assert V(mode="script", script="x" * 900 + "\n[visual: a cat]\n").credits == 14
state["stability"] = False
assert V(visual_source="ai").credits == 14
state["eleven"] = False
assert V().credits == 2 and V().free_eligible
state["eleven"] = state["stability"] = True
print("2 video quotes ok")

# ---- 3) the free daily pool pays for free-for-us jobs -----------------------------------------------------
db.credit_store.grant(who["u"]["id"], 100, reason="purchase")
base = {"mode": "prompt", "prompt": "cats", "target_duration_seconds": 60, "voice": "en-US-GuyNeural"}
post = lambda body: client.post("/api/videos", json=body)
rs = [post(base) for _ in range(3)]                                                       # 3 x 2 = the whole pool
assert all(r.status_code == 200 for r in rs) and bal() == 100 and left() == 0, (bal(), left())
assert all(db.job_store.get(r.json()["id"])["credits_charged"] == 0 for r in rs)
r4 = post(base)                                                                            # pool used up -> paid
assert r4.status_code == 200 and bal() == 98 and db.job_store.get(r4.json()["id"])["credits_charged"] == 2
print("3a pool covers 3 Basic videos (6 credits), the 4th is paid")
db.job_store.update(rs[0].json()["id"], status="failed", error="boom")                    # failed free job gives pool back
assert left() == 2
db.job_store.update(r4.json()["id"], status="failed", error="boom")                       # failed paid job is refunded
assert bal() == 100
print("3b failed free job returns its free credits; failed paid job is refunded")

before = bal(); l0 = left()
r = post({**base, "voice": "auto"})                                                       # premium: never touches the pool
assert r.status_code == 200 and bal() == before - 14 and left() == l0
db.credit_store.deduct(who["u"]["id"], bal() - 5, reason="spend")
bad = post({**base, "voice": "auto"})
assert bad.status_code == 402 and bal() == 5 and left() == l0, (bad.status_code, bal(), left())
print("3c premium is paid in full from credits (14), pool untouched; too few credits -> 402, nothing taken")

# partial cover: a job bigger than what the pool has left is topped up from the balance
who["u"] = mk("p"); db.credit_store.grant(who["u"]["id"], 10, reason="purchase")
r = client.post("/api/audio", json={"script": "x" * 4500, "voice": "standard"})            # 5 min standard voice = 5 credits
assert r.status_code == 200 and bal() == 10 and left() == 1                                # fully covered by the pool
r = post({**base, "voice": "standard"})                                                    # costs 2: 1 from the pool, 1 paid
assert r.status_code == 200 and bal() == 9 and left() == 0 and db.job_store.get(r.json()["id"])["credits_charged"] == 1
print("3d partial cover: 1 free credit left + 1 paid credit for a 2-credit video")

# a 402 must hand the reserved free credits back
who["u"] = mk("p2"); db.credit_store.grant(who["u"]["id"], 1, reason="purchase")
r = client.post("/api/audio", json={"script": "x" * 7200, "voice": "standard"})            # 8 min = 8 credits: pool 6 + 2 paid, only 1 owned
assert r.status_code == 402 and bal() == 1 and left() == 6, (r.status_code, bal(), left())
print("3e unaffordable job: 402, and the free credits it had reserved are released")

# ---- 4) pool resets each day ------------------------------------------------------------------------------
who["u"] = mk("d"); db.credit_store.grant(who["u"]["id"], 20, reason="purchase")
[post(base) for _ in range(3)]; assert left() == 0
with db._connect() as c:
    c.execute("UPDATE free_pool_uses SET day = '2000-01-01'")
assert left() == 6 and post(base).status_code == 200 and left() == 4
print("4 pool resets on a new day")

# ---- 5) batch ---------------------------------------------------------------------------------------------
who["u"] = mk("b"); db.credit_store.grant(who["u"]["id"], 1, reason="purchase")
items = [{"prompt": f"t{i}"} for i in range(4)]                                            # 4 x 2 = 8 credits; pool 6 + 2 paid
batch = lambda **kw: client.post("/api/videos/batch", json={"items": items, "mode": "prompt", "voice": "standard",
                                                              "target_duration_seconds": 45, **kw})
r = batch()
assert r.status_code == 402 and bal() == 1 and left() == 6, (r.status_code, bal(), left())
print("5a batch you can't afford: 402, earlier items cancelled, free credits + balance returned")
db.credit_store.grant(who["u"]["id"], 1, reason="purchase")
r = batch(); assert r.status_code == 200 and bal() == 0 and left() == 0, (r.status_code, bal(), left())
print("5b batch of 4 Basic videos: 6 free credits + 2 paid")

# ---- 6) /quote == what is charged ------------------------------------------------------------------------
who["u"] = mk("q"); db.credit_store.grant(who["u"]["id"], 500, reason="purchase")
qr = lambda body: client.post("/api/billing/quote", json=body).json()
a = qr({"kind": "video", "voice": "auto", "target_duration_seconds": 120})
assert a["credits"] == 26 and a["covered"] == 0 and a["free"]["left"] == 6 and a["lines"][1]["credits"] == 24, a
b = qr({"kind": "video", "voice": "standard", "target_duration_seconds": 60})
assert b["credits"] == 0 and b["covered"] == 2, b
c = qr({"kind": "video", "voice": "standard", "items": [{}, {}, {}, {}], "target_duration_seconds": 60})
assert c["credits"] == 2 and c["covered"] == 6 and c["jobs"] == 4, c                       # 8 credits: 6 free + 2 paid
d = qr({"kind": "audio", "script": "x" * 1800, "voice": "auto"}); assert d["credits"] == 24 and d["covered"] == 0, d
e = qr({"kind": "audio", "script": "x" * 1800, "voice": "standard"}); assert e["credits"] == 0 and e["covered"] == 2, e
s1 = qr({"kind": "slideshow"}); assert s1["credits"] == 0 and s1["covered"] == 2, s1
s2 = qr({"kind": "repurpose", "num_shorts": 3}); assert s2["credits"] == 9 and s2["covered"] == 6, s2   # 3 x 5 = 15: 6 free + 9 paid
before = bal(); post({"mode": "prompt", "prompt": "x", "target_duration_seconds": 120, "voice": "auto"})
assert before - bal() == a["credits"]
print("6 /quote matches what is charged (video, batch, audio, slideshow, shorts)")

# ---- 7) audio + translation by length (pool switched off to see the full prices) -----------------------------
db.credit_store.set_config("free_daily_credits", "0")
before = bal()
r = client.post("/api/audio", json={"script": "x" * 900, "voice": "auto"}); assert r.status_code == 200
assert before - bal() == 12 and db.job_store.get(r.json()["id"])["credits_charged"] == 12
before = bal()
r = client.post("/api/audio", json={"script": "x" * 2700, "voice": "en-US-GuyNeural"}); assert r.status_code == 200
assert before - bal() == 3, before - bal()
src = db.job_store.create({"title": "v", "aspect_ratio": "9:16"}, user_id=who["u"]["id"])
db.job_store.update(src["id"], status="completed", segments=[{"x": 1}], duration_seconds=120)
before = bal()
r = client.post("/api/translate", json={"source_job_id": src["id"], "target_language_code": "es", "target_language_name": "Spanish"})
assert r.status_code == 200 and before - bal() == 24, (r.status_code, before - bal())
before = bal()
r = client.post("/api/translate", json={"source_job_id": src["id"], "target_language_code": "es", "target_language_name": "Spanish", "voice": "es-ES-ElviraNeural"})
assert r.status_code == 200 and before - bal() == 8, before - bal()
print("7 script-to-audio and translation priced by length (premium vs free voice)")

# ---- 8) slideshow + shorts use the pool through charge() -----------------------------------------------------
db.credit_store.set_config("free_daily_credits", "6")
who["u"] = mk("s"); uid = who["u"]["id"]; db.credit_store.grant(uid, 3, reason="purchase")
sq = pricing.slideshow_quote(); rq = pricing.repurpose_quote(1)
paid, slot = pricing.charge(S_, live(), "slideshow", sq.credits, sq.free_eligible)
assert (paid, bal(), left()) == (0, 3, 4) and slot is not None
paid, slot2 = pricing.charge(S_, live(), "repurpose", rq.credits, rq.free_eligible)       # 5 credits: 4 free + 1 paid
assert (paid, bal(), left()) == (1, 2, 0), (paid, bal(), left())
db.credit_store.release_free_pool(reservation_id=slot2)                                      # (a failed job would do this)
assert left() == 4
print("8 slideshow and shorts are paid from the pool first, then the balance")

# ---- 9) admins and billing-off pay nothing --------------------------------------------------------------------
who["u"] = {**mk("adm"), "is_admin": True}
live2 = lambda: {**db.user_store.get(who["u"]["id"]), "is_admin": True}
app.dependency_overrides[current_user] = app.dependency_overrides[current_user_with_quota] = live2
r = post({**base, "voice": "auto"}); assert r.status_code == 200 and db.job_store.get(r.json()["id"])["credits_charged"] == 0
assert qr({"kind": "video"})["charged"] is False
with db._connect() as c:
    assert c.execute("SELECT COUNT(*) AS n FROM free_pool_uses WHERE user_id = ?", (who["u"]["id"],)).fetchone()["n"] == 0
print("9 admin: free, pool untouched, quote says not charged")

# ---- 10) standard voice never reaches ElevenLabs ---------------------------------------------------------------
import asyncio
from app.services import tts as ttsmod
who["u"] = mk("std"); app.dependency_overrides[current_user] = app.dependency_overrides[current_user_with_quota] = live
q = pricing.video_quote(S_, {"mode": "prompt", "target_duration_seconds": 60, "voice": "standard", "visual_source": "auto", "video_type": "explainer"})
assert q.credits == 2 and q.free_eligible and not q.premium_voice
assert pricing.video_quote(S_, {"mode": "prompt", "target_duration_seconds": 60, "voice": "auto"}).premium_voice
calls = []
eng = ttsmod.TTSEngine(S_)
async def fake_eleven(*a, **k): calls.append("eleven"); return "eleven"
async def fake_edge(text, voice, out): calls.append("edge:" + voice); return "edge"
eng._synthesize_elevenlabs = fake_eleven
eng._synthesize_edge = fake_edge
run = asyncio.run
assert run(eng.synthesize("hello world", "en-US-GuyNeural", None, force_free=True)) == "edge"
assert run(eng.synthesize("hello world", "en-US-GuyNeural", None)) == "eleven"
assert calls == ["edge:en-US-GuyNeural", "eleven"], calls
assert ttsmod.resolve_voice("standard", "explainer") == ttsmod.resolve_voice("auto", "explainer") != "standard"
print("10 standard voice: free-eligible, never calls ElevenLabs, 'auto' still does")

# ---- 11) AI music + AI clip visuals are paid per minute / per scene --------------------------------------------
Vm = lambda **kw: pricing.video_quote(S_, {"mode": "prompt", "target_duration_seconds": 60, "voice": "standard", "visual_source": "stock", "video_type": "explainer", **kw})
assert Vm(music_style="ai").credits == 2 + 12 and not Vm(music_style="ai").free_eligible
assert Vm(music_style="ai", music=False).credits == 2 and Vm(music_style="calm").credits == 2
assert Vm(music_style="ai", target_duration_seconds=900).credits == 2 + 60
state["eleven"] = False; assert Vm(music_style="ai").credits == 2; state["eleven"] = True
assert Vm(visual_source="ai_video").credits == 2 + 6 * 12 and not Vm(visual_source="ai_video").free_eligible
assert Vm(visual_source="ai_video", target_duration_seconds=30).credits == 2 + 3 * 12
print("11 AI music and AI-clip visuals priced; neither can use the free pool")

# ---- 12) noise removal + voice changer are priced per minute of the uploaded audio -------------------------------
import io, wave
import app.routers.audio_tools as atr
atr.get_settings = lambda: S()
atr._run_isolate_job = _noop
atr._run_voice_changer_job = _noop
with db._connect() as c:
    c.execute("UPDATE credit_costs SET cost = 2 WHERE feature_key = 'noise_removal'")
    c.execute("UPDATE credit_costs SET cost = 6 WHERE feature_key = 'voice_changer'")
db.init_db()
assert db.credit_store.get_cost("noise_removal") == 12 and db.credit_store.get_cost("voice_changer") == 12
def wav(seconds):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(bytes(2 * 8000 * seconds))
    return b.getvalue()
db.credit_store.set_config("free_daily_credits", "6")
who["u"] = mk("tools"); db.credit_store.grant(who["u"]["id"], 100, reason="purchase")
before = bal()
r = client.post("/api/audio-tools/isolate", files={"file": ("a.wav", wav(90), "audio/wav")})
assert r.status_code == 200 and before - bal() == 18 and db.job_store.get(r.json()["id"])["credits_charged"] == 18, (r.status_code, before - bal())
before = bal()
r = client.post("/api/audio-tools/voice-changer", data={"voice_id": "v1"}, files={"file": ("a.wav", wav(30), "audio/wav")})
assert r.status_code == 200 and before - bal() == 6, before - bal()
before = bal()
r = client.post("/api/audio-tools/isolate", files={"file": ("a.mp3", b"definitely not audio", "audio/mpeg")})
assert r.status_code == 400 and bal() == before and left() == 6                         # unreadable file: refused, nothing charged
before = bal()
r = client.post("/api/audio-tools/isolate", files={"file": ("a.wav", wav(3), "audio/wav")})
assert r.status_code == 400 and "at least" in r.json()["detail"] and bal() == before   # too short for the provider: refused, nothing charged
q = qr({"kind": "noise_removal", "source_seconds": 150}); assert q["credits"] == 30 and q["covered"] == 0, q   # never uses the free pool
q = qr({"kind": "voice_changer", "source_seconds": 20}); assert q["credits"] == 4, q
db.credit_store.deduct(who["u"]["id"], bal() - 5, reason="spend")
r = client.post("/api/audio-tools/isolate", files={"file": ("a.wav", wav(90), "audio/wav")})
assert r.status_code == 402 and bal() == 5
print("12 noise removal / voice changer: 12 credits per minute of audio, measured server-side; bad file refused; never free pool")

print("ALL PRICING CHECKS PASSED")
