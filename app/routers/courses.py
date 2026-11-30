import json
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
import os
import uuid
import shutil
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.tables import Course, Institute, Category, CourseProgram, Level, Curriculum, Language
from pydantic import BaseModel
from typing import Optional
import math

router = APIRouter()

COURSE_UPLOAD_DIR = os.path.join("app", "static", "uploads", "courses")
os.makedirs(COURSE_UPLOAD_DIR, exist_ok=True)

@router.post("/upload-cover")
async def upload_course_cover(file: UploadFile = File(...)):
    # 1. Try Cloudinary
    try:
        from app.core.cloudinary_config import upload_image_to_cloudinary
        cloudinary_url = upload_image_to_cloudinary(file.file, folder="courses")
        if cloudinary_url:
            return {"image_url": cloudinary_url}
    except Exception as cl_err:
        print(f"Cloudinary upload bypass to local fallback: {cl_err}")

    # 2. Local Fallback with WebP conversion algorithm
    try:
        file.file.seek(0)
        clean_stem = f"course_{uuid.uuid4().hex[:10]}"
        try:
            from PIL import Image
            img = Image.open(file.file)
            clean_name = f"{clean_stem}.webp"
            file_path = os.path.join(COURSE_UPLOAD_DIR, clean_name)
            img.save(file_path, "WEBP", quality=85, optimize=True)
            return {"image_url": f"/static/uploads/courses/{clean_name}"}
        except Exception as pil_err:
            file.file.seek(0)
            ext = os.path.splitext(file.filename)[1] or ".jpg"
            clean_name = f"{clean_stem}{ext}"
            file_path = os.path.join(COURSE_UPLOAD_DIR, clean_name)
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            return {"image_url": f"/static/uploads/courses/{clean_name}"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل رفع صورة غلاف الكورس: {str(e)}"
        )


def calculate_haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    # Earth radius in kilometers
    R = 6371.0
    
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    
    a = math.sin(d_lat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    
    return R * c

class CourseCreate(BaseModel):
    institute_slug: str
    title: str
    description: Optional[str] = None
    instructor_name: Optional[str] = None
    price: float
    seats_available: Optional[int] = 30
    registration_deadline: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    class_time: Optional[str] = "08:00 - 10:00"
    category_name: Optional[str] = None
    image_url: Optional[str] = None
    
    branch_id: Optional[str] = None
    # Advanced Phase 3/6 Fields
    program_id: Optional[str] = None
    level_id: Optional[str] = None
    curriculum_id: Optional[str] = None
    language_id: Optional[str] = None
    period: Optional[str] = "morning" # morning, evening
    is_intensive: Optional[bool] = False
    attendance_type: Optional[str] = "in_person"
    online_meeting_platform: Optional[str] = "khatwa_meet"
    max_online_students: Optional[int] = 100

@router.get("/catalog-info/")
def get_catalog_info(db: Session = Depends(get_db)):
    programs = db.query(CourseProgram).filter(CourseProgram.status == "active").all()
    levels = db.query(Level).filter(Level.status == "active").all()
    languages = db.query(Language).filter(Language.is_active == True).all()
    curriculums = db.query(Curriculum).filter(Curriculum.status == "active").all()
    
    return {
        "programs": [{"id": str(p.id), "name": p.name_ar} for p in programs],
        "levels": [{"id": str(l.id), "name": l.name_ar} for l in levels],
        "languages": [{"id": str(lg.id), "name": lg.name} for lg in languages],
        "curriculums": [{"id": str(c.id), "name": c.name} for c in curriculums]
    }

@router.get("/")
def get_all_courses(
    only_online: Optional[bool] = False,
    attendance_type: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Course).filter(Course.is_published == True)
    if only_online or attendance_type == "online":
        query = query.filter(Course.attendance_type.in_(["online", "hybrid"]))
    courses = query.order_by(Course.created_at.desc()).all()
    res = []
    for c in courses:
        inst_name = c.institute.name if c.institute else ""
        inst_slug = c.institute.slug if c.institute else ""
        wallets_dict = {}
        jeep_num = ""
        if c.institute:
            jeep_num = c.institute.jeep_number or ""
            if c.institute.description_en:
                try:
                    parsed_w = json.loads(c.institute.description_en)
                    if isinstance(parsed_w, dict):
                        wallets_dict = parsed_w.get("wallets", parsed_w)
                except Exception:
                    pass

        res.append({
            "id": str(c.id),
            "institute_id": str(c.institute_id) if c.institute_id else None,
            "title": c.title,
            "description": c.description or f"دورة معتمدة لدى {inst_name}",
            "instructor_name": c.instructor_name or "مدرب معتمد",
            "price": float(c.price),
            "institute_name": inst_name,
            "institute_slug": inst_slug,
            "category_name": (c.category.name_ar if hasattr(c.category, 'name_ar') else getattr(c.category, 'name', 'عام')) if c.category else (c.category_name or "عام"),
            "class_time": c.class_time or "08:00 - 10:00",
            "image": c.image_url or "",
            "period": c.period or "morning",
            "branch_id": str(c.branch_id) if c.branch_id else None,
            "branch_name": c.branch.name_ar if c.branch else "المقر الرئيسي",
            "branch_address": getattr(c.branch, 'address_line', "") if c.branch else (c.institute.location or ""),
            "branch_phone": getattr(c.branch, 'phone', "") if c.branch else (c.institute.manager_phone or ""),
            "is_intensive": bool(c.is_intensive) if c.is_intensive is not None else False,
            "attendance_type": getattr(c, "attendance_type", "in_person") or "in_person",
            "is_online": (getattr(c, "attendance_type", "in_person") in ["online", "hybrid"]),
            "online_meeting_platform": getattr(c, "online_meeting_platform", "khatwa_meet") or "khatwa_meet",
            "max_online_students": getattr(c, "max_online_students", 100) or 100,
            "wallets": wallets_dict,
            "jeep_number": jeep_num,
            "type": "courses"
        })
    return res

@router.get("/{institute_slug}")
def get_courses_by_institute(
    institute_slug: str, 
    branch_id: Optional[str] = None,
    program_id: Optional[str] = None,
    level_id: Optional[str] = None,
    language_id: Optional[str] = None,
    period: Optional[str] = None,
    is_intensive: Optional[bool] = None,
    include_unpublished: Optional[bool] = False,
    db: Session = Depends(get_db)
):
    # Fetch courses belonging to the institute slug
    query = db.query(Course).join(Institute).filter(
        Institute.slug == institute_slug
    )
    
    if not include_unpublished:
        query = query.filter(Course.is_published == True)
        
    if branch_id and branch_id.lower() not in ["all", "none", ""]:
        import uuid
        try:
            b_uuid = uuid.UUID(branch_id)
            query = query.filter(Course.branch_id == b_uuid)
        except Exception:
            pass
    if program_id:
        query = query.filter(Course.program_id == program_id)
    if level_id:
        query = query.filter(Course.level_id == level_id)
    if language_id:
        query = query.filter(Course.language_id == language_id)
    if period:
        query = query.filter(Course.period == period)
    if is_intensive is not None:
        query = query.filter(Course.is_intensive == is_intensive)
        
    courses = query.order_by(Course.created_at.desc()).all()
    
    # Return empty list if no courses exist for this institute
    if not courses:
        return []
        
    return [
        {
            "id": str(course.id),
            "institute_id": str(course.institute_id) if course.institute_id else None,
            "title": course.title,
            "description": course.description,
            "instructor_name": course.instructor_name or "",
            "price": float(course.price),
            "image": course.image_url or f"https://api.dicebear.com/7.x/shapes/png?seed={course.title}",
            "is_published": course.is_published,
            "seats_available": course.seats_available or 30,
            "registration_deadline": course.registration_deadline or "",
            "start_date": course.start_date or "",
            "end_date": course.end_date or "",
            "class_time": course.class_time or "08:00 - 10:00",
            "time": course.class_time or "08:00 - 10:00",
            "period": course.period or "morning",
            "is_intensive": bool(course.is_intensive) if course.is_intensive is not None else False,
            "attendance_type": getattr(course, "attendance_type", "in_person") or "in_person",
            "online_meeting_platform": getattr(course, "online_meeting_platform", "khatwa_meet") or "khatwa_meet",
            "max_online_students": getattr(course, "max_online_students", 100) or 100,
            "jeep_number": course.institute.jeep_number or "",
            "wallets": (lambda: (
                (lambda w: w.get("wallets", w) if isinstance(w, dict) else {})(json.loads(course.institute.description_en))
                if course.institute and course.institute.description_en else {}
            ))(),
            "category_name": course.category_name or "",
            "branch_id": str(course.branch_id) if course.branch_id else None,
            "branch_name": course.branch.name_ar if course.branch else "المقر الرئيسي",
            "branch_address": getattr(course.branch, 'address_line', "") if course.branch else (course.institute.location or ""),
            "branch_phone": getattr(course.branch, 'phone', "") if course.branch else (course.institute.manager_phone or ""),
            
            # Catalog details
            "program": {
                "id": str(course.program.id),
                "name_ar": course.program.name_ar,
                "name_en": course.program.name_en
            } if course.program else None,
            "level": {
                "id": str(course.level.id),
                "name_ar": course.level.name_ar,
                "name_en": course.level.name_en
            } if course.level else None,
            "language": {
                "id": str(course.language.id),
                "name": course.language.name,
                "code": course.language.code
            } if course.language else None,
            "curriculum": {
                "id": str(course.curriculum.id),
                "name": course.curriculum.name,
                "edition": course.curriculum.edition
            } if course.curriculum else None
        }
        for course in courses
    ]

@router.post("/")
def create_course(course_data: CourseCreate, db: Session = Depends(get_db)):
    # 1. Look up the institute by slug
    inst = db.query(Institute).filter(Institute.slug == course_data.institute_slug).first()
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المعهد غير موجود!"
        )
        
    # 2. Look up the category
    chosen_category = course_data.category_name if course_data.category_name else (inst.category if inst.category else "الحاسوب")
    parent_category_name = chosen_category.split(" - ")[0]
    cat = db.query(Category).filter(Category.name_ar == parent_category_name).first()
    if not cat:
        cat = db.query(Category).first()
        if not cat:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="الرجاء تهيئة الأقسام في قاعدة البيانات أولاً!"
            )
            
    # 3. Create course record
    new_course = Course(
        institute_id=inst.id,
        category_id=cat.id,
        category_name=course_data.category_name or chosen_category,
        title=course_data.title,
        description=course_data.description,
        instructor_name=course_data.instructor_name,
        price=course_data.price,
        image_url=course_data.image_url if course_data.image_url else f"https://api.dicebear.com/7.x/shapes/png?seed={course_data.title}",
        is_published=True,
        seats_available=course_data.seats_available,
        registration_deadline=course_data.registration_deadline,
        start_date=course_data.start_date,
        end_date=course_data.end_date,
        class_time=course_data.class_time,
        period=course_data.period or "morning",
        is_intensive=course_data.is_intensive if course_data.is_intensive is not None else False,
        attendance_type=course_data.attendance_type or "in_person",
        online_meeting_platform=course_data.online_meeting_platform or "khatwa_meet",
        max_online_students=course_data.max_online_students or 100,
        
        branch_id=uuid.UUID(course_data.branch_id) if course_data.branch_id and course_data.branch_id.strip() else None,
        # Link Phase 3/6 Entities
        program_id=course_data.program_id,
        level_id=course_data.level_id,
        curriculum_id=course_data.curriculum_id,
        language_id=course_data.language_id
    )
    
    try:
        db.add(new_course)
        db.commit()
        db.refresh(new_course)
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل إضافة الكورس في قاعدة البيانات: {str(e)}"
        )
        
    branch_name = new_course.branch.name_ar if new_course.branch else "المقر الرئيسي"
    return {
        "id": str(new_course.id),
        "title": new_course.title,
        "description": new_course.description,
        "instructor_name": new_course.instructor_name,
        "price": float(new_course.price),
        "image": new_course.image_url,
        "is_published": new_course.is_published,
        "seats_available": new_course.seats_available,
        "registration_deadline": new_course.registration_deadline,
        "start_date": new_course.start_date,
        "end_date": new_course.end_date,
        "class_time": new_course.class_time,
        "time": new_course.class_time,
        "is_intensive": bool(new_course.is_intensive) if new_course.is_intensive is not None else False,
        "category_name": new_course.category_name or "",
        "branch_id": str(new_course.branch_id) if new_course.branch_id else None,
        "branch_name": branch_name,
        "branch_address": getattr(new_course.branch, 'address_line', "") if new_course.branch else (inst.location or ""),
        "branch_phone": getattr(new_course.branch, 'phone', "") if new_course.branch else (inst.manager_phone or "")
    }

@router.patch("/{course_id}/toggle/")
def toggle_course_publish(course_id: str, db: Session = Depends(get_db)):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الكورس غير موجود!"
        )
        
    course.is_published = not course.is_published
    db.commit()
    return {
        "status": "success",
        "is_published": course.is_published
    }

class CourseUpdate(BaseModel):
    title: Optional[str] = None
    image_url: Optional[str] = None
    description: Optional[str] = None
    instructor_name: Optional[str] = None
    price: Optional[float] = None
    seats_available: Optional[int] = None
    registration_deadline: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    class_time: Optional[str] = None
    category_name: Optional[str] = None
    
    branch_id: Optional[str] = None
    # Advanced Phase 3/6 Fields
    program_id: Optional[str] = None
    level_id: Optional[str] = None
    curriculum_id: Optional[str] = None
    language_id: Optional[str] = None
    period: Optional[str] = None
    is_intensive: Optional[bool] = None
    attendance_type: Optional[str] = None
    online_meeting_platform: Optional[str] = None
    max_online_students: Optional[int] = None

@router.put("/{course_id}/")
def update_course(course_id: str, course_data: CourseUpdate, db: Session = Depends(get_db)):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الكورس غير موجود!"
        )
        
    if course_data.image_url is not None:
        course.image_url = course_data.image_url
    if course_data.title is not None:
        course.title = course_data.title
    if course_data.description is not None:
        course.description = course_data.description
    if course_data.instructor_name is not None:
        course.instructor_name = course_data.instructor_name
    if course_data.price is not None:
        course.price = course_data.price
    if course_data.seats_available is not None:
        course.seats_available = course_data.seats_available
    if course_data.registration_deadline is not None:
        course.registration_deadline = course_data.registration_deadline
    if course_data.start_date is not None:
        course.start_date = course_data.start_date
    if course_data.end_date is not None:
        course.end_date = course_data.end_date
    if course_data.class_time is not None:
        course.class_time = course_data.class_time
    if course_data.period is not None:
        course.period = course_data.period
    if course_data.is_intensive is not None:
        course.is_intensive = course_data.is_intensive
    if course_data.attendance_type is not None:
        course.attendance_type = course_data.attendance_type
    if course_data.online_meeting_platform is not None:
        course.online_meeting_platform = course_data.online_meeting_platform
    if course_data.max_online_students is not None:
        course.max_online_students = course_data.max_online_students
    if course_data.branch_id is not None:
        import uuid
        course.branch_id = uuid.UUID(course_data.branch_id) if course_data.branch_id and course_data.branch_id.strip() else None
        
    # Link Phase 3/6 updates
    if course_data.program_id is not None:
        course.program_id = course_data.program_id
    if course_data.level_id is not None:
        course.level_id = course_data.level_id
    if course_data.curriculum_id is not None:
        course.curriculum_id = course_data.curriculum_id
    if course_data.language_id is not None:
        course.language_id = course_data.language_id
        
    if course_data.category_name is not None:
        course.category_name = course_data.category_name
        parent_category_name = course_data.category_name.split(" - ")[0]
        cat = db.query(Category).filter(Category.name_ar == parent_category_name).first()
        if cat:
            course.category_id = cat.id
        
    db.commit()
    db.refresh(course)
    
    branch_name = course.branch.name_ar if course.branch else "المقر الرئيسي"
    return {
        "status": "success",
        "course": {
            "id": str(course.id),
            "title": course.title,
            "description": course.description,
            "instructor_name": course.instructor_name,
            "price": float(course.price),
            "image": course.image_url,
            "is_published": course.is_published,
            "seats_available": course.seats_available,
            "registration_deadline": course.registration_deadline,
            "start_date": course.start_date,
            "end_date": course.end_date,
            "class_time": course.class_time,
            "time": course.class_time,
            "is_intensive": bool(course.is_intensive) if course.is_intensive is not None else False,
            "attendance_type": getattr(course, "attendance_type", "in_person") or "in_person",
            "online_meeting_platform": getattr(course, "online_meeting_platform", "khatwa_meet") or "khatwa_meet",
            "max_online_students": getattr(course, "max_online_students", 100) or 100,
            "category_name": course.category_name or "",
            "branch_id": str(course.branch_id) if course.branch_id else None,
            "branch_name": branch_name,
            "branch_address": getattr(course.branch, 'address_line', "") if course.branch else "",
            "branch_phone": getattr(course.branch, 'phone', "") if course.branch else ""
        }
    }

@router.delete("/{course_id}/")
def delete_course(course_id: str, db: Session = Depends(get_db)):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الكورس غير موجود!"
        )
        
    try:
        db.delete(course)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حذف الكورس: {str(e)}"
        )
        
    return {
        "status": "success",
        "message": "تم حذف الكورس بنجاح!"
    }

# =========================================================================
# COURSE PROGRAMS (البرامج التدريبية والدبلومات للمعاهد)
# =========================================================================

class ProgramCreate(BaseModel):
    institute_id: Optional[str] = None
    institute_slug: Optional[str] = None
    name_ar: str
    category_id: Optional[str] = None
    language_id: Optional[str] = None
    duration_months: Optional[int] = 6
    price: Optional[float] = 0.0
    description_ar: Optional[str] = ""
    program_type: Optional[str] = "professional"

class ProgramUpdate(BaseModel):
    name_ar: Optional[str] = None
    category_id: Optional[str] = None
    duration_months: Optional[int] = None
    price: Optional[float] = None
    description_ar: Optional[str] = None
    program_type: Optional[str] = None

class ProgramRejectionPayload(BaseModel):
    rejection_reason: Optional[str] = "البيانات المقدمة غير كافية أو غير مطابقة"

@router.get("/programs/all")
def get_all_programs(
    institute_id: Optional[str] = None,
    institute_slug: Optional[str] = None,
    category_id: Optional[str] = None,
    include_pending: bool = False,
    db: Session = Depends(get_db)
):
    query = db.query(CourseProgram)
    if not include_pending:
        query = query.filter(CourseProgram.status.in_(["active", "approved"]))
    else:
        query = query.filter(CourseProgram.status != "deleted")

    target_inst = None
    if institute_id:
        try:
            inst_uuid = uuid.UUID(institute_id)
            target_inst = db.query(Institute).filter(Institute.id == inst_uuid).first()
        except ValueError:
            target_inst = db.query(Institute).filter(Institute.slug == institute_id).first()

    if not target_inst and institute_slug:
        target_inst = db.query(Institute).filter(Institute.slug == institute_slug).first()

    if target_inst:
        query = query.filter(CourseProgram.institute_id == target_inst.id)

    if category_id:
        try:
            cat_uuid = uuid.UUID(category_id)
            query = query.filter(CourseProgram.category_id == cat_uuid)
        except ValueError:
            pass

    programs = query.order_by(CourseProgram.created_at.desc()).all()
    res = []
    for p in programs:
        inst = db.query(Institute).filter(Institute.id == p.institute_id).first() if p.institute_id else None
        cat = db.query(Category).filter(Category.id == p.category_id).first() if p.category_id else None
        res.append({
            "id": str(p.id),
            "institute_id": str(p.institute_id) if p.institute_id else None,
            "institute_name": inst.name if inst else "عام",
            "category_id": str(p.category_id) if p.category_id else None,
            "category_name": cat.name_ar if cat else "عام",
            "name": p.name_ar,
            "name_ar": p.name_ar,
            "duration_months": p.duration_months or 6,
            "price": float(p.price) if p.price is not None else 0.0,
            "description_ar": p.description_ar or "",
            "program_type": p.program_type or "professional",
            "status": p.status or "pending",
            "rejection_reason": getattr(p, "rejection_reason", "") or "",
            "created_at": p.created_at.isoformat() if hasattr(p, "created_at") and p.created_at else ""
        })
    return res

@router.post("/programs/")
@router.post("/programs")
def create_program(data: ProgramCreate, db: Session = Depends(get_db)):
    inst = None
    target_id = (data.institute_id or "").strip()
    if target_id:
        try:
            inst_uuid = uuid.UUID(target_id)
            inst = db.query(Institute).filter(Institute.id == inst_uuid).first()
        except Exception:
            pass
        if not inst:
            inst = db.query(Institute).filter(Institute.slug == target_id).first()

    if not inst and data.institute_slug:
        inst = db.query(Institute).filter(Institute.slug == data.institute_slug.strip()).first()

    if not inst:
        # Fallback to the first institute in DB
        inst = db.query(Institute).first()

    if not inst:
        raise HTTPException(status_code=404, detail="المعهد غير موجود أو لا توجد معاهد مسجلة!")

    # Resolve category
    cat_id = None
    if data.category_id:
        try:
            cat_id = uuid.UUID(data.category_id)
        except Exception:
            pass
    if not cat_id:
        # Fallback to first category
        first_cat = db.query(Category).first()
        if first_cat:
            cat_id = first_cat.id

    prog_slug = f"prog-{uuid.uuid4().hex[:8]}"
    new_prog = CourseProgram(
        id=uuid.uuid4(),
        institute_id=inst.id,
        category_id=cat_id,
        name_ar=data.name_ar.strip(),
        slug=prog_slug,
        duration_months=data.duration_months or 6,
        price=data.price or 0.0,
        description_ar=data.description_ar or "",
        program_type=data.program_type or "professional",
        status="pending" # Starts pending Super Admin confirmation
    )
    db.add(new_prog)

    # Automatically create SuperAdminRequest for general review
    try:
        from app.models.tables import SuperAdminRequest
        admin_req = SuperAdminRequest(
            institute_id=inst.id,
            request_type="program_approval",
            title=f"طلب اعتماد برنامج تدريبي جديد: {new_prog.name_ar} ({inst.name})",
            details=f"المعهد: {inst.name}\nطلب اعتماد برنامج تدريبي: '{new_prog.name_ar}' | المدة: {new_prog.duration_months} أشهر | الرسوم: {new_prog.price} ر.ي | معرف البرنامج: {new_prog.id}",
            status="pending"
        )
        db.add(admin_req)
    except Exception as req_err:
        print(f"Warning: Failed to create SuperAdminRequest for program: {req_err}")

    try:
        db.commit()
        db.refresh(new_prog)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل إضافة البرنامج التدريبي: {str(e)}")

    return {
        "status": "success",
        "message": f"تم إرسال طلب إضافة البرنامج التدريبي '{new_prog.name_ar}' للإدارة العامة للمنصة للاعتماد والتأكيد بنجاح!",
        "program": {
            "id": str(new_prog.id),
            "name_ar": new_prog.name_ar,
            "duration_months": new_prog.duration_months,
            "price": float(new_prog.price) if new_prog.price else 0.0,
            "institute_name": inst.name,
            "status": new_prog.status
        }
    }

# =========================================================================
# SUPER ADMIN PROGRAM APPROVAL ENDPOINTS
# =========================================================================

@router.get("/admin/programs/requests/")
@router.get("/admin/programs/requests")
def get_admin_program_requests(status_filter: Optional[str] = "all", db: Session = Depends(get_db)):
    """Super Admin endpoint to list all institute training program requests."""
    query = db.query(CourseProgram).filter(
        CourseProgram.institute_id.isnot(None),
        CourseProgram.status != "deleted"
    )

    if status_filter and status_filter != "all":
        query = query.filter(CourseProgram.status == status_filter)

    programs = query.order_by(CourseProgram.created_at.desc()).all()
    results = []
    for p in programs:
        inst = db.query(Institute).filter(Institute.id == p.institute_id).first() if p.institute_id else None
        cat = db.query(Category).filter(Category.id == p.category_id).first() if p.category_id else None
        results.append({
            "id": str(p.id),
            "institute_id": str(p.institute_id) if p.institute_id else "",
            "institute_name": inst.name if inst else "معهد غير معروف",
            "institute_logo": inst.logo_url if inst else "",
            "category_id": str(p.category_id) if p.category_id else "",
            "category_name": cat.name_ar if cat else "عام",
            "name": p.name_ar,
            "name_ar": p.name_ar,
            "duration_months": p.duration_months or 6,
            "price": float(p.price) if p.price is not None else 0.0,
            "description_ar": p.description_ar or "",
            "program_type": p.program_type or "professional",
            "status": p.status or "pending",
            "rejection_reason": getattr(p, "rejection_reason", "") or "",
            "created_at": p.created_at.isoformat() if p.created_at else ""
        })
    return results

@router.patch("/admin/programs/{program_id}/approve")
@router.patch("/admin/programs/{program_id}/approve/")
def approve_program(program_id: str, db: Session = Depends(get_db)):
    """Super Admin approves a training program, publishing it to students."""
    try:
        p_uuid = uuid.UUID(program_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف البرنامج غير صالح!")

    prog = db.query(CourseProgram).filter(CourseProgram.id == p_uuid).first()
    if not prog:
        raise HTTPException(status_code=404, detail="البرنامج التدريبي غير موجود!")

    prog.status = "approved"
    prog.rejection_reason = None

    # Update matching SuperAdminRequest
    try:
        from app.models.tables import SuperAdminRequest
        reqs = db.query(SuperAdminRequest).filter(
            SuperAdminRequest.institute_id == prog.institute_id,
            SuperAdminRequest.request_type == "program_approval",
            SuperAdminRequest.details.contains(str(prog.id))
        ).all()
        for r in reqs:
            r.status = "approved"
    except Exception:
        pass

    db.commit()
    db.refresh(prog)

    # Send persistent announcement / notification to institute
    try:
        from app.models.tables import SuperAdminRequest
        ann = SuperAdminRequest(
            institute_id=prog.institute_id,
            request_type="broadcast_announcement",
            title=f"تم اعتماد برنامجكم التدريبي ({prog.name_ar}) 🟢",
            details=f"تهانينا! تمت مراجعة واعتماد البرنامج التدريبي '{prog.name_ar}' بنجاح من قبل المشرف العام للمنصة، وأصبح الآن متاحاً وظاهراً للطلاب في تطبيق خطوة.",
            status="approved"
        )
        db.add(ann)
        db.commit()
    except Exception:
        pass

    return {
        "status": "success",
        "message": f"تم اعتماد البرنامج التدريبي '{prog.name_ar}' بنجاح ونشره للطلاب!",
        "program_id": str(prog.id),
        "program_status": prog.status
    }

@router.patch("/admin/programs/{program_id}/reject")
@router.patch("/admin/programs/{program_id}/reject/")
def reject_program(program_id: str, payload: ProgramRejectionPayload, db: Session = Depends(get_db)):
    """Super Admin rejects a training program with a reason."""
    try:
        p_uuid = uuid.UUID(program_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف البرنامج غير صالح!")

    prog = db.query(CourseProgram).filter(CourseProgram.id == p_uuid).first()
    if not prog:
        raise HTTPException(status_code=404, detail="البرنامج التدريبي غير موجود!")

    reason = (payload.rejection_reason or "البيانات المقدمة غير كافية أو غير مطابقة").strip()
    prog.status = "rejected"
    prog.rejection_reason = reason

    # Update matching SuperAdminRequest
    try:
        from app.models.tables import SuperAdminRequest
        reqs = db.query(SuperAdminRequest).filter(
            SuperAdminRequest.institute_id == prog.institute_id,
            SuperAdminRequest.request_type == "program_approval",
            SuperAdminRequest.details.contains(str(prog.id))
        ).all()
        for r in reqs:
            r.status = "rejected"
    except Exception:
        pass

    db.commit()
    db.refresh(prog)

    # Send persistent alert to institute manager
    try:
        from app.models.tables import SuperAdminRequest
        ann = SuperAdminRequest(
            institute_id=prog.institute_id,
            request_type="broadcast_announcement",
            title=f"تنبيه بخصوص طلب اعتماد البرنامج ({prog.name_ar}) 🔴",
            details=f"نود إشعاركم بأنه تم رفض طلب اعتماد البرنامج التدريبي '{prog.name_ar}' من قبل إدارة المنصة.\nسبب الرفض: {reason}\nيرجى مراجعة تفاصيل البرنامج وإعادة المحاولة.",
            status="rejected"
        )
        db.add(ann)
        db.commit()
    except Exception:
        pass

    return {
        "status": "success",
        "message": f"تم رفض طلب اعتماد البرنامج: {reason}",
        "program_id": str(prog.id),
        "program_status": prog.status
    }

@router.patch("/admin/programs/{program_id}/archive")
@router.patch("/admin/programs/{program_id}/archive/")
def archive_program(program_id: str, db: Session = Depends(get_db)):
    """Super Admin archives a training program."""
    try:
        p_uuid = uuid.UUID(program_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف البرنامج غير صالح!")

    prog = db.query(CourseProgram).filter(CourseProgram.id == p_uuid).first()
    if not prog:
        raise HTTPException(status_code=404, detail="البرنامج التدريبي غير موجود!")

    prog.status = "archived"
    db.commit()
    db.refresh(prog)

    return {
        "status": "success",
        "message": f"تم نقل البرنامج التدريبي '{prog.name_ar}' إلى الأرشيف بنجاح!",
        "program_id": str(prog.id),
        "program_status": prog.status
    }

@router.patch("/admin/programs/{program_id}/restore")
@router.patch("/admin/programs/{program_id}/restore/")
def restore_program(program_id: str, db: Session = Depends(get_db)):
    """Super Admin restores an archived training program."""
    try:
        p_uuid = uuid.UUID(program_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف البرنامج غير صالح!")

    prog = db.query(CourseProgram).filter(CourseProgram.id == p_uuid).first()
    if not prog:
        raise HTTPException(status_code=404, detail="البرنامج التدريبي غير موجود!")

    prog.status = "approved"
    db.commit()
    db.refresh(prog)

    return {
        "status": "success",
        "message": f"تم استعادة البرنامج التدريبي '{prog.name_ar}' من الأرشيف بنجاح!",
        "program_id": str(prog.id),
        "program_status": prog.status
    }

@router.put("/programs/{program_id}/")
@router.put("/programs/{program_id}")
def update_program(program_id: str, data: ProgramUpdate, db: Session = Depends(get_db)):
    """Update training program details."""
    try:
        prog_uuid = uuid.UUID(program_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف البرنامج غير صالح!")

    prog = db.query(CourseProgram).filter(CourseProgram.id == prog_uuid).first()
    if not prog:
        raise HTTPException(status_code=404, detail="البرنامج التدريبي غير موجود!")

    if data.name_ar is not None and data.name_ar.strip():
        prog.name_ar = data.name_ar.strip()
    if data.duration_months is not None:
        prog.duration_months = data.duration_months
    if data.price is not None:
        prog.price = data.price
    if data.description_ar is not None:
        prog.description_ar = data.description_ar.strip()
    if data.program_type is not None:
        prog.program_type = data.program_type
    if data.category_id is not None and data.category_id.strip():
        try:
            prog.category_id = uuid.UUID(data.category_id)
        except Exception:
            pass

    # If it was rejected, editing resets it to pending review
    if prog.status == "rejected":
        prog.status = "pending"
        prog.rejection_reason = None

    try:
        db.commit()
        db.refresh(prog)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل تحديث البرنامج التدريبي: {str(e)}")

    return {
        "status": "success",
        "message": f"تم تحديث بيانات البرنامج التدريبي '{prog.name_ar}' بنجاح!",
        "program": {
            "id": str(prog.id),
            "name_ar": prog.name_ar,
            "duration_months": prog.duration_months,
            "price": float(prog.price) if prog.price else 0.0,
            "description_ar": prog.description_ar or "",
            "program_type": prog.program_type,
            "status": prog.status
        }
    }

@router.patch("/programs/{program_id}/toggle-pause/")
@router.patch("/programs/{program_id}/toggle-pause")
def toggle_pause_program(program_id: str, db: Session = Depends(get_db)):
    """Toggle pause/resume for a training program."""
    try:
        prog_uuid = uuid.UUID(program_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف البرنامج غير صالح!")

    prog = db.query(CourseProgram).filter(CourseProgram.id == prog_uuid).first()
    if not prog:
        raise HTTPException(status_code=404, detail="البرنامج غير موجود!")

    if prog.status == "paused":
        prog.status = "approved"
        msg = f"تم استئناف وتفعيل البرنامج التدريبي '{prog.name_ar}' بنجاح!"
    else:
        prog.status = "paused"
        msg = f"تم إيقاف البرنامج التدريبي '{prog.name_ar}' مؤقتاً."

    try:
        db.commit()
        db.refresh(prog)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل تغيير حالة البرنامج: {str(e)}")

    return {
        "status": "success",
        "message": msg,
        "program_id": str(prog.id),
        "program_status": prog.status
    }

@router.delete("/programs/{program_id}/")
@router.delete("/programs/{program_id}")
def delete_program(program_id: str, db: Session = Depends(get_db)):
    try:
        prog_uuid = uuid.UUID(program_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف البرنامج غير صالح!")

    prog = db.query(CourseProgram).filter(CourseProgram.id == prog_uuid).first()
    if not prog:
        raise HTTPException(status_code=404, detail="البرنامج غير موجود!")

    try:
        db.delete(prog)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل حذف البرنامج: {str(e)}")

    return {"status": "success", "message": "تم حذف البرنامج التدريبي بنجاح!"}
