# WP9: roles on the Business routes

Every `/api/product/business/*` route goes through one access check in `suryasetu/product/api.py`, either `_biz` or `_visible`. Signed-in users are then checked by `suryasetu/platform/security.py::business_access`. A test reads the source and fails if a route skips the check (`tests/test_business_security.py::test_every_business_route_is_guarded`).

| Caller | Sees | May do |
|---|---|---|
| Commercial customer (`mall281` … `mall290`, or a password user of that customer) | its own mall only | read, approve / modify / reject, standing permissions, dispatch, emergency stop: all on its own site |
| Platform admin (`admin`) | every business (mall) site | read only: bill check, approvals list, savings, provenance, devices, audit. Every approve, modify, permission, dispatch or stop is refused (403) and written to the audit log as `denied`. |
| DISCOM, SLDC roles | nothing | no Business workspace (403) |
| No token, bad or expired token | nothing | 401 |
| Product demo account header (`X-SuryaSetu-Account`) | planning views on the 10 malls, as before WP6 | actions only on the sites the account owns. A bearer token always wins over this header, and the header never widens a token. |

**Other rules:**
- **Household sites:** never open through these routes. A non-mall site is 404.
- **Foreign records:** a recommendation id that belongs to another site is refused (403), even when the site in the URL is the caller's own.
- **Chart images:** an `<img>` cannot send a bearer token, so the backtest chart links are signed (HMAC, per server process) for the caller who received them from `/business/savings`. Unsigned links are refused.

**Sign-in:** `POST /api/product/business/login`.
- With `{"username", "password"}`, any active platform user signs in (PBKDF2, `platform/security.py::login`).
- With `{"username"}` only, it is the demo persona switch, which works only for users flagged `demo`.
- Sessions last 8 hours.

## Tests

`tests/test_business_security.py`, 10 tests:
- isolation per mall;
- refusal of every read and write route on another mall;
- a cross-site recommendation id is a 403, not a 500;
- admin can read but not control, and the denials are audited;
- DISCOM and SLDC have no access;
- password users get the same isolation;
- no or bad credentials;
- household sites;
- a token is never widened by the header;
- every route is guarded.

## Found and fixed while writing the tests

- **Cross-site recommendation id:** passing one returned **500**, because `_do` did not map `security.AccessDenied`. It is now 403.
- **Chart route:** it served any run's PNGs without a check. It now serves signed links only.

## Not done

- No rate limiting.
- No CSRF tokens: the API takes bearer tokens, not cookies.
- No TLS: the server is localhost only.
- Demo personas have no password by design. Production sign-in would use the password path or an identity provider.
