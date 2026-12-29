# RAEN Autopilot status (2026-12-29T05:17:10Z)

- heartbeat: ok=True critical_down=[] noncritical_down=['worker_health', 'worker_offers'] block=76655259
  - OK shipgate_health HTTP 200 (298ms) 
  - OK shipgate_ping HTTP 402 (101ms) 
  - OK shipgate_revenue HTTP 200 (114ms) 
  - DOWN worker_health HTTP 402 (142ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - DOWN worker_offers HTTP 402 (118ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - OK directory HTTP 200 (110ms) 
  - OK directory_agents HTTP 200 (76ms) 
- bazaar RAEN hits: 0
- ledger totals: {'external_usdc': 0.442104, 'internal_usdc': 0.05, 'new_inbound_count': 0, 'new_external_count': 0} last_block=76645539
  - canonical: 19.106104 USDC Base, 1e-06 ETH Base
  - agentcash: 10.788259 USDC Base, 0.001695 ETH Base, 5.0 USDC Ethereum
  - retired: 16.628295 USDC Base, 1e-06 ETH Base
  - twin: 26.696473 USDC Base, 0.002492 ETH Base
- correctness: last run {'at': '2026-12-29T04:46:34Z', 'probed': 300, 'grades': {'A': 248, 'F': 31, 'C': 21}, 'defects': {'DEAD': 31, 'PAYEE_MISMATCH': 3, 'PRICE_DRIFT': 18}, 'cursor_before': 70, 'cursor_after': 370, 'pool': 29344, 'new_contacts': 34}
- outreach: sent total 10 last {'at': '2026-12-29T04:51:04Z', 'planned': 34, 'sent': 10, 'dry_run': False, 'cap': 10, 'total_sent': 10}
- opensea: {'at': '2026-12-29T04:45:13Z', 'assets_checked': 21, 'listed': 20, 'unlisted': 1, 'new_offers': 0, 'total_offers_now': 0}
