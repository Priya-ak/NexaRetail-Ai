from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from .db import get_db
from .security import decode_token
from .permissions import ROLE_PERMS
from .. import models as m

bearer = HTTPBearer(auto_error=False)


class Ctx:
    def __init__(self, db: Session, user: m.User, membership: m.Membership | None, jti: str | None = None):
        self.db, self.user, self.membership, self.jti = db, user, membership, jti
        self.business_id = membership.business_id if membership else None
        self.role = membership.role if membership else None
        self.branch_id = membership.branch_id if membership else None
        self.perms = ROLE_PERMS.get(self.role, set()) if membership else set()
        self._settings = None

    def can(self, perm: str) -> bool:
        return perm in self.perms

    @property
    def restricted(self) -> bool:
        return self.role != "owner" and self.branch_id is not None

    def check_branch(self, branch_id: int | None) -> None:
        """Raise 403 if this user may not act on the branch (branch-level isolation)."""
        if self.restricted and branch_id != self.branch_id:
            raise HTTPException(403, "You do not have access to this branch")

    def scope(self, q, col):
        """Restrict a query to the user's branch when they are branch-restricted."""
        return q.where(col == self.branch_id) if self.restricted else q

    def resolve_branch(self, requested: int | None) -> int | None:
        if self.restricted:
            if requested not in (None, self.branch_id):
                raise HTTPException(403, "You do not have access to this branch")
            return self.branch_id
        return requested

    @property
    def settings(self) -> m.BusinessSettings:
        if self._settings is None:
            s = self.db.query(m.BusinessSettings).filter_by(business_id=self.business_id).first()
            if not s:
                s = m.BusinessSettings(business_id=self.business_id)
                self.db.add(s)
                self.db.flush()
            self._settings = s
        return self._settings


def get_user_ctx(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)) -> Ctx:
    if not cred:
        raise HTTPException(401, "Not authenticated")
    try:
        data = decode_token(cred.credentials)
    except Exception:
        raise HTTPException(401, "Invalid or expired token")
    if db.get(m.RevokedToken, data.get("jti")):
        raise HTTPException(401, "Session ended")
    user = db.get(m.User, int(data["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "Account disabled")
    ms = db.query(m.Membership).filter_by(user_id=user.id, status="active").order_by(m.Membership.id).first()
    if ms:
        biz = db.get(m.Business, ms.business_id)
        if not biz or biz.status != "active":
            ms = None
    return Ctx(db, user, ms, data.get("jti"))


def get_ctx(ctx: Ctx = Depends(get_user_ctx)) -> Ctx:
    if not ctx.membership:
        raise HTTPException(403, "No active business membership")
    return ctx


def require(*perms: str):
    def dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if not all(ctx.can(p) for p in perms):
            raise HTTPException(403, "Permission denied")
        return ctx
    return dep


def require_super(ctx: Ctx = Depends(get_user_ctx)) -> Ctx:
    if not ctx.user.is_super_admin:
        raise HTTPException(403, "Super admin only")
    return ctx
