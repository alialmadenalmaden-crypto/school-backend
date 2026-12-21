import os
import uuid
import shutil
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Request
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.tables import SuperAdminRequest, Banner, Category, Institute
from pydantic import BaseModel
from typing import Optional, List

router = APIRouter()

class RequestCreate(BaseModel):
    institute_id: str
    request_type: str # ad, category, support
    title: Optional[str] = None
    details: Optional[str] = None
    image_url: Optional[str] = None

@router.post("/upload-image/")
def upload_image(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.core.media_helper import save_uploaded_image
    try:
        url = save_uploaded_image(
            file.file,
            db=db,
            subdir="",
            prefix="img",
            original_filename=file.filename,
            max_width=1200,
            quality=85,
            cloudinary_folder="institutes",
            request=request,
            return_absolute=True,
        )
        return {"url": url}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حفظ الصورة المرفوعة: {str(e)}"
        )

@router.post("/")
def create_request(req_data: RequestCreate, request: Request, db: Session = Depends(get_db)):
    from app.core.audit_helper import log_admin_action
    # Validate institute exists (unless broadcasting to all)
    inst = None
    is_broadcast = req_data.institute_id == "all" or req_data.request_type == "broadcast_announcement"
    
    if not is_broadcast:
        try:
            uuid.UUID(req_data.institute_id)
            inst = db.query(Institute).filter(Institute.id == req_data.institute_id).first()
        except ValueError:
            pass

        if not inst:
            inst = db.query(Institute).filter(Institute.slug == req_data.institute_id).first()
            if not inst:
                inst = db.query(Institute).first()
                if not inst:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="لم يتم العثور على المعهد المنسوب إليه الطلب."
                    )

    new_request = SuperAdminRequest(
        institute_id=inst.id if inst else None,
        request_type=req_data.request_type,
        title=req_data.title,
        details=req_data.details,
        image_url=req_data.image_url,
        status="pending"
    )
    
    try:
        db.add(new_request)
        db.commit()
        db.refresh(new_request)
    except Exception as e:
        db.rollback()
        if is_broadcast and not inst:
            # Fallback if PostgreSQL column still enforces NOT NULL constraint
            try:
                fallback_inst = db.query(Institute).first()
                if fallback_inst:
                    new_request.institute_id = fallback_inst.id
                    db.add(new_request)
                    db.commit()
                    db.refresh(new_request)
            except Exception as fb_err:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"فشل إرسال التعميم: {str(fb_err)}"
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"فشل إرسال الطلب: {str(e)}"
            )
        
    if new_request.request_type == "broadcast_announcement":
        log_admin_action(
            db, request,
            category="notifications",
            action_type="broadcast",
            action_title=f"نشر إعلان/تعميم إداري: {new_request.title}",
            target_type="super_admin_request",
            target_id=str(new_request.id),
            target_name=inst.name if inst else "كافة المعاهد",
            details=new_request.details,
            always_log=False,
        )

    return {
        "id": str(new_request.id),
        "institute_id": str(new_request.institute_id) if new_request.institute_id else "all",
        "request_type": new_request.request_type,
        "title": new_request.title,
        "details": new_request.details,
        "image_url": new_request.image_url,
        "status": new_request.status,
        "created_at": new_request.created_at.isoformat()
    }

@router.get("/")
def get_requests(status_filter: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(SuperAdminRequest)
    if status_filter:
        query = query.filter(SuperAdminRequest.status == status_filter)
    
    requests = query.order_by(SuperAdminRequest.created_at.desc()).all()
    
    return [
        {
            "id": str(r.id),
            "institute_id": str(r.institute_id) if r.institute_id else "all",
            "institute_name": r.institute.name if r.institute else "كافة المعاهد (تعميم عام)",
            "institute_slug": r.institute.slug if r.institute else "all",
            "request_type": r.request_type,
            "title": r.title,
            "details": r.details,
            "image_url": r.image_url,
            "status": r.status,
            "created_at": r.created_at.isoformat()
        }
        for r in requests
    ]

@router.patch("/{request_id}/approve/")
def approve_request(request_id: str, request: Request, db: Session = Depends(get_db)):
    from app.core.audit_helper import log_admin_action
    req = db.query(SuperAdminRequest).filter(SuperAdminRequest.id == request_id).first()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الطلب غير موجود في النظام."
        )
        
    if req.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="تمت معالجة هذا الطلب مسبقاً."
        )
        
    try:
        # Perform action based on request type
        if req.request_type == "ad":
            # Add to banners
            new_banner = Banner(
                title=req.title,
                image_url=req.image_url or "",
                category="news",
                target_url=req.institute.slug if req.institute else ""
            )
            db.add(new_banner)
            
        elif req.request_type == "category":
            # Add to categories
            new_cat = Category(
                name_ar=req.title,
                name_en=req.details or "New Category",
                icon="school"
            )
            db.add(new_cat)
            
        elif req.request_type in ["program_approval", "program"]:
            from app.models.tables import CourseProgram
            for prog in db.query(CourseProgram).filter(CourseProgram.institute_id == req.institute_id).all():
                if str(prog.id) in (req.details or "") or prog.name_ar in (req.title or ""):
                    prog.status = "approved"
                    prog.rejection_reason = None
            
        # Update request status
        req.status = "approved"
        db.commit()
        inst_label = req.institute.name if req.institute else "المنصة"
        log_admin_action(
            db, request,
            category="verification",
            action_type="approve",
            action_title=f"اعتماد طلب إداري ({req.request_type}): {req.title}",
            target_type="super_admin_request",
            target_id=str(req.id),
            target_name=inst_label,
            details=req.details,
            always_log=True,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل إقرار الطلب وتحديث النظام: {str(e)}"
        )
        
    return {"status": "success", "message": "تمت الموافقة على الطلب بنجاح وتحديث النظام."}

@router.patch("/{request_id}/reject/")
def reject_request(request_id: str, request: Request, db: Session = Depends(get_db)):
    from app.core.audit_helper import log_admin_action
    req = db.query(SuperAdminRequest).filter(SuperAdminRequest.id == request_id).first()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الطلب غير موجود في النظام."
        )
        
    if req.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="تمت معالجة هذا الطلب مسبقاً."
        )
        
    try:
        if req.request_type in ["program_approval", "program"]:
            from app.models.tables import CourseProgram
            for prog in db.query(CourseProgram).filter(CourseProgram.institute_id == req.institute_id).all():
                if str(prog.id) in (req.details or "") or prog.name_ar in (req.title or ""):
                    prog.status = "rejected"
                    prog.rejection_reason = "تم رفض البرنامج من قبل الإدارة العامة للمنصة"

        req.status = "rejected"
        db.commit()
        inst_label = req.institute.name if req.institute else "المنصة"
        log_admin_action(
            db, request,
            category="verification",
            action_type="reject",
            action_title=f"رفض طلب إداري ({req.request_type}): {req.title}",
            target_type="super_admin_request",
            target_id=str(req.id),
            target_name=inst_label,
            details=req.details,
            always_log=True,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل رفض الطلب: {str(e)}"
        )
        
    return {"status": "success", "message": "تم رفض الطلب واستبعاد التعديلات."}
