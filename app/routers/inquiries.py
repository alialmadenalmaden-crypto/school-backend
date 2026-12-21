from datetime import datetime
import uuid
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from app.core.audit_helper import log_admin_action
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr

from app.db.session import get_db
from app.models.tables import Inquiry

router = APIRouter()

class InquiryCreate(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    subject: str
    message: str

class InquiryReply(BaseModel):
    reply: str
    replied_by: Optional[str] = "إدارة النظام"

class InquiryStatusUpdate(BaseModel):
    status: str

@router.post("/", status_code=status.HTTP_201_CREATED)
def create_inquiry(inquiry_in: InquiryCreate, db: Session = Depends(get_db)):
    if not inquiry_in.name.strip():
        raise HTTPException(status_code=400, detail="الاسم مطلوب لإرسال الاستعلام.")
    if not inquiry_in.subject.strip():
        raise HTTPException(status_code=400, detail="موضوع الاستعلام مطلوب.")
    if not inquiry_in.message.strip():
        raise HTTPException(status_code=400, detail="تفاصيل الرسالة مطلوبة.")

    new_inquiry = Inquiry(
        name=inquiry_in.name.strip(),
        email=inquiry_in.email.strip() if inquiry_in.email else None,
        phone=inquiry_in.phone.strip() if inquiry_in.phone else None,
        subject=inquiry_in.subject.strip(),
        message=inquiry_in.message.strip(),
        status="new",
        created_at=datetime.utcnow(),
    )
    db.add(new_inquiry)
    db.commit()
    db.refresh(new_inquiry)

    return {
        "success": True,
        "message": "تم إرسال استعلامك بنجاح، سيقوم فريق الدعم بمراجعته والرد عليك قريباً.",
        "inquiry": {
            "id": str(new_inquiry.id),
            "name": new_inquiry.name,
            "email": new_inquiry.email,
            "phone": new_inquiry.phone,
            "subject": new_inquiry.subject,
            "message": new_inquiry.message,
            "status": new_inquiry.status,
            "created_at": new_inquiry.created_at.isoformat() if new_inquiry.created_at else None,
        }
    }

@router.get("/")
def list_inquiries(
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    query = db.query(Inquiry)

    if status_filter and status_filter.lower() != "all":
        query = query.filter(Inquiry.status == status_filter)

    if search:
        search_fmt = f"%{search.strip()}%"
        query = query.filter(
            (Inquiry.name.ilike(search_fmt)) |
            (Inquiry.subject.ilike(search_fmt)) |
            (Inquiry.email.ilike(search_fmt)) |
            (Inquiry.phone.ilike(search_fmt)) |
            (Inquiry.message.ilike(search_fmt))
        )

    total = query.count()
    inquiries = query.order_by(Inquiry.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "inquiries": [
            {
                "id": str(inq.id),
                "name": inq.name,
                "email": inq.email or "",
                "phone": inq.phone or "",
                "subject": inq.subject,
                "message": inq.message,
                "status": inq.status,
                "reply": inq.reply or "",
                "replied_by": inq.replied_by or "",
                "created_at": inq.created_at.isoformat() if inq.created_at else None,
                "answered_at": inq.answered_at.isoformat() if inq.answered_at else None,
            }
            for inq in inquiries
        ]
    }

@router.get("/{inquiry_id}")
def get_inquiry(inquiry_id: str, db: Session = Depends(get_db)):
    try:
        inq_uuid = uuid.UUID(inquiry_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف الاستعلام غير صالح.")

    inquiry = db.query(Inquiry).filter(Inquiry.id == inq_uuid).first()
    if not inquiry:
        raise HTTPException(status_code=404, detail="الاستعلام غير موجود.")

    return {
        "id": str(inquiry.id),
        "name": inquiry.name,
        "email": inquiry.email or "",
        "phone": inquiry.phone or "",
        "subject": inquiry.subject,
        "message": inquiry.message,
        "status": inquiry.status,
        "reply": inquiry.reply or "",
        "replied_by": inquiry.replied_by or "",
        "created_at": inquiry.created_at.isoformat() if inquiry.created_at else None,
        "answered_at": inquiry.answered_at.isoformat() if inquiry.answered_at else None,
    }

@router.put("/{inquiry_id}/reply")
def reply_to_inquiry(inquiry_id: str, reply_in: InquiryReply, request: Request, db: Session = Depends(get_db)):
    try:
        inq_uuid = uuid.UUID(inquiry_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف الاستعلام غير صالح.")

    inquiry = db.query(Inquiry).filter(Inquiry.id == inq_uuid).first()
    if not inquiry:
        raise HTTPException(status_code=404, detail="الاستعلام غير موجود.")

    inquiry.reply = reply_in.reply.strip()
    inquiry.replied_by = reply_in.replied_by or "إدارة النظام"
    inquiry.status = "answered"
    inquiry.answered_at = datetime.utcnow()

    db.commit()
    db.refresh(inquiry)
    log_admin_action(
        db, request,
        category="students",
        action_type="update",
        action_title=f"الرد على استعلام الطالب: {inquiry.student_name or inquiry.subject or inquiry_id}",
        target_type="inquiry",
        target_id=str(inquiry.id),
        target_name=inquiry.subject or inquiry.student_name,
        details=inquiry.reply,
        always_log=True,
    )

    return {
        "success": True,
        "message": "تم إرسال الرد وتحديث حالة الاستعلام بنجاح.",
        "inquiry": {
            "id": str(inquiry.id),
            "status": inquiry.status,
            "reply": inquiry.reply,
            "replied_by": inquiry.replied_by,
            "answered_at": inquiry.answered_at.isoformat() if inquiry.answered_at else None,
        }
    }

@router.put("/{inquiry_id}/status")
def update_inquiry_status(inquiry_id: str, status_in: InquiryStatusUpdate, db: Session = Depends(get_db)):
    try:
        inq_uuid = uuid.UUID(inquiry_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف الاستعلام غير صالح.")

    inquiry = db.query(Inquiry).filter(Inquiry.id == inq_uuid).first()
    if not inquiry:
        raise HTTPException(status_code=404, detail="الاستعلام غير موجود.")

    valid_statuses = ["new", "in_progress", "answered", "closed"]
    if status_in.status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"حالة غير صالحة. الحالات المقبولة: {', '.join(valid_statuses)}")

    inquiry.status = status_in.status
    db.commit()
    db.refresh(inquiry)
    log_admin_action(
        db, request,
        category="students",
        action_type="update",
        action_title=f"الرد على استعلام الطالب: {inquiry.student_name or inquiry.subject or inquiry_id}",
        target_type="inquiry",
        target_id=str(inquiry.id),
        target_name=inquiry.subject or inquiry.student_name,
        details=inquiry.reply,
        always_log=True,
    )

    return {"success": True, "status": inquiry.status}

@router.delete("/{inquiry_id}")
def delete_inquiry(inquiry_id: str, request: Request, db: Session = Depends(get_db)):
    try:
        inq_uuid = uuid.UUID(inquiry_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف الاستعلام غير صالح.")

    inquiry = db.query(Inquiry).filter(Inquiry.id == inq_uuid).first()
    if not inquiry:
        raise HTTPException(status_code=404, detail="الاستعلام غير موجود.")

    inq_label = inquiry.subject or inquiry.student_name or inquiry_id
    db.delete(inquiry)
    db.commit()
    log_admin_action(
        db, request,
        category="students",
        action_type="delete",
        action_title=f"حذف استعلام: {inq_label}",
        target_type="inquiry",
        target_id=str(inq_uuid),
        target_name=inq_label,
        always_log=True,
    )

    return {"success": True, "message": "تم حذف الاستعلام بنجاح."}
