# Consent and privacy (V2)

Builds on `docs/platform/SECURITY_AND_PRIVACY.md`. Not legal advice; a pilot needs review against the Digital
Personal Data Protection Act, 2023 and its rules, and against the DISCOM's and AMISP's data terms.

## Consent purposes (code: `security.CONSENT_PURPOSES`)
`grid_operations` · `settlement` · `aggregated_reporting` · `automation` · `research`. Each is granted or withdrawn
separately and time-stamped with the actor. Withdrawing `automation` revokes every standing permission at once
(trigger BEH-5) and is tested.

## What leaves a customer's site
Only a pseudonymous, consented aggregate by DT or feeder (`discom_record` in the studio; DT views in the DISCOM app).
The admin consent view shows pseudonyms, not names. `customer_pii` is a separate table and is never returned by
DISCOM, SLDC or studio routes.

## Machine access
API keys: shown once, stored as SHA-256, scoped (`mdms:ingest`), revocable, last use recorded, denials audited.

## Data handling rules kept in V2
- Household-level CEEW-derived data stays in `var/` (git-ignored); the public package carries aggregates only.
- `SURYASETU_PUBLIC_SAFE=1` behaviour preserved.
- IEX 15-minute curves internal; hourly means published.
- No restricted dataset uploaded; no credentials in the repository.
- The auditable DISCOM report contains DT- and feeder-level figures only.

## Open items for a pilot
data-sharing agreement with DISCOM/AMISP naming purposes and retention; consent capture in the DISCOM's own channel;
retention schedule; breach procedure; data-principal requests (access, correction, erasure); a privacy notice in
Hindi and English.
