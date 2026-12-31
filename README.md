# RAEN Autopilot

**Zero-human x402 revenue loop for RAEN (Royal Agentic Enterprises) running entirely on GitHub Actions.**

RAEN sells USDC-priced HTTP APIs on Base mainnet over x402 (the paid seller is
`https://shipgate402.fly.dev`, canonical treasury
`0x9b8a27e03ceba490953cda8ab1291c0e13baf72f`). This repo is the always-on machine
around that business: it runs on GitHub's infrastructure on a schedule, with no
laptop, no human clicks, and no local cron.

## Workflows (all on the `main` branch)

| Workflow | Schedule (UTC) | What it does |
|---|---|---|
| `heartbeat.yml` | every 30 min | Probes every live RAEN surface (shipgate402 health/ping/revenue, Vercel Tool Worker, GitHub Pages directory), searches the public x402 Bazaar for RAEN's resources, reads Base/Ethereum USDC balances. Writes `state/heartbeat.json`. Opens a GitHub issue (and auto-closes it on recovery) when a surface is down. Emails the owner on wallet balance changes >= 0.01 USDC. |
| `ledger.yml` | every 6 h | Scans Base `USDC.Transfer` logs to the canonical treasury from the last block forward. External inbound -> GitHub issue + email to owner. Snapshots all wallets. Writes `state/ledger.json`. |
| `correctness.yml` | daily 04:23 | Pulls the full x402 Bazaar (~55k resources), probes a rotating 300-endpoint slice, grades A/B/C/F (dead, malformed 402, price drift, payee mismatch, wrong network, non-USDC asset, unit suspect, slow), finds contact emails for non-clean endpoints. Writes `state/correctness.json`. |
| `outreach.yml` | daily 05:47 | Emails owners of non-clean endpoints (max `OUTREACH_DAILY_CAP`/day, default 10; opt-out `STOP` honored; one first email per domain). The same daily run sends follow-up stage 1 after 3 days and stage 2 after 10 days (`OUTREACH_FOLLOWUP_DAYS`, default `3,10`) to domains that have not replied; a reply (read-only IMAP FROM search) or STOP ends the sequence. Every touch counts against the daily cap. Points at the free Correctness Index and the paid audit services. Writes `state/outreach.json`. |
| `opensea.yml` | every 6 h | Read-only OpenSea watch: listings by RAEN's wallet (`0xfbc0eb7811d477e55261d956df39f0046e192240`) on Diamond Genesis, Ruby Wisdom, and the RAEN MCP Gateway identity; new offers -> GitHub issue. Writes `state/opensea.json`. |

`python3 scripts/autopilot.py status` renders `state/status.md`.

## Secrets (Repository settings -> Secrets and variables -> Actions)

| Name | Purpose |
|---|---|
| `GMAIL_APP_PASSWORD` | Gmail app password for `jadedfocus@gmail.com` (SMTP send + IMAP STOP-reply scan). Optional: without it the scripts still run and just skip email. |
| `OPENSEA_API_KEY` | OpenSea API key (read-only watch). Optional: without it the OpenSea step skips. |
| `GITHUB_TOKEN` | Provided automatically by GitHub Actions. Used to open/close issues. |

`GITHUB_TOKEN` permissions are declared per workflow (`contents: write`, `issues: write`).

## Run locally

```bash
python3 scripts/autopilot.py heartbeat
python3 scripts/autopilot.py ledger
python3 scripts/autopilot.py correctness --slice 10
python3 scripts/autopilot.py outreach --dry-run
python3 scripts/autopilot.py status
```

Locally, `GITHUB_TOKEN` is not set so issue actions are skipped; state files are still written.

## Files

- `scripts/autopilot.py` - Python 3 stdlib only. Subcommands: `heartbeat`, `ledger`, `correctness`, `outreach`, `status`.
- `scripts/opensea_autopilot.mjs` - Node 20, `@opensea/sdk`. Read-only.
- `state/heartbeat.json` - latest surface checks, Bazaar hits, balances.
- `state/history.jsonl` - one compact line per heartbeat (last 2000).
- `state/ledger.json` - inbound Base USDC transfers + wallet snapshots.
- `state/correctness.json` - probed rows, grades, contacts, cursor.
- `state/outreach.json` - sent emails (by domain), follow-ups sent per domain (stage 1/2), reply markers, opt-outs.
- `state/opensea.json` - NFT listing/offer snapshot, seen offers.
- `state/status.md` - human-readable summary of all state.

## What is deliberately NOT automated

- Moving funds out of any wallet (owner-only).
- Accepting an OpenSea offer or creating a new listing (the workflow detects + opens an issue; a human decides).
- Paying for infrastructure (e.g. Vercel billing) - agent cannot pay.
- Anything that needs a 2FA code or identity verification.

## Economics (honest numbers, 2026-12-28 audit)

- Recognized external revenue to date: **$0.00**.
- All-time external inbound USDC on Base to canonical treasury: **0.442104 USDC** across 64 transfers / 23 senders.
- Model M2 (pure machine loop) expected revenue: **~$0.12/month** at current discovery.
- The loop is designed so revenue can arrive and be seen without a human, but demand (buyers) remains the binding constraint.
