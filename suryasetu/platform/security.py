"""
Accounts, roles, permissions, tenant isolation, consent and audit.

Roles (one per persona)
  residential / commercial / industrial   a customer user: sees and controls ONLY its own customer's sites
  discom                                  a DISCOM operator: aggregated transformer / feeder data for its own DISCOM,
                                          household data only as pseudonymous, consented aggregates; never appliance
                                          activity of a named home
  sldc                                    a system-operator user: aggregated flexibility by area and time block only
  admin                                   platform administrator: users, connectors, audit log; no device control

Passwords are stored as PBKDF2-HMAC-SHA256 (200 000 iterations, per-user salt); session tokens are random and stored
only as SHA-256 hashes, with an expiry. No secret is kept in the repository.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time

from .db import DB, new_id

ROLES = ("residential", "commercial", "industrial", "discom", "sldc", "admin")
CUSTOMER_ROLES = ("residential", "commercial", "industrial")

PERMISSIONS = {
    "residential": {"site:read", "site:write", "asset:write", "data:import", "forecast:run", "rec:read",
                    "rec:decide", "automation:configure", "automation:simulate", "automation:override",
                    "consent:manage", "economics:read"},
    "commercial": {"site:read", "site:write", "asset:write", "data:import", "forecast:run", "rec:read", "rec:decide",
                   "automation:configure", "automation:simulate", "automation:override", "consent:manage",
                   "economics:read"},
    "industrial": {"site:read", "site:write", "asset:write", "data:import", "forecast:run", "rec:read", "rec:decide",
                   "automation:configure", "automation:simulate", "automation:override", "consent:manage",
                   "economics:read"},
    "discom": {"network:read", "network:write", "event:manage", "report:discom", "economics:discom",
               "aggregate:read"},
    "sldc": {"report:sldc", "aggregate:read"},
    "admin": {"admin:users", "admin:connectors", "admin:audit", "network:read", "network:write", "report:discom",
              "report:sldc", "aggregate:read"},
}
CONSENT_PURPOSES = ("grid_operations", "settlement", "aggregated_reporting", "automation", "research")

PBKDF2_ITER = 200_000
SESSION_S = 8 * 3600


class AccessDenied(Exception):
    pass


class ValidationError(Exception):
    pass


# ---------------------------------------------------------------------------------------------- passwords / sessions
def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITER).hex()
    return h, salt


def create_user(db: DB, username: str, password: str, role: str, org_id=None, customer_id=None, demo=False) -> dict:
    if role not in ROLES:
        raise ValidationError(f"unknown role {role}")
    if role in CUSTOMER_ROLES and not customer_id:
        raise ValidationError("a customer user needs a customer")
    if not re.fullmatch(r"[a-z0-9_.-]{3,40}", username):
        raise ValidationError("username: 3-40 lowercase letters, digits, . _ -")
    if len(password) < 8:
        raise ValidationError("password: at least 8 characters")
    h, s = hash_password(password)
    u = dict(id=new_id("usr"), username=username, role=role, org_id=org_id, customer_id=customer_id, pw_hash=h,
             salt=s, active=1, demo=int(demo))
    db.insert("users", u)
    return u


def login(db: DB, username: str, password: str) -> str:
    u = db.one("SELECT * FROM users WHERE username = ? AND active = 1", (username,))
    ok = bool(u) and hmac.compare_digest(hash_password(password, u["salt"])[0], u["pw_hash"])
    db.audit(username, "login", None, "ok" if ok else "denied")
    if not ok:
        raise AccessDenied("invalid credentials")
    return _issue(db, u)


def demo_login(db: DB, username: str) -> str:
    """Persona switch in the DEMO environment only: works for accounts flagged demo=1."""
    u = db.one("SELECT * FROM users WHERE username = ? AND active = 1 AND demo = 1", (username,))
    if not u:
        raise AccessDenied("not a demo account")
    db.audit(username, "demo_login", None, "ok", role=u["role"])
    return _issue(db, u)


def _issue(db: DB, u: dict) -> str:
    tok = secrets.token_urlsafe(32)
    db.insert("sessions", dict(token_hash=hashlib.sha256(tok.encode()).hexdigest(), user_id=u["id"],
                               expires=time.time() + SESSION_S))
    return tok


def user_for_token(db: DB, token: str | None) -> dict:
    if not token:
        raise AccessDenied("not signed in")
    s = db.one("SELECT * FROM sessions WHERE token_hash = ?", (hashlib.sha256(token.encode()).hexdigest(),))
    if not s or s["expires"] < time.time():
        raise AccessDenied("session expired")
    u = db.get("users", s["user_id"])
    if not u or not u["active"]:
        raise AccessDenied("account disabled")
    return {k: u[k] for k in ("id", "username", "role", "org_id", "customer_id", "demo")}


def logout(db: DB, token: str):
    db.execute("DELETE FROM sessions WHERE token_hash = ?", (hashlib.sha256(token.encode()).hexdigest(),))


# ---------------------------------------------------------------------------------------------- authorisation
def require(user: dict, perm: str, db: DB | None = None, obj: str | None = None):
    if perm not in PERMISSIONS.get(user["role"], set()):
        if db is not None:
            db.audit(user["username"], perm, obj, "denied", role=user["role"])
        raise AccessDenied(f"role {user['role']} lacks {perm}")


def site_access(db: DB, user: dict, site_id: str, perm: str = "site:read") -> dict:
    """Customer isolation: a customer user reaches only its own customer's sites; institutional roles never get
    site-level (household) access through this path."""
    require(user, perm, db, site_id)
    site = db.get("sites", site_id)
    if not site:
        raise AccessDenied("no such site")
    if user["role"] not in CUSTOMER_ROLES or site["customer_id"] != user["customer_id"]:
        db.audit(user["username"], perm, site_id, "denied", role=user["role"], reason="isolation")
        raise AccessDenied("site belongs to another customer")
    return site


ADMIN_BUSINESS_READ = {"site:read", "rec:read", "economics:read"}
ADMIN_SEGMENTS = ("commercial", "industrial")            # never "residential": the admin does not read households


def business_access(db: DB, user: dict, site_id: str, perm: str = "site:read") -> dict:
    """Business workspace: a customer user reaches only its own sites (site_access); the platform admin may READ every
    commercial or industrial site (no decisions, no device control). Household sites never open this way."""
    if user["role"] == "admin":
        if perm not in ADMIN_BUSINESS_READ:
            db.audit(user["username"], perm, site_id, "denied", role="admin", reason="admin is read-only here")
            raise AccessDenied(f"role admin may only read business sites ({perm} denied)")
        site = db.get("sites", site_id)
        cust = db.get("customers", site["customer_id"]) if site else None
        if not site or not cust or cust["segment"] not in ADMIN_SEGMENTS:
            raise AccessDenied("no such business site")
        db.audit(user["username"], perm, site_id, "ok", role="admin")
        return site
    return site_access(db, user, site_id, perm)


def discom_scope(db: DB, user: dict, transformer_id: str) -> dict:
    """A DISCOM operator reaches only transformers of its own DISCOM (organisation isolation)."""
    require(user, "network:read" if user["role"] != "sldc" else "aggregate:read", db, transformer_id)
    t = db.one("""SELECT t.*, u.discom_id FROM transformers t JOIN feeders f ON f.id = t.feeder_id
                  JOIN network_units u ON u.id = f.unit_id WHERE t.id = ?""", (transformer_id,))
    if not t:
        raise AccessDenied("no such transformer")
    if user["role"] == "discom" and t["discom_id"] != user["org_id"]:
        db.audit(user["username"], "network:read", transformer_id, "denied", role=user["role"], reason="org")
        raise AccessDenied("transformer belongs to another DISCOM")
    return t


def has_consent(db: DB, customer_id: str, purpose: str, at: float | None = None) -> bool:
    if purpose not in CONSENT_PURPOSES:
        raise ValidationError(purpose)
    r = db.one("SELECT * FROM consents WHERE customer_id = ? AND purpose = ? ORDER BY at DESC LIMIT 1",
               (customer_id, purpose))
    at = time.time() if at is None else at
    return bool(r and r["granted"] and (r["expires"] is None or r["expires"] > at))


def set_consent(db: DB, customer_id: str, purpose: str, granted: bool, actor: str, expires: float | None = None):
    if purpose not in CONSENT_PURPOSES:
        raise ValidationError(purpose)
    db.insert("consents", dict(id=new_id("cns"), customer_id=customer_id, purpose=purpose, granted=int(granted),
                               at=time.time(), expires=expires, actor=actor))
    db.audit(actor, "consent", customer_id, "ok", purpose=purpose, granted=granted)
    if purpose == "automation" and not granted:          # withdrawal revokes every standing permission at once
        for r in db.query("SELECT r.id FROM automation_rules r JOIN sites s ON s.id = r.site_id "
                          "WHERE s.customer_id = ? AND r.status = 'active'", (customer_id,)):
            db.update("automation_rules", "id", r["id"], status="revoked")
        db.audit(actor, "automation_revoked_all", customer_id, "ok", reason="consent withdrawn")


def pseudonym(db: DB, customer_id: str) -> str:
    """Stable pseudonymous key for aggregated utility views: HMAC of the customer id with a per-install secret kept in
    the local database (never in the repository)."""
    key = db.setting("pseudonym_key")
    if key is None:
        key = secrets.token_hex(32)
        db.set_setting("pseudonym_key", key)
    return "H-" + hmac.new(bytes.fromhex(key), customer_id.encode(), hashlib.sha256).hexdigest()[:10]


# ---------------------------------------------------------------------------------------------- validation
def num(x, lo=None, hi=None, name="value") -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValidationError(f"{name} must be a number")
    if v != v or v in (float("inf"), float("-inf")):
        raise ValidationError(f"{name} must be finite")
    if lo is not None and v < lo or hi is not None and v > hi:
        raise ValidationError(f"{name} must be within [{lo}, {hi}]")
    return v


def text(x, maxlen=120, name="text", pattern=None) -> str:
    if not isinstance(x, str) or not x.strip():
        raise ValidationError(f"{name} is required")
    x = x.strip()
    if len(x) > maxlen:
        raise ValidationError(f"{name} longer than {maxlen}")
    if pattern and not re.fullmatch(pattern, x):
        raise ValidationError(f"{name} has an invalid format")
    return x
