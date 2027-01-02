# RAEN Autopilot status (2027-01-02T15:14:48Z)

- heartbeat: ok=True critical_down=[] noncritical_down=[] block=78562543
  - OK shipgate_health HTTP 200 (146ms) 
  - OK shipgate_ping HTTP 402 (121ms) 
  - OK shipgate_revenue HTTP 200 (48ms) 
  - OK worker_health HTTP 200 (143ms) 
  - OK worker_offers HTTP 200 (50ms) 
  - OK directory HTTP 200 (44ms) 
  - OK directory_agents HTTP 200 (80ms) 
- bazaar RAEN hits: 0
- ledger totals: {'external_usdc': 0.490562, 'internal_usdc': 2.695, 'new_inbound_count': 191, 'new_external_count': 19} last_block=78407667
  - canonical: 21.940562 USDC Base, 1e-06 ETH Base
  - agentcash: 8.003259 USDC Base, 0.001695 ETH Base, 5.0 USDC Ethereum
  - retired: 16.628295 USDC Base, 1e-06 ETH Base
  - twin: 26.696473 USDC Base, 0.002492 ETH Base
- correctness: last run {'at': '2027-01-02T11:39:18Z', 'probed': 300, 'grades': {'A': 259, 'B': 1, 'C': 11, 'F': 29}, 'defects': {'SLOW': 1, 'PRICE_DRIFT': 9, 'DEAD': 29, 'PAYEE_MISMATCH': 2}, 'cursor_before': 1270, 'cursor_after': 1570, 'pool': 30368, 'new_contacts': 8}
- outreach: sent total 36 last {'at': '2027-01-02T12:39:40Z', 'planned': 47, 'followup_planned': 5, 'sent': 10, 'followups_sent': 5, 'dry_run': False, 'cap': 10, 'total_sent': 36, 'total_followups': 14}
- opensea: {'at': '2027-01-02T07:17:14Z', 'assets_checked': 21, 'listed': 0, 'unlisted': 21, 'new_offers': 0, 'total_offers_now': 0}
