import os
import json
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from app.db.session import get_db
from app.models.tables import Course, Institute, InstituteBranch, Category, CourseProgram, SystemSetting
from app.rag import get_relevant_context

logger = logging.getLogger(__name__)

router = APIRouter()

# Request & Response Models
class ChatMessage(BaseModel):
    role: str
    content: str

class AIChatRequest(BaseModel):
    message: str
    history: Optional[List[Dict[str, str]]] = []
    student_id: Optional[str] = None

class RecommendedCourse(BaseModel):
    id: str
    title: str
    institute_name: str
    price: float
    period: Optional[str] = None
    class_time: Optional[str] = None
    image_url: Optional[str] = None

class AIChatResponse(BaseModel):
    status: str
    reply: str
    engine_name: str
    recommended_courses: List[RecommendedCourse] = []
    timestamp: str

DEFAULT_GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")

def get_gemini_key(db: Session) -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key:
        return key
    try:
        setting = db.query(SystemSetting).filter(SystemSetting.key == "gemini_api_key").first()
        if setting and setting.value.strip():
            return setting.value.strip()
    except Exception:
        pass
    return DEFAULT_GEMINI_KEY

def build_knowledge_base(db: Session) -> tuple[str, List[Dict[str, Any]], List[Dict[str, Any]]]:
    courses = db.query(Course).filter(Course.is_published == True).all()
    courses_data = []
    context_lines = []
    
    context_lines.append("=== دليل الدورات والمعاهد المتاحة حالياً في منصة خُطوة (اليمن) ===")
    
    for c in courses:
        inst_name = c.institute.name if c.institute else "معهد شريك معتمد"
        branch_info = ""
        if c.institute and c.institute.branches:
            branch_names = [b.name_ar or b.name_en or "" for b in c.institute.branches if b.name_ar or b.name_en]
            if branch_names:
                branch_info = f" (الفروع: {', '.join(branch_names)})"
                
        price_val = float(c.price) if c.price else 0.0
        period_str = "مسائية" if c.period == "evening" else "صباحية" if c.period == "morning" else "مرنة"
        
        info = (
            f"- دورة: '{c.title}' | المعهد: {inst_name}{branch_info} | "
            f"السعر: {price_val:,.0f} ر.ي | الفترة: {period_str} ({c.class_time or 'غير محدد'}) | "
            f"المقاعد المتاحة: {c.seats_available or 0} مقعد"
        )
        context_lines.append(info)
        
        courses_data.append({
            "id": str(c.id),
            "title": c.title,
            "institute_name": inst_name,
            "price": price_val,
            "period": period_str,
            "class_time": c.class_time,
            "image_url": c.image_url or (c.institute.logo_url if hasattr(c.institute, 'logo_url') else None)
        })

    institutes_data = []
    try:
        institutes = db.query(Institute).filter(Institute.is_active == True).all()
        if institutes:
            context_lines.append("\n=== دليل المعاهد والمراكز التعليمية المعتمدة ===")
            for inst in institutes:
                institutes_data.append({
                    "id": str(inst.id),
                    "name": inst.name,
                    "location": inst.location or "صنعاء",
                    "category": inst.category or "عام",
                    "phone": inst.manager_phone or "",
                    "about": getattr(inst, 'about_us', '') or '',
                    "features": getattr(inst, 'features', '') or '',
                })
                feat = f" | المميزات: {inst.features}" if getattr(inst, 'features', None) else ""
                accr = f" | الاعتمادات: {inst.accreditations}" if getattr(inst, 'accreditations', None) else ""
                about = f" | نبذة: {inst.about_us}" if getattr(inst, 'about_us', None) else ""
                phone = f" | هاتف: {inst.manager_phone}" if inst.manager_phone else ""
                context_lines.append(f"- معهد: '{inst.name}' (التخصص: {inst.category or 'عام'}, الموقع: {inst.location or 'صنعاء'}){phone}{feat}{accr}{about}")
    except Exception as e:
        logger.warning(f"Error loading institutes for knowledge base: {e}")

    return "\n".join(context_lines), courses_data, institutes_data

def find_matching_courses(user_message: str, courses_data: List[Dict[str, Any]]) -> List[RecommendedCourse]:
    q = user_message.lower().strip()
    words = [w for w in q.split() if len(w) > 2]
    matches = []
    
    for c in courses_data:
        title_lower = c["title"].lower()
        inst_lower = c["institute_name"].lower()
        
        score = 0
        for w in words:
            if w in title_lower:
                score += 3
            if w in inst_lower:
                score += 2
                
        if score > 0:
            matches.append((score, RecommendedCourse(**c)))
            
    matches.sort(key=lambda x: x[0], reverse=True)
    return [m[1] for m in matches[:4]]

@router.post("/chat", response_model=AIChatResponse)
def chat_with_ai(request: AIChatRequest, db: Session = Depends(get_db)):
    user_msg = request.message.strip()
    if not user_msg:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رسالة الاستفسار لا يمكن أن تكون فارغة."
        )
        
    knowledge_base, all_courses, all_institutes = build_knowledge_base(db)
    matched_courses = find_matching_courses(user_msg, all_courses)
    
    gemini_api_key = get_gemini_key(db)
    reply_text = ""
    model_name = "Khatwa-Smart-Engine"
    
    system_prompt = f"""أنت "مُرشد خطوة الذكي" (Khatwa AI Smart Advisor)، المستشار الأكاديمي والمهني التوجيهي الذكي لمنصة "خُطوة" التعليمية في الجمهورية اليمنية.
مهمتك:
1. الترحيب بالطالب بأدب وتشجيعه، وتقديم التوجيه الأكاديمي والمهني الأنسب لاحتياجاته.
2. التحدث بلغة عربية سليمة وودودة ومختصرة (فقرتين إلى ثلاث فقرات مركزة).
3. استخدام معلومات الدورات والمعاهد الحقيقية المتاحة في قاعدة بيانات خُطوة أدناه لاقتراح الدورات بأسعارها ومعاهدها.
4. شجع الطالب على حجز مقعده عبر تطبيق خطوة والاستفادة من السداد الميسر عبر المحافظ الإلكترونية ومحفظة "جيب".

{knowledge_base}
"""
    rag_context = get_relevant_context(user_msg)
    if rag_context:
        system_prompt = f"{system_prompt}\n\n{rag_context}"

    if gemini_api_key:
        candidate_models = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash"]
        for c_model in candidate_models:
            try:
                import requests
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{c_model}:generateContent?key={gemini_api_key}"
                
                contents = []
                for h in request.history[-4:]:
                    role = "user" if h.get("role") in ["user", "student"] else "model"
                    contents.append({"role": role, "parts": [{"text": h.get("content", "")}]})
                contents.append({"role": "user", "parts": [{"text": user_msg}]})
                
                payload = {
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": contents,
                    "generationConfig": {"temperature": 0.7, "maxOutputTokens": 600}
                }
                
                r = requests.post(url, json=payload, timeout=12.0)
                if r.status_code == 200:
                    res_data = r.json()
                    candidates = res_data.get("candidates", [])
                    if candidates and "content" in candidates[0]:
                        reply_text = candidates[0]["content"]["parts"][0]["text"].strip()
                        model_name = f"Google-Gemini ({c_model})"
                        break
            except Exception as api_err:
                logger.warning(f"Gemini API model {c_model} failed: {api_err}")
                continue

    # Live Database RAG Engine (Accurate real system response)
    if not reply_text:
        model_name = "Khatwa-Live-RAG-Engine"
        q_lower = user_msg.lower()
        
        if any(w in q_lower for w in ["معهد", "معاهد", "المعاهد"]):
            inst_lines = []
            for inst in all_institutes[:6]:
                loc = f" ({inst['location']})" if inst['location'] else ""
                inst_lines.append(f"🏛️ **{inst['name']}**{loc} - تخصص: {inst['category']}")
            inst_str = "\n".join(inst_lines) if inst_lines else "لا توجد معاهد مسجلة حالياً."
            reply_text = (
                f"أهلاً بك! تضم منصة خُطوة نخبة من أفضل المعاهد والمراكز التعليمية المعتمدة في اليمن:\n\n"
                f"{inst_str}\n\n"
                "يمكنك تصفح دورات أي معهد بالضغط عليه مباشرة من الشاشة الرئيسية، أو إخباري بالتخصص الذي تريده وسأقترح لك الأنسب!"
            )
        elif any(w in q_lower for w in ["دورة", "دورات", "كورس", "كورسات", "برمج", "لغة", "إنجليزي", "تصميم", "محاسبة", "طبي"]):
            if matched_courses:
                matched_titles = [f"📚 **{c.title}** لدى ({c.institute_name}) - الرسوم: {c.price:,.0f} ر.ي ({c.period})" for c in matched_courses]
                courses_str = "\n".join(matched_titles)
                reply_text = (
                    f"بناءً على طلبك، وجدنا لك الدورات المتاحة التالية في المنصة:\n\n"
                    f"{courses_str}\n\n"
                    "يمكنك حجز مقعدك فوراً في أي دورة من خلال الضغط على بطاقة الدورة أدناه!"
                )
            else:
                top_courses = [f"📚 **{c['title']}** في ({c['institute_name']}) - {c['price']:,.0f} ر.ي" for c in all_courses[:4]]
                courses_str = "\n".join(top_courses)
                reply_text = (
                    f"مرحباً بك! لدينا في منصة خُطوة دورات تدريبية معتمدة ومتنوعة:\n\n"
                    f"{courses_str}\n\n"
                    "عن أي مجال تعليمي تفضل أن أساعدك به؟ (لغات، برمجة، إدارة، تصميم...)"
                )
        elif any(w in q_lower for w in ["ذكي", "ذكاء", "من انت", "مين انت", "عرفني", "بوت", "روبوت"]):
            reply_text = (
                "نعم بكل تأكيد! 🤖 أنا 'مُرشد خُطوة الذكي'، مساعدك الأكاديمي والمهني التوجيهي في منصة خُطوة التعليمية في اليمن.\n\n"
                "تم ربطي مباشرة بقاعدة بيانات المعاهد والدورات المعتمدة لأساعدك في:\n"
                "🎯 توجيهك للمسار التعليمي الأنسب لطموحك.\n"
                "📚 تزويدك بتفاصيل الدورات المتاحة ومواعيدها وأسعارها بالريال اليمني.\n"
                "🏛️ استعراض المعاهد والمراكز وفروعها.\n"
                "💳 إرشادك لحجز مقعدك فوراً والدفع بالمحافظ الإلكترونية.\n\n"
                "بماذا تحب أن نبدأ اليوم؟ بإمكانك أن تسألني مثلاً: 'اقترح لي كورس برمجة' أو 'ما هي معاهد اللغات المتاحة؟'!"
            )
        elif any(w in q_lower for w in ["انصح", "محتار", "ايش ادرس", "ماذا ادرس", "توجيه"]):
            reply_text = (
                "يسعدني جداً توجيهك! 🌟 لاختيار التخصص الأنسب لك في اليمن، إليك المجالات الأكثر طلباً:\n\n"
                "💻 **البرمجة وتكنولوجيا المعلومات**: تصميم المواقع، تطبيقات الموبايل، والشبكات.\n"
                "🗣️ **اللغات الأجنبية (الإنجليزية المكثفة)**: متطلب أساسي في كافة الوظائف والمنظمات.\n"
                "🏥 **المجال الطبي والصحي**: دورات التمريض ومساعد صيدلي والإسعافات الأولية.\n"
                "📊 **المجال الإداري والمالي**: المحاسبة وإدارة الأعمال والتسويق الرقمي.\n\n"
                "أخبرني بالمجال الذي يثير اهتمامك وسأعرض لك الدورات المعتمدة حالياً!"
            )
        elif any(w in q_lower for w in ["سعر", "أسعار", "اسعار", "خصم", "تكلفة"]):
            reply_text = (
                "تبدأ أسعار الدورات في منصة خُطوة بأسعار مناسبة جداً للطلاب، وتختلف حسب التخصص ومدة الدورة.\n"
                "كما تدعم المنصة السداد المباشر عبر 10 محافظ إلكترونية يمنية (جيب، ون كاش، فلوسك، كاش...) لتسهيل الحجز الفوري."
            )
        else:
            if matched_courses:
                matched_titles = [f"• **{c.title}** لدى ({c.institute_name}) بسعر {c.price:,.0f} ر.ي" for c in matched_courses]
                courses_str = "\n".join(matched_titles)
                reply_text = (
                    f"شكراً لتواصلك مع مُرشد خطوة الأكاديمي! 💡\n"
                    f"بناءً على استفسارك، إليك أبرز الخيارات المتوفرة لدينا حالياً في النظام:\n\n"
                    f"{courses_str}\n\n"
                    "هل تود تفاصيل أكثر عن أوقات المحاضرات أو حجز مقعدك؟"
                )
            else:
                reply_text = (
                    "أهلاً وسهلاً بك في منصة خُطوة التعليمية! 🌟\n"
                    "أنا مرشدك الذكي، متصل مباشرة بقاعدة بيانات المعاهد والدورات المعتمدة.\n"
                    "يمكنك أن تسألني عن: أسماء المعاهد وفروعها، الدورات المتاحة وأسعارها، أو خطوات التسجيل وحجز المقاعد."
                )

    return AIChatResponse(
        status="success",
        reply=reply_text,
        engine_name=model_name,
        recommended_courses=matched_courses,
        timestamp=datetime.utcnow().isoformat()
    )

@router.get("/status")
def get_ai_status(db: Session = Depends(get_db)):
    key = get_gemini_key(db)
    return {
        "status": "active",
        "gemini_api_configured": bool(key),
        "supported_models": ["Google-Gemini-1.5-Flash", "Khatwa-Live-RAG-Engine"],
        "rag_context_active": True
    }
