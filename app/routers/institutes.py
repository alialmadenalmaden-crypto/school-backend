from fastapi import APIRouter, Depends, HTTPException, Request, status, UploadFile, File
from app.core.audit_helper import log_admin_action
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.tables import Institute, InstituteAdmin, InstituteBranch, Course
from pydantic import BaseModel
from typing import Optional, Dict
import json
import math
import os
import uuid
import shutil

INSTITUTE_UPLOAD_DIR = os.path.join("app", "static", "uploads", "institutes")
os.makedirs(INSTITUTE_UPLOAD_DIR, exist_ok=True)

def sanitize_logo_url(url: Optional[str], slug: str = "institute") -> str:
    if not url or not str(url).strip():
        return f"https://api.dicebear.com/7.x/initials/png?seed={slug}"
    url_str = str(url).strip()
    if "dicebear.com" in url_str and "/svg" in url_str:
        return url_str.replace("/svg", "/png")
    return url_str

router = APIRouter()

def calculate_haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    # Earth radius in kilometers
    R = 6371.0
    
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    
    a = math.sin(d_lat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    
    return R * c

@router.post("/upload-logo")
async def upload_institute_logo(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.core.media_helper import save_uploaded_image
    try:
        url = save_uploaded_image(
            file.file,
            db=db,
            subdir="institutes",
            prefix="institute",
            original_filename=file.filename,
            max_width=800,
            quality=85,
            cloudinary_folder="institutes",
        )
        return {"logo_url": url}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل رفع شعار المعهد: {str(e)}"
        )

class InstituteCreate(BaseModel):
    name: str
    slug: Optional[str] = None
    location: Optional[str] = None
    logo_url: Optional[str] = None
    manager_phone: Optional[str] = None
    jeep_number: Optional[str] = None
    category: Optional[str] = None
    admin_email: str
    admin_password: str

class ChangePasswordRequest(BaseModel):
    email: str
    old_password: str
    new_password: str

@router.get("/")
def get_institutes(
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    only_online: Optional[bool] = False,
    db: Session = Depends(get_db)
):
    # Fetch all institutes from PostgreSQL (so Super Admin can manage all of them)
    try:
        query = db.query(Institute)
        if only_online:
            query = query.filter(Institute.is_online_enabled == True)
        institutes = query.order_by(Institute.created_at.desc()).all()
    except Exception as e:
        print(f"Error querying institutes from database: {e}")
        try:
            db.rollback()
        except Exception:
            pass
        institutes = []
    
    # If no institutes exist in database, return empty list
    if not institutes:
        return []
        
    res_list = []
    for inst in institutes:
        min_dist = None
        # Check direct institute coordinates
        inst_lat = getattr(inst, 'latitude', None)
        inst_lng = getattr(inst, 'longitude', None)
        if lat is not None and lng is not None and inst_lat is not None and inst_lng is not None:
            try:
                min_dist = calculate_haversine_distance(float(lat), float(lng), float(inst_lat), float(inst_lng))
            except Exception:
                pass

        # Check any branch coordinates
        from app.models.tables import InstituteBranch
        branches = db.query(InstituteBranch).filter(InstituteBranch.institute_id == inst.id).all()
        for branch in branches:
            if lat is not None and lng is not None and branch.latitude is not None and branch.longitude is not None:
                dist = calculate_haversine_distance(
                    float(lat), float(lng), 
                    float(branch.latitude), float(branch.longitude)
                )
                if min_dist is None or dist < min_dist:
                    min_dist = dist
                    
        # Get coordinates of main branch or direct institute
        main_branch = db.query(InstituteBranch).filter(
            InstituteBranch.institute_id == inst.id,
            InstituteBranch.is_main_branch == True
        ).first()

        final_lat = float(inst_lat) if inst_lat is not None else (float(main_branch.latitude) if main_branch and main_branch.latitude is not None else None)
        final_lng = float(inst_lng) if inst_lng is not None else (float(main_branch.longitude) if main_branch and main_branch.longitude is not None else None)

        wallets_dict = {}
        if inst.description_en:
            try:
                parsed_w = json.loads(inst.description_en)
                if isinstance(parsed_w, dict):
                    wallets_dict = parsed_w.get("wallets", parsed_w)
            except Exception:
                pass

        res_list.append({
            "id": str(inst.id),
            "name": inst.name,
            "slug": inst.slug,
            "logo_url": sanitize_logo_url(inst.logo_url, inst.slug),
            "location": inst.location or "",
            "manager_phone": inst.manager_phone or "",
            "jeep_number": inst.jeep_number or "",
            "wallets": wallets_dict,
            "category": inst.category or "",
            "is_active": inst.is_active,
            "about_us": getattr(inst, 'about_us', '') or '',
            "features": getattr(inst, 'features', '') or '',
            "accreditations": getattr(inst, 'accreditations', '') or '',
            "distance_km": round(min_dist, 2) if min_dist is not None else None,
            "latitude": final_lat,
            "longitude": final_lng,
            "is_online_enabled": bool(getattr(inst, 'is_online_enabled', False)),
            "online_feature_status": getattr(inst, 'online_feature_status', 'not_requested') or 'not_requested'
        })
        
    if lat is not None and lng is not None:
        # Sort by distance_km (nulls last)
        res_list.sort(key=lambda x: x["distance_km"] if x["distance_km"] is not None else 999999)
        
    return res_list

@router.post("/")
@router.post("")
def create_institute(inst_data: InstituteCreate, request: Request, db: Session = Depends(get_db)):
    clean_email = inst_data.admin_email.strip().lower()
    clean_slug = (inst_data.slug or "").strip().lower()
    if not clean_slug:
        import uuid
        clean_slug = f"inst_{uuid.uuid4().hex[:8]}"

    # Check if slug already exists
    existing = db.query(Institute).filter(Institute.slug == clean_slug).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="المعرف اللفظي للمعهد (slug) مسجل بالفعل!"
        )
        
    # Check if admin email already exists (case-insensitive)
    from sqlalchemy import func
    existing_admin = db.query(InstituteAdmin).filter(func.lower(InstituteAdmin.email) == clean_email).first()
    if existing_admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="البريد الإلكتروني لمدير المعهد مسجل بالفعل لجهة أخرى!"
        )
        
    new_inst = Institute(
        name=inst_data.name.strip(),
        slug=clean_slug,
        location=inst_data.location,
        logo_url=sanitize_logo_url(inst_data.logo_url, clean_slug),
        manager_phone=inst_data.manager_phone,
        jeep_number=inst_data.jeep_number,
        category=inst_data.category,
        is_active=True
    )
    
    try:
        db.add(new_inst)
        db.flush()
        
        # Create default Admin login credentials for this institute
        from app.core.security import get_password_hash
        new_admin = InstituteAdmin(
            institute_id=new_inst.id,
            name=f"مدير {new_inst.name}",
            email=clean_email,
            password_hash=get_password_hash(inst_data.admin_password.strip()),
            phone=inst_data.manager_phone,
            role="admin",
            permissions="all",
            is_active=True
        )
        db.add(new_admin)
        db.commit()
        db.refresh(new_inst)
        log_admin_action(
            db, request,
            category="institutes",
            action_type="create",
            action_title=f"إضافة معهد جديد: {new_inst.name}",
            target_type="institute",
            target_id=str(new_inst.id),
            target_name=new_inst.name,
            details=f"الموقع: {new_inst.location or '-'} | المعرف: {new_inst.slug}",
            always_log=True,
        )
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حفظ بيانات المعهد أو حساب المدير: {str(e)}"
        )
        
    return {
        "id": str(new_inst.id),
        "name": new_inst.name,
        "slug": new_inst.slug,
        "logo_url": sanitize_logo_url(new_inst.logo_url, new_inst.slug),
        "location": new_inst.location,
        "manager_phone": new_inst.manager_phone or "",
        "jeep_number": new_inst.jeep_number or "",
        "category": new_inst.category or "",
        "is_active": new_inst.is_active
    }

@router.patch("/{inst_id}/toggle/")
def toggle_institute_active(inst_id: str, request: Request, db: Session = Depends(get_db)):
    inst = db.query(Institute).filter(Institute.id == inst_id).first()
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المعهد غير موجود!"
        )
        
    inst.is_active = not inst.is_active
    db.commit()
    log_admin_action(
        db, request,
        category="institutes",
        action_type="toggle",
        action_title=f"{'تفعيل' if inst.is_active else 'تعطيل/إيقاف'} حساب معهد: {inst.name}",
        target_type="institute",
        target_id=str(inst.id),
        target_name=inst.name,
        always_log=True,
    )
    
    return {
        "status": "success",
        "is_active": inst.is_active
    }

@router.delete("/{inst_id}/")
@router.delete("/{inst_id}")
def delete_institute(inst_id: str, request: Request, db: Session = Depends(get_db)):
    import uuid
    try:
        val = uuid.UUID(inst_id)
        inst = db.query(Institute).filter(Institute.id == val).first()
    except Exception:
        inst = db.query(Institute).filter(Institute.slug == inst_id).first()
        
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المعهد غير موجود!"
        )
    try:
        from app.models.tables import Booking, Course, InstituteAdmin, InstituteBranch
        db.query(Booking).filter(Booking.institute_id == inst.id).delete(synchronize_session=False)
        db.query(Course).filter(Course.institute_id == inst.id).delete(synchronize_session=False)
        db.query(InstituteAdmin).filter(InstituteAdmin.institute_id == inst.id).delete(synchronize_session=False)
        db.query(InstituteBranch).filter(InstituteBranch.institute_id == inst.id).delete(synchronize_session=False)
        inst_name = inst.name
        inst_uid = str(inst.id)
        db.delete(inst)
        db.commit()
        log_admin_action(
            db, request,
            category="institutes",
            action_type="delete",
            action_title=f"حذف معهد نهائياً: {inst_name}",
            target_type="institute",
            target_id=inst_uid,
            target_name=inst_name,
            always_log=True,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"فشل حذف المعهد: {str(e)}"
        )
    return {"status": "success", "message": "تم حذف المعهد بنجاح"}

# Accept requests
@router.post("/requests/{req_id}/accept/")
def accept_institute_request(req_id: str, inst_data: InstituteCreate, request: Request, db: Session = Depends(get_db)):
    return create_institute(inst_data, request=request, db=db)

# Reject requests
@router.post("/requests/{req_id}/reject/")
def reject_institute_request(req_id: str, request: Request, db: Session = Depends(get_db)):
    log_admin_action(
        db, request,
        category="institutes",
        action_type="reject",
        action_title=f"رفض طلب انضمام معهد رقم {req_id}",
        target_type="institute_request",
        target_id=req_id,
        always_log=True,
    )
    return {"status": "success", "message": f"Request {req_id} rejected successfully."}

class UpdateSettingsRequest(BaseModel):
    email: str
    graduated_batches: Optional[int] = None
    total_graduates: Optional[int] = None
    jeep_number: Optional[str] = None
    wallet_numbers: Optional[Dict[str, str]] = None
    logo_url: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    about_us: Optional[str] = None
    features: Optional[str] = None
    accreditations: Optional[str] = None
    phone: Optional[str] = None
    whatsapp: Optional[str] = None
    institute_email: Optional[str] = None
    social_media: Optional[Dict[str, str]] = None

# Change admin password (first time or later)
@router.post("/admin/change-password/")
def change_admin_password(data: ChangePasswordRequest, db: Session = Depends(get_db)):
    from app.core.security import verify_password, get_password_hash
    clean_email = data.email.strip().lower()
    admin = db.query(InstituteAdmin).filter(InstituteAdmin.email == clean_email).first()
    if not admin:
        admin = db.query(InstituteAdmin).filter(InstituteAdmin.email == data.email).first()
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="حساب مدير المعهد غير موجود!"
        )
    is_valid = False
    try:
        is_valid = verify_password(data.old_password, admin.password_hash)
    except Exception:
        pass
    if not is_valid and admin.password_hash == data.old_password:
        is_valid = True

    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="كلمة المرور القديمة غير صحيحة!"
        )
    admin.password_hash = get_password_hash(data.new_password)
    db.commit()
    return {"status": "success", "message": "تم تغيير كلمة المرور بنجاح!"}

@router.post("/admin/update-settings/")
def update_settings(data: UpdateSettingsRequest, db: Session = Depends(get_db)):
    clean_email = data.email.strip().lower()
    admin = db.query(InstituteAdmin).filter(InstituteAdmin.email == clean_email).first()
    if not admin:
        admin = db.query(InstituteAdmin).filter(InstituteAdmin.email == data.email).first()
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="حساب مدير المعهد غير موجود!"
        )
    inst = db.query(Institute).filter(Institute.id == admin.institute_id).first()
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المعهد غير موجود!"
        )

    # Parse extra data from description_en (wallets, whatsapp, social_media, institute_email)
    extra_data = {}
    if inst.description_en:
        try:
            parsed = json.loads(inst.description_en)
            if isinstance(parsed, dict):
                extra_data = parsed
        except Exception:
            extra_data = {}

    if data.jeep_number is not None:
        inst.jeep_number = data.jeep_number
    if data.wallet_numbers is not None:
        extra_data["wallets"] = data.wallet_numbers
        if 'jeeb' in data.wallet_numbers and data.wallet_numbers['jeeb']:
            inst.jeep_number = data.wallet_numbers['jeeb']
    if data.whatsapp is not None:
        extra_data["whatsapp"] = data.whatsapp
    if data.institute_email is not None:
        extra_data["institute_email"] = data.institute_email
    if data.social_media is not None:
        if "social_media" not in extra_data or not isinstance(extra_data["social_media"], dict):
            extra_data["social_media"] = {}
        extra_data["social_media"].update(data.social_media)

    inst.description_en = json.dumps(extra_data, ensure_ascii=False)

    if data.phone is not None:
        inst.manager_phone = data.phone
    if data.logo_url is not None:
        inst.logo_url = data.logo_url
    if data.latitude is not None:
        inst.latitude = data.latitude
    if data.longitude is not None:
        inst.longitude = data.longitude
    if data.about_us is not None:
        inst.about_us = data.about_us
    if data.features is not None:
        inst.features = data.features
    if data.accreditations is not None:
        inst.accreditations = data.accreditations
    if data.graduated_batches is not None:
        inst.graduated_batches = data.graduated_batches
    if data.total_graduates is not None:
        inst.total_graduates = data.total_graduates
        
    # Update coordinates of the main branch
    from app.models.tables import InstituteBranch
    main_branch = db.query(InstituteBranch).filter(
        InstituteBranch.institute_id == inst.id,
        InstituteBranch.is_main_branch == True
    ).first()
    
    if main_branch:
        if data.latitude is not None:
            main_branch.latitude = data.latitude
        if data.longitude is not None:
            main_branch.longitude = data.longitude
            
    db.commit()
    
    wallets_dict = extra_data.get("wallets", {})
    return {
        "status": "success", 
        "message": "تم حفظ ونشر بيانات المعهد بنجاح في تطبيق الطلاب!", 
        "jeep_number": inst.jeep_number, 
        "wallets": wallets_dict, 
        "logo_url": sanitize_logo_url(inst.logo_url, inst.slug),
        "phone": inst.manager_phone,
        "whatsapp": extra_data.get("whatsapp", inst.manager_phone),
        "institute_email": extra_data.get("institute_email", admin.email),
        "social_media": extra_data.get("social_media", {}),
        "about_us": inst.about_us,
        "features": inst.features,
        "accreditations": inst.accreditations,
        "total_graduates": inst.total_graduates,
        "graduated_batches": inst.graduated_batches,
        "latitude": float(main_branch.latitude) if main_branch and main_branch.latitude is not None else None,
        "longitude": float(main_branch.longitude) if main_branch and main_branch.longitude is not None else None
    }

@router.get("/admin/profile/")
def get_admin_profile(email: str, db: Session = Depends(get_db)):
    clean_email = email.strip().lower()
    admin = db.query(InstituteAdmin).filter(InstituteAdmin.email == clean_email).first()
    if not admin:
        admin = db.query(InstituteAdmin).filter(InstituteAdmin.email == email.strip()).first()
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="حساب مدير المعهد غير موجود!"
        )
    inst = db.query(Institute).filter(Institute.id == admin.institute_id).first()
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المعهد غير موجود!"
        )
    return get_institute_details(inst.slug, db)

class InstituteUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    logo_url: Optional[str] = None
    manager_phone: Optional[str] = None
    category: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

@router.get("/debug-db")
def debug_db(db: Session = Depends(get_db)):
    insts = db.query(Institute).all()
    return [{"id": inst.id, "name": inst.name, "slug": inst.slug, "logo_url": sanitize_logo_url(inst.logo_url, inst.slug)} for inst in insts]

@router.put("/{inst_id}/")
@router.put("/{inst_id}")
def update_institute(inst_id: str, inst_data: InstituteUpdate, request: Request, db: Session = Depends(get_db)):
    import uuid
    inst = None
    try:
        val = uuid.UUID(inst_id)
        inst = db.query(Institute).filter(Institute.id == val).first()
    except Exception:
        inst = db.query(Institute).filter(Institute.slug == inst_id).first()
        
    if not inst:
        inst = db.query(Institute).filter(Institute.slug == inst_id).first()

    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المعهد غير موجود!"
        )

    if inst_data.name is not None and inst_data.name.strip():
        inst.name = inst_data.name.strip()
    if inst_data.location is not None:
        inst.location = inst_data.location.strip()
    if inst_data.logo_url is not None:
        inst.logo_url = inst_data.logo_url.strip()
    if inst_data.manager_phone is not None:
        inst.manager_phone = inst_data.manager_phone.strip()
    if inst_data.category is not None:
        inst.category = inst_data.category.strip()
        
    # Update coordinates of the main branch
    from app.models.tables import InstituteBranch, InstituteAdmin
    main_branch = db.query(InstituteBranch).filter(
        InstituteBranch.institute_id == inst.id,
        InstituteBranch.is_main_branch == True
    ).first()
    if main_branch:
        if inst_data.latitude is not None:
            main_branch.latitude = inst_data.latitude
        if inst_data.longitude is not None:
            main_branch.longitude = inst_data.longitude

    try:
        db.commit()
        db.refresh(inst)
        log_admin_action(
            db, request,
            category="institutes",
            action_type="update",
            action_title=f"تعديل بيانات معهد: {inst.name}",
            target_type="institute",
            target_id=str(inst.id),
            target_name=inst.name,
            always_log=False,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل تحديث بيانات المعهد: {str(e)}"
        )

    admin = db.query(InstituteAdmin).filter(InstituteAdmin.institute_id == inst.id).first()
    whatsapp = inst.manager_phone or "777111222"
    inst_email = admin.email if admin else "info@khatwa.com"
    social_media = {
        "facebook": "",
        "instagram": "",
        "telegram": "",
        "x": "",
        "website": ""
    }
    if inst.description_en:
        try:
            extra = json.loads(inst.description_en)
            if isinstance(extra, dict):
                if "whatsapp" in extra and extra["whatsapp"]:
                    whatsapp = extra["whatsapp"]
                if "institute_email" in extra and extra["institute_email"]:
                    inst_email = extra["institute_email"]
                if "social_media" in extra and isinstance(extra["social_media"], dict):
                    social_media.update(extra["social_media"])
        except Exception:
            pass

    return {
        "id": str(inst.id),
        "name": inst.name,
        "whatsapp": whatsapp,
        "social_media": social_media,
        "slug": inst.slug,
        "logo_url": sanitize_logo_url(inst.logo_url, inst.slug),
        "location": inst.location,
        "manager_phone": inst.manager_phone or "",
        "category": inst.category or "",
        "is_active": inst.is_active,
        "latitude": float(main_branch.latitude) if main_branch and main_branch.latitude is not None else None,
        "longitude": float(main_branch.longitude) if main_branch and main_branch.longitude is not None else None
    }


# =========================================================================
# STAFF / MULTI-USER PERMISSIONS ROUTERS (طاقم عمل المعهد وصلاحياتهم)
# =========================================================================
from app.models.tables import InstituteAdmin

class StaffCreate(BaseModel):
    institute_id: str
    branch_id: Optional[str] = None
    name: str
    email: str
    phone: str
    password: str
    role: str
    permissions: str

@router.get("/admin/staff/")
def get_staff_members(institute_id: str, db: Session = Depends(get_db)):
    import uuid
    try:
        uuid.UUID(institute_id)
    except (ValueError, AttributeError):
        return []

    staff = db.query(InstituteAdmin).filter(
        InstituteAdmin.institute_id == institute_id
    ).order_by(InstituteAdmin.created_at.desc()).all()
    return [
        {
            "id": str(s.id),
            "name": s.name,
            "email": s.email,
            "phone": s.phone or "",
            "role": s.role or "admin",
            "permissions": s.permissions or "all",
            "is_active": s.is_active
        }
        for s in staff
    ]

@router.post("/admin/staff/")
def add_staff_member(data: StaffCreate, db: Session = Depends(get_db)):
    # Check if email is already taken
    existing = db.query(InstituteAdmin).filter(InstituteAdmin.email == data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="البريد الإلكتروني مسجل بالفعل لمستخدم آخر!")
    
    # Check if phone is already taken
    existing_phone = db.query(InstituteAdmin).filter(InstituteAdmin.phone == data.phone).first()
    if existing_phone:
        raise HTTPException(status_code=400, detail="رقم الموبايل مسجل بالفعل لمستخدم آخر!")
        
    from app.core.security import get_password_hash
    new_staff = InstituteAdmin(
        institute_id=data.institute_id,
        name=data.name,
        email=data.email,
        phone=data.phone,
        password_hash=get_password_hash(data.password),
        role=data.role,
        permissions=data.permissions,
        branch_id=uuid.UUID(data.branch_id) if data.branch_id and data.branch_id.strip() else None,
        is_active=True
    )
    db.add(new_staff)
    try:
        db.commit()
        db.refresh(new_staff)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    return {"status": "success", "message": "تم إضافة العضو بنجاح!"}

@router.delete("/admin/staff/{staff_id}/")
def delete_staff_member(staff_id: str, db: Session = Depends(get_db)):
    staff = db.query(InstituteAdmin).filter(InstituteAdmin.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="العضو غير موجود!")
    db.delete(staff)
    try:
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    return {"status": "success", "message": "تم حذف العضو بنجاح!"}


@router.get("/{slug}/details")
def get_institute_details(slug: str, db: Session = Depends(get_db)):
    inst = db.query(Institute).filter(Institute.slug == slug).first()
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المعهد غير موجود!"
        )
        
    courses_count = db.query(Course).filter(
        Course.institute_id == inst.id,
        Course.is_published == True
    ).count()
    
    branches = db.query(InstituteBranch).filter(
        InstituteBranch.institute_id == inst.id
    ).all()
    
    admin = db.query(InstituteAdmin).filter(
        InstituteAdmin.institute_id == inst.id
    ).first()
    
    # Custom values based on institute identity
    if "yali" in inst.slug or "يالي" in inst.name:
        established_year = 1995
        graduated_batches = 58
        total_graduates = "25,000+"
        about_text = "يُعد المعهد من أعرق وأبرز الصروح التعليمية الرائدة في تدريس اللغات الحية وعلوم الحاسوب، ويتميز بكادر تدريسي معتمد دولياً ومناهج متطورة تواكب متطلبات سوق العمل المحلي والعالمي وتؤهل الطلاب للالتحاق بالجامعات العالمية."
        accreditations = [
            "اعتماد رسمي من وزارة التعليم الفني والتدريب المهني",
            "مركز معتمد لاختبارات التوفل TOEFL الدولية",
            "شهادة الجودة التعليمية والتدريبية ISO 9001",
            "شراكة تدريبية مع كبرى الجامعات والمؤسسات الأكاديمية"
        ]
        features = [
            "معامل لغات وحاسوب رقمية مجهزة بأحدث التقنيات",
            "كادر تدريسي أجنبي ومحلي حاصل على شهادات دولية",
            "شهادات تخرج معمدة ومقبولة لدى السفارات والشركات",
            "قاعات تدريبية مكيفة ومجهزة بشاشات ذكية تفاعلية"
        ]
    elif "ميثاق" in inst.name or "mithaq" in inst.slug:
        established_year = 2008
        graduated_batches = 34
        total_graduates = "12,000+"
        about_text = "معهد رائد متخصص في بناء المهارات التقنية، البرمجية، واللغوية، يهدف إلى إعداد كوادر شابة مؤهلة تقنياً وفق أحدث المعايير العلمية والتطبيقية لسوق العمل المتسارع."
        accreditations = [
            "ترخيص رسمي من وزارة التعليم الفني",
            "اعتماد أكاديمي من سيسكو Cisco Networking Academy",
            "مركز تدريب واختبارات معتمد لشهادات مايكروسوفت العالمية"
        ]
        features = [
            "تطبيق عملي ومشاريع تخرج لكل دورة",
            "بيئة تدريبية تفاعلية ومحفزة للابتكار",
            "منح وخصومات للمتفوقين وتسهيل التوظيف"
        ]
    elif "اكسيد" in inst.name or "exceed" in inst.slug:
        established_year = 2014
        graduated_batches = 26
        total_graduates = "8,500+"
        about_text = "صرح تدريبي متكامل يركز على التطوير المهني، إدارة الأعمال، واللغات، لتمكين الطلاب والخريجين من قيادة مسيرتهم الوظيفية بنجاح واقتدار."
        accreditations = [
            "مرخص رسمياً ومعتمد من الجهات الحكومية المختصة",
            "عضوية الجمعية الدولية للتدريب والتطوير",
            "شهادات دبلومات مهنية معتمدة محلياً وإقليمياً"
        ]
        features = [
            "مرونة في المواعيد (فترات صباحية ومسائية)",
            "استشارات مهنية وتوجيه وظيفي مجاني للطلاب",
            "قاعات مجهزة ونظام متابعة إلكتروني حديث"
        ]
    else:
        established_year = 2016
        graduated_batches = 22
        total_graduates = "6,500+"
        about_text = inst.about_us or inst.description_ar or f"يقدم {inst.name} برامج تدريبية وتأهيلية مكثفة بإشراف نخبة من الخبراء، مع التركيز على المهارات العملية اللازمة للنجاح الأكاديمي والمهني."
        accreditations = [
            "مرخص ومعتمد من وزارة التعليم الفني والتدريب المهني",
            "شهادات معتمدة وموثقة رسمياً",
            "معايير جودة تدريبية عالية"
        ]
        features = [
            "مناهج حديثة ومحدثة دورياً ومطابقة للمعايير الدولية",
            "قاعات مجهزة ووسائل إيضاح متطورة ومكيفة",
            "مدربون ذوو خبرة ميدانية وأكاديمية واسعة",
            "شهادات معتمدة رسمياً وموثقة من وزارة التعليم الفني"
        ]
    if getattr(inst, "graduated_batches", None) is not None and inst.graduated_batches > 0:
        graduated_batches = inst.graduated_batches
    if getattr(inst, "total_graduates", None) is not None and inst.total_graduates > 0:
        total_graduates = str(inst.total_graduates)

    # Override with customized profile settings from institute_desktop if present
    if getattr(inst, 'about_us', None) and inst.about_us and inst.about_us.strip():
        about_text = inst.about_us.strip()
    if getattr(inst, 'accreditations', None) and inst.accreditations and inst.accreditations.strip():
        acc_lines = [l.strip() for l in inst.accreditations.replace('\r\n', '\n').split('\n') if l.strip()]
        if acc_lines:
            accreditations = acc_lines
    if getattr(inst, 'features', None) and inst.features and inst.features.strip():
        feat_lines = [l.strip() for l in inst.features.replace('\r\n', '\n').split('\n') if l.strip()]
        if feat_lines:
            features = feat_lines

    # Fetch institute course programs
    programs_list = []
    try:
        from app.models.tables import CourseProgram
        if hasattr(CourseProgram, 'institute_id'):
            prog_rows = db.query(CourseProgram).filter(getattr(CourseProgram, 'institute_id') == inst.id).all()
            for p in prog_rows:
                programs_list.append({
                    "id": str(p.id),
                    "name": p.name_ar,
                    "duration_months": getattr(p, 'duration_months', 6) or 6,
                    "price": float(p.price) if getattr(p, 'price', None) is not None else 0.0,
                    "description": p.description_ar or "",
                    "program_type": getattr(p, 'program_type', 'professional') or 'professional'
                })
    except Exception:
        pass
        
    branches_list = []
    for b in branches:
        branches_list.append({
            "id": str(b.id),
            "name": getattr(b, 'name_ar', None) or getattr(b, 'name_en', None) or "فرع المعهد",
            "address": getattr(b, 'address_line', None) or getattr(b, 'address', "") or "",
            "phone": b.phone or inst.manager_phone or "",
            "is_main_branch": b.is_main_branch,
            "latitude": float(b.latitude) if b.latitude else None,
            "longitude": float(b.longitude) if b.longitude else None,
        })
        
    if not branches_list:
        branches_list.append({
            "id": "main",
            "name": "الفرع الرئيسي",
            "address": inst.location or "صنعاء - الفرع الرئيسي",
            "phone": inst.manager_phone or "777111222",
            "is_main_branch": True,
            "latitude": 15.3562,
            "longitude": 44.1953
        })

    whatsapp = inst.manager_phone or "777111222"
    inst_email = admin.email if admin else "info@khatwa.com"
    social_media = {
        "facebook": "",
        "instagram": "",
        "telegram": "",
        "x": "",
        "website": ""
    }
    wallets_data = {}
    if inst.description_en:
        try:
            extra = json.loads(inst.description_en)
            if isinstance(extra, dict):
                if "wallets" in extra and isinstance(extra["wallets"], dict):
                    wallets_data = extra["wallets"]
                elif "wallets" not in extra:
                    wallets_data = extra
                if "whatsapp" in extra and extra["whatsapp"]:
                    whatsapp = extra["whatsapp"]
                if "institute_email" in extra and extra["institute_email"]:
                    inst_email = extra["institute_email"]
                if "social_media" in extra and isinstance(extra["social_media"], dict):
                    social_media.update(extra["social_media"])
        except Exception:
            pass

    return {
        "id": str(inst.id),
        "name": inst.name,
        "slug": inst.slug,
        "logo_url": sanitize_logo_url(inst.logo_url, inst.slug),
        "cover_url": "https://images.unsplash.com/photo-1523240795612-9a054b0db644?w=1200&q=80",
        "location": inst.location or "صنعاء",
        "phone": inst.manager_phone or "777111222",
        "whatsapp": whatsapp,
        "email": inst_email,
        "social_media": social_media,
        "jeep_number": inst.jeep_number or "",
        "wallets": wallets_data,
        "category": inst.category or "معهد تعليمي",
        "rating_average": float(inst.rating_average) if inst.rating_average else 4.9,
        "ratings_count": inst.ratings_count if inst.ratings_count else 142,
        "established_year": established_year,
        "graduated_batches": graduated_batches,
        "total_graduates": total_graduates,
        "courses_count": courses_count,
        "about_ar": about_text,
        "about_us": about_text,
        "accreditations": accreditations,
        "accreditations_raw": getattr(inst, 'accreditations', '') or '',
        "features": features,
        "features_raw": getattr(inst, 'features', '') or '',
        "branches": branches_list,
        "programs": programs_list,
        "is_active": inst.is_active
    }


# =========================================================================
# BRANCHES MANAGEMENT ROUTERS (إدارة فروع المعاهد المتقدمة)
# =========================================================================

class BranchCreate(BaseModel):
    institute_id: Optional[str] = None
    institute_slug: Optional[str] = None
    name: Optional[str] = None
    name_ar: Optional[str] = None
    name_en: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    address_line: Optional[str] = None
    phone: Optional[str] = None
    whatsapp: Optional[str] = None
    whatsapp_number: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_main: Optional[bool] = None
    is_main_branch: Optional[bool] = False

class BranchUpdate(BaseModel):
    name: Optional[str] = None
    name_ar: Optional[str] = None
    name_en: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    address_line: Optional[str] = None
    phone: Optional[str] = None
    whatsapp: Optional[str] = None
    whatsapp_number: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_main: Optional[bool] = None
    is_main_branch: Optional[bool] = None

class BranchManagerCreate(BaseModel):
    name: str
    email: str
    phone: Optional[str] = None
    password: str

@router.get("/{slug}/branches/")
@router.get("/{slug}/branches")
def get_institute_branches_public(slug: str, include_pending: bool = False, db: Session = Depends(get_db)):
    """Public endpoint to get branches. Students only see approved branches; institute admins can include pending."""
    inst = db.query(Institute).filter(Institute.slug == slug).first()
    if not inst:
        try:
            import uuid
            u_id = uuid.UUID(slug)
            inst = db.query(Institute).filter(Institute.id == u_id).first()
        except Exception:
            pass
            
    if not inst:
        raise HTTPException(status_code=404, detail="المعهد غير موجود!")
        
    query = db.query(InstituteBranch).filter(
        InstituteBranch.institute_id == inst.id,
        InstituteBranch.status != "deleted"
    )

    if not include_pending:
        # Students and public visitors only see approved / active branches!
        query = query.filter(InstituteBranch.status.in_(["active", "approved"]))

    branches = query.order_by(InstituteBranch.is_main_branch.desc(), InstituteBranch.name_ar.asc()).all()
    
    res = []
    for b in branches:
        c_count = db.query(Course).filter(Course.branch_id == b.id, Course.is_published == True).count()
        manager = db.query(InstituteAdmin).filter(InstituteAdmin.branch_id == b.id).first()
        res.append({
            "id": str(b.id),
            "institute_id": str(inst.id),
            "name": b.name_ar or b.name_en or "فرع المعهد",
            "name_ar": b.name_ar,
            "name_en": b.name_en or "",
            "city": inst.location or "",
            "address": b.address_line or "",
            "address_line": b.address_line or "",
            "phone": b.phone or inst.manager_phone or "",
            "whatsapp": b.whatsapp_number or b.phone or inst.manager_phone or "",
            "whatsapp_number": b.whatsapp_number or b.phone or inst.manager_phone or "",
            "latitude": float(b.latitude) if b.latitude is not None else None,
            "longitude": float(b.longitude) if b.longitude is not None else None,
            "is_main": bool(b.is_main_branch),
            "is_main_branch": bool(b.is_main_branch),
            "status": b.status or "pending",
            "rejection_reason": getattr(b, 'rejection_reason', '') or '',
            "courses_count": c_count,
            "manager_name": manager.name if manager else None,
            "manager_email": manager.email if manager else None
        })
        
    if not res and not include_pending:
        res.append({
            "id": "main",
            "institute_id": str(inst.id),
            "name": "الفرع الرئيسي",
            "name_ar": "الفرع الرئيسي",
            "name_en": "Main Branch",
            "city": inst.location or "صنعاء",
            "address": inst.location or "صنعاء",
            "address_line": inst.location or "صنعاء",
            "phone": inst.manager_phone or "777111222",
            "whatsapp": inst.manager_phone or "777111222",
            "whatsapp_number": inst.manager_phone or "777111222",
            "latitude": float(inst.latitude) if getattr(inst, 'latitude', None) is not None else 15.3562,
            "longitude": float(inst.longitude) if getattr(inst, 'longitude', None) is not None else 44.1953,
            "is_main": True,
            "is_main_branch": True,
            "status": "approved",
            "courses_count": db.query(Course).filter(Course.institute_id == inst.id, Course.is_published == True).count(),
            "manager_name": inst.name,
            "manager_email": None
        })
        
    return res

@router.post("/admin/branches/")
@router.post("/admin/branches")
def create_branch(data: BranchCreate, db: Session = Depends(get_db)):
    """Admin endpoint to create a new branch under an institute."""
    import uuid
    inst = None

    # 1. Try institute_id as UUID
    target_id_str = data.institute_id or ""
    if target_id_str:
        try:
            inst_uuid = uuid.UUID(target_id_str)
            inst = db.query(Institute).filter(Institute.id == inst_uuid).first()
        except Exception:
            pass

    # 2. Try institute_slug or institute_id as slug
    if not inst:
        target_slug = data.institute_slug or data.institute_id
        if target_slug:
            inst = db.query(Institute).filter(Institute.slug == target_slug).first()

    if not inst:
        raise HTTPException(status_code=404, detail="المعهد غير موجود أو معرف المعهد غير صالح!")
        
    branch_name = (data.name_ar or data.name or "فرع جديد").strip()
    branch_address = (data.address_line or data.address or data.city or inst.location or "").strip()
    branch_phone = (data.phone or inst.manager_phone or "777111222").strip()
    branch_whatsapp = (data.whatsapp_number or data.whatsapp or branch_phone).strip()
    is_main = data.is_main_branch if data.is_main_branch is not None else (data.is_main if data.is_main is not None else False)

    if is_main:
        db.query(InstituteBranch).filter(
            InstituteBranch.institute_id == inst.id,
            InstituteBranch.is_main_branch == True
        ).update({"is_main_branch": False})
        
    # All branches created by institute managers require Super Admin approval before being shown to students!
    initial_status = "pending"

    new_branch = InstituteBranch(
        institute_id=inst.id,
        name_ar=branch_name,
        name_en=data.name_en or branch_name,
        address_line=branch_address,
        phone=branch_phone,
        whatsapp_number=branch_whatsapp,
        latitude=data.latitude,
        longitude=data.longitude,
        is_main_branch=bool(is_main),
        status=initial_status
    )
    db.add(new_branch)
    try:
        db.flush()

        # Always create approval request for Super Admin when a new branch is created
        try:
            from app.models.tables import SuperAdminRequest
            req = SuperAdminRequest(
                institute_id=inst.id,
                request_type="branch_approval",
                title=f"طلب اعتماد فرع جديد: {branch_name} ({inst.name})",
                details=f"المعهد: {inst.name}\nاسم الفرع: {branch_name}\nالعنوان: {branch_address}\nالهاتف: {branch_phone}\nواتساب: {branch_whatsapp}\nمعرف الفرع: {new_branch.id}",
                status="pending"
            )
            db.add(req)
        except Exception as req_err:
            print(f"Error creating SuperAdminRequest for branch: {req_err}")

        db.commit()
        db.refresh(new_branch)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل إنشاء الفرع: {str(e)}")
        
    branch_dict = {
        "id": str(new_branch.id),
        "institute_id": str(inst.id),
        "name": new_branch.name_ar,
        "name_ar": new_branch.name_ar,
        "name_en": new_branch.name_en or "",
        "city": data.city or "",
        "address": new_branch.address_line,
        "address_line": new_branch.address_line,
        "phone": new_branch.phone,
        "whatsapp": new_branch.whatsapp_number,
        "whatsapp_number": new_branch.whatsapp_number,
        "latitude": float(new_branch.latitude) if new_branch.latitude is not None else None,
        "longitude": float(new_branch.longitude) if new_branch.longitude is not None else None,
        "is_main": new_branch.is_main_branch,
        "is_main_branch": new_branch.is_main_branch,
        "status": new_branch.status or "pending"
    }

    msg = f"تم إرسال طلب إضافة {branch_name} إلى إدارة المنصة للاعتماد والمراجعة بنجاح!" if not is_main else f"تم إنشاء {branch_name} بنجاح!"

    return {
        "status": "success",
        "message": msg,
        "branch": branch_dict,
        **branch_dict
    }

@router.put("/admin/branches/{branch_id}/")
@router.put("/admin/branches/{branch_id}")
def update_branch(branch_id: str, data: BranchUpdate, db: Session = Depends(get_db)):
    """Admin endpoint to update branch details or GPS coordinates."""
    import uuid
    try:
        b_uuid = uuid.UUID(branch_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف الفرع غير صالح!")
        
    branch = db.query(InstituteBranch).filter(InstituteBranch.id == b_uuid).first()
    if not branch:
        raise HTTPException(status_code=404, detail="الفرع غير موجود!")
        
    target_name = data.name_ar or data.name
    if target_name is not None:
        branch.name_ar = target_name.strip()
    if data.name_en is not None:
        branch.name_en = data.name_en.strip()
    target_address = data.address_line or data.address
    if target_address is not None:
        branch.address_line = target_address.strip()
    if data.phone is not None:
        branch.phone = data.phone.strip()
    target_whatsapp = data.whatsapp_number or data.whatsapp
    if target_whatsapp is not None:
        branch.whatsapp_number = target_whatsapp.strip()
    if data.latitude is not None:
        branch.latitude = data.latitude
    if data.longitude is not None:
        branch.longitude = data.longitude
    is_main = data.is_main_branch if data.is_main_branch is not None else data.is_main
    if is_main is not None:
        if is_main:
            db.query(InstituteBranch).filter(
                InstituteBranch.institute_id == branch.institute_id,
                InstituteBranch.is_main_branch == True
            ).update({"is_main_branch": False})
        branch.is_main_branch = bool(is_main)
        
    try:
        db.commit()
        db.refresh(branch)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل تحديث الفرع: {str(e)}")
        
    branch_dict = {
        "id": str(branch.id),
        "institute_id": str(branch.institute_id),
        "name": branch.name_ar,
        "name_ar": branch.name_ar,
        "name_en": branch.name_en or "",
        "city": data.city or "",
        "address": branch.address_line,
        "address_line": branch.address_line,
        "phone": branch.phone,
        "whatsapp": branch.whatsapp_number,
        "whatsapp_number": branch.whatsapp_number,
        "latitude": float(branch.latitude) if branch.latitude is not None else None,
        "longitude": float(branch.longitude) if branch.longitude is not None else None,
        "is_main": branch.is_main_branch,
        "is_main_branch": branch.is_main_branch
    }

    return {
        "status": "success",
        "message": "تم تحديث بيانات الفرع بنجاح!",
        "branch": branch_dict,
        **branch_dict
    }

@router.delete("/admin/branches/{branch_id}/")
@router.delete("/admin/branches/{branch_id}")
def delete_branch(branch_id: str, db: Session = Depends(get_db)):
    """Admin endpoint to delete or deactivate a branch safely."""
    import uuid
    try:
        b_uuid = uuid.UUID(branch_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف الفرع غير صالح!")
        
    branch = db.query(InstituteBranch).filter(InstituteBranch.id == b_uuid).first()
    if not branch:
        raise HTTPException(status_code=404, detail="الفرع غير موجود!")
        
    db.query(Course).filter(Course.branch_id == branch.id).update({"branch_id": None})
    db.delete(branch)
    try:
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل حذف الفرع: {str(e)}")
        
    return {"status": "success", "message": "تم حذف الفرع بنجاح وتأمين الكورسات!"}

@router.post("/admin/branches/{branch_id}/manager/")
@router.post("/admin/branches/{branch_id}/manager")
def create_branch_manager(branch_id: str, data: BranchManagerCreate, db: Session = Depends(get_db)):
    """Admin endpoint to create a dedicated branch manager login account."""
    import uuid
    from app.core.security import get_password_hash
    try:
        b_uuid = uuid.UUID(branch_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف الفرع غير صالح!")
        
    branch = db.query(InstituteBranch).filter(InstituteBranch.id == b_uuid).first()
    if not branch:
        raise HTTPException(status_code=404, detail="الفرع غير موجود!")
        
    clean_email = data.email.strip().lower()
    existing = db.query(InstituteAdmin).filter(InstituteAdmin.email == clean_email).first()
    if existing:
        raise HTTPException(status_code=400, detail="البريد الإلكتروني مسجل بالفعل لمستخدم آخر!")
        
    manager = InstituteAdmin(
        institute_id=branch.institute_id,
        branch_id=branch.id,
        name=data.name,
        email=clean_email,
        phone=data.phone or branch.phone,
        password_hash=get_password_hash(data.password),
        role="branch_manager",
        permissions="branch_scope",
        is_active=True
    )
    db.add(manager)
    try:
        db.commit()
        db.refresh(manager)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل إنشاء حساب مسؤول الفرع: {str(e)}")
        
    return {
        "status": "success",
        "message": f"تم إنشاء حساب مسؤول الفرع ({data.name}) بنجاح!",
        "manager": {
            "id": str(manager.id),
            "name": manager.name,
            "email": manager.email,
            "role": manager.role,
            "branch_id": str(branch.id),
            "branch_name": branch.name_ar
        }
    }

# =========================================================================
# SUPER ADMIN BRANCH APPROVAL & VERIFICATION ENDPOINTS
# =========================================================================

class BranchRejectionPayload(BaseModel):
    rejection_reason: Optional[str] = "البيانات المقدمة غير كافية أو غير مطابقة"

@router.get("/admin/branches/requests/")
@router.get("/admin/branches/requests")
def get_branch_requests(status_filter: Optional[str] = "all", db: Session = Depends(get_db)):
    """Super Admin endpoint to list all branch approval requests with institute details."""
    query = db.query(InstituteBranch).join(Institute).filter(
        InstituteBranch.status != "deleted"
    )

    if status_filter and status_filter != "all":
        if status_filter == "approved":
            query = query.filter(InstituteBranch.status.in_(["approved", "active"]))
        else:
            query = query.filter(InstituteBranch.status == status_filter)

    branches = query.order_by(InstituteBranch.created_at.desc()).all()
    results = []
    for b in branches:
        inst = b.institute
        results.append({
            "id": str(b.id),
            "institute_id": str(b.institute_id),
            "institute_name": inst.name if inst else "معهد غير معروف",
            "institute_slug": inst.slug if inst else "",
            "institute_logo": sanitize_logo_url(inst.logo_url, inst.slug if inst else "branch"),
            "name": b.name_ar,
            "name_ar": b.name_ar,
            "name_en": b.name_en or "",
            "address": b.address_line or "",
            "phone": b.phone or "",
            "whatsapp": b.whatsapp_number or "",
            "latitude": float(b.latitude) if b.latitude is not None else None,
            "longitude": float(b.longitude) if b.longitude is not None else None,
            "is_main": bool(b.is_main_branch),
            "status": b.status or "pending",
            "rejection_reason": getattr(b, 'rejection_reason', '') or '',
            "created_at": b.created_at.isoformat() if b.created_at else ""
        })
    return results

@router.patch("/admin/branches/{branch_id}/approve")
@router.patch("/admin/branches/{branch_id}/approve/")
def approve_branch(branch_id: str, request: Request, db: Session = Depends(get_db)):
    """Super Admin approves a branch, publishing it to the student app."""
    import uuid
    try:
        b_uuid = uuid.UUID(branch_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف الفرع غير صالح!")

    branch = db.query(InstituteBranch).filter(InstituteBranch.id == b_uuid).first()
    if not branch:
        raise HTTPException(status_code=404, detail="الفرع غير موجود!")

    branch.status = "approved"
    branch.rejection_reason = None

    # Update matching SuperAdminRequest
    try:
        from app.models.tables import SuperAdminRequest
        reqs = db.query(SuperAdminRequest).filter(
            SuperAdminRequest.institute_id == branch.institute_id,
            SuperAdminRequest.request_type == "branch_approval",
            SuperAdminRequest.details.contains(str(branch.id))
        ).all()
        for r in reqs:
            r.status = "approved"
    except Exception:
        pass

    db.commit()
    db.refresh(branch)
    log_admin_action(
        db, request,
        category="verification",
        action_type="approve",
        action_title=f"توثيق واعتماد فرع معهد: {branch.name_ar}",
        target_type="institute_branch",
        target_id=str(branch.id),
        target_name=branch.name_ar,
        details=f"المحافظة/المدينة: {branch.city or '-'}",
        always_log=True,
    )

    # Send persistent announcement / notification to institute
    try:
        from app.models.tables import SuperAdminRequest
        ann = SuperAdminRequest(
            institute_id=branch.institute_id,
            request_type="broadcast_announcement",
            title=f"تم اعتماد فرعكم الجديد ({branch.name_ar}) 🟢",
            details=f"تهانينا! تمت مراجعة واعتماد فرعكم '{branch.name_ar}' بنجاح من قبل المشرف العام للمنصة، وأصبح الآن متاحاً وظاهراً لكافة الطلاب في تطبيق خطوة.",
            status="approved"
        )
        db.add(ann)
        db.commit()
    except Exception:
        pass

    return {
        "status": "success",
        "message": f"تم اعتماد فرع '{branch.name_ar}' بنجاح ونشره في تطبيق الطلاب!",
        "branch_id": str(branch.id),
        "branch_status": branch.status
    }

@router.patch("/admin/branches/{branch_id}/reject")
@router.patch("/admin/branches/{branch_id}/reject/")
def reject_branch(branch_id: str, payload: BranchRejectionPayload, request: Request, db: Session = Depends(get_db)):
    """Super Admin rejects a branch request with a reason."""
    import uuid
    try:
        b_uuid = uuid.UUID(branch_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف الفرع غير صالح!")

    branch = db.query(InstituteBranch).filter(InstituteBranch.id == b_uuid).first()
    if not branch:
        raise HTTPException(status_code=404, detail="الفرع غير موجود!")

    reason = (payload.rejection_reason or "البيانات المقدمة غير كافية أو غير مطابقة").strip()
    branch.status = "rejected"
    branch.rejection_reason = reason

    # Update matching SuperAdminRequest
    try:
        from app.models.tables import SuperAdminRequest
        reqs = db.query(SuperAdminRequest).filter(
            SuperAdminRequest.institute_id == branch.institute_id,
            SuperAdminRequest.request_type == "branch_approval",
            SuperAdminRequest.details.contains(str(branch.id))
        ).all()
        for r in reqs:
            r.status = "rejected"
    except Exception:
        pass

    db.commit()
    db.refresh(branch)
    log_admin_action(
        db, request,
        category="verification",
        action_type="reject",
        action_title=f"رفض اعتماد فرع معهد: {branch.name_ar}",
        target_type="institute_branch",
        target_id=str(branch.id),
        target_name=branch.name_ar,
        details=f"السبب: {reason}",
        always_log=True,
    )

    # Send persistent alert to institute manager
    try:
        from app.models.tables import SuperAdminRequest
        ann = SuperAdminRequest(
            institute_id=branch.institute_id,
            request_type="broadcast_announcement",
            title=f"تنبيه بخصوص طلب اعتماد الفرع ({branch.name_ar}) 🔴",
            details=f"نود إشعاركم بأنه تم رفض طلب اعتماد الفرع '{branch.name_ar}' من قبل إدارة المنصة.\nسبب الرفض: {reason}\nيرجى مراجعة البيانات من شاشة فروع المعهد وإعادة المحاولة.",
            status="rejected"
        )
        db.add(ann)
        db.commit()
    except Exception:
        pass

    return {
        "status": "success",
        "message": f"تم رفض طلب اعتماد الفرع: {reason}",
        "branch_id": str(branch.id),
        "branch_status": branch.status
    }
