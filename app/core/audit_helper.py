from __future__ import annotations

import uuid
from typing import Optional, Dict, Any
from fastapi import Request
from jose import jwt, JWTError
from sqlalchemy.orm import Session

from app.core.security import SECRET_KEY, ALGORITHM
from app.models.tables import SuperAdmin, User, AdminActivityLog

ROLE_LABELS_AR: Dict[str, str] = {
    "super_admin": "المدير العام",
    "institutes_manager": "مسؤول شؤون المعاهد",
    "financial_auditor": "المدقق المالي والمحافظ",
    "media_officer": "مسؤول الإعلام والإشعارات",
}

CATEGORY_LABELS_AR: Dict[str, str] = {
    "institutes": "المعاهد",
    "verification": "التوثيق والاعتماد",
    "notifications": "الإشعارات والتعميمات",
    "ads": "إعلانات التطبيق",
    "finance": "المحافظ والمالية",
    "students": "الطلاب",
    "settings": "الإعدادات والأقسام",
    "staff": "أعضاء لوحة التحكم",
}


def get_client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    if request.client and request.client.host:
        return str(request.client.host)[:64]
    return None


def extract_admin_actor(request: Optional[Request], db: Session) -> Optional[Dict[str, Any]]:
    """Decode Bearer JWT from request headers and resolve SuperAdmin (or fallback admin User)."""
    if request is None:
        return None
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        return None

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None

    sub = payload.get("sub")
    if not sub:
        return None

    try:
        actor_uuid = uuid.UUID(str(sub))
    except ValueError:
        return None

    admin = db.query(SuperAdmin).filter(SuperAdmin.id == actor_uuid).first()
    if admin is not None:
        return {
            "id": admin.id,
            "name": admin.name or admin.email,
            "email": admin.email,
            "role": admin.role or "super_admin",
        }

    # Fallback: check User table if logged in via legacy admin user account
    user = db.query(User).filter(User.id == actor_uuid).first()
    if user is not None and (user.role in ROLE_LABELS_AR or user.role == "admin"):
        return {
            "id": None,  # FK references super_admins.id
            "name": user.full_name or user.email,
            "email": user.email,
            "role": user.role if user.role in ROLE_LABELS_AR else "super_admin",
        }

    return None


def log_admin_action(
    db: Session,
    request: Optional[Request],
    category: str,
    action_type: str,
    action_title: str,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    target_name: Optional[str] = None,
    details: Optional[str] = None,
    always_log: bool = False,
) -> Optional[AdminActivityLog]:
    """
    Record an audit event in admin_activity_logs.
    Never raises an exception so audit logging cannot break business operations.
    """
    try:
        actor = extract_admin_actor(request, db)
        if actor is None and not always_log:
            return None

        entry = AdminActivityLog(
            id=uuid.uuid4(),
            admin_id=actor["id"] if actor else None,
            admin_name=(actor["name"] if actor else "مسؤول (جلسة قديمة)")[:150],
            admin_email=(actor["email"] if actor else None),
            admin_role=(actor["role"] if actor else "unknown")[:50],
            action_category=(category or "settings")[:50],
            action_type=(action_type or "update")[:80],
            action_title=action_title[:255],
            target_type=target_type[:80] if target_type else None,
            target_id=str(target_id)[:100] if target_id is not None else None,
            target_name=target_name[:255] if target_name else None,
            details=details,
            ip_address=get_client_ip(request),
        )
        db.add(entry)
        db.commit()
        return entry
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        return None
