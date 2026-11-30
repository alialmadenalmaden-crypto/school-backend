import math
import uuid
import logging
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, func, desc

from app.models.tables import (
    Course, Institute, InstituteBranch, Category, 
    Student, Booking, SystemSetting
)

logger = logging.getLogger(__name__)

def calculate_haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Earth radius in kilometers = 6371.0"""
    R = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = math.sin(d_lat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

# =========================================================================
# Tool 1: search_courses
# =========================================================================
def search_courses(
    db: Session, 
    query: Optional[str] = None, 
    category: Optional[str] = None, 
    institute: Optional[str] = None, 
    level: Optional[str] = None,
    min_price: Optional[float] = None, 
    max_price: Optional[float] = None, 
    limit: int = 5,
    **kwargs
) -> Dict[str, Any]:
    try:
        q = db.query(Course).filter(Course.is_published == True)
        
        if query and query.strip():
            kw = f"%{query.strip()}%"
            q = q.filter(or_(Course.title.ilike(kw), Course.description.ilike(kw), Course.category_name.ilike(kw)))
            
        if category and category.strip():
            kw_cat = f"%{category.strip()}%"
            q = q.filter(Course.category_name.ilike(kw_cat))
            
        if institute and institute.strip():
            kw_inst = f"%{institute.strip()}%"
            q = q.join(Course.institute).filter(Institute.name.ilike(kw_inst))
            
        if min_price is not None:
            q = q.filter(Course.price >= min_price)
            
        if max_price is not None:
            q = q.filter(Course.price <= max_price)
            
        courses = q.limit(limit).all()
        
        result_list = []
        cards = []
        for c in courses:
            inst_name = c.institute.name if c.institute else "معهد معتمد"
            item = {
                "course_id": str(c.id),
                "title": c.title,
                "price": float(c.price) if c.price else 0.0,
                "institute_name": inst_name,
                "category_name": c.category_name or (c.category.name_ar if c.category else "عام"),
                "period": "مسائي" if c.period == "evening" else "صباحي" if c.period == "morning" else (c.period or "مرن"),
                "class_time": c.class_time or "08:00 - 10:00",
                "seats_available": c.seats_available or 0,
                "start_date": c.start_date or "قريباً",
                "description": c.description[:120] if c.description else "",
                "image_url": c.image_url or (c.institute.logo_url if c.institute else None)
            }
            result_list.append(item)
            cards.append({
                "type": "course",
                "id": str(c.id),
                "title": c.title,
                "subtitle": inst_name,
                "price": f"{float(c.price):,.0f} ر.ي" if c.price else "مجاني",
                "badge": item["period"],
                "image_url": item["image_url"],
                "action_type": "view_course"
            })
            
        return {
            "found_count": len(result_list),
            "courses": result_list,
            "_cards": cards
        }
    except Exception as e:
        logger.error(f"Error in search_courses: {e}")
        return {"error": str(e), "courses": []}

# =========================================================================
# Tool 2: get_course_details
# =========================================================================
def get_course_details(
    db: Session, 
    course_id: Optional[str] = None, 
    course_title: Optional[str] = None, 
    **kwargs
) -> Dict[str, Any]:
    try:
        course = None
        if course_id:
            try:
                c_uuid = uuid.UUID(course_id)
                course = db.query(Course).filter(Course.id == c_uuid).first()
            except Exception:
                pass
                
        if not course and course_title:
            kw = f"%{course_title.strip()}%"
            course = db.query(Course).filter(Course.title.ilike(kw)).first()
            
        if not course:
            return {"found": False, "message": "لم يتم العثور على الدورة المطلوبة في قاعدة البيانات."}
            
        inst = course.institute
        data = {
            "course_id": str(course.id),
            "title": course.title,
            "description": course.description or "لا يوجد وصف متوفر حالياً.",
            "price": float(course.price) if course.price else 0.0,
            "instructor_name": course.instructor_name or "نخبة من المدربين المعتمدين",
            "institute_name": inst.name if inst else "معهد معتمد",
            "institute_location": inst.location if inst else "صنعاء",
            "period": "مسائي" if course.period == "evening" else "صباحي" if course.period == "morning" else "مرن",
            "class_time": course.class_time or "08:00 - 10:00",
            "seats_available": course.seats_available or 0,
            "start_date": course.start_date or "تحدد لاحقاً",
            "end_date": course.end_date or "تحدد لاحقاً",
            "registration_deadline": course.registration_deadline or "مفتوح حتى اكتمال المقاعد",
            "image_url": course.image_url or (inst.logo_url if inst else None)
        }
        card = {
            "type": "course",
            "id": str(course.id),
            "title": course.title,
            "subtitle": inst.name if inst else "معهد معتمد",
            "price": f"{data['price']:,.0f} ر.ي",
            "badge": data["period"],
            "image_url": data["image_url"],
            "action_type": "view_course"
        }
        return {"found": True, "details": data, "_cards": [card]}
    except Exception as e:
        logger.error(f"Error in get_course_details: {e}")
        return {"error": str(e)}

# =========================================================================
# Tool 3: search_institutes
# =========================================================================
def search_institutes(
    db: Session, 
    query: Optional[str] = None, 
    city: Optional[str] = None, 
    district: Optional[str] = None, 
    category: Optional[str] = None, 
    limit: int = 5,
    **kwargs
) -> Dict[str, Any]:
    try:
        q = db.query(Institute).filter(Institute.is_active == True)
        
        if query and query.strip():
            kw = f"%{query.strip()}%"
            q = q.filter(or_(Institute.name.ilike(kw), Institute.slug.ilike(kw), Institute.location.ilike(kw)))
            
        if city and city.strip():
            kw_city = f"%{city.strip()}%"
            q = q.filter(Institute.location.ilike(kw_city))
            
        if category and category.strip():
            kw_cat = f"%{category.strip()}%"
            q = q.filter(Institute.category.ilike(kw_cat))
            
        institutes = q.limit(limit).all()
        result_list = []
        cards = []
        
        for inst in institutes:
            item = {
                "institute_id": str(inst.id),
                "name": inst.name,
                "category": inst.category or "عام",
                "location": inst.location or "صنعاء",
                "phone": inst.manager_phone or "",
                "about": getattr(inst, 'about_us', '') or '',
                "features": getattr(inst, 'features', '') or '',
                "logo_url": inst.logo_url
            }
            result_list.append(item)
            cards.append({
                "type": "institute",
                "id": str(inst.id),
                "title": inst.name,
                "subtitle": f"{item['category']} • {item['location']}",
                "badge": item["category"],
                "image_url": inst.logo_url,
                "phone": inst.manager_phone,
                "action_type": "view_institute"
            })
            
        return {
            "found_count": len(result_list),
            "institutes": result_list,
            "_cards": cards
        }
    except Exception as e:
        logger.error(f"Error in search_institutes: {e}")
        return {"error": str(e), "institutes": []}

# =========================================================================
# Tool 4: get_institute_details
# =========================================================================
def get_institute_details(
    db: Session, 
    institute_id: Optional[str] = None, 
    institute_name: Optional[str] = None, 
    **kwargs
) -> Dict[str, Any]:
    try:
        inst = None
        if institute_id:
            try:
                i_uuid = uuid.UUID(institute_id)
                inst = db.query(Institute).filter(Institute.id == i_uuid).first()
            except Exception:
                pass
                
        if not inst and institute_name:
            kw = f"%{institute_name.strip()}%"
            inst = db.query(Institute).filter(Institute.name.ilike(kw)).first()
            
        if not inst:
            return {"found": False, "message": "لم يتم العثور على المعهد في قاعدة البيانات."}
            
        # Get branches
        branches = []
        if inst.branches:
            for b in inst.branches:
                branches.append({
                    "name": b.name_ar or b.name_en or "فرع رئيسي",
                    "address": b.address_line or inst.location or "",
                    "phone": b.phone or inst.manager_phone or ""
                })
                
        # Get active courses sample
        courses_sample = []
        for c in inst.courses[:6]:
            if c.is_published:
                courses_sample.append({
                    "id": str(c.id),
                    "title": c.title,
                    "price": float(c.price) if c.price else 0.0
                })
                
        data = {
            "institute_id": str(inst.id),
            "name": inst.name,
            "category": inst.category or "عام",
            "location": inst.location or "صنعاء",
            "phone": inst.manager_phone or "",
            "about_us": getattr(inst, 'about_us', '') or '',
            "features": getattr(inst, 'features', '') or '',
            "accreditations": getattr(inst, 'accreditations', '') or '',
            "branches": branches,
            "total_courses": len(inst.courses),
            "sample_courses": courses_sample,
            "logo_url": inst.logo_url
        }
        card = {
            "type": "institute",
            "id": str(inst.id),
            "title": inst.name,
            "subtitle": f"{data['category']} • {data['location']}",
            "badge": f"{len(inst.courses)} دورات",
            "image_url": inst.logo_url,
            "phone": inst.manager_phone,
            "action_type": "view_institute"
        }
        return {"found": True, "details": data, "_cards": [card]}
    except Exception as e:
        logger.error(f"Error in get_institute_details: {e}")
        return {"error": str(e)}

# =========================================================================
# Tool 5: get_course_schedule
# =========================================================================
def get_course_schedule(
    db: Session, 
    course_id: Optional[str] = None, 
    course_title: Optional[str] = None, 
    **kwargs
) -> Dict[str, Any]:
    try:
        course = None
        if course_id:
            try:
                c_uuid = uuid.UUID(course_id)
                course = db.query(Course).filter(Course.id == c_uuid).first()
            except Exception:
                pass
                
        if not course and course_title:
            kw = f"%{course_title.strip()}%"
            course = db.query(Course).filter(Course.title.ilike(kw)).first()
            
        if not course:
            return {"found": False, "message": "لم يتم العثور على الدورة لمعرفة جدولها ومواعيدها."}
            
        schedule = {
            "title": course.title,
            "institute": course.institute.name if course.institute else "معهد معتمد",
            "period": "مسائية" if course.period == "evening" else "صباحية" if course.period == "morning" else "مرنة",
            "class_time": course.class_time or "08:00 - 10:00",
            "start_date": course.start_date or "تحدد لاحقاً",
            "end_date": course.end_date or "تحدد لاحقاً",
            "registration_deadline": course.registration_deadline or "حتى اكتمال المقاعد",
            "seats_available": course.seats_available or 0
        }
        return {"found": True, "schedule": schedule}
    except Exception as e:
        logger.error(f"Error in get_course_schedule: {e}")
        return {"error": str(e)}

# =========================================================================
# Tool 6: get_my_bookings
# =========================================================================
def get_my_bookings(
    db: Session, 
    student_id: Optional[str] = None, 
    **kwargs
) -> Dict[str, Any]:
    if not student_id or student_id in ["guest", "none"]:
        return {
            "authenticated": False,
            "message": "عزيزي الطالب، يجب تسجيل الدخول إلى حسابك للاطلاع على حجوزاتك المسجلة وحالتها."
        }
        
    try:
        s_uuid = None
        try:
            s_uuid = uuid.UUID(student_id)
        except Exception:
            pass
            
        q = db.query(Booking)
        if s_uuid:
            q = q.filter(Booking.student_id == s_uuid)
        else:
            q = q.filter(Booking.student_phone == student_id)
            
        bookings = q.order_by(desc(Booking.created_at)).all()
        
        result_list = []
        cards = []
        status_map = {
            "pending": "قيد المراجعة",
            "confirmed": "مؤكد",
            "cancelled": "ملغي",
            "rejected": "مرفوض"
        }
        
        for b in bookings:
            c_title = b.course.title if b.course else "دورة تدريبية"
            inst_name = b.course.institute.name if b.course and b.course.institute else "معهد معتمد"
            st_text = status_map.get(b.payment_status, b.payment_status)
            item = {
                "booking_id": str(b.id),
                "course_title": c_title,
                "institute_name": inst_name,
                "seats": b.seats,
                "payment_status": st_text,
                "payment_method": "محفظة جيب/إلكتروني" if b.payment_method == "electronic" else "نقداً في المعهد",
                "registration_type": "شخصي" if b.registration_type == "personal" else "عائلي",
                "created_at": b.created_at.strftime("%Y-%m-%d %H:%M") if b.created_at else ""
            }
            result_list.append(item)
            cards.append({
                "type": "booking",
                "id": str(b.id),
                "title": c_title,
                "subtitle": f"{inst_name} • {item['payment_method']}",
                "badge": st_text,
                "action_type": "view_booking"
            })
            
        return {
            "authenticated": True,
            "total_bookings": len(result_list),
            "bookings": result_list,
            "_cards": cards
        }
    except Exception as e:
        logger.error(f"Error in get_my_bookings: {e}")
        return {"error": str(e), "bookings": []}

# =========================================================================
# Tool 7: get_booking_details
# =========================================================================
def get_booking_details(
    db: Session, 
    booking_id: str, 
    student_id: Optional[str] = None, 
    **kwargs
) -> Dict[str, Any]:
    try:
        b_uuid = uuid.UUID(booking_id)
        b = db.query(Booking).filter(Booking.id == b_uuid).first()
        if not b:
            return {"found": False, "message": "لم يتم العثور على الحجز المطلوب."}
            
        c_title = b.course.title if b.course else "دورة تدريبية"
        inst_name = b.course.institute.name if b.course and b.course.institute else "معهد معتمد"
        data = {
            "booking_id": str(b.id),
            "course_title": c_title,
            "institute_name": inst_name,
            "student_name": b.student_name,
            "student_phone": b.student_phone,
            "seats": b.seats,
            "registration_type": b.registration_type,
            "payment_method": b.payment_method,
            "payment_status": b.payment_status,
            "transaction_id": b.transaction_id or "لا يوجد",
            "created_at": b.created_at.strftime("%Y-%m-%d %H:%M") if b.created_at else ""
        }
        return {"found": True, "details": data}
    except Exception as e:
        logger.error(f"Error in get_booking_details: {e}")
        return {"error": str(e)}

# =========================================================================
# Tool 8: get_my_profile
# =========================================================================
def get_my_profile(
    db: Session, 
    student_id: Optional[str] = None, 
    **kwargs
) -> Dict[str, Any]:
    if not student_id or student_id in ["guest", "none"]:
        return {
            "authenticated": False,
            "message": "أنت حالياً تتصفح كزائر. سجل دخولك للاستفادة الكاملة من مميزات المنصة وحفظ سجلك التعليمي."
        }
        
    try:
        s_uuid = None
        student = None
        try:
            s_uuid = uuid.UUID(student_id)
            student = db.query(Student).filter(Student.id == s_uuid).first()
        except Exception:
            pass
            
        if not student:
            student = db.query(Student).filter(or_(Student.phone == student_id, Student.email == student_id)).first()
            
        if not student:
            return {"authenticated": False, "message": "لم نتمكن من العثور على بيانات هذا الطالب في النظام."}
            
        bookings_count = len(student.bookings) if student.bookings else 0
        return {
            "authenticated": True,
            "profile": {
                "full_name": student.full_name,
                "email": student.email,
                "phone": student.phone,
                "is_email_verified": student.is_email_verified,
                "total_bookings": bookings_count
            }
        }
    except Exception as e:
        logger.error(f"Error in get_my_profile: {e}")
        return {"error": str(e)}

# =========================================================================
# Tool 9: get_recommended_courses
# =========================================================================
def get_recommended_courses(
    db: Session, 
    student_id: Optional[str] = None, 
    interests: Optional[str] = None, 
    limit: int = 5,
    **kwargs
) -> Dict[str, Any]:
    try:
        q = db.query(Course).filter(Course.is_published == True)
        if interests and interests.strip():
            kw = f"%{interests.strip()}%"
            q = q.filter(or_(Course.title.ilike(kw), Course.description.ilike(kw), Course.category_name.ilike(kw)))
            
        courses = q.order_by(desc(Course.created_at)).limit(limit).all()
        
        result_list = []
        cards = []
        for c in courses:
            inst_name = c.institute.name if c.institute else "معهد معتمد"
            item = {
                "course_id": str(c.id),
                "title": c.title,
                "price": float(c.price) if c.price else 0.0,
                "institute_name": inst_name,
                "category_name": c.category_name or "تخصص معتمد",
                "period": "مسائي" if c.period == "evening" else "صباحي" if c.period == "morning" else "مرن",
                "image_url": c.image_url or (c.institute.logo_url if c.institute else None)
            }
            result_list.append(item)
            cards.append({
                "type": "course",
                "id": str(c.id),
                "title": c.title,
                "subtitle": inst_name,
                "price": f"{float(c.price):,.0f} ر.ي" if c.price else "مجاني",
                "badge": item["period"],
                "image_url": item["image_url"],
                "action_type": "view_course"
            })
            
        return {
            "recommended_count": len(result_list),
            "courses": result_list,
            "_cards": cards
        }
    except Exception as e:
        logger.error(f"Error in get_recommended_courses: {e}")
        return {"error": str(e), "courses": []}

# =========================================================================
# Tool 10: find_nearby_institutes
# =========================================================================
def find_nearby_institutes(
    db: Session, 
    current_lat: Optional[float] = None, 
    current_lon: Optional[float] = None, 
    radius_km: float = 25.0, 
    specialty: Optional[str] = None, 
    limit: int = 5,
    **kwargs
) -> Dict[str, Any]:
    if current_lat is None or current_lon is None:
        return {
            "location_provided": False,
            "message": "لم يتم إرسال إحداثيات الموقع الجغرافي (GPS). يرجى تمكين خدمة الموقع في هاتفك ليتمكن المساعد من حساب المسافة بدقة، أو أخبرني باسم مدينتك لعرض المعاهد المتاحة فيها."
        }
        
    try:
        institutes = db.query(Institute).filter(Institute.is_active == True).all()
        results = []
        cards = []
        
        for inst in institutes:
            if specialty and specialty.strip():
                if specialty.strip().lower() not in (inst.category or "").lower():
                    continue
                    
            # Check main institute coordinates or branch coordinates
            best_dist = None
            lat = getattr(inst, 'latitude', None)
            lon = getattr(inst, 'longitude', None)
            
            if lat is not None and lon is not None:
                try:
                    best_dist = calculate_haversine_distance(current_lat, current_lon, float(lat), float(lon))
                except Exception:
                    pass
                    
            if inst.branches:
                for b in inst.branches:
                    if b.latitude is not None and b.longitude is not None:
                        try:
                            b_dist = calculate_haversine_distance(current_lat, current_lon, float(b.latitude), float(b.longitude))
                            if best_dist is None or b_dist < best_dist:
                                best_dist = b_dist
                        except Exception:
                            pass
                            
            if best_dist is not None and best_dist <= radius_km:
                results.append((best_dist, inst))
                
        # Sort by shortest distance
        results.sort(key=lambda x: x[0])
        
        output_list = []
        for dist, inst in results[:limit]:
            dist_formatted = f"{dist:.1f} كم" if dist >= 1.0 else f"{int(dist * 1000)} متر"
            item = {
                "institute_id": str(inst.id),
                "name": inst.name,
                "category": inst.category or "عام",
                "location": inst.location or "صنعاء",
                "distance_km": round(dist, 2),
                "distance_text": dist_formatted,
                "phone": inst.manager_phone or "",
                "logo_url": inst.logo_url
            }
            output_list.append(item)
            cards.append({
                "type": "institute",
                "id": str(inst.id),
                "title": inst.name,
                "subtitle": f"{item['category']} • {item['location']}",
                "badge": dist_formatted,
                "image_url": inst.logo_url,
                "phone": inst.manager_phone,
                "action_type": "view_institute"
            })
            
        return {
            "location_provided": True,
            "nearby_count": len(output_list),
            "institutes": output_list,
            "_cards": cards
        }
    except Exception as e:
        logger.error(f"Error in find_nearby_institutes: {e}")
        return {"error": str(e), "institutes": []}

# Registry mapping tool names to functions
AVAILABLE_TOOLS = {
    "search_courses": search_courses,
    "get_course_details": get_course_details,
    "search_institutes": search_institutes,
    "get_institute_details": get_institute_details,
    "get_course_schedule": get_course_schedule,
    "get_my_bookings": get_my_bookings,
    "get_booking_details": get_booking_details,
    "get_my_profile": get_my_profile,
    "get_recommended_courses": get_recommended_courses,
    "find_nearby_institutes": find_nearby_institutes
}

# Function Calling Tools Schema for Google Gemini API
GEMINI_TOOLS_DECLARATION = [
    {
        "name": "search_courses",
        "description": "البحث في منصة خُطوة عن الدورات والكورسات المتاحة بالاسم، التخصص، المعهد، أو نطاق السعر.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "كلمة البحث عن الدورة أو الموضوع (مثل بايثون، إنجليزي مكثف)"},
                "category": {"type": "STRING", "description": "القسم أو التخصص (مثل لغات، حاسوب، تقوية)"},
                "institute": {"type": "STRING", "description": "اسم المعهد إن حدده الطالب"},
                "min_price": {"type": "NUMBER", "description": "الحد الأدنى للسعر بالريال اليمني"},
                "max_price": {"type": "NUMBER", "description": "الحد الأقصى للسعر بالريال اليمني"}
            }
        }
    },
    {
        "name": "get_course_details",
        "description": "استرجاع التفاصيل الكاملة لدورة تدريبية محددة: الأسعار، المواعيد، عدد المقاعد، ووصف الدورة.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "course_id": {"type": "STRING", "description": "معرف الدورة (UUID) إن توفر"},
                "course_title": {"type": "STRING", "description": "عنوان أو اسم الدورة للبحث عنه بدقة"}
            }
        }
    },
    {
        "name": "search_institutes",
        "description": "البحث عن المعاهد والمراكز التعليمية المعتمدة بالاسم، المدينة، أو التخصص.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "اسم المعهد أو كلمة مفتاحية"},
                "city": {"type": "STRING", "description": "المدينة أو المحافظة"},
                "category": {"type": "STRING", "description": "مجال التدريب الرئيسي للمعهد"}
            }
        }
    },
    {
        "name": "get_institute_details",
        "description": "عرض بيانات معهد معين: النبذة، الفروع، وسائل التواصل، والمميزات وقائمة دوراته.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "institute_id": {"type": "STRING", "description": "معرف المعهد (UUID)"},
                "institute_name": {"type": "STRING", "description": "اسم المعهد"}
            }
        }
    },
    {
        "name": "get_course_schedule",
        "description": "معرفة جدول الدورة وأوقات المحاضرات الصباحية/المسائية وتاريخ البدء والانتهاء.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "course_id": {"type": "STRING", "description": "معرف الدورة"},
                "course_title": {"type": "STRING", "description": "اسم الدورة"}
            }
        }
    },
    {
        "name": "get_my_bookings",
        "description": "استعراض قائمة الحجوزات الخاصة بالطالب الحالي وحالة الدفع لكل حجز.",
        "parameters": {
            "type": "OBJECT",
            "properties": {}
        }
    },
    {
        "name": "get_booking_details",
        "description": "استرجاع تفاصيل حجز محدد بواسطة رقم الحجز.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "booking_id": {"type": "STRING", "description": "رقم أو معرف الحجز (UUID)"}
            },
            "required": ["booking_id"]
        }
    },
    {
        "name": "get_my_profile",
        "description": "عرض معلومات الحساب الشخصي للطالب (الاسم، البريد، الهاتف، عدد الحجوزات).",
        "parameters": {
            "type": "OBJECT",
            "properties": {}
        }
    },
    {
        "name": "get_recommended_courses",
        "description": "اقتراح دورات تدريبية متميزة للطالب بناءً على اهتماماته الشخصية وتطلعاته المستقبلية.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "interests": {"type": "STRING", "description": "المجال أو الاهتمام مثل برمجة وتطبيقات، لغة إنجليزية، تسويق"}
            }
        }
    },
    {
        "name": "find_nearby_institutes",
        "description": "البحث عن المعاهد الأقرب جغرافياً إلى موقع الطالب الحالي مع حساب المسافة بدقة بالكيلومتر.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "radius_km": {"type": "NUMBER", "description": "نصف قطر البحث بالكيلومتر (افتراضي 25 كم)"},
                "specialty": {"type": "STRING", "description": "تخصص المعهد المطلوب إن وجد"}
            }
        }
    }
]
