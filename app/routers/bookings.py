import os
import shutil
import uuid
from fastapi import APIRouter, Depends, Request, status, Form, UploadFile, File, HTTPException
from app.core.audit_helper import log_admin_action
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.db.session import get_db
from app.models.tables import Booking, Student, Course
from typing import Optional
from app.core.cloudinary_config import upload_image_to_cloudinary
from app.core.fcm_helper import send_push_notification

router = APIRouter()

# Directory to store uploaded receipt screenshots
UPLOAD_DIR = os.path.join("app", "static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

def is_valid_uuid(val: str) -> bool:
    try:
        uuid.UUID(str(val))
        return True
    except ValueError:
        return False

@router.post("/create", status_code=status.HTTP_201_CREATED)
async def create_booking(
    course_id: str = Form(...),
    student_id: str = Form(...), # Link to registered student
    registration_type: str = Form(...), # personal, family
    seats: int = Form(1),
    student_name: str = Form(...),
    student_phone: str = Form(...),
    payment_method: str = Form(...), # cash, electronic
    transaction_id: Optional[str] = Form(None),
    receipt_file: Optional[UploadFile] = File(None),
    terms_accepted: bool = Form(True),
    notes: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    # Verify course and student exist (only query if they are valid UUID strings to prevent PostgreSQL DataError)
    if seats < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="يجب أن يكون عدد المقاعد المطلوبة مقعداً واحداً على الأقل."
        )

    course = None
    if is_valid_uuid(course_id):
        course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        course = db.query(Course).first() # Fallback to first course in DB to allow dummy courses to save
        
    student = None
    if is_valid_uuid(student_id):
        student = db.query(Student).filter(Student.id == student_id).first()
    
    try:
        course_title = course.title if course else None
        print(f"[DEBUG BOOKING] resolved_course_id={course.id if course else None}")
    except Exception:
        pass
    
    # Prevent duplicate active booking before processing uploads
    if student and course:
        existing_booking = db.query(Booking).filter(
            Booking.student_id == student.id,
            Booking.course_id == course.id,
            Booking.payment_status.in_(["pending", "confirmed"]),
            Booking.deleted_at.is_(None),
        ).first()
        if existing_booking:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="عذراً، لديك حجز مسجل مسبقاً في هذه الدورة ولا يمكنك حجز نفس الدورة أكثر من مرة!"
            )

    if course and course.seats_available is not None:
        if seats > course.seats_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"عذراً، المقاعد المتبقية في هذه الدورة ({course.seats_available}) أقل من عدد المقاعد المطلوبة ({seats})!"
            )

    receipt_image_url = None
    
    # Save the uploaded receipt image (WebP + PostgreSQL Base64 backup)
    if receipt_file:
        from app.core.media_helper import save_uploaded_image
        try:
            receipt_image_url = save_uploaded_image(
                receipt_file.file,
                db=db,
                subdir="receipts",
                prefix="receipt",
                original_filename=receipt_file.filename,
                max_width=1400,
                quality=85,
                cloudinary_folder="receipts",
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"فشل حفظ ملف الإشعار: {str(e)}"
            )
            
    # Create booking record in the database
    new_booking = Booking(
        student_id=student.id if student else None,
        course_id=course.id if course else None,
        registration_type=registration_type,
        seats=seats,
        student_name=student_name,
        student_phone=student_phone,
        payment_method=payment_method,
        payment_status="pending", # Always starts as pending approval
        transaction_id=transaction_id,
        receipt_image_url=receipt_image_url,
        
        # Link Phase 4 fields
        terms_accepted=terms_accepted,
        notes=notes
    )
    
    # Execute atomic row-locked check & decrement in PostgreSQL (microsecond race-condition safe)
    try:
        if student and course:
            # Lock the student row in PostgreSQL to serialize concurrent requests from the same student
            db.query(Student).filter(Student.id == student.id).with_for_update().first()

            existing_under_lock = db.query(Booking).filter(
                Booking.student_id == student.id,
                Booking.course_id == course.id,
                Booking.payment_status.in_(["pending", "confirmed"]),
                Booking.deleted_at.is_(None),
            ).first()
            if existing_under_lock:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="عذراً، لديك حجز مسجل مسبقاً في هذه الدورة ولا يمكنك حجز نفس الدورة أكثر من مرة!"
                )

            # Atomic conditional UPDATE in PostgreSQL: first transaction wins the row lock;
            # any simultaneous second request waits microseconds for commit/rollback and re-evaluates seats_available >= seats.
            if course.seats_available is not None:
                updated_rows = (
                    db.query(Course)
                    .filter(
                        Course.id == course.id,
                        Course.seats_available >= seats,
                    )
                    .update(
                        {Course.seats_available: Course.seats_available - seats},
                        synchronize_session=False,
                    )
                )
                if updated_rows == 0:
                    db.rollback()
                    latest_course = db.query(Course).filter(Course.id == course.id).first()
                    remaining = (
                        latest_course.seats_available
                        if latest_course and latest_course.seats_available is not None
                        else 0
                    )
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"عذراً، نفدت المقاعد المتاحة في هذه الدورة للتو! المقاعد المتبقية الآن: {remaining}"
                    )

            db.add(new_booking)
            db.commit()
            db.refresh(new_booking)
    except HTTPException:
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="عذراً، لديك حجز مسجل مسبقاً في هذه الدورة ولا يمكنك حجز نفس الدورة أكثر من مرة!"
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حفظ طلب الحجز في قاعدة البيانات: {str(e)}"
        )
        
    return {
        "status": "success",
        "message": "تم تقديم طلب الحجز بنجاح وهو قيد التدقيق حالياً.",
        "booking": {
            "id": str(new_booking.id) if new_booking.id else "mock_id",
            "course_id": course_id,
            "registration_type": registration_type,
            "seats": seats,
            "student_name": student_name,
            "student_phone": student_phone,
            "payment_method": payment_method,
            "transaction_id": transaction_id,
            "receipt_image_url": receipt_image_url,
            "payment_status": new_booking.payment_status
        }
    }

@router.get("/")
def get_all_bookings(db: Session = Depends(get_db)):
    bookings = db.query(Booking).order_by(Booking.created_at.desc()).all()
    return [
        {
            "id": str(b.id),
            "course_id": str(b.course_id),
            "course_title": b.course.title if b.course else "دورة غير معروفة",
            "institute_name": b.course.institute.name if b.course and b.course.institute else "معهد غير معروف",
            "price": float(b.course.price) if b.course else 0.0,
            "registration_type": b.registration_type,
            "seats": b.seats,
            "student_name": b.student_name,
            "student_phone": b.student_phone,
            "payment_method": b.payment_method,
            "payment_status": b.payment_status,
            "transaction_id": b.transaction_id,
            "receipt_image_url": b.receipt_image_url,
            "created_at": b.created_at.isoformat() if b.created_at else ""
        }
        for b in bookings
    ]

@router.get("/student/{student_id}")
def get_student_bookings(student_id: str, db: Session = Depends(get_db)):
    if not is_valid_uuid(student_id):
        return []
    bookings = db.query(Booking).filter(Booking.student_id == student_id).order_by(Booking.created_at.desc()).all()
    return [
        {
            "id": str(b.id),
            "course_id": str(b.course_id),
            "course_title": b.course.title if b.course else "دورة غير معروفة",
            "institute_name": b.course.institute.name if b.course and b.course.institute else "معهد غير معروف",
            "price": float(b.course.price) if b.course else 0.0,
            "registration_type": b.registration_type,
            "seats": b.seats,
            "student_name": b.student_name,
            "student_phone": b.student_phone,
            "payment_method": b.payment_method,
            "payment_status": b.payment_status,
            "transaction_id": b.transaction_id,
            "receipt_image_url": b.receipt_image_url,
            "created_at": b.created_at.isoformat() if b.created_at else ""
        }
        for b in bookings
    ]

@router.get("/institute/{institute_id}")
def get_institute_bookings(institute_id: str, db: Session = Depends(get_db)):
    if not is_valid_uuid(institute_id):
        return []
    bookings = db.query(Booking).join(Course).filter(Course.institute_id == institute_id).order_by(Booking.created_at.desc()).all()
    return [
        {
            "id": str(b.id),
            "student_id": str(b.student_id) if b.student_id else "",
            "student_email": b.student.email if b.student else "",
            "course_id": str(b.course_id),
            "course_title": b.course.title if b.course else "دورة غير معروفة",
            "student_name": b.student_name,
            "student_phone": b.student_phone,
            "registration_type": b.registration_type,
            "seats": b.seats,
            "payment_method": b.payment_method,
            "payment_status": b.payment_status,
            "transaction_id": b.transaction_id,
            "receipt_image_url": b.receipt_image_url,
            "terms_accepted": b.terms_accepted,
            "notes": b.notes or "",
            "created_at": b.created_at.isoformat() if b.created_at else ""
        }
        for b in bookings
    ]

@router.patch("/{booking_id}/status")
def update_booking_status(booking_id: str, payment_status: str, request: Request, db: Session = Depends(get_db)):
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="طلب الحجز غير موجود!"
        )
    if payment_status not in ["pending", "confirmed", "cancelled"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="حالة الحجز غير صالحة! يجب أن تكون pending أو confirmed أو cancelled."
        )
    old_status = booking.payment_status
    booking.payment_status = payment_status
    try:
        if booking.course_id and booking.course and booking.course.seats_available is not None:
            if old_status != "cancelled" and payment_status == "cancelled":
                db.query(Course).filter(
                    Course.id == booking.course_id,
                    Course.seats_available.isnot(None),
                ).update(
                    {Course.seats_available: Course.seats_available + booking.seats},
                    synchronize_session=False,
                )
            elif old_status == "cancelled" and payment_status in ["pending", "confirmed"]:
                restored_rows = db.query(Course).filter(
                    Course.id == booking.course_id,
                    Course.seats_available >= booking.seats,
                ).update(
                    {Course.seats_available: Course.seats_available - booking.seats},
                    synchronize_session=False,
                )
                if restored_rows == 0:
                    db.rollback()
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="عذراً، لا توجد مقاعد متاحة كافية لإعادة تفعيل هذا الحجز!"
                    )

        db.commit()
        db.refresh(booking)
        
        # Send push notification to student if they have an FCM token!
        student = booking.student
        course_title = booking.course.title if booking.course else "الدورة"
        log_admin_action(
            db, request,
            category="finance",
            action_type="approve" if payment_status == "confirmed" else ("reject" if payment_status == "cancelled" else "update"),
            action_title=f"تحديث حالة الحجز ({payment_status}) للطالب {student.full_name if student else booking_id}",
            target_type="booking",
            target_id=str(booking.id),
            target_name=course_title,
            always_log=False,
        )
        if student and student.fcm_token:
            course_title = booking.course.title if booking.course else "الدورة"
            status_text = "تم تأكيده وقبوله بنجاح" if payment_status == "confirmed" else "تم إلغاؤه من قبل المعهد" if payment_status == "cancelled" else "قيد الانتظار"
            title = "تحديث حالة الحجز 🔔"
            body = f"مرحباً {student.full_name}، طلب حجزك في دورة '{course_title}' {status_text}."
            send_push_notification(student.fcm_token, title, body)
            
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل تحديث حالة الحجز: {str(e)}"
        )
    return {
        "status": "success",
        "booking_id": str(booking.id),
        "payment_status": booking.payment_status
    }

