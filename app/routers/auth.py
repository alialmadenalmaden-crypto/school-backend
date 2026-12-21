import json
import secrets
import hashlib
import uuid
from datetime import datetime
from fastapi import BackgroundTasks, APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from app.db.session import get_db
from app.models.tables import Student, Institute, InstituteAdmin, SuperAdmin, User, Role, UserRole, UserDevice
from pydantic import BaseModel, EmailStr, validator
from typing import Optional
from app.core.security import verify_password, create_access_token, get_password_hash
from app.core.email_helper import generate_and_save_otp, verify_saved_otp, send_otp_email

router = APIRouter()

class StudentRegister(BaseModel):
    full_name: str
    email: EmailStr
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

class DeviceRegisterRequest(BaseModel):
    device_id: str
    device_name: Optional[str] = None
    device_model: Optional[str] = None
    email: Optional[str] = None
    student_id: Optional[str] = None
    phone: Optional[str] = None

class DeviceCheckRequest(BaseModel):
    device_id: str

class InstantLoginRequest(BaseModel):
    device_id: str
    instant_token: Optional[str] = None
    account_id: Optional[str] = None
    student_email: Optional[str] = None
    user_id: Optional[str] = None

class DeviceForgetRequest(BaseModel):
    device_id: str
    account_id: Optional[str] = None
    student_email: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str
    role: Optional[str] = "student"

class InstituteLogin(BaseModel):
    slug: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    password: str

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_student(student: StudentRegister, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    # Clean phone number formats
    clean_phone = student.phone.strip()
    if not clean_phone.startswith("+"):
        if clean_phone.startswith("7") or clean_phone.startswith("0"):
            clean_phone = "+967" + clean_phone.lstrip("0")
        else:
            clean_phone = "+967" + clean_phone

    # Check if email already exists
    email_taken_student = db.query(Student).filter(Student.email == student.email).first()
    email_taken_user = db.query(User).filter(User.email == student.email).first()
    if email_taken_student or email_taken_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="هذا البريد الإلكتروني مسجل بالفعل لمستخدم آخر!"
        )
        
    # Check if phone already exists
    phone_taken_user = db.query(User).filter(User.phone == clean_phone).first()
    if phone_taken_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رقم الهاتف هذا مسجل بالفعل لمستخدم آخر!"
        )
        
    # 1. Create new student in legacy Student table (for backward compatibility)
    new_student = Student(
        full_name=student.full_name,
        email=student.email,
        phone=student.phone,
        is_email_verified=False
    )
    
    # 2. Create new user in the unified User table
    name_parts = student.full_name.strip().split()
    first_name = name_parts[0] if name_parts else student.full_name
    last_name = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
    
    new_user = User(
        first_name=first_name,
        last_name=last_name,
        email=student.email,
        phone=clean_phone,
        password_hash=get_password_hash("student123"), # Default password fallback
        status="pending_verification"
    )
    
    try:
        db.add(new_student)
        db.add(new_user)
        db.flush() # Populate IDs
        
        # 3. Assign Student role
        student_role = db.query(Role).filter(Role.code == "student").first()
        if student_role:
            ur = UserRole(user_id=new_user.id, role_id=student_role.id)
            db.add(ur)
            
        db.commit()
        db.refresh(new_student)
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حفظ البيانات في قاعدة البيانات: {str(e)}"
        )
        
    # Generate OTP and send email asynchronously in background
    code = generate_and_save_otp(student.email)
    background_tasks.add_task(send_otp_email, student.email, code)
    
    return {
        "status": "success",
        "message": "تم إنشاء الحساب بنجاح. أرسلنا رمز التحقق إلى بريدك الإلكتروني!",
        "student": {
            "id": str(new_student.id),
            "full_name": new_student.full_name,
            "email": new_student.email,
            "phone": new_student.phone
        }
    }

@router.post("/login")
@router.post("/login/")
def login_user(credentials: UserLogin, db: Session = Depends(get_db)):
    if credentials.role == "super_admin":
        # First check the new User table with super_admin role
        user = db.query(User).filter(User.email == credentials.email).first()
        if user:
            # Verify role is super_admin
            role_assigned = db.query(UserRole).join(Role).filter(
                UserRole.user_id == user.id,
                Role.code.in_(["super_admin", "platform_admin"])
            ).first()
            
            if role_assigned and verify_password(credentials.password, user.password_hash):
                token = create_access_token(data={"sub": str(user.id), "role": "super_admin"})
                return {
                    "token": token,
                    "access_token": token,
                    "token_type": "bearer",
                    "name": f"{user.first_name} {user.last_name or ''}".strip(),
                    "email": user.email
                }
        
        # SuperAdmin login
        admin = db.query(SuperAdmin).filter(SuperAdmin.email == credentials.email).first()
        if not admin or not verify_password(credentials.password, admin.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="البريد الإلكتروني أو كلمة المرور للمشرف غير صحيحة!"
            )
        
        if hasattr(admin, "is_active") and not admin.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="تم تعطيل حساب هذا المشرف! يرجى مراجعة مدير النظام العام."
            )
        
        admin_role = getattr(admin, "role", "super_admin") or "super_admin"
        token = create_access_token(data={"sub": str(admin.id), "role": admin_role})
        return {
            "token": token,
            "access_token": token,
            "token_type": "bearer",
            "name": admin.name,
            "email": admin.email,
            "role": admin_role
        }
        
    # Student login
    user = db.query(User).filter(User.email == credentials.email).first()
    if user:
        if user.status == "blocked" or user.status == "suspended":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="تم تجميد حسابك! يرجى التواصل مع إدارة المنصة."
            )
            
        token = create_access_token(data={"sub": str(user.id), "role": "student"})
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "name": f"{user.first_name} {user.last_name or ''}".strip()
            }
        }

    # Legacy student login fallback
    student = db.query(Student).filter(Student.email == credentials.email).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="البريد الإلكتروني أو كلمة المرور غير صحيحة!"
        )
        
    if not student.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="تم تجميد حسابك! يرجى التواصل مع إدارة المنصة."
        )
        
    token = create_access_token(data={"sub": str(student.id), "role": "student"})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": str(student.id),
            "email": student.email,
            "name": student.full_name
        }
    }

@router.post("/verify-email")
def verify_email(email: str, code: str, device_id: Optional[str] = None, device_name: Optional[str] = None, db: Session = Depends(get_db)):
    if not verify_saved_otp(email, code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="رمز التحقق غير صحيح أو منتهي الصلاحية!"
        )
        
    # Verify legacy Student
    student = db.query(Student).filter(Student.email == email).first()
    if student:
        student.is_email_verified = True
        
    # Verify new User
    user = db.query(User).filter(User.email == email).first()
    if user:
        user.status = "active"
        if not user.phone_verified_at:
            user.phone_verified_at = datetime.utcnow()
        user.email_verified_at = datetime.utcnow()
        
    db.commit()
    
    # Generate a real JWT token for the student
    student_id = student.id if student else (user.id if user else None)
    token = create_access_token(data={"sub": str(student_id), "role": "student"})
    
    # Auto-register device if device_id is provided
    instant_token = None
    if device_id and device_id.strip():
        try:
            instant_token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(instant_token.encode()).hexdigest()
            clean_dev_id = device_id.strip()
            display_name = student.full_name if student else (f"{user.first_name} {user.last_name or ''}".strip() if user else "")
            
            existing_dev = db.query(UserDevice).filter(UserDevice.device_id == clean_dev_id).first()
            if existing_dev:
                existing_dev.user_id = user.id if user else None
                existing_dev.student_id = student.id if student else None
                existing_dev.device_name = device_name or existing_dev.device_name
                existing_dev.instant_token_hash = token_hash
                existing_dev.student_name = display_name
                existing_dev.student_email = email
                existing_dev.is_active = True
                existing_dev.last_used_at = datetime.utcnow()
            else:
                new_dev = UserDevice(
                    id=uuid.uuid4(),
                    user_id=user.id if user else None,
                    student_id=student.id if student else None,
                    device_id=clean_dev_id,
                    device_name=device_name,
                    instant_token_hash=token_hash,
                    student_name=display_name,
                    student_email=email,
                    is_active=True,
                    last_used_at=datetime.utcnow()
                )
                db.add(new_dev)
            db.commit()
        except Exception as dev_err:
            print(f"Auto device register note: {dev_err}")

    res = {
        "status": "success",
        "message": "تم تفعيل الحساب بنجاح!",
        "access_token": token,
        "token_type": "bearer",
        "student": {
            "id": str(student_id),
            "full_name": student.full_name if student else f"{user.first_name} {user.last_name or ''}".strip(),
            "email": email,
            "phone": student.phone if student else (user.phone if user else "")
        }
    }
    if instant_token:
        res["instant_token"] = instant_token
        res["device_id"] = device_id.strip()
    return res

@router.post("/resend-code")
def resend_code(email: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.email == email).first()
    user = db.query(User).filter(User.email == email).first()
    
    if not student and not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الحساب غير موجود!"
        )
        
    code = generate_and_save_otp(email)
    background_tasks.add_task(send_otp_email, email, code)
    return {
        "status": "success",
        "message": "تم إعادة إرسال رمز التحقق بنجاح!"
    }

@router.post("/delete-student-by-email")
def delete_student_by_email(email: str, db: Session = Depends(get_db)):
    from app.models.tables import Student, User
    deleted_s = False
    deleted_u = False
    student = db.query(Student).filter(Student.email == email).first()
    if student:
        db.delete(student)
        deleted_s = True
    user = db.query(User).filter(User.email == email).first()
    if user:
        db.delete(user)
        deleted_u = True
    db.commit()
    return {
        "status": "success", 
        "message": f"Successfully cleared {email}", 
        "deleted_from_students": deleted_s,
        "deleted_from_users": deleted_u
    }


@router.post("/institute/login")
@router.post("/institute/login/")
def login_institute(credentials: InstituteLogin, db: Session = Depends(get_db)):
    admin = None
    inst = None

    # 1. Check if login is via Email (Official method)
    if credentials.email and credentials.email.strip():
        clean_email = credentials.email.strip().lower()
        admin = db.query(InstituteAdmin).filter(
            func.lower(InstituteAdmin.email) == clean_email
        ).first()

        if not admin:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="البريد الإلكتروني المدخل غير مسجل لأي معهد!"
            )
        inst = db.query(Institute).filter(Institute.id == admin.institute_id).first()
        if not inst:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="المعهد التابع لهذا الحساب غير موجود بالنظام!"
            )
    else:
        # Fallback: Verify institute by slug or phone
        if credentials.slug:
            inst = db.query(Institute).filter(Institute.slug == credentials.slug).first()
        elif credentials.phone:
            inst = db.query(Institute).filter(Institute.manager_phone == credentials.phone).first()

        if not inst:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="المعهد غير موجود بالنظام!"
            )

        if credentials.phone:
            admin = db.query(InstituteAdmin).filter(
                InstituteAdmin.institute_id == inst.id,
                InstituteAdmin.phone == credentials.phone
            ).first()

        if not admin and inst.manager_phone == credentials.phone:
            admin = db.query(InstituteAdmin).filter(InstituteAdmin.institute_id == inst.id).first()

        if not admin:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="بيانات الدخول المدخلة غير مسجلة لهذا المعهد!"
            )

    # Fetch coordinates of the main branch
    from app.models.tables import InstituteBranch
    main_branch = db.query(InstituteBranch).filter(
        InstituteBranch.institute_id == inst.id,
        InstituteBranch.is_main_branch == True
    ).first()
        
    # 3. Verify password
    if not verify_password(credentials.password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="كلمة المرور المدخلة غير صحيحة!"
        )
        
    if not inst.is_active or not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="هذا الحساب موقوف حالياً!"
        )
        
    # Return user details, role, and permissions
    token = create_access_token(data={
        "sub": str(admin.id), 
        "role": getattr(admin, 'role', 'admin') or 'admin', 
        "institute_id": str(inst.id),
        "branch_id": str(admin.branch_id) if getattr(admin, 'branch_id', None) else None
    })
    wallets_data = {}
    if inst.description_en:
        try:
            wallets_data = json.loads(inst.description_en)
        except Exception:
            pass

    return {
        "status": "success",
        "access_token": token,
        "token_type": "bearer",
        "admin": {
            "id": str(admin.id),
            "name": admin.name,
            "email": admin.email,
            "role": getattr(admin, 'role', 'admin') or 'admin',
            "permissions": getattr(admin, 'permissions', 'all') or 'all',
            "branch_id": str(admin.branch_id) if getattr(admin, 'branch_id', None) else None,
            "branch_name": admin.branch.name_ar if getattr(admin, 'branch', None) and admin.branch else None
        },
        "institute": {
            "id": str(inst.id),
            "name": inst.name,
            "slug": inst.slug,
            "logo_url": inst.logo_url or f"https://api.dicebear.com/7.x/initials/png?seed={inst.slug}",
            "category": inst.category or "",
            "location": inst.location or "",
            "jeep_number": inst.jeep_number or "",
            "wallets": wallets_data,
            "about_us": getattr(inst, 'about_us', '') or '',
            "features": getattr(inst, 'features', '') or '',
            "accreditations": getattr(inst, 'accreditations', '') or '',
            "graduated_batches": getattr(inst, 'graduated_batches', 0) or 0,
            "total_graduates": getattr(inst, 'total_graduates', 0) or 0,
            "latitude": float(main_branch.latitude) if main_branch and main_branch.latitude is not None else None,
            "longitude": float(main_branch.longitude) if main_branch and main_branch.longitude is not None else None
        }
    }

class ChangePasswordRequest(BaseModel):
    email: str
    old_password: str
    new_password: str

@router.post("/change-password")
@router.post("/change-password/")
def change_password(data: ChangePasswordRequest, db: Session = Depends(get_db)):
    """Change password for Super Admin, Institute Admin, or User in PostgreSQL"""
    clean_email = data.email.strip().lower()

    # 1. Check SuperAdmin table
    admin = db.query(SuperAdmin).filter(func.lower(SuperAdmin.email) == clean_email).first()
    if admin:
        if not verify_password(data.old_password, admin.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="كلمة المرور القديمة غير صحيحة!"
            )
        admin.password_hash = get_password_hash(data.new_password)
        db.commit()
        return {"status": "success", "message": "تم تحديث كلمة مرور المشرف بنجاح!"}

    # 2. Check InstituteAdmin table
    inst_admin = db.query(InstituteAdmin).filter(func.lower(InstituteAdmin.email) == clean_email).first()
    if inst_admin:
        if not verify_password(data.old_password, inst_admin.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="كلمة المرور القديمة غير صحيحة!"
            )
        inst_admin.password_hash = get_password_hash(data.new_password)
        db.commit()
        return {"status": "success", "message": "تم تحديث كلمة المرور لمدير المعهد بنجاح!"}

    # 3. Check Users table
    user = db.query(User).filter(func.lower(User.email) == clean_email).first()
    if user:
        if not verify_password(data.old_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="كلمة المرور القديمة غير صحيحة!"
            )
        user.password_hash = get_password_hash(data.new_password)
        db.commit()
        return {"status": "success", "message": "تم تحديث كلمة المرور بنجاح!"}

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="الحساب غير موجود في قاعدة البيانات!"
    )


def _mask_email(email: str) -> str:
    if not email or "@" not in email:
        return email or ""
    parts = email.split("@")
    name = parts[0]
    domain = parts[1]
    if len(name) <= 2:
        masked_name = name[0] + "*"
    else:
        masked_name = name[:2] + "***" + name[-1]
    return f"{masked_name}@{domain}"


# ==============================================================================
# INSTANT ONE-TAP LOGIN & SAVED DEVICE ENDPOINTS
# ==============================================================================

@router.post("/device/register")
@router.post("/device/register/")
def register_user_device(req: DeviceRegisterRequest, db: Session = Depends(get_db)):
    """
    Registers or updates a device for instant one-tap login.
    Generates a secure instant_token and saves its SHA-256 hash.
    """
    if not req.device_id or not req.device_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="معرف الجهاز مطلوب!"
        )

    clean_device_id = req.device_id.strip()

    # 1. Locate student/user
    user = None
    student = None
    if req.email:
        clean_email = req.email.strip().lower()
        user = db.query(User).filter(func.lower(User.email) == clean_email).first()
        student = db.query(Student).filter(func.lower(Student.email) == clean_email).first()
    elif req.student_id:
        try:
            uid = uuid.UUID(req.student_id)
            user = db.query(User).filter(User.id == uid).first()
            student = db.query(Student).filter(Student.id == uid).first()
        except Exception:
            pass

    if not user and not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="لم يتم العثور على حساب الطالب المراد ربط الجهاز به!"
        )

    # Determine display info
    display_name = ""
    display_email = ""
    display_phone = req.phone or ""
    if student:
        display_name = student.full_name
        display_email = student.email
        if not display_phone and student.phone:
            display_phone = student.phone
        elif display_phone and not student.phone:
            student.phone = display_phone
    elif user:
        display_name = f"{user.first_name} {user.last_name or ''}".strip()
        display_email = user.email
        u_phone = getattr(user, 'phone', None)
        if not display_phone and u_phone:
            display_phone = u_phone
        elif display_phone and not u_phone:
            user.phone = display_phone

    # Generate secure random instant token
    instant_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(instant_token.encode()).hexdigest()

    # Find if this specific user is already linked to this device
    target_user_id = user.id if user else None
    target_student_id = student.id if student else None
    clean_email = display_email.strip().lower()

    existing_dev = db.query(UserDevice).filter(
        UserDevice.device_id == clean_device_id,
        or_(
            UserDevice.user_id == target_user_id,
            UserDevice.student_id == target_student_id,
            func.lower(UserDevice.student_email) == clean_email
        )
    ).first()

    if existing_dev:
        existing_dev.user_id = user.id if user else None
        existing_dev.student_id = student.id if student else None
        existing_dev.device_name = req.device_name or existing_dev.device_name
        existing_dev.device_model = req.device_model or existing_dev.device_model
        existing_dev.instant_token_hash = token_hash
        existing_dev.student_name = display_name
        existing_dev.student_email = display_email
        existing_dev.is_active = True
        existing_dev.last_used_at = datetime.utcnow()
    else:
        new_dev = UserDevice(
            id=uuid.uuid4(),
            user_id=user.id if user else None,
            student_id=student.id if student else None,
            device_id=clean_device_id,
            device_name=req.device_name,
            device_model=req.device_model,
            instant_token_hash=token_hash,
            student_name=display_name,
            student_email=display_email,
            is_active=True,
            last_used_at=datetime.utcnow()
        )
        db.add(new_dev)

    db.commit()

    return {
        "status": "success",
        "message": "تم حفظ الجهاز لتسجيل الدخول السريع بنجاح!",
        "device_id": clean_device_id,
        "instant_token": instant_token,
        "student_name": display_name,
        "phone": display_phone
    }


@router.post("/device/check")
@router.post("/device/check/")
def check_saved_device(req: DeviceCheckRequest, db: Session = Depends(get_db)):
    """
    Checks if this device has saved active student accounts (supports multi-accounts).
    Returns list of saved accounts and preview data for the UI badge/button.
    """
    if not req.device_id or not req.device_id.strip():
        return {"has_saved_account": False, "count": 0, "accounts": []}

    clean_device_id = req.device_id.strip()
    devs = db.query(UserDevice).filter(
        UserDevice.device_id == clean_device_id,
        UserDevice.is_active == True
    ).order_by(UserDevice.last_used_at.desc()).all()

    if not devs:
        return {"has_saved_account": False, "count": 0, "accounts": []}

    accounts = []
    seen_emails = set()
    for dev in devs:
        email = (dev.student_email or "").strip().lower()
        if email and email in seen_emails:
            continue
        if email:
            seen_emails.add(email)

        # Verify student / user still exists and is not blocked
        is_valid = True
        user = None
        student = None
        if dev.user_id:
            user = db.query(User).filter(User.id == dev.user_id).first()
            if not user or user.status in ["blocked", "suspended"]:
                is_valid = False
        elif dev.student_id:
            student = db.query(Student).filter(Student.id == dev.student_id).first()
            if not student or not student.is_active:
                is_valid = False

        if is_valid:
            if not student and dev.student_email:
                student = db.query(Student).filter(func.lower(Student.email) == dev.student_email.strip().lower()).first()
            if not user and dev.student_email:
                user = db.query(User).filter(func.lower(User.email) == dev.student_email.strip().lower()).first()

            name = dev.student_name or (student.full_name if student else (f"{user.first_name} {user.last_name or ''}".strip() if user else "طالب خُطوة"))
            masked_email = _mask_email(dev.student_email or (student.email if student else (user.email if user else "")))
            phone = (student.phone if student else (getattr(user, 'phone', '') or '')) or ""

            accounts.append({
                "account_id": str(dev.id),
                "user_id": str(dev.user_id) if dev.user_id else (str(user.id) if user else None),
                "student_id": str(dev.student_id or dev.user_id or (student.id if student else (user.id if user else ""))),
                "student_name": name,
                "student_email": dev.student_email or (student.email if student else (user.email if user else "")),
                "student_email_masked": masked_email,
                "phone": phone,
                "device_name": dev.device_name or "",
                "last_used_at": dev.last_used_at.isoformat() if dev.last_used_at else None
            })

    if not accounts:
        return {"has_saved_account": False, "count": 0, "accounts": []}

    primary = accounts[0]
    return {
        "has_saved_account": True,
        "count": len(accounts),
        "accounts": accounts,
        "student_name": primary["student_name"],
        "student_email_masked": primary["student_email_masked"],
        "student_id": primary["student_id"],
        "phone": primary.get("phone", ""),
        "device_name": primary["device_name"]
    }


@router.post("/device/instant-login")
@router.post("/device/instant-login/")
def instant_one_tap_login(req: InstantLoginRequest, db: Session = Depends(get_db)):
    """
    Instant One-Tap Login (supports selecting a specific account when multiple exist):
    Verifies device and issues a fresh JWT access token immediately.
    No email typing, no password, no OTP verification code required.
    """
    if not req.device_id or not req.device_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="معرف الجهاز مطلوب!"
        )

    clean_device_id = req.device_id.strip()
    query = db.query(UserDevice).filter(
        UserDevice.device_id == clean_device_id,
        UserDevice.is_active == True
    )

    if req.account_id:
        try:
            acc_uuid = uuid.UUID(req.account_id)
            dev = query.filter(UserDevice.id == acc_uuid).first()
            if not dev:
                dev = db.query(UserDevice).filter(UserDevice.id == acc_uuid, UserDevice.is_active == True).first()
        except Exception:
            dev = query.filter(UserDevice.id == req.account_id).first()
            if not dev:
                dev = db.query(UserDevice).filter(UserDevice.id == req.account_id, UserDevice.is_active == True).first()
    elif req.student_email:
        dev = query.filter(func.lower(UserDevice.student_email) == req.student_email.strip().lower()).first()
        if not dev:
            dev = db.query(UserDevice).filter(
                func.lower(UserDevice.student_email) == req.student_email.strip().lower(),
                UserDevice.is_active == True
            ).first()
    elif req.user_id:
        try:
            u_uuid = uuid.UUID(req.user_id)
            dev = query.filter(or_(UserDevice.user_id == u_uuid, UserDevice.student_id == u_uuid)).first()
        except Exception:
            dev = query.filter(or_(UserDevice.user_id == req.user_id, UserDevice.student_id == req.user_id)).first()
    else:
        dev = query.order_by(UserDevice.last_used_at.desc()).first()

    # Fallback: if dev not found by device query, but student_email was provided and student exists in system
    if not dev and req.student_email and req.student_email.strip():
        s_email = req.student_email.strip().lower()
        existing_stud = db.query(Student).filter(func.lower(Student.email) == s_email).first()
        existing_user = db.query(User).filter(func.lower(User.email) == s_email).first()
        if existing_stud or existing_user:
            new_dev_id = uuid.uuid4()
            dev = UserDevice(
                id=new_dev_id,
                user_id=existing_user.id if existing_user else None,
                student_id=existing_stud.id if existing_stud else None,
                device_id=clean_device_id,
                student_name=existing_stud.full_name if existing_stud else f"{existing_user.first_name} {existing_user.last_name or ''}".strip(),
                student_email=existing_stud.email if existing_stud else existing_user.email,
                is_active=True,
                last_used_at=datetime.utcnow()
            )
            db.add(dev)
            db.commit()
            db.refresh(dev)

    if not dev:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="لم يتم العثور على حساب محفوظ لهذا الجهاز! يرجى إنشاء حساب أو تسجيل الدخول."
        )

    # If client passed an instant_token, verify hash if present
    if req.instant_token and req.instant_token.strip() and dev.instant_token_hash:
        provided_hash = hashlib.sha256(req.instant_token.strip().encode()).hexdigest()
        if provided_hash != dev.instant_token_hash:
            # Multi-account device tolerance: Verify if this token belongs to ANY active device registration for this clean_device_id
            device_token_match = db.query(UserDevice).filter(
                UserDevice.device_id == clean_device_id,
                UserDevice.is_active == True,
                UserDevice.instant_token_hash == provided_hash
            ).first()
            if not device_token_match:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="انتهت صلاحية مفتاح الدخول السريع لهذا الجهاز! يرجى تسجيل الدخول مجدداً."
                )

    # Locate user or student
    user = None
    student = None
    if dev.user_id:
        user = db.query(User).filter(User.id == dev.user_id).first()
    if dev.student_id:
        student = db.query(Student).filter(Student.id == dev.student_id).first()
    if not user and not student and dev.student_email:
        user = db.query(User).filter(func.lower(User.email) == dev.student_email.strip().lower()).first()
        student = db.query(Student).filter(func.lower(Student.email) == dev.student_email.strip().lower()).first()

    if not user and not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="حساب الطالب المرتبط بهذا الجهاز غير موجود أو تم حذفه!"
        )

    if user and user.status in ["blocked", "suspended"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="تم تجميد حسابك! يرجى مراجعة إدارة المنصة."
        )

    if student and not student.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="تم تجميد حسابك! يرجى مراجعة إدارة المنصة."
        )

    # Rotate instant token for maximum security
    new_instant_token = secrets.token_urlsafe(32)
    dev.instant_token_hash = hashlib.sha256(new_instant_token.encode()).hexdigest()
    dev.last_used_at = datetime.utcnow()
    db.commit()

    student_id = student.id if student else user.id
    full_name = student.full_name if student else f"{user.first_name} {user.last_name or ''}".strip()
    email = student.email if student else user.email
    phone = student.phone if student else (getattr(user, 'phone', '') or '')

    # Generate fresh JWT token
    token = create_access_token(data={"sub": str(student_id), "role": "student"})

    return {
        "status": "success",
        "message": f"مرحباً بك مجدداً يا {full_name}!",
        "access_token": token,
        "token_type": "bearer",
        "new_instant_token": new_instant_token,
        "student": {
            "id": str(student_id),
            "full_name": full_name,
            "email": email,
            "phone": phone
        }
    }


@router.post("/device/forget")
@router.post("/device/forget/")
def forget_saved_device(req: DeviceForgetRequest, db: Session = Depends(get_db)):
    """
    Removes a specific account (or all accounts) from this device.
    """
    clean_device_id = req.device_id.strip() if req.device_id else ""
    if clean_device_id:
        query = db.query(UserDevice).filter(UserDevice.device_id == clean_device_id)
        if req.account_id:
            try:
                acc_uuid = uuid.UUID(req.account_id)
                query = query.filter(UserDevice.id == acc_uuid)
            except Exception:
                query = query.filter(UserDevice.id == req.account_id)
        elif req.student_email:
            query = query.filter(func.lower(UserDevice.student_email) == req.student_email.strip().lower())
        
        devs = query.all()
        for d in devs:
            d.is_active = False
        db.commit()
    return {
        "status": "success",
        "message": "تمت إزالة الحساب المحفوظ من هذا الجهاز بنجاح."
    }

