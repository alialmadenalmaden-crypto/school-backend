# -*- coding: utf-8 -*-
"""
Certificate Requests & Official Documents Router
Manages student certificate requests, receipt uploads (Cloudinary),
institute approval workflow, issuance, and verification.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status, Form, File, UploadFile
from app.core.audit_helper import log_admin_action
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
import uuid
import os
import shutil
from datetime import datetime

from app.db.session import get_db
from app.models.tables import CertificateRequest, Student, Institute, Course
from app.core.cloudinary_config import upload_image_to_cloudinary
from app.core.fcm_helper import send_push_notification

router = APIRouter()

def is_valid_uuid(val: str) -> bool:
    try:
        uuid.UUID(str(val))
        return True
    except (ValueError, AttributeError):
        return False

def format_file_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    cleaned = str(url).strip()
    while cleaned.startswith("//"):
        cleaned = cleaned[1:]
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned
    base = "https://education-api-ol58.onrender.com"
    clean_path = "/" + cleaned.lstrip("/")
    return f"{base}{clean_path}"

# Pydantic Schemas for status updates
class UpdateCertificateStatusRequest(BaseModel):
    status: Optional[str] = None # pending, in_progress, ready, completed, rejected
    payment_status: Optional[str] = None # pending, verified, failed
    certificate_pdf_url: Optional[str] = None
    admin_notes: Optional[str] = None


@router.post("/request", status_code=status.HTTP_201_CREATED)
async def submit_certificate_request(
    student_id: Optional[str] = Form(None),
    institute_id: Optional[str] = Form(None),
    course_id: Optional[str] = Form(None),
    student_name_ar: str = Form(...),
    student_name_en: Optional[str] = Form(None),
    identity_number: Optional[str] = Form(None),
    student_phone: str = Form(...),
    certificate_type: str = Form("digital"), # digital, printed, attested
    delivery_type: str = Form("institute_pickup"), # institute_pickup, delivery, digital_only
    fee_amount: float = Form(0.00),
    payment_method: str = Form("cash"), # cash, electronic
    wallet_name: Optional[str] = Form(None),
    transaction_id: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    receipt_file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db)
):
    """
    Submits a new certificate request from the student mobile app.
    Uploads payment receipt to Cloudinary with local storage fallback.
    """
    # 1. Process Receipt Upload if provided
    receipt_image_url = None
    receipt_base64_str = None
    if receipt_file:
        try:
            import base64
            receipt_file.file.seek(0)
            r_bytes = receipt_file.file.read()
            receipt_base64_str = base64.b64encode(r_bytes).decode("utf-8")
        except Exception as b_err:
            print(f"Receipt base64 read note: {b_err}")

        # A. Try Cloudinary first
        try:
            cloudinary_url = upload_image_to_cloudinary(receipt_file.file, folder="certificate_receipts")
            if cloudinary_url:
                receipt_image_url = cloudinary_url
        except Exception as cl_err:
            print(f"Cloudinary certificate receipt upload fallback: {cl_err}")

        # B. Local storage fallback if Cloudinary not configured or failed
        if not receipt_image_url:
            try:
                receipt_file.file.seek(0)
                upload_dir = "app/static/certificate_receipts"
                os.makedirs(upload_dir, exist_ok=True)
                ext = receipt_file.filename.split(".")[-1] if "." in receipt_file.filename else "jpg"
                filename = f"cert_receipt_{uuid.uuid4().hex[:12]}.{ext}"
                file_path = os.path.join(upload_dir, filename)
                with open(file_path, "wb") as buffer:
                    shutil.copyfileobj(receipt_file.file, buffer)
                receipt_image_url = f"/static/certificate_receipts/{filename}"
            except Exception as loc_err:
                print(f"Local receipt fallback error: {loc_err}")

    # 2. Resolve Foreign Key entities safely
    s_uuid = uuid.UUID(student_id) if is_valid_uuid(student_id) else None
    i_uuid = uuid.UUID(institute_id) if is_valid_uuid(institute_id) else None
    c_uuid = uuid.UUID(course_id) if is_valid_uuid(course_id) else None

    # Resolve course and institute relationships
    if not c_uuid:
        first_course = db.query(Course).first()
        if first_course:
            c_uuid = first_course.id

    if not i_uuid and c_uuid:
        target_course = db.query(Course).filter(Course.id == c_uuid).first()
        if target_course and target_course.institute_id:
            i_uuid = target_course.institute_id

    if not i_uuid:
        first_inst = db.query(Institute).first()
        if first_inst:
            i_uuid = first_inst.id

    if not s_uuid:
        first_student = db.query(Student).first()
        if first_student:
            s_uuid = first_student.id

    if not s_uuid or not i_uuid or not c_uuid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="بيانات الطالب أو المعهد أو الدورة غير موجودة في قاعدة البيانات!"
        )

    # 3. Generate unique verification code for QR verification
    verification_code = f"KHATWA-{uuid.uuid4().hex[:8].upper()}"

    # 4. Create and persist CertificateRequest
    new_request = CertificateRequest(
        student_id=s_uuid,
        institute_id=i_uuid,
        course_id=c_uuid,
        student_name_ar=student_name_ar.strip(),
        student_name_en=student_name_en.strip() if student_name_en else None,
        identity_number=identity_number.strip() if identity_number else None,
        student_phone=student_phone.strip(),
        certificate_type=certificate_type,
        delivery_type=delivery_type,
        fee_amount=fee_amount,
        payment_method=payment_method,
        wallet_name=wallet_name,
        transaction_id=transaction_id.strip() if transaction_id else None,
        receipt_image_url=receipt_image_url,
        receipt_base64=receipt_base64_str,
        payment_status="verified" if payment_method == "cash" else "pending",
        status="pending",
        verification_code=verification_code,
        notes=notes
    )

    db.add(new_request)
    db.commit()
    db.refresh(new_request)

    # Fetch course and institute names for response
    course = db.query(Course).filter(Course.id == c_uuid).first()
    institute = db.query(Institute).filter(Institute.id == i_uuid).first()

    return {
        "status": "success",
        "message": "تم استلام طلب الشهادة بنجاح وهو قيد المراجعة حالياً من قبل إدارة المعهد.",
        "certificate_request": {
            "id": str(new_request.id),
            "verification_code": new_request.verification_code,
            "student_name_ar": new_request.student_name_ar,
            "student_name_en": new_request.student_name_en,
            "course_title": course.title if course else "دورة تدريبية",
            "institute_name": institute.name if institute else "المعهد المعتمد",
            "certificate_type": new_request.certificate_type,
            "delivery_type": new_request.delivery_type,
            "fee_amount": float(new_request.fee_amount),
            "payment_method": new_request.payment_method,
            "wallet_name": new_request.wallet_name,
            "transaction_id": new_request.transaction_id,
            "receipt_image_url": new_request.receipt_image_url,
            "payment_status": new_request.payment_status,
            "status": new_request.status,
            "created_at": new_request.created_at.isoformat() if new_request.created_at else None,
        }
    }


@router.get("/student/{student_id}")
def get_student_certificate_requests(student_id: str, db: Session = Depends(get_db)):
    """
    Returns all certificate requests and issued certificates for a student.
    """
    if not is_valid_uuid(student_id):
        return []

    requests = db.query(CertificateRequest).filter(
        CertificateRequest.student_id == uuid.UUID(student_id)
    ).order_by(CertificateRequest.created_at.desc()).all()

    results = []
    for r in requests:
        course = db.query(Course).filter(Course.id == r.course_id).first()
        institute = db.query(Institute).filter(Institute.id == r.institute_id).first()

        results.append({
            "id": str(r.id),
            "verification_code": r.verification_code,
            "student_name_ar": r.student_name_ar,
            "student_name_en": r.student_name_en,
            "course_id": str(r.course_id),
            "course_title": course.title if course else "دورة تدريبية",
            "institute_id": str(r.institute_id),
            "institute_name": institute.name if institute else "المعهد المعتمد",
            "certificate_type": r.certificate_type,
            "delivery_type": r.delivery_type,
            "fee_amount": float(r.fee_amount),
            "payment_method": r.payment_method,
            "wallet_name": r.wallet_name,
            "transaction_id": r.transaction_id,
            "receipt_image_url": format_file_url(r.receipt_image_url),
            "payment_status": r.payment_status,
            "status": r.status,
            "certificate_pdf_url": format_file_url(r.certificate_pdf_url),
            "notes": r.notes,
            "admin_notes": r.admin_notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "issued_at": r.issued_at.isoformat() if r.issued_at else None,
        })
    return results


@router.get("/institute/{institute_id}")
def get_institute_certificate_requests(
    institute_id: str,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Returns all certificate requests received by a specific institute.
    Used by Institute Admin Desktop and Super Admin.
    """
    if not is_valid_uuid(institute_id):
        return []

    query = db.query(CertificateRequest).filter(
        CertificateRequest.institute_id == uuid.UUID(institute_id)
    )

    if status_filter and status_filter.strip():
        query = query.filter(CertificateRequest.status == status_filter.strip())

    requests = query.order_by(CertificateRequest.created_at.desc()).all()

    results = []
    for r in requests:
        course = db.query(Course).filter(Course.id == r.course_id).first()
        student = db.query(Student).filter(Student.id == r.student_id).first()

        results.append({
            "id": str(r.id),
            "verification_code": r.verification_code,
            "student_id": str(r.student_id),
            "student_name_ar": r.student_name_ar,
            "student_name_en": r.student_name_en,
            "student_phone": r.student_phone,
            "student_email": student.email if student else "",
            "identity_number": r.identity_number,
            "course_id": str(r.course_id),
            "course_title": course.title if course else "دورة تدريبية",
            "certificate_type": r.certificate_type,
            "delivery_type": r.delivery_type,
            "fee_amount": float(r.fee_amount),
            "payment_method": r.payment_method,
            "wallet_name": r.wallet_name,
            "transaction_id": r.transaction_id,
            "receipt_image_url": format_file_url(r.receipt_image_url),
            "payment_status": r.payment_status,
            "status": r.status,
            "certificate_pdf_url": format_file_url(r.certificate_pdf_url),
            "notes": r.notes,
            "admin_notes": r.admin_notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "issued_at": r.issued_at.isoformat() if r.issued_at else None,
        })
    return results


@router.get("/all")
def get_all_certificate_requests(
    status_filter: Optional[str] = None,
    institute_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Returns all certificate requests across all institutes.
    Used by Super Admin Desktop for central platform monitoring.
    """
    query = db.query(CertificateRequest)
    if institute_id and is_valid_uuid(institute_id):
        query = query.filter(CertificateRequest.institute_id == uuid.UUID(institute_id))
    if status_filter and status_filter.strip():
        query = query.filter(CertificateRequest.status == status_filter.strip())

    requests = query.order_by(CertificateRequest.created_at.desc()).all()

    results = []
    for r in requests:
        course = db.query(Course).filter(Course.id == r.course_id).first()
        institute = db.query(Institute).filter(Institute.id == r.institute_id).first()
        student = db.query(Student).filter(Student.id == r.student_id).first()

        results.append({
            "id": str(r.id),
            "verification_code": r.verification_code,
            "student_id": str(r.student_id),
            "student_name_ar": r.student_name_ar,
            "student_name_en": r.student_name_en,
            "student_phone": r.student_phone,
            "student_email": student.email if student else "",
            "identity_number": r.identity_number,
            "course_id": str(r.course_id),
            "course_title": course.title if course else "دورة تدريبية",
            "institute_id": str(r.institute_id),
            "institute_name": institute.name if institute else "معهد معتمد",
            "certificate_type": r.certificate_type,
            "delivery_type": r.delivery_type,
            "fee_amount": float(r.fee_amount),
            "payment_method": r.payment_method,
            "wallet_name": r.wallet_name,
            "transaction_id": r.transaction_id,
            "receipt_image_url": format_file_url(r.receipt_image_url),
            "payment_status": r.payment_status,
            "status": r.status,
            "certificate_pdf_url": format_file_url(r.certificate_pdf_url),
            "notes": r.notes,
            "admin_notes": r.admin_notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "issued_at": r.issued_at.isoformat() if r.issued_at else None,
        })
    return results


@router.get("/{request_id}")
def get_certificate_request_details(request_id: str, db: Session = Depends(get_db)):
    """
    Fetches full details of a single certificate request by ID.
    """
    if not is_valid_uuid(request_id):
        raise HTTPException(status_code=400, detail="معرف الطلب غير صحيح!")

    cert_req = db.query(CertificateRequest).filter(
        CertificateRequest.id == uuid.UUID(request_id)
    ).first()

    if not cert_req:
        raise HTTPException(status_code=404, detail="طلب الشهادة غير موجود!")

    course = db.query(Course).filter(Course.id == cert_req.course_id).first()
    institute = db.query(Institute).filter(Institute.id == cert_req.institute_id).first()

    return {
        "id": str(cert_req.id),
        "verification_code": cert_req.verification_code,
        "student_id": str(cert_req.student_id),
        "student_name_ar": cert_req.student_name_ar,
        "student_name_en": cert_req.student_name_en,
        "student_phone": cert_req.student_phone,
        "identity_number": cert_req.identity_number,
        "course_title": course.title if course else "دورة تدريبية",
        "institute_name": institute.name if institute else "المعهد المعتمد",
        "certificate_type": cert_req.certificate_type,
        "delivery_type": cert_req.delivery_type,
        "fee_amount": float(cert_req.fee_amount),
        "payment_method": cert_req.payment_method,
        "wallet_name": cert_req.wallet_name,
        "transaction_id": cert_req.transaction_id,
        "receipt_image_url": format_file_url(cert_req.receipt_image_url),
        "payment_status": cert_req.payment_status,
        "status": cert_req.status,
        "certificate_pdf_url": format_file_url(cert_req.certificate_pdf_url),
        "notes": cert_req.notes,
        "admin_notes": cert_req.admin_notes,
        "created_at": cert_req.created_at.isoformat() if cert_req.created_at else None,
        "issued_at": cert_req.issued_at.isoformat() if cert_req.issued_at else None,
    }


@router.put("/{request_id}/status")
def update_certificate_request_status(
    request_id: str,
    data: UpdateCertificateStatusRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Updates certificate status, payment confirmation, and notes.
    Triggers FCM push notifications to the student.
    """
    if not is_valid_uuid(request_id):
        raise HTTPException(status_code=400, detail="معرف الطلب غير صحيح!")

    cert_req = db.query(CertificateRequest).filter(
        CertificateRequest.id == uuid.UUID(request_id)
    ).first()

    if not cert_req:
        raise HTTPException(status_code=404, detail="طلب الشهادة غير موجود!")

    if data.status:
        cert_req.status = data.status
        if data.status in ["ready", "completed"] and not cert_req.issued_at:
            cert_req.issued_at = datetime.utcnow()

    if data.payment_status:
        cert_req.payment_status = data.payment_status

    if data.certificate_pdf_url:
        cert_req.certificate_pdf_url = data.certificate_pdf_url

    if data.admin_notes is not None:
        cert_req.admin_notes = data.admin_notes

    db.commit()
    db.refresh(cert_req)

    # Trigger Push Notification to student if FCM token exists
    student = db.query(Student).filter(Student.id == cert_req.student_id).first()
    course = db.query(Course).filter(Course.id == cert_req.course_id).first()
    course_name = course.title if course else "الدورة"
    log_admin_action(
        db, request,
        category="verification",
        action_type="update",
        action_title=f"تحديث شهادة الطالب {cert_req.student_name_ar} ({cert_req.status})",
        target_type="certificate_request",
        target_id=str(cert_req.id),
        target_name=course_name,
        details=f"الحالة: {cert_req.status} | السداد: {cert_req.payment_status}",
        always_log=False,
    )

    if student and student.fcm_token:
        try:
            if cert_req.status == "ready":
                send_push_notification(
                    student.fcm_token,
                    "شهادتك أصبحت جاهزة! 🎓",
                    f"تهانينا {cert_req.student_name_ar}! أصبحت شهادتك في دورة '{course_name}' جاهزة للاستلام والتحميل."
                )
            elif cert_req.status == "in_progress":
                send_push_notification(
                    student.fcm_token,
                    "تأكيد سداد الشهادة ⏳",
                    f"مرحباً {cert_req.student_name_ar}، تم تأكيد سدادك وجاري الآن تجهيز وطباعة شهادتك في دورة '{course_name}'."
                )
            elif cert_req.status == "rejected":
                send_push_notification(
                    student.fcm_token,
                    "تنبيه بخصوص طلب الشهادة ⚠️",
                    f"نأسف {cert_req.student_name_ar}، تعذر قبول طلب الشهادة في دورة '{course_name}'. يرجى مراجعة المعهد أو ملاحظات الطلب."
                )
        except Exception as fcm_err:
            print(f"FCM Notification for certificate trigger error: {fcm_err}")

    return {
        "status": "success",
        "message": f"تم تحديث حالة طلب الشهادة إلى: {cert_req.status}",
        "certificate_id": str(cert_req.id),
        "new_status": cert_req.status,
        "payment_status": cert_req.payment_status,
        "certificate_pdf_url": cert_req.certificate_pdf_url,
    }


def generate_official_certificate_html(cert: CertificateRequest, course_title: str, institute_name: str) -> str:
    verify_url = f"https://education-api-ol58.onrender.com/api/certificates/verify/{cert.verification_code}"
    qr_img_url = f"https://api.qrserver.com/v1/create-qr-code/?size=180x180&data={verify_url}"
    issued_date = cert.issued_at.strftime("%Y/%m/%d") if cert.issued_at else datetime.utcnow().strftime("%Y/%m/%d")

    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>شهادة إتمام معتمدة - {cert.student_name_ar}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Amiri:wght@400;700&family=Cairo:wght@400;600;700;900&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #0f172a;
    font-family: 'Cairo', sans-serif;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 20px;
    min-height: 100vh;
  }}
  .actions-bar {{
    width: 100%;
    max-width: 960px;
    margin-bottom: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .btn-print {{
    background: linear-gradient(135deg, #0f52ba, #2563eb);
    color: #fff;
    border: none;
    padding: 12px 28px;
    font-family: 'Cairo', sans-serif;
    font-size: 15px;
    font-weight: bold;
    border-radius: 10px;
    cursor: pointer;
    box-shadow: 0 4px 14px rgba(37,99,235,0.4);
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .btn-print:hover {{ opacity: 0.95; }}
  .cert-container {{
    width: 100%;
    max-width: 960px;
    background: #ffffff;
    border: 14px solid #0f2942;
    outline: 4px solid #d4af37;
    outline-offset: -10px;
    padding: 40px 50px;
    position: relative;
    box-shadow: 0 10px 30px rgba(0,0,0,0.5);
    background-image: radial-gradient(#f8fafc 90%, #f1f5f9 100%);
  }}
  .watermark {{
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    font-size: 130px;
    color: rgba(15, 82, 186, 0.03);
    font-weight: 900;
    pointer-events: none;
    user-select: none;
    z-index: 0;
  }}
  .cert-header {{
    text-align: center;
    margin-bottom: 25px;
    position: relative;
    z-index: 1;
  }}
  .republic {{
    font-size: 14px;
    color: #475569;
    font-weight: 700;
  }}
  .platform-title {{
    font-size: 18px;
    color: #0f52ba;
    font-weight: 900;
    margin-top: 4px;
  }}
  .main-heading {{
    font-family: 'Amiri', serif;
    font-size: 38px;
    color: #0f2942;
    margin: 15px 0 10px;
    font-weight: 700;
    text-shadow: 1px 1px 0 rgba(212,175,55,0.4);
  }}
  .cert-body {{
    text-align: center;
    position: relative;
    z-index: 1;
    margin: 20px 0;
  }}
  .certify-text {{
    font-size: 16px;
    color: #64748b;
  }}
  .student-name {{
    font-family: 'Amiri', serif;
    font-size: 36px;
    font-weight: 700;
    color: #0f52ba;
    margin: 15px 0;
    padding-bottom: 8px;
    border-bottom: 2px dashed #cbd5e1;
    display: inline-block;
    min-width: 350px;
  }}
  .course-text {{
    font-size: 17px;
    color: #334155;
    line-height: 1.8;
  }}
  .course-title {{
    font-size: 22px;
    font-weight: 900;
    color: #0f2942;
    margin: 6px 0;
  }}
  .cert-footer {{
    margin-top: 40px;
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    position: relative;
    z-index: 1;
    padding-top: 20px;
    border-top: 1px solid #e2e8f0;
  }}
  .footer-col {{
    text-align: center;
  }}
  .qr-box img {{
    width: 100px;
    height: 100px;
    border: 2px solid #e2e8f0;
    border-radius: 8px;
    padding: 4px;
    background: #fff;
  }}
  .verify-code {{
    font-size: 12px;
    font-weight: bold;
    color: #0f52ba;
    margin-top: 4px;
    letter-spacing: 1px;
  }}
  .stamp-badge {{
    width: 90px;
    height: 90px;
    border-radius: 50%;
    border: 3px dashed #d4af37;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    color: #d4af37;
    font-weight: 900;
    font-size: 11px;
    margin: 0 auto 8px;
    background: rgba(212,175,55,0.06);
  }}
  .signature-title {{
    font-size: 13px;
    font-weight: bold;
    color: #475569;
  }}
  .signature-name {{
    font-size: 15px;
    font-weight: 900;
    color: #0f2942;
    margin-top: 2px;
  }}
  @media print {{
    body {{ background: #fff; padding: 0; }}
    .actions-bar {{ display: none !important; }}
    .cert-container {{ border-width: 10px; outline-width: 3px; box-shadow: none; max-width: 100%; }}
    @page {{ size: landscape; margin: 10mm; }}
  }}
</style>
</head>
<body>
  <div class="actions-bar">
    <button class="btn-print" onclick="window.print()">
      🖨️ طباعة الشهادة / حفظ كملف PDF
    </button>
    <div style="color: #94a3b8; font-size: 13px;">
      كود التوثيق: <b style="color: #38bdf8;">{cert.verification_code}</b>
    </div>
  </div>

  <div class="cert-container">
    <div class="watermark">KHATWA</div>

    <div class="cert-header">
      <div class="republic">الجمهورية اليمنية — وزارة التعليم الفني والتدريب المهني</div>
      <div class="platform-title">منصة خُطوة المركزية لتأهيل وتدريب الكوادر</div>
      <h1 class="main-heading">شهادة إتمام واجتياز دورة تدريبية</h1>
    </div>

    <div class="cert-body">
      <div class="certify-text">تشهد إدارة <b style="color: #0f2942;">{institute_name}</b> المعتمدة بأن المتدرب:</div>
      <div class="student-name">{cert.student_name_ar}</div>
      <div class="course-text">
        قد اجتاز بنجاح كافة متطلبات وساعات الدورة التدريبية المقررة في مجال:
        <div class="course-title">« {course_title} »</div>
        بتقدير ممتاز واستيفاء كامل للمشروعات العملية، وبناءً عليه مُنح هذه الشهادة المعتمدة توثيقاً لإنجازه.
      </div>
    </div>

    <div class="cert-footer">
      <div class="footer-col">
        <div class="stamp-badge">
          <span>ختم رسمي</span>
          <span style="font-size: 9px; margin-top: 2px;">★ معتمد ★</span>
        </div>
        <div class="signature-title">إدارة المعهد</div>
        <div class="signature-name">{institute_name}</div>
      </div>

      <div class="footer-col qr-box">
        <img src="{qr_img_url}" alt="QR Verification">
        <div class="verify-code">{cert.verification_code}</div>
        <div style="font-size: 10px; color: #64748b;">مسح الرمز للتحقق الفوري</div>
      </div>

      <div class="footer-col">
        <div style="height: 60px; display: flex; align-items: center; justify-content: center;">
          <span style="font-family: 'Amiri', serif; font-size: 24px; color: #0f52ba; font-weight: bold;">خُطـوة</span>
        </div>
        <div class="signature-title">تاريخ الإصدار</div>
        <div class="signature-name">{issued_date} م</div>
      </div>
    </div>
  </div>
</body>
</html>"""

@router.post("/{request_id}/upload-pdf")
async def upload_certificate_pdf(
    request_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    Uploads the issued Certificate PDF or document file and marks it as ready.
    Stores base64 in PostgreSQL for zero-loss persistence across restarts.
    """
    if not is_valid_uuid(request_id):
        raise HTTPException(status_code=400, detail="معرف الطلب غير صحيح!")

    cert_req = db.query(CertificateRequest).filter(
        CertificateRequest.id == uuid.UUID(request_id)
    ).first()

    if not cert_req:
        raise HTTPException(status_code=404, detail="طلب الشهادة غير موجود!")

    # Store base64 in database for permanent persistence across container restarts
    import base64
    try:
        file.file.seek(0)
        content_bytes = file.file.read()
        cert_req.pdf_base64 = base64.b64encode(content_bytes).decode("utf-8")
    except Exception as b64_err:
        print(f"pdf_base64 encoding note: {b64_err}")

    # Try Cloudinary upload for PDF/document
    pdf_url = None
    try:
        cloudinary_url = upload_image_to_cloudinary(file.file, folder="issued_certificates", resource_type="auto")
        if cloudinary_url:
            pdf_url = cloudinary_url
    except Exception as cl_err:
        print(f"Cloudinary PDF upload bypass to local fallback: {cl_err}")

    if not pdf_url:
        file.file.seek(0)
        upload_dir = "app/static/issued_certificates"
        os.makedirs(upload_dir, exist_ok=True)
        ext = file.filename.split(".")[-1] if "." in file.filename else "pdf"
        filename = f"cert_{cert_req.verification_code}_{uuid.uuid4().hex[:6]}.{ext}"
        file_path = os.path.join(upload_dir, filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        pdf_url = f"/static/issued_certificates/{filename}"

    cert_req.certificate_pdf_url = pdf_url
    cert_req.status = "ready"
    cert_req.issued_at = datetime.utcnow()
    db.commit()
    db.refresh(cert_req)

    # Notify student
    student = db.query(Student).filter(Student.id == cert_req.student_id).first()
    course = db.query(Course).filter(Course.id == cert_req.course_id).first()
    if student and student.fcm_token:
        try:
            send_push_notification(
                student.fcm_token,
                "شهادتك أصبحت جاهزة للتحميل! 🎓",
                f"تهانينا {cert_req.student_name_ar}! تم إصدار شهادتك في دورة '{course.title if course else ''}' ويمكنك تحميلها الآن من التطبيق."
            )
        except Exception as fcm_err:
            print(f"FCM notification error: {fcm_err}")

    return {
        "status": "success",
        "message": "تم رفع الشهادة بنجاح وتحديث حالتها إلى جاهزة للاستلام/التحميل.",
        "certificate_pdf_url": format_file_url(pdf_url),
    }


@router.get("/verify/{verification_code}")
def verify_certificate_authenticity(verification_code: str, db: Session = Depends(get_db)):
    """
    Public QR verification endpoint for employers, universities, and students.
    Returns official certificate verification data.
    """
    cert = db.query(CertificateRequest).filter(
        CertificateRequest.verification_code == verification_code.strip()
    ).first()

    if not cert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="كود التحقق غير صحيح أو غير مسجل في منظومة خُطوة المعتمدة!"
        )

    course = db.query(Course).filter(Course.id == cert.course_id).first()
    institute = db.query(Institute).filter(Institute.id == cert.institute_id).first()

    return {
        "status": "verified",
        "is_valid": cert.status in ["ready", "completed"],
        "verification_code": cert.verification_code,
        "student_name_ar": cert.student_name_ar,
        "student_name_en": cert.student_name_en,
        "course_title": course.title if course else "دورة معتمدة",
        "institute_name": institute.name if institute else "معهد معتمد",
        "certificate_type": cert.certificate_type,
        "issued_at": cert.issued_at.isoformat() if cert.issued_at else None,
        "certificate_pdf_url": format_file_url(cert.certificate_pdf_url),
        "platform": "Khatwa Platform - منصة خُطوة المعتمدة",
    }


@router.get("/{request_id}/download")
@router.get("/{request_id}/pdf")
def download_certificate(request_id: str, db: Session = Depends(get_db)):
    from fastapi.responses import HTMLResponse, Response, FileResponse
    import base64

    cert = None
    if is_valid_uuid(request_id):
        cert = db.query(CertificateRequest).filter(CertificateRequest.id == uuid.UUID(request_id)).first()
    if not cert:
        cert = db.query(CertificateRequest).filter(CertificateRequest.verification_code == request_id).first()

    if not cert:
        raise HTTPException(status_code=404, detail="طلب الشهادة غير موجود!")

    # Check if local PDF exists on disk
    if cert.certificate_pdf_url and "static" in cert.certificate_pdf_url:
        clean_rel = cert.certificate_pdf_url.split("static/")[-1]
        local_path = os.path.join("app", "static", clean_rel)
        if os.path.exists(local_path):
            return FileResponse(local_path, media_type="application/pdf")

    # If base64 exists in PostgreSQL
    if getattr(cert, "pdf_base64", None) and cert.pdf_base64:
        pdf_bytes = base64.b64decode(cert.pdf_base64)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f"inline; filename=Certificate_{cert.verification_code}.pdf"}
        )

    # Official Certificate HTML fallback
    course = db.query(Course).filter(Course.id == cert.course_id).first()
    inst = db.query(Institute).filter(Institute.id == cert.institute_id).first()
    html = generate_official_certificate_html(
        cert,
        course.title if course else "دورة تدريبية معتمدة",
        inst.name if inst else "المعهد المعتمد"
    )
    return HTMLResponse(content=html)
