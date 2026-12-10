"""MCP server end-to-end: a separate process speaks the real MCP protocol over stdio to the Quorvid MCP server, which
calls a live (throwaway) Quorvid backend over HTTP with an API key. Nothing real is rendered or charged."""
import json, os, pathlib, socket, subprocess, sys, tempfile, time

PY = sys.executable
SP = pathlib.Path(__file__).parent
MCP_FILE = str(pathlib.Path(__file__).resolve().parents[2] / "mcp-server" / "quorvid_mcp.py")
PORT = 8437
keyfile = pathlib.Path(tempfile.mkdtemp()) / "key.txt"

backend = subprocess.Popen([PY, str(SP / "e2e_backend.py"), str(PORT), str(keyfile)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
try:
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=0.3).close(); break
        except OSError:
            time.sleep(0.3)
    else:
        raise SystemExit("backend did not start: " + backend.stdout.read().decode(errors="replace")[:2000])
    KEY = keyfile.read_text()

    env = {**os.environ, "QUORVID_API_KEY": KEY, "QUORVID_API_URL": f"http://127.0.0.1:{PORT}"}
    errlog = open(keyfile.parent / "mcp-stderr.txt", "w+")  # a file, not a pipe: nobody reads a pipe, and when it fills the server freezes
    server = subprocess.Popen([PY, MCP_FILE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errlog, env=env, text=True, bufsize=1)
    _id = [0]

    def rpc(method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None: msg["params"] = params
        if not notify:
            _id[0] += 1; msg["id"] = _id[0]
        server.stdin.write(json.dumps(msg) + "\n"); server.stdin.flush()
        if notify: return None
        while True:
            line = server.stdout.readline()
            if not line:
                errlog.flush(); errlog.seek(0); raise SystemExit("server closed: " + errlog.read()[-3500:])
            data = json.loads(line)
            if data.get("id") == _id[0]:
                return data

    def call(name, **args):
        r = rpc("tools/call", {"name": name, "arguments": args})
        assert "result" in r, r
        res = r["result"]
        text = "".join(c.get("text", "") for c in res.get("content", []))
        payload = res.get("structuredContent")
        if payload is None:
            try: payload = json.loads(text)
            except ValueError: payload = text
        if isinstance(payload, dict) and set(payload) == {"result"}: payload = payload["result"]
        return res.get("isError", False), payload

    init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}})
    assert "result" in init and init["result"]["serverInfo"]["name"] == "quorvid", init
    rpc("notifications/initialized", notify=True)
    tools = rpc("tools/list")["result"]["tools"]
    names = {t["name"] for t in tools}
    expected = {"check_account", "price_list", "list_voices", "quote_video", "create_video", "get_video", "list_videos", "create_audio",
                "get_audio", "generate_image", "get_image", "make_shorts", "translate_video", "make_thumbnail"}
    assert expected <= names, expected - names
    assert all(t.get("description") for t in tools)
    print(f"1 protocol ok: server 'quorvid' initialised, {len(names)} tools listed, all described")

    err, acct = call("check_account")
    assert not err and acct["email"] == "assistant-user@example.com" and acct["credits"] == 200 and acct["free_daily_credits_left"] == 6, acct
    err, prices = call("price_list"); assert not err and prices["prices"], prices
    err, voices = call("list_voices", language="ur"); assert not err and any(v["locale"].startswith("ur") for v in voices), voices
    print("2 account, price list and Urdu voices work through MCP")

    err, q = call("quote_video", length_seconds=60, voice="premium")
    assert not err and q["credits_to_pay"] == 14, q
    err, q = call("quote_video", length_seconds=45, voice="standard")
    assert not err and q["credits_to_pay"] == 0 and q["covered_by_free_daily_credits"] == 2, q
    print("3 quotes: premium 1 min = 14 credits; standard 45 s is covered by free daily credits")

    err, refused = call("create_video", topic="Cleopatra", voice="premium", length_seconds=60, max_credits=5)
    assert not err and refused["created"] is False and "more than your limit" in refused["reason"], refused
    err, acct = call("check_account"); assert acct["credits"] == 200
    err, made = call("create_video", topic="Cleopatra and the Moon", voice="standard", length_seconds=45)
    assert not err and made["created"] and made["job_id"], made
    err, vid = call("get_video", job_id=made["job_id"])
    assert not err and vid["job_id"] == made["job_id"] and vid["status"] == "queued", vid
    err, lst = call("list_videos"); assert not err and any(v["job_id"] == made["job_id"] for v in lst), lst
    print("4 max_credits refuses a pricier video without charging; a standard video is created and visible")

    err, prem = call("create_video", script="A short script about the pyramids.", voice="premium", length_seconds=60)
    assert not err and prem["created"], prem
    err, acct = call("check_account"); assert acct["credits"] == 200 - 3, acct   # a one-line script is a few seconds of narration: 2 + 1
    err, aud = call("create_audio", script="Hello from Quorvid.", voice="standard"); assert not err and aud["created"], aud
    err, img = call("generate_image", prompt="a lighthouse at dawn", aspect_ratio="16:9", style="cinematic"); assert not err and img["created"], img
    err, got = call("get_image", job_id=img["job_id"]); assert not err and got["job_id"] == img["job_id"], got
    print("5 premium script video charged by script length (3); audio and image jobs created")

    err, msg = call("get_video", job_id="doesnotexist1")
    assert err and "Not found" in json.dumps(msg), msg
    err, msg = call("create_video")  # neither topic nor script
    assert err and "topic or a script" in json.dumps(msg), msg
    print("6 errors come back as clear tool errors (unknown id, missing input)")

    # the key's own limit (60/day) also stops the assistant, with a message it can relay
    for _ in range(5):                                  # 3 spent so far; four 14-credit videos fit (59), the fifth would be 73 > 60
        err, r = call("create_video", topic="Another topic", voice="premium", length_seconds=60)
    assert err and "daily limit of 60" in json.dumps(r), (err, r)
    print("7 the key's daily limit stops the assistant:", json.dumps(r)[:110] + "...")

    # bad key
    env_bad = {**env, "QUORVID_API_KEY": "qv_wrong"}
    out = subprocess.run([PY, MCP_FILE, "--check"], env=env_bad, capture_output=True, text=True)
    assert out.returncode == 1 and "rejected" in out.stdout, out
    out = subprocess.run([PY, MCP_FILE, "--check"], env=env, capture_output=True, text=True)
    assert out.returncode == 0 and "assistant-user@example.com" in out.stdout, out
    print("8 --check: good key prints the account, bad key explains the problem")
    server.terminate()
    print("ALL MCP END-TO-END CHECKS PASSED")
finally:
    backend.terminate()
