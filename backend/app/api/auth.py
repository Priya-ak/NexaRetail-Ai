import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field
from ..core.config import settings
from ..core.google import verify_google_token
from ..core.db import get_db
from ..core.deps import Ctx, get_user_ctx
from ..core.permissions import ROLE_PERMS
from ..core.security import create_token, hash_password, new_reset_token, sha, verify_password
from .. import models as m
from ..schemas import ForgotIn, LoginIn, RegisterIn, ResetIn
from ..services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])
_attempts: dict[str, deque] = defaultdict(deque)


def rate_limit(key: str, limit: int = 10, window: int = 300):
    """Tiny in-memory limiter (single process). Use a shared store if you scale out."""
    now, dq = time.time(), _attempts[key]
    while dq and now - dq[0] > window:
        dq.popleft()
    if len(dq) >= limit:
        raise HTTPException(429, "Too many attempts, try again later")
    dq.append(now)


def me_payload(ctx: Ctx) -> dict:
    u, ms = ctx.user, ctx.membership
    biz = ctx.db.get(m.Business, ms.business_id) if ms else None
    return {"id": u.id, "name": u.name, "email": u.email, "is_super_admin": u.is_super_admin,
            "role": ctx.role, "branch_id": ctx.branch_id, "permissions": sorted(ctx.perms),
            "business": {"id": biz.id, "name": biz.name, "currency": biz.currency, "is_demo": biz.is_demo} if biz else None}


@router.post("/register", status_code=201)
def register(p: RegisterIn, request: Request, db: Session = Depends(get_db)):
    rate_limit("reg:" + (request.client.host if request.client else "x"), 10, 3600)
    email = p.email.lower()
    if db.query(m.User).filter_by(email=email).first():
        raise HTTPException(409, "Email already registered")
    user = m.User(email=email, name=p.owner_name, phone=p.phone, password_hash=hash_password(p.password))
    db.add(user)
    db.flush()
    _bootstrap_business(db, user, p.business_name, p.business_type, p.phone, p.gstin)
    db.commit()
    tok, _, _ = create_token(user.id)
    return {"access_token": tok, "token_type": "bearer"}


def _bootstrap_business(db: Session, user: m.User, name: str, btype: str | None, phone: str | None, gstin: str | None) -> m.Business:
    biz = m.Business(name=name, business_type=btype, gstin=gstin, email=user.email, phone=phone,
                     currency=settings.default_currency, timezone=settings.default_timezone)
    db.add(biz)
    db.flush()
    db.add(m.Membership(business_id=biz.id, user_id=user.id, role="owner"))
    db.add(m.BusinessSettings(business_id=biz.id))
    for n in ("Rent", "Electricity", "Transport", "Packaging", "Maintenance", "Salaries", "Other"):
        db.add(m.ExpenseCategory(business_id=biz.id, name=n))
    db.add(m.AuditLog(business_id=biz.id, user_id=user.id, action="business.register", entity="business", entity_id=biz.id))
    return biz


class GoogleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: str = Field(min_length=20, max_length=4000)
    business_name: str | None = Field(default=None, min_length=2, max_length=160)  # only needed to create a new business


@router.get("/config")
def public_config():
    """Non-secret settings the login page needs."""
    return {"google_client_id": settings.google_client_id or None}


@router.post("/google")
def google_auth(p: GoogleIn, request: Request, db: Session = Depends(get_db)):
    """Sign in (or sign up) with a Google ID token. Existing accounts (including employees created by an owner) are matched by
    Google subject, then by *verified* email. A brand-new user must supply business_name, which creates their business."""
    rate_limit("google:" + (request.client.host if request.client else "x"), 30, 300)
    g = verify_google_token(p.credential)
    if not g["email"] or not g["email_verified"]:
        raise HTTPException(401, "Your Google email address is not verified")
    user = db.query(m.User).filter_by(google_sub=g["sub"]).first() or db.query(m.User).filter_by(email=g["email"]).first()
    created = False
    if user:
        if user.google_sub and user.google_sub != g["sub"]:
            raise HTTPException(409, "This email is linked to a different Google account")
        if not user.is_active:
            raise HTTPException(401, "Account disabled")
        user.google_sub = g["sub"]
    else:
        if not p.business_name:
            raise HTTPException(404, detail="signup_required")
        user = m.User(email=g["email"], name=g["name"], google_sub=g["sub"], password_hash=hash_password(new_reset_token()))  # unusable random password
        db.add(user)
        db.flush()
        _bootstrap_business(db, user, p.business_name, "Retail", None, None)
        created = True
    ms = db.query(m.Membership).filter_by(user_id=user.id, status="active").first()
    db.add(m.AuditLog(business_id=ms.business_id if ms else None, user_id=user.id, action="auth.google_signup" if created else "auth.google_login"))
    db.commit()
    tok, _, _ = create_token(user.id)
    return {"access_token": tok, "token_type": "bearer", "created": created}


@router.post("/login")
def login(p: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = p.email.lower()
    rate_limit(f"login:{email}", 10, 300)
    user = db.query(m.User).filter_by(email=email).first()
    if not user or not user.is_active or not verify_password(p.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    tok, _, _ = create_token(user.id)
    ms = db.query(m.Membership).filter_by(user_id=user.id, status="active").first()
    db.add(m.AuditLog(business_id=ms.business_id if ms else None, user_id=user.id, action="auth.login"))
    db.commit()
    return {"access_token": tok, "token_type": "bearer"}


@router.post("/logout")
def logout(ctx: Ctx = Depends(get_user_ctx)):
    if ctx.jti:
        ctx.db.merge(m.RevokedToken(jti=ctx.jti, expires_at=datetime.utcnow() + timedelta(hours=settings.jwt_hours)))
        ctx.db.commit()
    return {"ok": True}


@router.get("/me")
def me(ctx: Ctx = Depends(get_user_ctx)):
    return me_payload(ctx)


@router.post("/forgot-password")
def forgot(p: ForgotIn, db: Session = Depends(get_db)):
    """No email provider is bundled. In DEMO_MODE the reset token is returned so the flow can be tested end to end."""
    rate_limit("forgot:" + p.email.lower(), 5, 3600)
    user = db.query(m.User).filter_by(email=p.email.lower()).first()
    out = {"message": "If the account exists, a reset link has been generated."}
    if user:
        tok = new_reset_token()
        db.add(m.PasswordReset(user_id=user.id, token_hash=sha(tok), expires_at=datetime.utcnow() + timedelta(hours=1)))
        db.commit()
        if settings.demo_mode:
            out["demo_reset_token"] = tok
    return out


@router.post("/reset-password")
def reset(p: ResetIn, db: Session = Depends(get_db)):
    r = db.query(m.PasswordReset).filter_by(token_hash=sha(p.token), used=False).first()
    if not r or r.expires_at < datetime.utcnow():
        raise HTTPException(400, "Invalid or expired token")
    user = db.get(m.User, r.user_id)
    user.password_hash = hash_password(p.new_password)
    r.used = True
    db.commit()
    return {"ok": True}
