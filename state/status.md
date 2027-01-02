# RAEN Autopilot status (2027-01-02T00:33:26Z)

- heartbeat: ok=True critical_down=[] noncritical_down=[] block=78298126
  - OK shipgate_health HTTP 200 (250ms) 
  - OK shipgate_ping HTTP 402 (133ms) 
  - OK shipgate_revenue HTTP 200 (140ms) 
  - OK worker_health HTTP 200 (131ms) 
  - OK worker_offers HTTP 200 (133ms) 
  - OK directory HTTP 200 (134ms) 
  - OK directory_agents HTTP 200 (120ms) 
- bazaar RAEN hits: 0
- ledger totals: {'external_usdc': 0.468562, 'internal_usdc': 2.356, 'new_inbound_count': 147, 'new_external_count': 10} last_block=78215502
  - canonical: 21.648562 USDC Base, 1e-06 ETH Base
  - agentcash: 8.275259 USDC Base, 0.001695 ETH Base, 5.0 USDC Ethereum
  - retired: 16.628295 USDC Base, 1e-06 ETH Base
  - twin: 26.696473 USDC Base, 0.002492 ETH Base
- correctness: last run {'at': '2027-01-01T04:30:33Z', 'probed': 300, 'grades': {'A': 257, 'F': 23, 'C': 19, 'B': 1}, 'defects': {'DEAD': 23, 'PAYEE_MISMATCH': 7, 'UNIT_SUSPECT': 1, 'PRICE_DRIFT': 12}, 'cursor_before': 970, 'cursor_after': 1270, 'pool': 29873, 'new_contacts': 14}
- outreach: sent total 31 last {'at': '2027-01-01T05:49:36Z', 'planned': 40, 'followup_planned': 9, 'sent': 10, 'followups_sent': 9, 'dry_run': False, 'cap': 10, 'total_sent': 31, 'total_followups': 9}
- opensea: {'at': '2027-01-01T20:22:35Z', 'assets_checked': 21, 'listed': 20, 'unlisted': 1, 'new_offers': 0, 'total_offers_now': 0}
