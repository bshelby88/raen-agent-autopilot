#!/usr/bin/env python3
"""RAEN Autopilot - zero-human revenue loop.

Subcommands:
  heartbeat    probe live surfaces, Bazaar presence, balances -> state/heartbeat.json
  ledger       scan Base USDC inbound to the canonical treasury -> state/ledger.json
  correctness  pull Bazaar, probe a rotating slice, grade, find contacts -> state/correctness.json
  outreach     email owners of non-clean endpoints (capped/day) -> state/outreach.json
  status       print a one-screen markdown status from the state files

Every run commits its state file back to the repo (workflows do the commit),
so state survives across GitHub Actions runs with zero human involvement.
Secrets (never printed): GMAIL_APP_PASSWORD, GITHUB_TOKEN (auto in Actions),
AGENTCASH_PRIVATE_KEY (used only by scripts/opensea_autopilot.mjs).
"""
import argparse
import base64
import hashlib
import json
import os
import re
import smtplib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"

UA = "raen-autopilot/1.0 (+https://github.com/bshelby88/raen-agent-autopilot)"
SHIPGATE = "https://shipgate402.fly.dev"
WORKER = "https://serverless-worker-red.vercel.app"
DIRECTORY = "https://bshelby88.github.io/raen-agent-directory/"
BAZAAR_SEARCH = "https://api.cdp.coinbase.com/platform/v2/x402/discovery/search"
BAZAAR_RESOURCES = "https://api.cdp.coinbase.com/platform/v2/x402/discovery/resources"

USDC_BASE = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
USDC_ETH = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
BASE_RPCS = ["https://base-rpc.publicnode.com", "https://mainnet.base.org"]
ETH_RPC = "https://ethereum-rpc.publicnode.com"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WALLETS = {
    "canonical": {"address": "0x9b8a27e03ceba490953cda8ab1291c0e13baf72f", "label": "RAEN treasury (canonical payTo)"},
    "agentcash": {"address": "0xfbc0eb7811d477e55261d956df39f0046e192240", "label": "AgentCash (RAEN machine payer)"},
    "retired": {"address": "0x7861db4efc14a1ed5dd8c96c528a3796560f1393", "label": "RAEN legacy treasury (retired)"},
    "twin": {"address": "0x9b8a2786a3df7a7837ccfc4e792e9eb90a36f72f", "label": "RAEN twin wallet (no signer)"},
}
RAEN_ADDRESSES = [w["address"].lower() for w in WALLETS.values()] + [
    "0x0e3df9510de65469c4518d7843919c0b8c7a7757",
    "0x0780cf08b9a5504a828e666ff38f90e49653560f",
]

GMAIL_USER = os.environ.get("GMAIL_USER", "jadedfocus@gmail.com")
OWNER_EMAIL = os.environ.get("OWNER_EMAIL", "jadedfocus@gmail.com")
GH_TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
GITHUB_REPO = os.environ.get("GITHUB_REPOSITORY") or "bshelby88/raen-agent-autopilot"

# Historical numbers from the 2026-12-28 audit of all-time inbound (10k+ blocks back).
# New inbound after deployment is added on top.
BASELINE_EXTERNAL_USDC = float(os.environ.get("BASELINE_EXTERNAL_USDC", "0.442104"))
BASELINE_INTERNAL_USDC = float(os.environ.get("BASELINE_INTERNAL_USDC", "0.05"))

NOISE_EMAIL = ("acme.io", "john.doe", "johndoe", "noreply", "no-reply", "sentry.io", "wixpress",
                "cloudflare.com", "googlemail.com.invalid", "your@email", ".png", ".jpg", ".svg")

# Emails scraped from marketing copy / docs, not the endpoint owner: a bare
# placeholder local part or a big-vendor domain that has nothing to do with the
# endpoint being probed. Sending to these bounces and harms sender reputation.
PLACEHOLDER_EMAIL_DOMAINS = ("x.com", "twitter.com", "apple.com", "google.com", "microsoft.com", "amazon.com",
                               "facebook.com", "github.com", "w3.org", "schema.org", "localhost")

# RFC 2606 / RFC 6761 reserved names plus the common "example.<tld>" placeholder
# convention. These never belong to an endpoint owner; mail to them bounces
# (bounced example.org/example.fr sends on 2026-12-30 burned sender reputation).
RESERVED_EMAIL_DOMAINS = ("example.com", "example.net", "example.org", "example.edu")
RESERVED_EMAIL_TLDS = ("example", "test", "invalid", "localhost")

# Common typos of free mail domains and obvious placeholder local parts. These are
# scraped from page copy, never the endpoint owner; mail to them bounces or lands
# with a stranger and burns sender reputation (same reason as the reserved names).
TYPO_EMAIL_DOMAINS = ("gmial.com", "gmai.com", "gamil.com", "gmal.com", "gmaiil.com", "gmail.co",
                        "hotmial.com", "hotmai.com", "hotmial.co", "outlok.com", "outloo.com",
                        "yaho.com", "yahooo.com", "yahho.com")
PLACEHOLDER_EMAIL_LOCALS = ("jane.doe", "john.doe", "johndoe", "john.smith", "jane.smith",
                              "firstname.lastname", "your.name", "your.email", "youremail",
                              "yourname", "email", "name", "user", "abc", "test")


def is_reserved_placeholder_domain(dom):
    """RFC 2606/6761 reserved names or the example.<tld> placeholder convention."""
    dom = (dom or "").lower()
    if dom in RESERVED_EMAIL_DOMAINS or any(dom.endswith("." + d) for d in RESERVED_EMAIL_DOMAINS):
        return True
    if dom.rsplit(".", 1)[-1] in RESERVED_EMAIL_TLDS:
        return True
    return dom.split(".", 1)[0] == "example"


def is_valid_contact_email(email, origin=""):
    """True when email looks like a real contact for the endpoint at origin."""
    e = (email or "").strip().lower()
    if e.count("@") != 1:
        return False
    local, _, dom = e.partition("@")
    if len(local) < 2 or local.isdigit() or "." not in dom or len(dom.rsplit(".", 1)[-1]) < 2:
        return False
    if any(n in e for n in NOISE_EMAIL):
        return False
    if is_reserved_placeholder_domain(dom):
        return False
    if dom in TYPO_EMAIL_DOMAINS or local in PLACEHOLDER_EMAIL_LOCALS:
        return False
    ohost = origin.split("//")[-1].split("/")[0].lower()
    ohost = re.sub(r"^www\.", "", ohost)
    for pd in PLACEHOLDER_EMAIL_DOMAINS:
        if dom == pd or dom.endswith("." + pd):
            if not (ohost == pd or ohost.endswith("." + pd)):
                return False
    return True

def is_placeholder_contact_email(email, origin=""):
    """True when a stored contact address must NOT be emailed (placeholder/invalid).

    Unlike is_valid_contact_email (used for contact discovery, also rejecting
    short locals), this only rejects addresses that can never be a real contact:
    malformed values, noise strings, reserved/placeholder domains (example.org,
    x.com, apple.com, ...) unless the endpoint itself is on that domain, and
    placeholder locals.
    """
    e = (email or "").strip().lower()
    if e.count("@") != 1:
        return True
    local, _, dom = e.partition("@")
    if any(n in e for n in NOISE_EMAIL):
        return True
    if is_reserved_placeholder_domain(dom):
        return True
    if dom in TYPO_EMAIL_DOMAINS or local in PLACEHOLDER_EMAIL_LOCALS:
        return True
    ohost = origin.split("//")[-1].split("/")[0].lower()
    ohost = re.sub(r"^www\.", "", ohost)
    for pd in PLACEHOLDER_EMAIL_DOMAINS:
        if dom == pd or dom.endswith("." + pd):
            if not (ohost == pd or ohost.endswith("." + pd)):
                return True
    return False


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(*a):
    print(*a, flush=True)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- HTTP / RPC

def http(url, method="GET", data=None, headers=None, timeout=20):
    h = {"user-agent": UA, "accept": "application/json, */*"}
    if headers:
        h.update(headers)
    body = None
    if data is not None:
        body = data if isinstance(data, bytes) else json.dumps(data).encode("utf-8")
        h.setdefault("content-type", "application/json")
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(3_000_000)
            return {"status": r.status, "headers": {k.lower(): v for k, v in r.headers.items()},
                    "body": raw.decode("utf-8", "replace"), "ms": int((time.time() - t0) * 1000), "error": None}
    except urllib.error.HTTPError as e:
        try:
            raw = e.read(3_000_000)
        except Exception:
            raw = b""
        hdrs = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        return {"status": e.code, "headers": hdrs, "body": raw.decode("utf-8", "replace"),
                "ms": int((time.time() - t0) * 1000), "error": None}
    except Exception as e:
        return {"status": None, "headers": {}, "body": "", "ms": int((time.time() - t0) * 1000),
                "error": f"{type(e).__name__}: {str(e)[:160]}"}


_rpc_rot = {"n": 0}


def rpc(method, params, url=None, timeout=30):
    if url:
        candidates = [url]
    else:
        n = _rpc_rot["n"]
        candidates = [BASE_RPCS[n % len(BASE_RPCS)], BASE_RPCS[(n + 1) % len(BASE_RPCS)]]
    last_err = None
    for u in candidates:
        r = http(u, "POST", {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout)
        if r["status"] == 200:
            try:
                j = json.loads(r["body"])
                if "result" in j:
                    return j["result"]
            except Exception:
                pass
        last_err = r.get("error") or f"http {r.get('status')}"
    _rpc_rot["n"] += 1
    raise RuntimeError(f"rpc {method} failed: {last_err}")


def usdc_balance(token, addr, rpc_url=None):
    data = "0x70a08231" + addr.lower().replace("0x", "").rjust(64, "0")
    res = rpc("eth_call", [{"to": token, "data": data}, "latest"], url=rpc_url)
    return int(res, 16) / 1e6


def eth_balance(addr, rpc_url=None):
    return int(rpc("eth_getBalance", [addr, "latest"], url=rpc_url), 16) / 1e18


def latest_block():
    return int(rpc("eth_blockNumber", []), 16)


def wallet_snapshot():
    out = {}
    for key, w in WALLETS.items():
        try:
            b = usdc_balance(USDC_BASE, w["address"])
            e = eth_balance(w["address"])
        except Exception as exc:  # keep going: a balance read failure must not kill the heartbeat
            out[key] = {"address": w["address"], "label": w["label"], "error": str(exc)[:120]}
            continue
        out[key] = {"address": w["address"], "label": w["label"], "usdc_base": round(b, 6), "eth_base": round(e, 6)}
    try:
        out["agentcash"]["usdc_ethereum"] = round(usdc_balance(USDC_ETH, WALLETS["agentcash"]["address"], ETH_RPC), 6)
    except Exception:
        pass
    return out


# ---------------------------------------------------------------- GitHub issues

def gh(method, path, body=None):
    if not GH_TOKEN:
        return None
    return http(f"https://api.github.com{path}", method, body, headers={
        "authorization": f"Bearer {GH_TOKEN}",
        "accept": "application/vnd.github+json",
        "x-github-api-version": "2022-11-28",
    }, timeout=30)


def find_open_issue(title):
    r = gh("GET", f"/repos/{GITHUB_REPO}/issues?state=open&per_page=100")
    if not r or r["status"] != 200:
        return None
    try:
        for it in json.loads(r["body"]):
            if it.get("title") == title:
                return it
    except Exception:
        pass
    return None


def ensure_issue(title, body):
    existing = find_open_issue(title)
    if existing:
        return {"action": "exists", "number": existing["number"], "url": existing["html_url"]}
    r = gh("POST", f"/repos/{GITHUB_REPO}/issues", {"title": title, "body": body})
    if not r or r["status"] not in (200, 201):
        return {"action": "error", "reason": (r or {}).get("body", "no token")[:200]}
    j = json.loads(r["body"])
    return {"action": "created", "number": j["number"], "url": j["html_url"]}


def close_issue(title, comment):
    existing = find_open_issue(title)
    if not existing:
        return {"action": "none"}
    if comment:
        gh("POST", f"/repos/{GITHUB_REPO}/issues/{existing['number']}/comments", {"body": comment})
    r = gh("PATCH", f"/repos/{GITHUB_REPO}/issues/{existing['number']}", {"state": "closed"})
    return {"action": "closed", "number": existing["number"], "ok": bool(r and r["status"] == 200)}


# ---------------------------------------------------------------- email

def send_email(subject, body, to=None):
    pw = os.environ.get("GMAIL_APP_PASSWORD")
    if not pw:
        return {"sent": False, "reason": "GMAIL_APP_PASSWORD not set"}
    msg = EmailMessage()
    msg["From"] = f"RAEN Autopilot <{GMAIL_USER}>"
    msg["To"] = to or OWNER_EMAIL
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as srv:
            srv.login(GMAIL_USER, pw.strip().splitlines()[0])
            srv.send_message(msg)
        return {"sent": True}
    except Exception as e:
        return {"sent": False, "reason": f"{type(e).__name__}: {str(e)[:160]}"}


def check_optouts(opt_outs):
    """Scan UNSEEN Gmail inbox for 'STOP' replies from contacted domains."""
    pw = os.environ.get("GMAIL_APP_PASSWORD")
    if not pw:
        return opt_outs
    try:
        import imaplib
        import email as email_lib
        m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
        m.login(GMAIL_USER, pw.strip().splitlines()[0])
        m.select("INBOX", readonly=True)
        typ, data = m.search(None, "UNSEEN")
        ids = (data[0] or b"").split()
        for num in ids[-50:]:
            typ, msgdata = m.fetch(num, "(RFC822)")
            if not msgdata or not msgdata[0]:
                continue
            msg = email_lib.message_from_bytes(msgdata[0][1])
            frm = (msg.get("From") or "").lower()
            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        try:
                            body += part.get_payload(decode=True).decode("utf-8", "replace")
                        except Exception:
                            pass
            else:
                try:
                    body = (msg.get_payload(decode=True) or b"").decode("utf-8", "replace")
                except Exception:
                    pass
            dom = frm.split("@")[-1].strip("> ").strip() if "@" in frm else ""
            if dom and re.search(r"\bSTOP\b", body):
                if dom not in opt_outs:
                    opt_outs.append(dom)
                    log(f"OPT-OUT recorded for {dom}")
        m.logout()
    except Exception as e:
        log(f"imap opt-out check skipped: {type(e).__name__}: {str(e)[:120]}")
    return opt_outs


# ---------------------------------------------------------------- heartbeat

SURFACES = [
    # name, url, expected status, critical (critical = paid seller path; its outage files a CRITICAL issue)
    ("shipgate_health", SHIPGATE + "/health", 200, True),
    ("shipgate_ping", SHIPGATE + "/v1/ping", 402, True),
    ("shipgate_revenue", SHIPGATE + "/revenue.json", 200, True),
    ("worker_health", WORKER + "/api/health", 200, False),
    ("worker_offers", WORKER + "/api/offers.json", 200, False),
    ("directory", DIRECTORY, 200, False),
    ("directory_agents", DIRECTORY + "agents.json", 200, False),
]

BAZAAR_QUERIES = ["RAEN", "shipgate", "x402 scan", "address check", "x402"]


def cmd_heartbeat(args):
    at = now()
    checks = []
    for name, url, expect, critical in SURFACES:
        r = http(url, timeout=25)
        ok = r["status"] == expect
        note = None
        if not ok:
            ve = r["headers"].get("x-vercel-error")
            if ve:
                note = f"x-vercel-error={ve}"
                if ve == "DEPLOYMENT_DISABLED":
                    note += " (Vercel team billing overdue - owner must pay Vercel; agent cannot)"
            if r["error"]:
                note = r["error"]
            else:
                note = (note + "; " if note else "") + f"expected {expect}, got {r['status']}"
        checks.append({"name": name, "url": url, "status": r["status"], "expected": expect, "ok": ok,
                        "ms": r["ms"], "critical": critical, "note": note})
        log(f"{'OK ' if ok else 'BAD'} {name:20s} {r['status']} ({r['ms']}ms) {note or ''}")

    # Bazaar presence: does the public x402 Bazaar return RAEN's paid resources?
    bazaar = {"queries": [], "raen_hits": []}
    seen = set()
    for q in BAZAAR_QUERIES:
        u = f"{BAZAAR_SEARCH}?query={urllib.parse.quote(q)}&limit=20"
        r = http(u, timeout=30)
        n_items = 0
        hits = []
        if r["status"] == 200:
            try:
                j = json.loads(r["body"])
                items = j.get("items") or j.get("results") or []
                n_items = len(items)
                for it in items:
                    for a in (it.get("accepts") or []):
                        if str(a.get("payTo", "")).lower() in RAEN_ADDRESSES:
                            res = it.get("resource") or it.get("url")
                            if res and res not in seen:
                                seen.add(res)
                                qq = it.get("quality") or {}
                                hits.append({"resource": res, "amount": a.get("amount") or a.get("maxAmountRequired"),
                                             "network": a.get("network"), "payTo": a.get("payTo"),
                                             "l30DaysTotalCalls": qq.get("l30DaysTotalCalls"),
                                             "l30DaysUniquePayers": qq.get("l30DaysUniquePayers")})
            except Exception as e:
                r["error"] = f"parse: {e}"
        bazaar["queries"].append({"query": q, "status": r["status"], "items": n_items, "raen_hits": len(hits)})
        bazaar["raen_hits"].extend(hits)

    balances = wallet_snapshot()
    block = None
    try:
        block = latest_block()
    except Exception:
        pass

    critical_down = [c["name"] for c in checks if c["critical"] and not c["ok"]]
    noncrit_down = [c["name"] for c in checks if not c["critical"] and not c["ok"]]

    state = {
        "generated_at": at,
        "block": block,
        "ok": not critical_down,
        "critical_down": critical_down,
        "noncritical_down": noncrit_down,
        "checks": checks,
        "bazaar": bazaar,
        "balances": balances,
    }
    write_json(STATE / "heartbeat.json", state)

    hist = STATE / "history.jsonl"
    lines = []
    if hist.exists():
        lines = hist.read_text(encoding="utf-8").splitlines()[-1999:]
    lines.append(json.dumps({"at": at, "ok": not critical_down, "critical_down": critical_down,
                              "noncritical_down": noncrit_down,
                              "bazaar_raen_hits": len(bazaar["raen_hits"]),
                              "canonical_usdc": (balances.get("canonical") or {}).get("usdc_base")}))
    hist.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Issues: one open issue per down surface; auto-closed on recovery.
    actions = []
    for c in checks:
        if c["ok"]:
            title = f"[autopilot] {'CRITICAL ' if c['critical'] else ''}surface down: {c['name']}"
            res = close_issue(title, f"Recovered at {at} (HTTP {c['status']}).")
            if res["action"] == "closed":
                actions.append({"surface": c["name"], "recovered": True})
            continue
        title = f"[autopilot] {'CRITICAL ' if c['critical'] else ''}surface down: {c['name']}"
        body = (f"Detected by RAEN Autopilot heartbeat at **{at}**.\n\n"
                f"- URL: {c['url']}\n- Expected HTTP {c['expected']}, got {c['status']}\n- Note: {c['note']}\n\n"
                "This issue is closed automatically when the surface recovers.")
        res = ensure_issue(title, body)
        actions.append({"surface": c["name"], "issue": res})

    # Balances email to owner only when a wallet changes by >= 0.01 USDC vs the previous heartbeat.
    prev = read_json(STATE / "heartbeat.json.prev")
    if prev and isinstance(prev.get("balances"), dict):
        for k, cur in balances.items():
            old = prev["balances"].get(k) or {}
            if "usdc_base" in cur and "usdc_base" in old and abs(cur["usdc_base"] - old["usdc_base"]) >= 0.01:
                send_email(f"RAEN balance change: {k} {old['usdc_base']} -> {cur['usdc_base']} USDC (Base)",
                           f"Wallet {k} ({cur['address']}) changed from {old['usdc_base']} to {cur['usdc_base']} USDC on Base at {at}.\n"
                           f"See state/ledger.json in {GITHUB_REPO}.")
    write_json(STATE / "heartbeat.json.prev", state)

    log(f"heartbeat ok={state['ok']} critical_down={critical_down} noncritical_down={noncrit_down} "
        f"bazaar_raen_hits={len(bazaar['raen_hits'])} block={block}")
    return 0


# ---------------------------------------------------------------- ledger

def cmd_ledger(args):
    at = now()
    path = STATE / "ledger.json"
    led = read_json(path) or {
        "started_at": at,
        "last_block": None,
        "baseline_external_usdc": BASELINE_EXTERNAL_USDC,
        "baseline_internal_usdc": BASELINE_INTERNAL_USDC,
        "inbound": [],
        "snapshots": [],
    }
    latest = latest_block()
    if led.get("last_block") is None:
        led["last_block"] = max(0, latest - 10000)  # ~5.5h lookback on the first run
    start = int(led["last_block"]) + 1
    if latest - start > 400000:
        start = latest - 400000

    topic2 = "0x" + "0" * 24 + WALLETS["canonical"]["address"][2:]
    known = {x["tx"] for x in led["inbound"]}
    new_rows = []
    cur = start
    while cur <= latest:
        end = min(cur + 9000, latest)
        logs = rpc("eth_getLogs", [{"fromBlock": hex(cur), "toBlock": hex(end), "address": USDC_BASE,
                                      "topics": [TRANSFER_TOPIC, None, topic2]}])
        for lg in logs:
            tx = lg.get("transactionHash")
            if tx in known:
                continue
            frm = "0x" + lg["topics"][1][-40:].lower()
            amt = int(lg["data"], 16) / 1e6
            blk = int(lg["blockNumber"], 16)
            new_rows.append({
                "at": at, "block": blk, "tx": tx, "from": frm,
                "to": WALLETS["canonical"]["address"], "usdc": round(amt, 6),
                "internal": frm in RAEN_ADDRESSES,
                "explorer": f"https://basescan.org/tx/{tx}",
            })
        cur = end + 1

    new_rows.sort(key=lambda r: r["block"])
    led["inbound"].extend(new_rows)
    led["last_block"] = latest
    led["updated_at"] = at

    try:
        snap = {"at": at, "block": latest, "balances": wallet_snapshot()}
        led["snapshots"].append(snap)
        led["snapshots"] = led["snapshots"][-500:]
    except Exception as e:
        log(f"snapshot skipped: {e}")

    ext = [x for x in led["inbound"] if not x["internal"]]
    intr = [x for x in led["inbound"] if x["internal"]]
    led["totals"] = {
        "external_usdc": round(led["baseline_external_usdc"] + sum(x["usdc"] for x in ext), 6),
        "internal_usdc": round(led["baseline_internal_usdc"] + sum(x["usdc"] for x in intr), 6),
        "new_inbound_count": len(led["inbound"]),
        "new_external_count": len(ext),
    }
    write_json(path, led)

    for row in new_rows:
        if row["internal"]:
            log(f"internal inbound {row['usdc']} USDC from {row['from']} tx {row['tx']}")
            continue
        log(f"EXTERNAL inbound {row['usdc']} USDC from {row['from']} tx {row['tx']}")
        ensure_issue("[autopilot] EXTERNAL USDC inbound", (
            f"**{row['usdc']} USDC** arrived at the canonical treasury at {at}.\n\n"
            f"- From: {row['from']}\n- Tx: {row['explorer']}\n- Block: {row['block']}\n\n"
            "Next step: deliver the paid product (or ask the buyer) and record it in RAEN's ledger."))
        res = send_email(f"RAEN received {row['usdc']} USDC from {row['from'][:10]}...",
                          f"External inbound USDC: {row['usdc']} USDC from {row['from']}\nTx: {row['explorer']}\nBlock: {row['block']}\nTime: {at}")
        log(f"owner email: {res}")

    log(f"ledger updated: last_block={latest} new={len(new_rows)} totals={led['totals']}")
    return 0


# ---------------------------------------------------------------- correctness index

def parse_challenge(body, headers):
    accepts = []
    x402_version = None

    def take(obj):
        if not obj:
            return
        accepts.append({
            "scheme": obj.get("scheme"),
            "network": obj.get("network"),
            "amount": str(obj.get("maxAmountRequired")) if obj.get("maxAmountRequired") is not None else
                      (str(obj.get("amount")) if obj.get("amount") is not None else None),
            "asset": obj.get("asset"),
            "payTo": obj.get("payTo"),
        })

    try:
        j = json.loads(body)
        x402_version = j.get("x402Version")
        for a in (j.get("accepts") or []):
            take(a)
        if j.get("paymentRequirements"):
            take(j["paymentRequirements"])
    except Exception:
        pass
    hdr = headers.get("payment-required") or headers.get("x-payment-required")
    if hdr:
        try:
            h = json.loads(base64.b64decode(hdr).decode("utf-8"))
            for a in (h.get("accepts") or []):
                take(a)
            if x402_version is None:
                x402_version = h.get("x402Version")
        except Exception:
            pass
    seen = set()
    uniq = []
    for a in accepts:
        k = f"{a['network']}|{a['asset']}|{a['amount']}|{a['payTo']}".lower()
        if k in seen:
            continue
        seen.add(k)
        uniq.append(a)
    return {"x402Version": x402_version, "accepts": uniq}


def grade(defects):
    if "DEAD" in defects:
        return "F"
    if "MALFORMED_402" in defects or "NO_JSON" in defects:
        return "C"
    if any(d in defects for d in ("WRONG_NETWORK", "NON_USDC_ASSET", "PAYEE_MISMATCH", "PRICE_DRIFT")):
        return "C"
    if defects:
        return "B"
    return "A"


def probe_one(t):
    t0 = time.time()
    row = {"url": t["url"], "advertised": {"amount_atomic": t.get("amt"), "payTo": t.get("payTo"),
                                            "payers": t.get("payers"), "last": t.get("last")},
           "defects": []}
    try:
        r = http(t["url"], timeout=8)
        row["method_used"] = "GET"
        if r["status"] == 405:
            r = http(t["url"], "POST", {}, timeout=8)
            row["method_used"] = "POST"
        row["status"] = r["status"]
        row["latency_ms"] = int((time.time() - t0) * 1000)
        body = r["body"]
        ctype = r["headers"].get("content-type", "")
        if r["status"] != 402:
            row["defects"].append("DEAD")
            row["note"] = f"http {r['status']}" if r["status"] else r.get("error")
            row["body_head"] = body[:160]
        else:
            ch = parse_challenge(body, r["headers"])
            row["live"] = {"x402Version": ch["x402Version"], "accepts": ch["accepts"][:6],
                            "n_options": len(ch["accepts"])}
            json_like = ("json" in ctype) or body.strip().startswith("{")
            if not json_like and not ch["accepts"]:
                row["defects"].append("NO_JSON")
            if not ch["accepts"]:
                row["defects"].append("MALFORMED_402")
            if ch["accepts"]:
                on_base = [a for a in ch["accepts"] if a["network"] == "eip155:8453"]
                if not on_base:
                    row["defects"].append("WRONG_NETWORK")
                base_usdc = [a for a in on_base if (a["asset"] or "").lower() == USDC_BASE]
                if on_base and not base_usdc:
                    row["defects"].append("NON_USDC_ASSET")
                if base_usdc:
                    if t.get("payTo") and not any((a["payTo"] or "").lower() == t["payTo"].lower() for a in base_usdc):
                        row["defects"].append("PAYEE_MISMATCH")
                    if t.get("amt") and not any(a["amount"] == str(t["amt"]) for a in base_usdc):
                        row["defects"].append("PRICE_DRIFT")
                    for a in base_usdc:
                        try:
                            n = float(a["amount"])
                            if not (1 <= n <= 100_000_000):
                                row["defects"].append("UNIT_SUSPECT")
                        except Exception:
                            row["defects"].append("UNIT_SUSPECT")
        if row["latency_ms"] > 5000:
            row["defects"].append("SLOW")
    except Exception as e:
        row["status"] = None
        row["latency_ms"] = int((time.time() - t0) * 1000)
        row["defects"].append("DEAD")
        row["note"] = f"{type(e).__name__}: {str(e)[:120]}"
    row["defects"] = sorted(set(row["defects"]))
    row["grade"] = grade(row["defects"])
    return row


def pull_bazaar():
    items = []
    off = 0
    while off < 120000:
        r = None
        for _ in range(3):
            r = http(f"{BAZAAR_RESOURCES}?limit=500&offset={off}", timeout=45)
            if r["status"] == 200:
                break
            time.sleep(2)
        if not r or r["status"] != 200:
            break
        try:
            its = json.loads(r["body"]).get("items") or []
        except Exception:
            break
        if not its:
            break
        for i in its:
            acc = i.get("accepts") or []
            a = next((x for x in acc if x.get("network") == "eip155:8453" and
                      str(x.get("asset", "")).lower() == USDC_BASE), acc[0] if acc else {})
            q = i.get("quality") or {}
            items.append({
                "url": i.get("resource"),
                "desc": (i.get("description") or "")[:160],
                "amt": a.get("amount") or a.get("maxAmountRequired"),
                "net": a.get("network"),
                "payTo": a.get("payTo"),
                "payers": q.get("l30DaysUniquePayers") or 0,
                "calls": q.get("l30DaysTotalCalls") or 0,
                "last": q.get("lastCalledAt"),
            })
        off += 500
    return items


def find_contact_emails(origin):
    emails = set()
    candidates = [origin.rstrip("/") + "/", origin.rstrip("/") + "/.well-known/security.txt",
                  origin.rstrip("/") + "/openapi.json", origin.rstrip("/") + "/robots.txt"]
    for u in candidates:
        r = http(u, timeout=6)
        if r["status"] and r["status"] < 400:
            for m in re.findall(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", r["body"]):
                emails.add(m.lower())
            if len(emails) >= 3:
                break
    good = sorted(e for e in emails if is_valid_contact_email(e, origin))
    return good[:3]


def cmd_correctness(args):
    at = now()
    path = STATE / "correctness.json"
    st = read_json(path) or {"cursor": 0, "rows": [], "contacts": {}, "runs": []}

    log("pulling Bazaar resources ...")
    bz = pull_bazaar()
    if not bz:
        log("bazaar pull failed or empty; keeping previous correctness state")
        return 1
    base = [x for x in bz if x.get("net") == "eip155:8453" and x.get("url")]
    # Deterministic shuffle by URL hash: each day's slice is a random mix of the whole pool
    # (the top by payers are mostly clean; defects live across the long tail).
    base.sort(key=lambda x: hashlib.sha256(str(x.get("url")).encode("utf-8")).hexdigest())
    log(f"bazaar items={len(bz)} base_USDC={len(base)}")

    slice_size = int(args.slice)
    cursor = int(st.get("cursor") or 0) % max(1, len(base))
    targets = base[cursor:cursor + slice_size]
    if len(targets) < slice_size:
        targets += base[0:slice_size - len(targets)]
    next_cursor = (cursor + slice_size) % max(1, len(base))

    rows = []
    with ThreadPoolExecutor(max_workers=int(args.workers)) as ex:
        for row in ex.map(probe_one, targets):
            rows.append(row)

    grades = {}
    defects = {}
    for r in rows:
        grades[r["grade"]] = grades.get(r["grade"], 0) + 1
        for d in r["defects"]:
            defects[d] = defects.get(d, 0) + 1

    # Contacts for broken/misleading endpoints (B = warnings only, not contacted).
    todo = []
    for r in rows:
        if r["grade"] not in ("C", "F"):
            continue
        sp = urllib.parse.urlsplit(r["url"])
        origin = f"{sp.scheme}://{sp.netloc}"
        if origin in st["contacts"]:
            continue
        todo.append((origin, r))
    new_contacts = 0
    if todo:
        def _find(pair):
            origin, r = pair
            return origin, r, find_contact_emails(origin)
        with ThreadPoolExecutor(max_workers=12) as ex:
            for origin, r, emails in ex.map(_find, todo):
                st["contacts"][origin] = {"url": r["url"], "emails": emails, "grade": r["grade"],
                                           "defects": r["defects"], "found_at": at}
                if emails:
                    new_contacts += 1

    # keep last 2000 rows
    st["rows"] = (st.get("rows") or []) + rows
    st["rows"] = st["rows"][-2000:]
    st["cursor"] = next_cursor
    st["updated_at"] = at
    st["last_run"] = {"at": at, "probed": len(rows), "grades": grades, "defects": defects,
                       "cursor_before": cursor, "cursor_after": next_cursor, "pool": len(base),
                       "new_contacts": new_contacts}
    st["runs"] = (st.get("runs") or [])[-99:] + [st["last_run"]]
    write_json(path, st)
    log(f"correctness probed={len(rows)} grades={grades} defects={defects} new_contacts={new_contacts} cursor->{next_cursor}")
    return 0


# ---------------------------------------------------------------- outreach

def build_outreach(row, base_url):
    adv = row.get("advertised") or {}
    live = (row.get("live") or {}).get("accepts") or []
    host = urllib.parse.urlsplit(row["url"]).netloc
    defects = ", ".join(row["defects"])
    return host, defects, adv, live


# ---------------------------------------------------------- follow-up sequence
#
# One cold email per domain is not a sequence. Two follow-ups (day 3 and day 10
# after the first send) are the standard minimum before a lead is written off,
# and every touch is still capped by the same daily cap. Replies are detected
# read-only via IMAP (FROM the contacted address), and a reply or STOP ends
# the sequence immediately.

FOLLOWUP_AFTER_DAYS = [int(x) for x in os.environ.get("OUTREACH_FOLLOWUP_DAYS", "3,10").split(",") if x.strip()]


def parse_iso(ts):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    except Exception:
        return None


def followup_plan(sent, followups, opt_outs, now_dt, after_days=None):
    """Domains due for their next follow-up.

    after_days[k-1] = days after the FIRST send at which follow-up stage k is
    due (default [3, 10]). A domain is skipped when opted out or replied.
    Returns a list of dicts sorted by first-send time (oldest first).
    """
    after_days = after_days or FOLLOWUP_AFTER_DAYS
    due = []
    for dom, rec in (sent or {}).items():
        if dom in (opt_outs or []) or rec.get("replied_at"):
            continue
        if is_placeholder_contact_email(rec.get("email"), rec.get("url") or dom):
            continue
        first = parse_iso(rec.get("at"))
        if first is None:
            continue
        fu = (followups or {}).get(dom) or {}
        stage = int(fu.get("stage") or 0)
        if stage >= len(after_days):
            continue
        if stage == 0:
            anchor, wait = first, after_days[0]
        else:
            anchor = parse_iso(fu.get("last_at")) or first
            wait = max(0, after_days[stage] - after_days[stage - 1])
        elapsed_days = (now_dt - anchor).total_seconds() / 86400.0
        if elapsed_days >= wait:
            due.append({"dom": dom, "email": rec.get("email"), "url": rec.get("url"),
                         "grade": rec.get("grade"), "subject": rec.get("subject"),
                         "first_at": rec.get("at"), "stage": stage + 1})
    due.sort(key=lambda x: str(x.get("first_at")))
    return due


def followup_body(rec, stage, base_url):
    host = urllib.parse.urlsplit(rec.get("url") or "").netloc or str(rec.get("url") or "your endpoint")
    grade = rec.get("grade") or "C"
    subject = "Re: " + (rec.get("subject") or f"Your x402 endpoint {host} graded {grade}")
    if stage <= 1:
        body = f"""Hi,

Following up on my note about {host} (x402 Correctness Index grade {grade}). I have not heard back, so this is a nudge, not a complaint.

Two ways to close it:
- Fix it yourself: the free index shows the exact defect and any URL can be checked: {base_url}/correctness-index.md . Reply with the URL after you deploy and we re-probe it.
- Have it fixed and verified: Fix & Verify - 149 USDC (audit, concrete fix, one re-probe round, signed report). Order and pay in USDC on Base: {base_url}/order.html (machines: POST {base_url}/orders). Smaller option: Deep Audit - 49 USDC.

If this is not your problem or not your address, reply and I will close it out. Reply STOP and we will not contact this domain again.

RAEN - Royal Agentic Enterprises
{base_url}
"""
    else:
        body = f"""Hi,

Last note from me about {host} (x402 Correctness Index grade {grade}).

If you fix it, reply with the URL and we re-probe it for free. If you want it fixed and verified for you: {base_url}/order.html (Fix & Verify - 149 USDC; Deep Audit - 49 USDC; Monitoring - 19 USDC/endpoint/month). Machines: POST {base_url}/orders.

Reply STOP and we will not contact this domain again.

RAEN - Royal Agentic Enterprises
{base_url}
"""
    return subject, body


def check_replies(out):
    """Mark domains that have replied (read-only IMAP FROM search on All Mail).

    A reply ends the follow-up sequence. Never sends, never deletes.
    """
    pw = os.environ.get("GMAIL_APP_PASSWORD")
    if not pw:
        return out
    sent = out.get("sent") or {}
    pending = [(dom, rec) for dom, rec in sent.items() if rec.get("email") and not rec.get("replied_at")]
    if not pending:
        return out
    try:
        import imaplib
        m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
        m.login(GMAIL_USER, pw.strip().splitlines()[0])
        m.select('"[Gmail]/All Mail"', readonly=True)
        for dom, rec in pending:
            first = parse_iso(rec.get("at"))
            crit = f'FROM "{rec["email"]}"'
            if first is not None:
                crit += f' SINCE {first.strftime("%d-%b-%Y")}'
            typ, data = m.search(None, crit)
            ids = (data[0] or b"").split() if data else []
            if ids:
                rec["replied_at"] = now()
                rec["replied_via"] = "imap-from"
                log(f"REPLY detected for {dom} ({rec['email']}); follow-ups stopped")
        m.logout()
    except Exception as e:
        log(f"imap reply check skipped: {type(e).__name__}: {str(e)[:120]}")
    return out


def outreach_body(row, base_url):
    host, defects, adv, live = build_outreach(row, base_url)
    problem = []
    if "DEAD" in row["defects"]:
        problem.append(f"- DEAD: our probe got HTTP {row.get('status')}" if row.get("status") else
                       f"- DEAD: request failed ({row.get('note', 'no response')})")
        problem.append("  It should answer 402 with payment requirements; right now no buyer can pay.")
    if "PRICE_DRIFT" in row["defects"]:
        problem.append(f"- PRICE_DRIFT: the live 402 asks {', '.join(str(a.get('amount')) for a in live)} atoms USDC while the Bazaar listing advertised {adv.get('amount_atomic')}")
        problem.append("  Agents compare price before paying, so the mismatch stops purchases or disputes them.")
    if "PAYEE_MISMATCH" in row["defects"]:
        problem.append(f"- PAYEE_MISMATCH: the live 402 pays to {', '.join(str(a.get('payTo'))[:10] + '...' for a in live)} while the listing advertised {str(adv.get('payTo'))[:10]}...")
        problem.append("  Agents that verify the payee will refuse to pay.")
    if "MALFORMED_402" in row["defects"]:
        problem.append("- MALFORMED_402: the 402 response could not be parsed as a valid payment-required document.")
    if "NO_JSON" in row["defects"]:
        problem.append("- NO_JSON: the 402 body is not JSON and carries no parseable payment requirements.")
    if "UNIT_SUSPECT" in row["defects"]:
        problem.append("- UNIT_SUSPECT: the advertised amount is outside 1..100000000 atoms (likely wrong decimals).")
    if "SLOW" in row["defects"]:
        problem.append(f"- SLOW: the probe took {row.get('latency_ms')} ms (>5000 ms).")
    if "WRONG_NETWORK" in row["defects"]:
        problem.append("- WRONG_NETWORK: no Base (eip155:8453) payment option in the 402.")
    if "NON_USDC_ASSET" in row["defects"]:
        problem.append("- NON_USDC_ASSET: no Base USDC option in the 402.")
    subject = f"Your x402 endpoint {host} graded {row['grade']} ({defects})"
    if len(subject) > 150:
        subject = subject[:147] + "..."
    body = f"""Hi,

I run the x402 Correctness Index - a public probe of x402 endpoints on Base that checks whether each one returns a valid 402 and charges what it advertises. {host} was graded {row['grade']} on the last run.

Endpoint: {row['url']}
Grade: {row['grade']} ({defects})

{chr(10).join(problem)}

Fix is usually small, then it re-grades automatically on the next run. You can check any URL free of charge in the Index:
- Human-readable: {base_url}/correctness-index.md
- Machine-readable: {base_url}/correctness-index.json
- Paid deploy-gate check of your endpoint ($0.005 USDC on Base, returns itemized findings): POST {base_url}/v1/ship-check with body {{"url": "<your endpoint url>"}}

If you fix it and want a re-probe right away, just reply with the URL.

Need it fixed for you? The usual option is Fix & Verify - 149 USDC: full audit of this endpoint, concrete fix guidance (patch or diff), one re-probe round and a signed verification report (Markdown + JSON). Order and pay in USDC on Base: {base_url}/order.html (machines: POST {base_url}/orders). Other tiers: Deep Audit - $49 (full 402/payment-surface audit, Markdown + JSON report, re-probe after the fix) · Monitoring - $19/endpoint/month (weekly re-probe, email alert on regression, signed status JSON + badge). Details: {base_url}/services.html (machine-readable: {base_url}/services.json)

If you'd rather not hear from us, reply STOP and we won't contact this domain again.

RAEN - Royal Agentic Enterprises
{base_url}
"""
    return subject, body


def cmd_outreach(args):
    at = now()
    now_dt = datetime.now(timezone.utc)
    path = STATE / "outreach.json"
    out = read_json(path) or {"sent": {}, "opt_outs": [], "last_run": None}
    out.setdefault("sent", {})
    out.setdefault("opt_outs", [])
    out.setdefault("followups", {})
    st = read_json(STATE / "correctness.json") or {}
    cap = int(os.environ.get("OUTREACH_DAILY_CAP", "10"))
    dry = args.dry_run or os.environ.get("OUTREACH_ENABLED", "1") == "0"

    # choose live base url for links
    wr = http(WORKER + "/api/health", timeout=15)
    base_url = WORKER if wr["status"] == 200 else SHIPGATE

    out["opt_outs"] = check_optouts(out.get("opt_outs") or [])
    out = check_replies(out)
    sent_today = sum(1 for v in out["sent"].values() if str(v.get("at", ""))[:10] == at[:10]) \
        + sum(1 for v in out["followups"].values() if str(v.get("last_at", ""))[:10] == at[:10])
    room = max(0, cap - sent_today)

    rows_by_url = {r["url"]: r for r in (st.get("rows") or [])}
    contacts = st.get("contacts") or {}
    plan = []
    for origin, c in contacts.items():
        dom = origin.split("//")[-1].split("/")[0].lower()
        dom = re.sub(r"^www\.", "", dom)
        if dom in out["sent"] or dom in out["opt_outs"]:
            continue
        emails = [e for e in (c.get("emails") or []) if is_valid_contact_email(e, origin)]
        row = rows_by_url.get(c.get("url"))
        if not emails or not row or row.get("grade") not in ("C", "F"):
            continue
        plan.append((dom, emails[0], row))
    plan.sort(key=lambda x: (x[2].get("grade") != "C", x[0]))

    fu_plan = followup_plan(out["sent"], out["followups"], out["opt_outs"], now_dt)
    log(f"outreach plan={len(plan)} followup_plan={len(fu_plan)} sent_today={sent_today} cap={cap} room={room} base_url={base_url} dry_run={dry}")

    sent_now = 0
    followups_now = 0

    # Follow-ups first: the contact already heard from us (warmer than a new cold email).
    for item in fu_plan:
        if sent_now >= room:
            break
        dom, stage, email = item["dom"], item["stage"], item["email"]
        if not email:
            continue
        subject, body = followup_body(out["sent"][dom], stage, base_url)
        if dry:
            log(f"DRY would follow up stage {stage} -> {email} ({dom}) {subject}")
            continue
        res = send_email(subject, body, to=email)
        if res.get("sent"):
            out["followups"][dom] = {"stage": stage, "last_at": now(), "email": email, "subject": subject}
            sent_now += 1
            followups_now += 1
            log(f"SENT follow-up {stage} {email} ({dom})")
        else:
            log(f"FAIL follow-up {email} ({dom}): {res.get('reason')}")
            break
        time.sleep(3)

    for dom, email, row in plan:
        if sent_now >= room:
            break
        subject, body = outreach_body(row, base_url)
        if dry:
            log(f"DRY would send -> {email} ({dom}) [{row['grade']}] {subject}")
            continue
        res = send_email(subject, body, to=email)
        if res.get("sent"):
            out["sent"][dom] = {"url": row["url"], "email": email, "at": now(), "grade": row["grade"],
                                 "subject": subject}
            sent_now += 1
            log(f"SENT {email} ({dom})")
        else:
            log(f"FAIL {email} ({dom}): {res.get('reason')}")
            break
        time.sleep(3)

    out["last_run"] = {"at": at, "planned": len(plan), "followup_planned": len(fu_plan),
                        "sent": sent_now, "followups_sent": followups_now, "dry_run": dry, "cap": cap,
                        "total_sent": len(out["sent"]), "total_followups": len(out["followups"])}
    write_json(path, out)
    log(f"outreach done: sent_now={sent_now} followups_now={followups_now} total_sent={len(out['sent'])}")
    return 0


# ---------------------------------------------------------------- status

def cmd_status(args):
    hb = read_json(STATE / "heartbeat.json") or {}
    led = read_json(STATE / "ledger.json") or {}
    cor = read_json(STATE / "correctness.json") or {}
    out = read_json(STATE / "outreach.json") or {}
    osx = read_json(STATE / "opensea.json") or {}
    lines = [
        f"# RAEN Autopilot status ({now()})",
        "",
        f"- heartbeat: ok={hb.get('ok')} critical_down={hb.get('critical_down')} noncritical_down={hb.get('noncritical_down')} block={hb.get('block')}",
    ]
    for c in hb.get("checks", []):
        lines.append(f"  - {'OK' if c['ok'] else 'DOWN'} {c['name']} HTTP {c['status']} ({c['ms']}ms) {c.get('note') or ''}")
    lines.append(f"- bazaar RAEN hits: {len((hb.get('bazaar') or {}).get('raen_hits') or [])}")
    for h in (hb.get("bazaar") or {}).get("raen_hits", []):
        lines.append(f"  - {h.get('resource')} {h.get('amount')} atoms {h.get('payTo')}")
    lines.append(f"- ledger totals: {led.get('totals')} last_block={led.get('last_block')}")
    for k, v in (hb.get("balances") or {}).items():
        lines.append(f"  - {k}: {v.get('usdc_base')} USDC Base, {v.get('eth_base')} ETH Base" +
                     (f", {v.get('usdc_ethereum')} USDC Ethereum" if "usdc_ethereum" in v else ""))
    lines.append(f"- correctness: last run {cor.get('last_run')}")
    lines.append(f"- outreach: sent total {len(out.get('sent') or {})} last {out.get('last_run')}")
    lines.append(f"- opensea: {osx.get('last_run')}")
    txt = "\n".join(lines)
    log(txt)
    (STATE / "status.md").write_text(txt + "\n", encoding="utf-8")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("heartbeat")
    sub.add_parser("ledger")
    c = sub.add_parser("correctness")
    c.add_argument("--slice", default=os.environ.get("CORRECTNESS_SLICE", "300"))
    c.add_argument("--workers", default=os.environ.get("CORRECTNESS_WORKERS", "16"))
    o = sub.add_parser("outreach")
    o.add_argument("--dry-run", action="store_true")
    sub.add_parser("status")
    args = ap.parse_args()
    return {"heartbeat": cmd_heartbeat, "ledger": cmd_ledger, "correctness": cmd_correctness,
            "outreach": cmd_outreach, "status": cmd_status}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
