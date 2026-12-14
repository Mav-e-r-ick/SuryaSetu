"""
Stage 11D economic intelligence layer.

An additive post-processing layer over the preserved Stage 11B and 11C results. It never runs a new policy, never
changes a simulation engine and never imports the prototype pitch economics (`suryasetu/mv.py`,
`suryasetu/economics.py`). Every economic effect is one typed Flow (RESOURCE or TRANSFER) linked to a physical
quantity; the customer, DISCOM and society ledgers are projections of the flows.

Delhi-contextualised synthetic city simulation: not a validated digital twin of TPDDL's network.
"""
SCHEMA_VERSION = "11D-1.0"
