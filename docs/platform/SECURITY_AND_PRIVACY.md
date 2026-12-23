# Security and privacy

Scope: the demonstrator (`suryasetu/platform/security.py`, `app.py`). It has **not** been penetration-tested and is
**not** production-hardened. The list below is what is implemented and tested.

## Authentication and sessions

- **Passwords.** PBKDF2-HMAC-SHA256 with 200,000 iterations and a per-user 16-byte salt. Minimum 8 characters.
  Usernames match a strict pattern.
- **Sessions.** 32-byte random bearer tokens. Only the SHA-256 hash is stored. They expire after 8 hours; logout
  deletes them.
- **Demo personas.** Each install gets random passwords (`secrets.token_urlsafe`), which are never stored or printed.
  Persona switching (`/api/auth/demo-login`) works only for accounts flagged `demo=1`, and only while
  `SURYASETU_DEMO` is not set to 0.
- **Secrets.** There are no secrets in the repository. The pseudonymisation key is generated per install and kept in
  the database `settings` table, which is git-ignored.

## Authorisation (RBAC)

Customer roles (residential, commercial and industrial each hold the same set):

- site:read, site:write, asset:write, data:import;
- forecast:run, rec:read, rec:decide;
- automation:configure, automation:override, automation:simulate;
- economics:read, consent:manage.

Utility and platform roles:

| Role | Permissions |
|---|---|
| discom | network:read, network:write, aggregate:read, event:manage, report:discom, economics:discom |
| sldc | aggregate:read, report:sldc |
| admin | admin:users, admin:connectors, admin:audit, network:read, network:write, aggregate:read, report:discom, report:sldc |

Isolation rules:

- **Customer isolation.** `site_access` checks that the site belongs to the user's customer. Otherwise it returns 403
  and writes an audit entry.
- **Organisation scope.** `discom_scope` limits a DISCOM user to its own organisation's network.
- **No device commands from utility roles.** Recommendations can only be decided and executed by the owning customer.

All of these rules are tested in `test_passwords_sessions_and_isolation` and `test_api_roles_isolation_and_validation`.

## Input validation

- Numeric fields are range-checked (`security.num`) and text fields are length-checked (`security.text`).
- CSV uploads are limited to 5 MB and must have the `ts,value` columns.
- Errors return 422 for invalid input, 403 for denied access and 409 for infeasible requests.

## Privacy

- **PII separation.** Legal name, phone, address and consumer number live in `customer_pii` and are never returned to
  DISCOM, SLDC or admin views.
- **Purpose-based consent.** grid_operations, settlement, aggregated_reporting, automation and research. Each change
  is recorded with an actor and a timestamp. Withdrawing *automation* consent revokes every standing rule (trigger
  BEH-5).
- **Pseudonyms.** Utility participation views show `HMAC(customer_id, per-install key)`.
- **Public-safe mode** (`SURYASETU_PUBLIC_SAFE=1`). Participation is returned as aggregates only; single-household
  views are withheld.
- **Restricted data.**
  - CEEW household-level arrays stay in `var/` (git-ignored).
  - IEX 15-minute curves stay internal; published outputs use hourly means.
  - The 150-home average used for Meena's history is an aggregate.

## Audit

The `audit_log` is append-only from the application's side. It records:

- logins and denied access;
- data imports;
- recommendation decisions and standing-permission creation or revocation;
- every command with its eight steps;
- overrides and emergency stops;
- consent changes, connector changes and fault injection.

## Known gaps (production would need)

- TLS termination, rate limiting and login lock-out.
- CSRF protection if the app moves to cookie-based sessions.
- An external identity provider (OIDC) and multi-factor authentication for utility and admin roles.
- Encryption of PII at rest, a key-management service, a retention policy and DPDP Act 2023 compliance review.
- A security review and penetration test.
- Tamper-evident audit (hash chain) and audit export.
