import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.tables import SuperAdmin
from app.core.security import get_password_hash

router = APIRouter()

VALID_ROLES = {
    "super_admin": "مدير النظام العام",
    "institutes_manager": "مسؤول شؤون المعاهد",
    "financial_auditor": "المدقق المالي والمحافظ",
    "media_officer": "مسؤول الإعلام والإعلانات والإشعارات",
}

class AdminStaffCreate(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = ""
    password: str
    role: str

@router.get("/")
def get_all_admin_staff(db: Session = Depends(get_db)):
    admins = db.query(SuperAdmin).order_by(SuperAdmin.created_at.desc()).all()
    return [
        {
            "id": str(a.id),
            "name": a.name,
            "email": a.email,
            "phone": a.phone or "",
            "role": a.role or "super_admin",
            "role_name": VALID_ROLES.get(a.role or "super_admin", "مشرف إداري"),
            "is_active": a.is_active if a.is_active is not None else True,
            "created_at": a.created_at.strftime("%Y-%m-%d") if a.created_at else "",
        }
        for a in admins
    ]

@router.post("/", status_code=status.HTTP_201_CREATED)
def create_admin_staff(data: AdminStaffCreate, db: Session = Depends(get_db)):
    # Check email duplicate
    existing = db.query(SuperAdmin).filter(SuperAdmin.email == data.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="البريد الإلكتروني مسجل بالفعل لمشرف آخر في النظام!"
        )

    if data.role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"الرتبة المحددة غير صحيحة! الرتب المتاحة: {list(VALID_ROLES.keys())}"
        )

    new_admin = SuperAdmin(
        id=uuid.uuid4(),
        name=data.name.strip(),
        email=data.email.strip().lower(),
        phone=data.phone.strip() if data.phone else "",
        password_hash=get_password_hash(data.password),
        role=data.role,
        is_active=True
    )
    db.add(new_admin)
    try:
        db.commit()
        db.refresh(new_admin)
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حفظ بيانات المشرف: {str(e)}"
        )

    return {
        "status": "success",
        "message": f"تم إنشاء حساب المشرف '{new_admin.name}' بنجاح وتعيين رتبته: {VALID_ROLES.get(new_admin.role)}",
        "admin": {
            "id": str(new_admin.id),
            "name": new_admin.name,
            "email": new_admin.email,
            "role": new_admin.role,
            "role_name": VALID_ROLES.get(new_admin.role),
            "is_active": new_admin.is_active
        }
    }

@router.delete("/{admin_id}/")
def delete_admin_staff(admin_id: str, db: Session = Depends(get_db)):
    try:
        target_uuid = uuid.UUID(admin_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف المشرف غير صالح!")

    admin = db.query(SuperAdmin).filter(SuperAdmin.id == target_uuid).first()
    if not admin:
        raise HTTPException(status_code=404, detail="المشرف غير موجود!")

    # Protect root admin from deletion
    if admin.email == "admin@khatwa.com":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="لا يمكن حذف الحساب الجذري الأساسي لمدير النظام!"
        )

    db.delete(admin)
    db.commit()
    return {"status": "success", "message": f"تم حذف حساب المشرف '{admin.name}' بنجاح!"}

@router.put("/{admin_id}/toggle-status/")
def toggle_admin_status(admin_id: str, db: Session = Depends(get_db)):
    try:
        target_uuid = uuid.UUID(admin_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف المشرف غير صالح!")

    admin = db.query(SuperAdmin).filter(SuperAdmin.id == target_uuid).first()
    if not admin:
        raise HTTPException(status_code=404, detail="المشرف غير موجود!")

    if admin.email == "admin@khatwa.com":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="لا يمكن تعطيل الحساب الأساسي لمدير النظام!"
        )

    current_status = admin.is_active if admin.is_active is not None else True
    admin.is_active = not current_status
    db.commit()
    return {
        "status": "success",
        "is_active": admin.is_active,
        "message": f"تم {'تفعيل' if admin.is_active else 'تجميد'} حساب المشرف بنجاح!"
    }
