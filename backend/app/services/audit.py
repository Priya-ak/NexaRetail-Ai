from .. import models as m


def audit(ctx, action: str, entity: str | None = None, entity_id: int | None = None, detail: dict | None = None):
    ctx.db.add(m.AuditLog(business_id=ctx.business_id, user_id=ctx.user.id, action=action, entity=entity,
                          entity_id=entity_id, detail=detail))


def notify(db, business_id: int, kind: str, title: str, message: str | None = None, link: str | None = None,
           branch_id: int | None = None):
    db.add(m.Notification(business_id=business_id, branch_id=branch_id, kind=kind, title=title, message=message,
                          link=link))
