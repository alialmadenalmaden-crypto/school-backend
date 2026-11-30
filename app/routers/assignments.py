from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
import uuid
from datetime import datetime, timedelta
import os
import shutil

from app.db.session import get_db
from app.models.tables import (
    Assignment,
    AssignmentSubmission,
    Course,
    Student,
    Notification
)

router = APIRouter()

# -------------------------------------------------------------------------
# Helper Functions
# -------------------------------------------------------------------------

def is_valid_uuid(val: str) -> bool:
    try:
        uuid.UUID(str(val))
        return True
    except (ValueError, AttributeError):
        return False

# -------------------------------------------------------------------------
# Pydantic Schemas
# -------------------------------------------------------------------------

class CreateAssignmentPayload(BaseModel):
    course_id: str
    institute_id: str
    session_id: Optional[str] = None
    title: str
    description: Optional[str] = None
    max_grade: float = 100.0
    due_date: str # ISO string

class GradeSubmissionPayload(BaseModel):
    grade: float
    teacher_feedback: Optional[str] = None

# -------------------------------------------------------------------------
# API Endpoints
# -------------------------------------------------------------------------

@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_assignment(
    course_id: str = Form(...),
    institute_id: str = Form(...),
    title: str = Form(...),
    description: Optional[str] = Form(None),
    max_grade: float = Form(100.0),
    due_date: str = Form(...),
    session_id: Optional[str] = Form(None),
    attachment_file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db)
):
    """
    إنشاء تكليف أو واجب جديد من قبل المدرس مع إمكانية إرفاق ملف PDF أو ملخص.
    """
    if not is_valid_uuid(course_id) or not is_valid_uuid(institute_id):
        raise HTTPException(status_code=400, detail="معرف الدورة أو المعهد غير صالح")

    course = db.query(Course).filter(Course.id == uuid.UUID(course_id)).first()
    if not course:
        raise HTTPException(status_code=404, detail="الدورة التدريبية غير موجودة")

    # Handle file upload if provided
    attachment_url = None
    if attachment_file:
        try:
            upload_dir = "app/static/assignments"
            os.makedirs(upload_dir, exist_ok=True)
            ext = attachment_file.filename.split(".")[-1] if "." in attachment_file.filename else "pdf"
            filename = f"assign_{uuid.uuid4().hex[:12]}.{ext}"
            file_path = os.path.join(upload_dir, filename)
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(attachment_file.file, buffer)
            attachment_url = f"/static/assignments/{filename}"
        except Exception as up_err:
            print(f"Assignment upload error: {up_err}")

    try:
        parsed_due_date = datetime.fromisoformat(due_date.replace("Z", "+00:00"))
    except Exception:
        parsed_due_date = datetime.utcnow() + timedelta(days=3)

    session_uuid = uuid.UUID(session_id) if (session_id and is_valid_uuid(session_id)) else None

    assignment = Assignment(
        course_id=uuid.UUID(course_id),
        institute_id=uuid.UUID(institute_id),
        session_id=session_uuid,
        title=title,
        description=description,
        attachment_url=attachment_url,
        max_grade=max_grade,
        due_date=parsed_due_date,
        is_active=True
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)

    return {
        "success": True,
        "message": "تم إنشاء ونشر التكليف بنجاح",
        "data": {
            "id": str(assignment.id),
            "course_id": str(assignment.course_id),
            "title": assignment.title,
            "max_grade": float(assignment.max_grade),
            "due_date": assignment.due_date.isoformat(),
            "attachment_url": assignment.attachment_url
        }
    }


@router.get("/course/{course_id}")
def get_course_assignments(course_id: str, db: Session = Depends(get_db)):
    """
    جلب كافة التكاليف والواجبات المرتبطة بدورة تدريبية معينة.
    """
    if not is_valid_uuid(course_id):
        return []

    assignments = db.query(Assignment).filter(
        Assignment.course_id == uuid.UUID(course_id)
    ).order_by(Assignment.created_at.desc()).all()

    results = []
    for a in assignments:
        submissions_count = db.query(AssignmentSubmission).filter(AssignmentSubmission.assignment_id == a.id).count()
        results.append({
            "id": str(a.id),
            "course_id": str(a.course_id),
            "session_id": str(a.session_id) if a.session_id else None,
            "title": a.title,
            "description": a.description,
            "attachment_url": a.attachment_url,
            "max_grade": float(a.max_grade),
            "due_date": a.due_date.isoformat() if a.due_date else None,
            "is_active": a.is_active,
            "submissions_count": submissions_count,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        })
    return results


@router.get("/{assignment_id}")
def get_assignment_details(assignment_id: str, db: Session = Depends(get_db)):
    """
    جلب تفاصيل تكليف محدد.
    """
    if not is_valid_uuid(assignment_id):
        raise HTTPException(status_code=400, detail="معرف التكليف غير صالح")

    a = db.query(Assignment).filter(Assignment.id == uuid.UUID(assignment_id)).first()
    if not a:
        raise HTTPException(status_code=404, detail="التكليف غير موجود")

    course = db.query(Course).filter(Course.id == a.course_id).first()

    return {
        "id": str(a.id),
        "course_id": str(a.course_id),
        "course_title": course.title if course else "",
        "title": a.title,
        "description": a.description,
        "attachment_url": a.attachment_url,
        "max_grade": float(a.max_grade),
        "due_date": a.due_date.isoformat() if a.due_date else None,
        "is_active": a.is_active,
        "created_at": a.created_at.isoformat() if a.created_at else None
    }


@router.post("/{assignment_id}/submit")
async def submit_assignment_solution(
    assignment_id: str,
    student_id: str = Form(...),
    student_name: str = Form(...),
    submission_text: Optional[str] = Form(None),
    submission_file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db)
):
    """
    رفع تسليم الطالب لحل الواجب (كتابياً أو بملف PDF / صورة مرفوعة).
    """
    if not is_valid_uuid(assignment_id) or not is_valid_uuid(student_id):
        raise HTTPException(status_code=400, detail="بيانات التكليف أو الطالب غير صالحة")

    assignment = db.query(Assignment).filter(Assignment.id == uuid.UUID(assignment_id)).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="التكليف غير موجود")

    # Handle student file upload
    file_url = None
    if submission_file:
        try:
            upload_dir = "app/static/submissions"
            os.makedirs(upload_dir, exist_ok=True)
            ext = submission_file.filename.split(".")[-1] if "." in submission_file.filename else "pdf"
            filename = f"sub_{uuid.uuid4().hex[:12]}.{ext}"
            file_path = os.path.join(upload_dir, filename)
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(submission_file.file, buffer)
            file_url = f"/static/submissions/{filename}"
        except Exception as up_err:
            print(f"Submission upload note: {up_err}")

    # Check if student already submitted (allow resubmission or update)
    existing = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id == assignment.id,
        AssignmentSubmission.student_id == uuid.UUID(student_id)
    ).first()

    now = datetime.utcnow()
    is_late = now > assignment.due_date if assignment.due_date else False
    sub_status = "late" if is_late else "submitted"

    if existing:
        existing.submission_text = submission_text or existing.submission_text
        if file_url:
            existing.submission_file_url = file_url
        existing.submitted_at = now
        existing.status = sub_status
        db.commit()
        db.refresh(existing)
        target_sub = existing
    else:
        target_sub = AssignmentSubmission(
            assignment_id=assignment.id,
            student_id=uuid.UUID(student_id),
            student_name=student_name,
            submission_text=submission_text,
            submission_file_url=file_url,
            submitted_at=now,
            status=sub_status
        )
        db.add(target_sub)
        db.commit()
        db.refresh(target_sub)

    return {
        "success": True,
        "message": "تم تسليم الواجب بنجاح وهو قيد المراجعة والتقييم من قبل الأستاذ",
        "data": {
            "id": str(target_sub.id),
            "status": target_sub.status,
            "submitted_at": target_sub.submitted_at.isoformat(),
            "submission_file_url": target_sub.submission_file_url
        }
    }


@router.get("/{assignment_id}/submissions")
def get_assignment_submissions_for_teacher(assignment_id: str, db: Session = Depends(get_db)):
    """
    استعراض كافة تسليمات الطلاب للتكليف من قبل المدرس لرصد الدرجات.
    """
    if not is_valid_uuid(assignment_id):
        return []

    submissions = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id == uuid.UUID(assignment_id)
    ).order_by(AssignmentSubmission.submitted_at.desc()).all()

    return [
        {
            "id": str(s.id),
            "assignment_id": str(s.assignment_id),
            "student_id": str(s.student_id),
            "student_name": s.student_name,
            "submission_text": s.submission_text,
            "submission_file_url": s.submission_file_url,
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
            "grade": float(s.grade) if s.grade is not None else None,
            "teacher_feedback": s.teacher_feedback,
            "graded_at": s.graded_at.isoformat() if s.graded_at else None,
            "status": s.status
        }
        for s in submissions
    ]


@router.get("/{assignment_id}/my-submission/{student_id}")
def get_my_submission(assignment_id: str, student_id: str, db: Session = Depends(get_db)):
    """
    جلب تسليم الطالب الخاص بتكليف معين لمعرفة الدرجة وملاحظات الأستاذ.
    """
    if not is_valid_uuid(assignment_id) or not is_valid_uuid(student_id):
        return None

    sub = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id == uuid.UUID(assignment_id),
        AssignmentSubmission.student_id == uuid.UUID(student_id)
    ).first()

    if not sub:
        return {"submitted": False}

    return {
        "submitted": True,
        "id": str(sub.id),
        "status": sub.status,
        "submitted_at": sub.submitted_at.isoformat() if sub.submitted_at else None,
        "grade": float(sub.grade) if sub.grade is not None else None,
        "teacher_feedback": sub.teacher_feedback,
        "graded_at": sub.graded_at.isoformat() if sub.graded_at else None,
        "submission_file_url": sub.submission_file_url,
        "submission_text": sub.submission_text
    }


@router.post("/submissions/{submission_id}/grade")
def grade_submission(submission_id: str, payload: GradeSubmissionPayload, db: Session = Depends(get_db)):
    """
    تصحيح ورصد درجة التكليف من قبل الأستاذ وإرسال إشعار فوري للطالب بالدرجة المرصودة.
    """
    if not is_valid_uuid(submission_id):
        raise HTTPException(status_code=400, detail="معرف التسليم غير صالح")

    sub = db.query(AssignmentSubmission).filter(AssignmentSubmission.id == uuid.UUID(submission_id)).first()
    if not sub:
        raise HTTPException(status_code=404, detail="التسليم غير موجود")

    assignment = db.query(Assignment).filter(Assignment.id == sub.assignment_id).first()

    sub.grade = payload.grade
    sub.teacher_feedback = payload.teacher_feedback
    sub.graded_at = datetime.utcnow()
    sub.status = "graded"
    db.commit()

    # Send Notification to student
    try:
        max_g = float(assignment.max_grade) if assignment else 100.0
        course = db.query(Course).filter(Course.id == assignment.course_id).first() if assignment else None
        
        notif = Notification(
            student_id=sub.student_id,
            institute_id=course.institute_id if course else None,
            title="🎯 تم رصد درجتك في التكليف",
            body=f"قام الأستاذ بتصحيح تكليف '{assignment.title if assignment else ''}'. درجتك: {payload.grade:g} من {max_g:g}." + (f" ملاحظات: {payload.teacher_feedback}" if payload.teacher_feedback else ""),
            type="assignment_grade"
        )
        db.add(notif)
        db.commit()
    except Exception as n_err:
        print(f"Grade notification error: {n_err}")

    return {
        "success": True,
        "message": "تم رصد الدرجة وإرسال الإشعار للطالب بنجاح",
        "data": {
            "submission_id": str(sub.id),
            "grade": float(sub.grade),
            "teacher_feedback": sub.teacher_feedback,
            "status": sub.status
        }
    }
