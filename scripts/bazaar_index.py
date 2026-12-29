#!/usr/bin/env python3
"""Coinbase Bazaar (Agentic Market) indexing for RAEN paid routes.

Bazaar has no sign-up form. Per Coinbase docs (x402/seller/get-discovered):
a route is indexed when (1) its HTTP 402 carries a valid `extensions.bazaar`
discovery declaration, (2) the challenge metadata is valid, and (3) at least
one payment settles through the CDP Facilitator. Indexing takes up to 15
minutes and a route with no settlement for 30 days is removed from the index.

Commands:
  validate   POST /platform/v2/x402/validate for every route, record results
  due        print routes that need a fresh (self-paid) settlement
  record     record a self-paid call result (used by scripts/self_pay.mjs)
  check      search the public Bazaar for RAEN payTo, record hits
  status     render state/bazaar-status.md

All self-payments are RAEN's own wallet -> RAEN canonical treasury (internal
receipts, never counted as revenue; see /receipts.json).
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
BAZAAR_FILE = STATE / "bazaar.json"

UA = "raen-autopilot/1.0 (+https://github.com/bshelby88/raen-agent-autopilot)"
VALIDATE_URL = "https://api.cdp.coinbase.com/platform/v2/x402/validate"
SEARCH_URL = "https://api.cdp.coinbase.com/platform/v2/x402/discovery/search"
RESOURCES_URL = "https://api.cdp.coinbase.com/platform/v2/x402/discovery/resources"

CANONICAL = "0x9b8a27e03ceba490953cda8ab1291c0e13baf72f"
AGENTCASH = "0xfbc0eb7811d477e55261d956df39f0046e192240"
RETIRED = "0x7861db4efc14a1ed5dd8c96c528a3796560f1393"
TWIN = "0x9b8a2786a3df7a7837ccfc4e792e9eb90a36f72f"
RAEN_ADDRESSES = [a.lower() for a in (CANONICAL, AGENTCASH, RETIRED, TWIN)]

# A route is kept indexed by at least one settlement per 30 days (CDP removes
# stale routes). Re-pay when the last settlement is older than 25 days.
REPAY_AFTER_DAYS = 25

ROUTES = [
    {
        "name": "shipgate_ping",
        "method": "GET",
        "url": "https://shipgate402.fly.dev/v1/ping",
        "body": None,
    },
    {
        "name": "shipgate_ship_check",
        "method": "POST",
        "url": "https://shipgate402.fly.dev/v1/ship-check",
        "body": {"url": "https://shipgate402.fly.dev/v1/ping"},
    },
    {
        "name": "shipgate_ship_check_batch",
        "method": "POST",
        "url": "https://shipgate402.fly.dev/v1/ship-check/batch",
        "body": {"urls": ["https://shipgate402.fly.dev/v1/ping"]},
    },
]

BAZAAR_QUERIES = [
    "shipgate",
    "x402 ship check",
    "validate x402 endpoint",
    "x402 liveness ping",
    "RAEN",
]


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def http(url: str, method: str = "GET", payload=None, timeout: int = 45):
    data = None
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read().decode("utf-8", "replace")
            return {"status": res.status, "body": body, "headers": {k.lower(): v for k, v in res.headers.items()}}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return {"status": e.code, "body": body, "headers": {k.lower(): v for k, v in e.headers.items()}}
    except Exception as e:  # noqa: BLE001
        return {"status": 0, "body": "", "error": f"{type(e).__name__}: {e}", "headers": {}}


def load_state() -> dict:
    st = read_json(BAZAAR_FILE, {})
    if not isinstance(st, dict):
        st = {}
    routes = st.get("routes") or {}
    for r in ROUTES:
        entry = routes.get(r["url"]) or {}
        entry.update({"name": r["name"], "method": r["method"], "url": r["url"], "body": r.get("body")})
        routes[r["url"]] = entry
    st["routes"] = routes
    return st


def cmd_validate(_args):
    st = load_state()
    ok_all = True
    for r in ROUTES:
        payload = {"resource": r["url"], "method": r["method"]}
        if r.get("body") is not None:
            payload["body"] = r["body"]
        res = http(VALIDATE_URL, method="POST", payload=payload)
        entry = st["routes"][r["url"]]
        entry["last_validated_at"] = now()
        entry["validate_status"] = res["status"]
        try:
            j = json.loads(res["body"])
        except Exception:
            j = {"raw": res["body"][:500]}
        valid = j.get("valid")
        sim = (j.get("simulation") or {}).get("outcome") if isinstance(j.get("simulation"), dict) else None
        preflight = j.get("preflight") or {}
        # keep a compact record of the validator response
        entry["validation"] = {
            "valid": valid,
            "simulation_outcome": sim,
            "preflight": preflight,
            "error": j.get("error") or res.get("error"),
            "raw_keys": list(j.keys())[:20],
        }
        if valid is not True:
            ok_all = False
        print(f"VALIDATE {r['name']:26s} http={res['status']} valid={valid} sim={sim} err={j.get('error') or res.get('error')}")
        if preflight:
            print("  preflight:", json.dumps(preflight)[:600])
    st["last_validate_at"] = now()
    write_json(BAZAAR_FILE, st)
    return 0 if ok_all else 1


def cmd_due(_args):
    st = load_state()
    due = []
    for r in ROUTES:
        entry = st["routes"][r["url"]]
        last = parse_ts(entry.get("last_paid_at"))
        if last is None or (datetime.now(timezone.utc) - last).days >= REPAY_AFTER_DAYS:
            due.append(r)
    for r in due:
        print(r["url"])
    return 0


def cmd_record(args):
    # record <url> <http_status> <tx> <payment_response_json>
    if len(args) < 3:
        print("usage: record <url> <paid_status> <tx>", file=sys.stderr)
        return 2
    url, status, tx = args[0], args[1], args[2]
    st = load_state()
    entry = st["routes"].get(url)
    if entry is None:
        print(f"unknown route {url}", file=sys.stderr)
        return 2
    entry["last_paid_at"] = now()
    entry["last_paid_status"] = status
    entry["last_tx"] = tx
    write_json(BAZAAR_FILE, st)
    print(f"RECORDED {url} status={status} tx={tx}")
    return 0


def _hits_from(items):
    hits = []
    for it in items or []:
        accepts = it.get("accepts") or []
        for a in accepts:
            if str(a.get("payTo", "")).lower() in RAEN_ADDRESSES:
                res = it.get("resource") or it.get("url")
                q = it.get("quality") or {}
                hits.append({
                    "resource": res,
                    "description": (it.get("description") or "")[:200],
                    "payTo": a.get("payTo"),
                    "amount": a.get("amount") or a.get("maxAmountRequired"),
                    "network": a.get("network"),
                    "l30DaysTotalCalls": q.get("l30DaysTotalCalls"),
                    "l30DaysUniquePayers": q.get("l30DaysUniquePayers"),
                    "lastCalledAt": q.get("lastCalledAt"),
                })
    return hits


def cmd_check(_args):
    st = load_state()
    all_hits = {}
    queries = []
    for q in BAZAAR_QUERIES:
        u = f"{SEARCH_URL}?query={urllib.parse.quote(q)}&limit=20"
        res = http(u)
        n_items = 0
        hits = []
        if res["status"] == 200:
            try:
                j = json.loads(res["body"])
                # search API returns {"resources": [...], "searchMethod": ...}
                items = j.get("resources") or j.get("items") or j.get("results") or []
                n_items = len(items)
                hits = _hits_from(items)
            except Exception as e:  # noqa: BLE001
                res["error"] = f"parse: {e}"
        queries.append({"query": q, "status": res["status"], "items": n_items, "raen_hits": len(hits),
                        "error": res.get("error")})
        for h in hits:
            all_hits[h["resource"]] = h
        print(f"SEARCH {q!r:28s} http={res['status']} items={n_items} raen_hits={len(hits)}")
    # direct payTo lookup (limit is capped at 20 by the API)
    res = http(f"{SEARCH_URL}?payTo={CANONICAL}&limit=20")
    payto_hits = []
    if res["status"] == 200:
        try:
            j = json.loads(res["body"])
            payto_hits = _hits_from(j.get("resources") or j.get("items") or [])
        except Exception as e:  # noqa: BLE001
            res["error"] = f"parse: {e}"
    for h in payto_hits:
        all_hits[h["resource"]] = h
    print(f"SEARCH payTo={CANONICAL[:10]}… http={res['status']} raen_hits={len(payto_hits)}")
    # full catalog scan (GET /discovery/resources is paginated: items + pagination.total)
    catalog_total = 0
    catalog_hits = []
    offset = 0
    for _ in range(10):
        r2 = http(f"{RESOURCES_URL}?type=http&limit=1000&offset={offset}")
        if r2["status"] != 200:
            break
        try:
            j2 = json.loads(r2["body"])
        except Exception:  # noqa: BLE001
            break
        items2 = j2.get("items") or []
        pg = j2.get("pagination") or {}
        catalog_total = pg.get("total") or catalog_total
        hits2 = _hits_from(items2)
        catalog_hits.extend(hits2)
        for h in hits2:
            all_hits[h["resource"]] = h
        offset += len(items2)
        if not items2 or offset >= (catalog_total or 0):
            break
    print(f"CATALOG scanned={offset} total={catalog_total} raen_hits={len(catalog_hits)}")
    # Agentic Market public API (separate frontend surface)
    am = []
    for q in ("shipgate", "RAEN", "address check"):
        r3 = http(f"https://api.agentic.market/v1/services/search?q={urllib.parse.quote(q)}")
        body = r3["body"] or ""
        found = ("shipgate402" in body) or any(a in body.lower() for a in RAEN_ADDRESSES)
        am.append({"query": q, "status": r3["status"], "found": found, "bytes": len(body)})
        print(f"AGENTIC_MARKET {q!r:16s} http={r3['status']} found={found} bytes={len(body)}")
    st["last_check_at"] = now()
    st["last_check"] = {"queries": queries, "payto_status": res["status"], "payto_hits": len(payto_hits),
                         "catalog_scanned": offset, "catalog_total": catalog_total,
                         "catalog_hits": len(catalog_hits), "agentic_market": am,
                         "raen_hits": list(all_hits.values())}
    for url, entry in st["routes"].items():
        entry["indexed"] = url in all_hits
    write_json(BAZAAR_FILE, st)
    print(f"TOTAL RAEN BAZAAR HITS: {len(all_hits)}")
    return 0


def cmd_status(_args):
    st = load_state()
    lines = [f"# RAEN Bazaar index status ({now()})", ""]
    lines.append(f"- last validate: {st.get('last_validate_at')}")
    lines.append(f"- last check: {st.get('last_check_at')} — RAEN hits: {len((st.get('last_check') or {}).get('raen_hits') or [])}")
    lines.append("")
    lines.append("| route | method | valid | last paid | paid status | tx | indexed |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in ROUTES:
        e = st["routes"][r["url"]]
        v = (e.get("validation") or {}).get("valid")
        lines.append(f"| {r['url']} | {r['method']} | {v} | {e.get('last_paid_at') or '-'} | {e.get('last_paid_status') or '-'} | {e.get('last_tx') or '-'} | {e.get('indexed')} |")
    hits = (st.get("last_check") or {}).get("raen_hits") or []
    if hits:
        lines.append("")
        lines.append("## Bazaar hits")
        for h in hits:
            lines.append(f"- {h['resource']} (payTo {h['payTo']}, calls30d {h['l30DaysTotalCalls']}, payers30d {h['l30DaysUniquePayers']})")
    text = "\n".join(lines) + "\n"
    (STATE / "bazaar-status.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


def main(argv):
    cmd = argv[0] if argv else "status"
    fn = {"validate": cmd_validate, "due": cmd_due, "record": cmd_record, "check": cmd_check, "status": cmd_status}.get(cmd)
    if fn is None:
        print(f"unknown command {cmd}", file=sys.stderr)
        return 2
    return fn(argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
