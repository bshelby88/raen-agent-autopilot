# RAEN Autopilot status (2026-12-31T22:36:10Z)

- heartbeat: ok=True critical_down=[] noncritical_down=['worker_health', 'worker_offers'] block=77830959
  - OK shipgate_health HTTP 200 (250ms) 
  - OK shipgate_ping HTTP 402 (197ms) 
  - OK shipgate_revenue HTTP 200 (231ms) 
  - DOWN worker_health HTTP 402 (137ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - DOWN worker_offers HTTP 402 (127ms) x-vercel-error=DEPLOYMENT_DISABLED (Vercel team billing overdue - owner must pay Vercel; agent cannot); expected 200, got 402
  - OK directory HTTP 200 (174ms) 
  - OK directory_agents HTTP 200 (258ms) 
- bazaar RAEN hits: 0
- ledger totals: {'external_usdc': 0.447104, 'internal_usdc': 0.156, 'new_inbound_count': 25, 'new_external_count': 1} last_block=77755548
  - canonical: 19.277104 USDC Base, 1e-06 ETH Base
  - agentcash: 10.622259 USDC Base, 0.001695 ETH Base, 5.0 USDC Ethereum
  - retired: 16.628295 USDC Base, 1e-06 ETH Base
  - twin: 26.696473 USDC Base, 0.002492 ETH Base
- correctness: last run {'at': '2026-12-31T04:30:35Z', 'probed': 300, 'grades': {'A': 250, 'F': 28, 'C': 21, 'B': 1}, 'defects': {'DEAD': 28, 'PRICE_DRIFT': 11, 'PAYEE_MISMATCH': 10, 'SLOW': 1}, 'cursor_before': 670, 'cursor_after': 970, 'pool': 29879, 'new_contacts': 12}
- outreach: sent total 30 last {'at': '2026-12-31T19:28:50Z', 'planned': 32, 'followup_planned': 0, 'sent': 0, 'followups_sent': 0, 'dry_run': True, 'cap': 10, 'total_sent': 30, 'total_followups': 0}
- opensea: {'at': '2026-12-31T18:39:45Z', 'assets_checked': 21, 'listed': 20, 'unlisted': 1, 'new_offers': 0, 'total_offers_now': 0}
