"""
Renewable Energy & Market Opportunity layer (Stage 12).

A separate, additive decision-support layer on top of the full-site demonstrator. It never changes the optimiser,
the engine or any Stage 11B-11E result: it re-evaluates a stored engine configuration and writes its own outputs.

Modules
  sources     source register, national curtailment benchmark (level A), data-readiness matrix
  ledger      raw re-solve of an engine configuration, renewable absorption (levels B and C), DAM / G-DAM / RTM
              position ledger with reconciliation, non-delivery scenarios
  flexbess    four-strategy comparison: reference, flexibility only, BESS only, flexibility + BESS
  adoption    segmentation, COM-B / EAST / 7Ps programme design, incentive budget rule, campaign workspace

SuryaSetu is a market-position planning and decision-support system. It is not an exchange trading member, places
no bids and computes no trading profit.
"""
