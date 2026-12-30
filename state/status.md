# RAEN Autopilot status (2026-12-30T21:10:22Z)

- heartbeat: ok=False critical_down=['shipgate_revenue'] noncritical_down=['worker_health', 'worker_offers'] block=77373213
  - OK shipgate_health HTTP 200 (282ms) 
  - OK shipgate_ping HTTP 402 (161ms) 
  - DOWN shipgate_revenue HTTP 404 (155ms) expected 200, got 404
  - DOWN worker_health HTTP 402 (141ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - DOWN worker_offers HTTP 402 (118ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - OK directory HTTP 200 (179ms) 
  - OK directory_agents HTTP 200 (203ms) 
- bazaar RAEN hits: 0
- ledger totals: {'external_usdc': 0.442104, 'internal_usdc': 0.101, 'new_inbound_count': 14, 'new_external_count': 0} last_block=77323781
  - canonical: 19.177104 USDC Base, 1e-06 ETH Base
  - agentcash: 10.717259 USDC Base, 0.001695 ETH Base, 5.0 USDC Ethereum
  - retired: 16.628295 USDC Base, 1e-06 ETH Base
  - twin: 26.696473 USDC Base, 0.002492 ETH Base
- correctness: last run {'at': '2026-12-30T04:30:57Z', 'probed': 300, 'grades': {'A': 251, 'C': 18, 'F': 31}, 'defects': {'PRICE_DRIFT': 13, 'PAYEE_MISMATCH': 5, 'DEAD': 31}, 'cursor_before': 370, 'cursor_after': 670, 'pool': 29382, 'new_contacts': 26}
- outreach: sent total 20 last {'at': '2026-12-30T05:49:37Z', 'planned': 47, 'sent': 10, 'dry_run': False, 'cap': 10, 'total_sent': 20}
- opensea: {'at': '2026-12-30T18:39:35Z', 'assets_checked': 21, 'listed': 20, 'unlisted': 1, 'new_offers': 0, 'total_offers_now': 0}
