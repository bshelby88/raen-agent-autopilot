# RAEN Autopilot status (2027-01-01T05:50:16Z)

- heartbeat: ok=True critical_down=[] noncritical_down=['worker_health', 'worker_offers'] block=77903337
  - OK shipgate_health HTTP 200 (210ms) 
  - OK shipgate_ping HTTP 402 (140ms) 
  - OK shipgate_revenue HTTP 200 (139ms) 
  - DOWN worker_health HTTP 402 (50ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - DOWN worker_offers HTTP 402 (51ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - OK directory HTTP 200 (185ms) 
  - OK directory_agents HTTP 200 (138ms) 
- bazaar RAEN hits: 0
- ledger totals: {'external_usdc': 0.448104, 'internal_usdc': 0.326, 'new_inbound_count': 43, 'new_external_count': 2} last_block=77869277
  - canonical: 19.402562 USDC Base, 1e-06 ETH Base
  - agentcash: 10.512259 USDC Base, 0.001695 ETH Base, 5.0 USDC Ethereum
  - retired: 16.628295 USDC Base, 1e-06 ETH Base
  - twin: 26.696473 USDC Base, 0.002492 ETH Base
- correctness: last run {'at': '2027-01-01T04:30:33Z', 'probed': 300, 'grades': {'A': 257, 'F': 23, 'C': 19, 'B': 1}, 'defects': {'DEAD': 23, 'PAYEE_MISMATCH': 7, 'UNIT_SUSPECT': 1, 'PRICE_DRIFT': 12}, 'cursor_before': 970, 'cursor_after': 1270, 'pool': 29873, 'new_contacts': 14}
- outreach: sent total 31 last {'at': '2027-01-01T05:49:36Z', 'planned': 40, 'followup_planned': 9, 'sent': 10, 'followups_sent': 9, 'dry_run': False, 'cap': 10, 'total_sent': 31, 'total_followups': 9}
- opensea: {'at': '2027-01-01T00:52:17Z', 'assets_checked': 21, 'listed': 20, 'unlisted': 1, 'new_offers': 0, 'total_offers_now': 0}
