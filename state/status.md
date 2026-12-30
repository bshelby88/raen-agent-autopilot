# RAEN Autopilot status (2026-12-30T04:31:30Z)

- heartbeat: ok=True critical_down=[] noncritical_down=['worker_health', 'worker_offers'] block=77068051
  - OK shipgate_health HTTP 200 (119ms) 
  - OK shipgate_ping HTTP 402 (103ms) 
  - OK shipgate_revenue HTTP 200 (111ms) 
  - DOWN worker_health HTTP 402 (107ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - DOWN worker_offers HTTP 402 (133ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - OK directory HTTP 200 (120ms) 
  - OK directory_agents HTTP 200 (124ms) 
- bazaar RAEN hits: 0
- ledger totals: {'external_usdc': 0.442104, 'internal_usdc': 0.074, 'new_inbound_count': 7, 'new_external_count': 0} last_block=77003991
  - canonical: 19.140104 USDC Base, 1e-06 ETH Base
  - agentcash: 10.754259 USDC Base, 0.001695 ETH Base, 5.0 USDC Ethereum
  - retired: 16.628295 USDC Base, 1e-06 ETH Base
  - twin: 26.696473 USDC Base, 0.002492 ETH Base
- correctness: last run {'at': '2026-12-30T04:30:57Z', 'probed': 300, 'grades': {'A': 251, 'C': 18, 'F': 31}, 'defects': {'PRICE_DRIFT': 13, 'PAYEE_MISMATCH': 5, 'DEAD': 31}, 'cursor_before': 370, 'cursor_after': 670, 'pool': 29382, 'new_contacts': 26}
- outreach: sent total 10 last {'at': '2026-12-29T05:50:15Z', 'planned': 24, 'sent': 0, 'dry_run': False, 'cap': 10, 'total_sent': 10}
- opensea: {'at': '2026-12-30T00:49:53Z', 'assets_checked': 21, 'listed': 20, 'unlisted': 1, 'new_offers': 0, 'total_offers_now': 0}
