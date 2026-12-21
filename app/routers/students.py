from fastapi import APIRouter, Depends, HTTPException, Request, status
from app.core.audit_helper import log_admin_action
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.tables import Student, StudentActivityLog
from pydantic import BaseModel, validator

router = APIRouter()

class SendAlertRequest(BaseModel):
    title: str
    message: str

@router.get("/")
def get_students(db: Session = Depends(get_db)):
    students = db.query(Student).order_by(Student.created_at.desc()).all()
    
    return [
        {
            "id": str(student.id),
            "full_name": student.full_name,
            "email": student.email,
            "phone": student.phone,
            "is_email_verified": student.is_email_verified,
            "is_active": student.is_active,
            "created_at": student.created_at.isoformat() if student.created_at else ""
        }
        for student in students
    ]

@router.patch("/{student_id}/toggle-active/")
def toggle_student_active(student_id: str, request: Request, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الطالب غير موجود!"
        )
    student.is_active = not student.is_active
    db.commit()
    log_admin_action(
        db, request,
        category="students",
        action_type="toggle",
        action_title=f"{'تفعيل' if student.is_active else 'تعطيل'} حساب الطالب: {student.full_name}",
        target_type="student",
        target_id=str(student.id),
        target_name=student.full_name,
        always_log=True,
    )
    return {
        "status": "success",
        "is_active": student.is_active
    }

@router.post("/{student_id}/send-alert/")
def send_student_alert(student_id: str, alert: SendAlertRequest, request: Request, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الطالب غير موجود!"
        )

    # 1. Send push notification to student FCM token if available
    if student.fcm_token:
        try:
            from app.core.fcm_helper import send_push_notification
            send_push_notification(student.fcm_token, alert.title, alert.message)
        except Exception as e:
            print(f"FCM push send error: {e}")

    # 2. Store in Notification table so student receives it when opening app
    try:
        from app.models.tables import Notification, User
        user = db.query(User).filter(User.email == student.email).first()
        if user:
            notif = Notification(
                user_id=user.id,
                title=alert.title,
                body=alert.message,
                notification_type="institute_alert"
            )
            db.add(notif)
            db.commit()
    except Exception as e:
        print(f"Save notification DB error: {e}")
        db.rollback()

    print(f"[DIRECT ALERT] Sent to Student: {student.full_name} | Title: {alert.title} | Message: {alert.message}")
    log_admin_action(
        db, request,
        category="notifications",
        action_type="broadcast",
        action_title=f"إرسال تنبيه مباشر للطالب {student.full_name}: {alert.title}",
        target_type="student",
        target_id=str(student.id),
        target_name=student.full_name,
        details=alert.message,
        always_log=False,
    )
    return {
        "status": "success",
        "message": f"تم إرسال التنبيه إلى {student.full_name} بنجاح!"
    }


@router.delete("/{student_id}/")
@router.delete("/{student_id}")
def delete_student(student_id: str, request: Request, db: Session = Depends(get_db)):
    import uuid
    student = None
    try:
        s_uuid = uuid.UUID(student_id)
        student = db.query(Student).filter(Student.id == s_uuid).first()
    except Exception:
        student = db.query(Student).filter(Student.id == student_id).first()
        
    if not student:
        # Also try finding by email directly
        student = db.query(Student).filter(Student.email == student_id.strip()).first()

    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الطالب غير موجود!"
        )
    try:
        from app.models.tables import User, UserDevice, Booking
        # Cleanly delete linked devices and bookings
        db.query(UserDevice).filter(UserDevice.student_id == student.id).delete(synchronize_session=False)
        db.query(Booking).filter(Booking.student_id == student.id).delete(synchronize_session=False)

        # Also find and delete from new User table
        if student.email:
            user = db.query(User).filter(User.email == student.email).first()
            if user:
                db.query(UserDevice).filter(UserDevice.user_id == user.id).delete(synchronize_session=False)
                db.delete(user)
        s_name = student.full_name
        s_uid = str(student.id)
        db.delete(student)
        db.commit()
        log_admin_action(
            db, request,
            category="students",
            action_type="delete",
            action_title=f"حذف حساب الطالب: {s_name}",
            target_type="student",
            target_id=s_uid,
            target_name=s_name,
            always_log=True,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حذف الطالب من قاعدة البيانات: {str(e)}"
        )
    return {
        "status": "success",
        "message": "تم حذف حساب الطالب بنجاح!"
    }

class StudentUpdateProfile(BaseModel):
    current_email: str
    full_name: str
    email: str
    phone: str

    @validator("phone")
    def validate_phone(cls, v):
        digits = "".join(filter(str.isdigit, str(v or "")))
        if digits.startswith("967") and len(digits) == 12:
            digits = digits[3:]
        elif digits.startswith("0") and len(digits) == 10:
            digits = digits[1:]
        if len(digits) != 9:
            raise ValueError("يجب أن يتكون رقم الهاتف من 9 أرقام بالضبط (لا يزيد ولا ينقص)")
        return digits

@router.patch("/update-profile")
def update_profile(data: StudentUpdateProfile, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.email == data.current_email).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الطالب غير موجود!"
        )
    
    if data.email != data.current_email:
        email_taken = db.query(Student).filter(Student.email == data.email).first()
        if email_taken:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="هذا البريد الإلكتروني مسجل بالفعل لمستخدم آخر!"
            )
            
    student.full_name = data.full_name
    student.email = data.email
    student.phone = data.phone
    
    from app.models.tables import User
    user = db.query(User).filter(User.email == data.current_email).first()
    if user:
        name_parts = data.full_name.strip().split()
        first_name = name_parts[0] if name_parts else data.full_name
        last_name = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
        
        user.first_name = first_name
        user.last_name = last_name
        user.email = data.email
        
        clean_phone = data.phone.strip()
        if not clean_phone.startswith("+"):
            if clean_phone.startswith("7") or clean_phone.startswith("0"):
                clean_phone = "+967" + clean_phone.lstrip("0")
            else:
                clean_phone = "+967" + clean_phone
        user.phone = clean_phone

    try:
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل تحديث البيانات الشخصية: {str(e)}"
        )
        
    return {
        "status": "success",
        "message": "تم تحديث البيانات الشخصية بنجاح!",
        "full_name": student.full_name,
        "email": student.email,
        "phone": student.phone
    }

# =========================================================================
# STUDENT ACTIVITY & DEVICE TRACKING (سجل نشاط وأجهزة الطلاب)
# =========================================================================
import uuid
from typing import Optional
from datetime import datetime

class StudentActivityCreate(BaseModel):
    student_id: Optional[str] = "guest"
    student_name: Optional[str] = "طالب زائر"
    device_brand: Optional[str] = ""
    device_model: Optional[str] = ""
    os_version: Optional[str] = ""
    app_version: Optional[str] = "1.0.0"
    action_type: str # app_open, view_institute, view_course, click_book, click_category
    action_target: Optional[str] = "" # اسم المعهد، الدورة، أو القسم
    details: Optional[str] = ""

@router.post("/log-activity")
def log_student_activity(data: StudentActivityCreate, db: Session = Depends(get_db)):
    """
    Record student entrance, device info, and user clicks in the Student App
    """
    log_entry = StudentActivityLog(
        id=uuid.uuid4(),
        student_id=data.student_id or "guest",
        student_name=data.student_name or ("طالب زائر" if data.student_id in ["guest", None, ""] else "طالب مسجل"),
        device_brand=data.device_brand or "غير معروف",
        device_model=data.device_model or "غير محدد",
        os_version=data.os_version or "",
        app_version=data.app_version or "1.0.0",
        action_type=data.action_type,
        action_target=data.action_target or "",
        details=data.details or "",
        created_at=datetime.utcnow()
    )
    db.add(log_entry)
    try:
        db.commit()
    except Exception as e:
        db.rollback()
        # Non-blocking, return safe response
        return {"status": "warning", "message": f"Log failed: {str(e)}"}

    return {"status": "success", "message": "Activity logged successfully"}

@router.get("/activities")
def get_student_activities(
    limit: int = 50,
    offset: int = 0,
    action_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Retrieve activity logs for Super Admin Desktop with device info & timestamps
    """
    query = db.query(StudentActivityLog)
    if action_type:
        query = query.filter(StudentActivityLog.action_type == action_type)
        
    total_count = query.count()
    logs = query.order_by(StudentActivityLog.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "total": total_count,
        "logs": [
            {
                "id": str(log.id),
                "student_id": log.student_id or "guest",
                "student_name": log.student_name or "طالب زائر",
                "device_brand": log.device_brand or "",
                "device_model": log.device_model or "",
                "os_version": log.os_version or "",
                "app_version": log.app_version or "",
                "action_type": log.action_type,
                "action_target": log.action_target or "",
                "details": log.details or "",
                "created_at": log.created_at.strftime("%Y-%m-%d %H:%M:%S") if log.created_at else ""
            }
            for log in logs
        ]
    }
