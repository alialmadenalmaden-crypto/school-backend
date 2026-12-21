from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.audit_helper import (
    CATEGORY_LABELS_AR,
    ROLE_LABELS_AR,
    extract_admin_actor,
)
from app.db.session import get_db
from app.models.tables import AdminActivityLog, SuperAdmin

router = APIRouter()


def _ensure_root_super_admin(request: Request, db: Session):
    actor = extract_admin_actor(request, db)
    if actor is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="يجب تسجيل الدخول بحساب المدير العام لعرض سجل الرقابة.",
        )
    if actor.get("role") != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="هذه الصفحة مخصصة للمدير العام فقط (super_admin).",
        )
    return actor


@router.get("/")
def list_admin_audit_logs(
    request: Request,
    admin_id: Optional[str] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """جلب سجل أنشطة وأعمال أعضاء لوحة التحكم العليا للمدير العام فقط."""
    _ensure_root_super_admin(request, db)

    query = db.query(AdminActivityLog)

    if admin_id and admin_id != "all":
        try:
            admin_uuid = uuid.UUID(admin_id)
            query = query.filter(AdminActivityLog.admin_id == admin_uuid)
        except ValueError:
            pass

    if category and category != "all":
        query = query.filter(AdminActivityLog.action_category == category)

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                AdminActivityLog.admin_name.ilike(term),
                AdminActivityLog.admin_email.ilike(term),
                AdminActivityLog.action_title.ilike(term),
                AdminActivityLog.target_name.ilike(term),
                AdminActivityLog.details.ilike(term),
            )
        )

    total = query.count()
    rows = (
        query.order_by(AdminActivityLog.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    staff_rows = db.query(SuperAdmin).order_by(SuperAdmin.created_at.asc()).all()

    items = []
    for r in rows:
        created_iso = (r.created_at.isoformat() + "Z") if r.created_at else None
        items.append(
            {
                "id": str(r.id),
                "admin_id": str(r.admin_id) if r.admin_id else None,
                "admin_name": r.admin_name,
                "admin_email": r.admin_email,
                "admin_role": r.admin_role,
                "admin_role_label": ROLE_LABELS_AR.get(r.admin_role, r.admin_role),
                "action_category": r.action_category,
                "category_label": CATEGORY_LABELS_AR.get(r.action_category, r.action_category),
                "action_type": r.action_type,
                "action_title": r.action_title,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "target_name": r.target_name,
                "details": r.details,
                "ip_address": r.ip_address,
                "created_at": created_iso,
            }
        )

    return {
        "total": total,
        "items": items,
        "staff_options": [
            {
                "id": str(s.id),
                "name": s.name or s.email,
                "email": s.email,
                "role": s.role or "super_admin",
                "role_label": ROLE_LABELS_AR.get(s.role or "super_admin", s.role or ""),
            }
            for s in staff_rows
        ],
        "category_options": [
            {"key": k, "label": v} for k, v in CATEGORY_LABELS_AR.items()
        ],
    }
