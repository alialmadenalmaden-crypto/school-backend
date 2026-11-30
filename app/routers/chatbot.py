import os
import json
import uuid
import logging
import requests
from datetime import datetime
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Header, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import desc
from jose import jwt

from app.db.session import get_db
from app.core.security import SECRET_KEY, ALGORITHM
from app.models.tables import (
    ChatConversation, ChatMessage, Student, SystemSetting
)
from app.services.ai_tools import (
    AVAILABLE_TOOLS, GEMINI_TOOLS_DECLARATION,
    search_courses, search_institutes, calculate_haversine_distance
)
from app.rag import get_relevant_context, retrieve_relevant_snippets

logger = logging.getLogger(__name__)

router = APIRouter()

# =========================================================================
# Request & Response Schemas
# =========================================================================

class ChatCard(BaseModel):
    type: str # course, institute, booking
    id: str
    title: str
    subtitle: Optional[str] = None
    price: Optional[str] = None
    badge: Optional[str] = None
    image_url: Optional[str] = None
    phone: Optional[str] = None
    action_type: str = "view_details"

class SendMessageRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    guest_session_id: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

class SendMessageResponse(BaseModel):
    status: str
    conversation_id: str
    conversation_title: str
    reply: str
    cards: List[Dict[str, Any]] = []
    engine: str
    timestamp: str

class ConversationSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    last_message: Optional[str] = None

class MessageDetail(BaseModel):
    id: str
    role: str
    content: str
    cards: List[Dict[str, Any]] = []
    created_at: str

class ConversationDetail(BaseModel):
    id: str
    title: str
    created_at: str
    messages: List[MessageDetail] = []

class CreateConversationRequest(BaseModel):
    title: Optional[str] = "محادثة جديدة"
    guest_session_id: Optional[str] = None


# =========================================================================
# Helper Functions
# =========================================================================

DEFAULT_GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")

def get_gemini_config(db: Session) -> tuple[str, str]:
    """Retrieve Gemini API key and active model name."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        try:
            setting = db.query(SystemSetting).filter(SystemSetting.key == "gemini_api_key").first()
            if setting and setting.value.strip():
                api_key = setting.value.strip()
        except Exception:
            pass
    if not api_key:
        api_key = DEFAULT_GEMINI_KEY

    model_name = os.getenv("GEMINI_MODEL", "").strip()
    if not model_name:
        try:
            m_setting = db.query(SystemSetting).filter(SystemSetting.key == "gemini_model").first()
            if m_setting and m_setting.value.strip():
                model_name = m_setting.value.strip()
        except Exception:
            pass
    if not model_name:
        model_name = "gemini-3.5-flash"

    return api_key, model_name

def extract_student_id_from_auth(authorization: Optional[str]) -> Optional[str]:
    """Safely extracts student UUID from Bearer token if valid."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ")[1]
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload.get("sub")
    except Exception:
        return None

SYSTEM_PROMPT = """أنت "مُرشد خُطوة الذكي" (Khatwa AI Smart Assistant) — المساعد التوجيهي والأكاديمي والمهني الرسمي لمنصة «خُطوة» التعليمية في الجمهورية اليمنية.
أنت مساعد ذكي هجين (Hybrid AI Assistant):
1. تجيب بلباقة ولغة عربية سليمة وودودة ومختصرة على كافة الأسئلة العامة والتعليمية، وتقدم نصائح للدراسة والتوجيه الأكاديمي والمهني.
2. أنت متصل مباشرة بالنظام الحقيقي لمنصة خُطوة عبر مجموعة من الوظائف (Tools):
   - عندما يسأل الطالب عن دورات أو أسعار أو معاهد أو مواعيد أو حجوزات أو معاهد قريبة، استخدم الوظيفة المناسبة لاسترجاع بيانات حقيقية من قاعدة البيانات.
   - لا تخترع دورات أو معاهد أو أسعاراً من خيالك؛ اعتمد على مخرجات الوظائف.
   - إذا سأل عن معاهد قريبة، استخدم وظيفة find_nearby_institutes.
   - إذا سأل عن حجوزاته، استخدم وظيفة get_my_bookings.
3. لخص الإجابة بنقاط مريحة وجذابة للقراءة (من فقرة إلى ثلاث فقرات)، ووضح للطالب أنه بإمكانه الضغط على البطاقات التفاعلية المعروضة أسفل الرد لعرض التفاصيل وحجز مقعده فوراً والدفع بالمحافظ الإلكترونية (جيب، فلوسك، ون كاش...).
"""


# =========================================================================
# API Endpoints
# =========================================================================

@router.post("/message", response_model=SendMessageResponse)
def send_message(
    payload: SendMessageRequest,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    user_text = payload.message.strip()
    if not user_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="لا يمكن إرسال رسالة فارغة."
        )

    # 1. Resolve student identity
    auth_student_id = extract_student_id_from_auth(authorization)
    student_uuid = None
    if auth_student_id:
        try:
            student_uuid = uuid.UUID(auth_student_id)
        except Exception:
            pass

    # 2. Resolve or create conversation
    conv = None
    if payload.conversation_id:
        try:
            conv_uuid = uuid.UUID(payload.conversation_id)
            conv = db.query(ChatConversation).filter(ChatConversation.id == conv_uuid).first()
        except Exception:
            pass

    if not conv:
        # Title snippet from first message
        first_title = user_text[:35] + ("..." if len(user_text) > 35 else "")
        conv = ChatConversation(
            id=uuid.uuid4(),
            student_id=student_uuid,
            guest_session_id=payload.guest_session_id or ("guest_" + str(uuid.uuid4())[:8]),
            title=first_title
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    # 3. Save User message to DB
    user_msg_db = ChatMessage(
        id=uuid.uuid4(),
        conversation_id=conv.id,
        role="user",
        content=user_text
    )
    db.add(user_msg_db)
    db.commit()

    # 4. Load past messages in this conversation for context
    past_messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .limit(12)
        .all()
    )

    # Build Gemini history contents
    contents: List[Dict[str, Any]] = []
    for m in past_messages[:-1]: # exclude the latest user message which we will format with location context
        role = "user" if m.role == "user" else "model"
        contents.append({"role": role, "parts": [{"text": m.content}]})

    # Append current message with context notes (e.g. location or student info)
    context_notes = []
    if payload.latitude and payload.longitude:
        context_notes.append(f"[الموقع الجغرافي الحالي للطالب: خط العرض {payload.latitude}, خط الطول {payload.longitude}]")
    if auth_student_id:
        context_notes.append(f"[معرف الطالب المسجل في الجلسة: {auth_student_id}]")

    current_prompt = user_text
    if context_notes:
        current_prompt = f"{' '.join(context_notes)}\n{user_text}"

    contents.append({"role": "user", "parts": [{"text": current_prompt}]})

    # 5. Execute Gemini with Function Calling Loop
    api_key, model_name = get_gemini_config(db)
    reply_text = ""
    engine_used = f"Google-Gemini ({model_name})"
    accumulated_cards: List[Dict[str, Any]] = []

    candidate_models = [model_name, "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite", "gemini-flash-latest"]
    # De-duplicate preserving order
    seen_models = set()
    ordered_models = []
    for m in candidate_models:
        if m not in seen_models:
            seen_models.add(m)
            ordered_models.append(m)

    # Retrieve RAG context for user message
    rag_context = get_relevant_context(user_text)
    active_system_prompt = SYSTEM_PROMPT
    if rag_context:
        active_system_prompt = f"{SYSTEM_PROMPT}\n\n{rag_context}"

    if api_key:
        for c_model in ordered_models:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{c_model}:generateContent?key={api_key}"
                req_body = {
                    "system_instruction": {"parts": [{"text": active_system_prompt}]},
                    "contents": contents,
                    "tools": [{"function_declarations": GEMINI_TOOLS_DECLARATION}],
                    "generationConfig": {"temperature": 0.7, "maxOutputTokens": 800}
                }

                res = requests.post(url, json=req_body, timeout=20.0)
                if res.status_code == 200:
                    res_json = res.json()
                    candidates = res_json.get("candidates", [])
                    if candidates and "content" in candidates[0]:
                        parts = candidates[0]["content"].get("parts", [])
                        
                        # Check if model requested a Tool/Function Call
                        function_call = None
                        for p in parts:
                            if "functionCall" in p:
                                function_call = p["functionCall"]
                                break

                        if function_call:
                            fn_name = function_call.get("name")
                            fn_args = function_call.get("args", {})
                            logger.info(f"Gemini requested tool '{fn_name}' with args {fn_args}")

                            tool_fn = AVAILABLE_TOOLS.get(fn_name)
                            tool_result = {}
                            if tool_fn:
                                tool_result = tool_fn(
                                    db=db,
                                    student_id=auth_student_id,
                                    current_lat=payload.latitude,
                                    current_lon=payload.longitude,
                                    **fn_args
                                )
                                # Collect UI cards
                                if "_cards" in tool_result:
                                    accumulated_cards.extend(tool_result.pop("_cards", []))

                            # Send tool execution result back to Gemini for final natural language answer
                            follow_up_contents = list(contents)
                            follow_up_contents.append({
                                "role": "model",
                                "parts": [{"functionCall": {"name": fn_name, "args": fn_args}}]
                            })
                            follow_up_contents.append({
                                "role": "function",
                                "parts": [{
                                    "functionResponse": {
                                        "name": fn_name,
                                        "response": tool_result
                                    }
                                }]
                            })

                            follow_up_body = {
                                "system_instruction": {"parts": [{"text": active_system_prompt}]},
                                "contents": follow_up_contents,
                                "tools": [{"function_declarations": GEMINI_TOOLS_DECLARATION}],
                                "generationConfig": {"temperature": 0.7, "maxOutputTokens": 800}
                            }

                            res2 = requests.post(url, json=follow_up_body, timeout=20.0)
                            if res2.status_code == 200:
                                res2_json = res2.json()
                                c2 = res2_json.get("candidates", [])
                                if c2 and "content" in c2[0]:
                                    p2 = c2[0]["content"].get("parts", [])
                                    if p2 and "text" in p2[0]:
                                        reply_text = p2[0]["text"].strip()
                                        engine_used = f"Google-Gemini-Tools ({c_model})"
                                        break
                        else:
                            # Direct text answer from Gemini
                            if parts and "text" in parts[0]:
                                reply_text = parts[0]["text"].strip()
                                engine_used = f"Google-Gemini ({c_model})"
                                break
            except Exception as api_err:
                logger.warning(f"Gemini API model {c_model} failed: {api_err}")
                continue

    # 6. Fallback Search Engine (Local RAG) if Gemini is unreachable or on Render free tier delay
    if not reply_text:
        engine_used = "Khatwa-Internal-Engine"
        q_lower = user_text.lower()
        
        # Check if RAG knowledge base has a direct high-confidence match
        rag_snippets = retrieve_relevant_snippets(user_text, top_k=1, min_score=4.0)
        if rag_snippets:
            top_s = rag_snippets[0]
            engine_used = f"Khatwa-RAG-KnowledgeBase ({top_s['category']})"
            reply_text = f"💡 **{top_s['title']}**\n\n{top_s['content']}"

        # Check if user asked for nearby institutes
        elif any(w in q_lower for w in ["قريب", "قريبة", "أقرب", "اقرب", "موقعي", "المسافة"]):
            nearby_res = AVAILABLE_TOOLS["find_nearby_institutes"](
                db=db,
                current_lat=payload.latitude,
                current_lon=payload.longitude,
                radius_km=25.0
            )
            accumulated_cards.extend(nearby_res.get("_cards", []))
            if nearby_res.get("nearby_count", 0) > 0:
                inst_lines = [f"• **{i['name']}** - المسافة: {i['distance_text']} ({i['location']})" for i in nearby_res["institutes"]]
                reply_text = (
                    "بناءً على موقعك الجغرافي الحالي، إليك أقرب المعاهد والمراكز التعليمية المعتمدة إليك:\n\n"
                    + "\n".join(inst_lines)
                    + "\n\nيمكنك الضغط على بطاقة المعهد أدناه لمعرفة تفاصيله وتصفح دوراته مباشرة!"
                )
            else:
                reply_text = "لم يتم تحديد موقعك الجغرافي بدقة أو لم يتم العثور على معاهد في هذا النطاق. هل يمكنك إخباري باسم مدينتك أو منطقتك (مثلاً: صنعاء - حدة، أو التحرير) لعرض كافة المعاهد المتاحة فوراً؟ 🗺️"

        elif any(w in q_lower for w in ["حجز", "حجوزاتي", "تسجيلي", "مسجل"]):
            bookings_res = AVAILABLE_TOOLS["get_my_bookings"](db=db, student_id=auth_student_id)
            accumulated_cards.extend(bookings_res.get("_cards", []))
            if bookings_res.get("authenticated") and bookings_res.get("total_bookings", 0) > 0:
                b_lines = [f"• **{b['course_title']}** في ({b['institute_name']}) - الحالة: **{b['payment_status']}**" for b in bookings_res["bookings"]]
                reply_text = (
                    f"أهلاً بك! إليك قائمة حجوزاتك المسجلة في منصة خُطوة ({bookings_res['total_bookings']} حجز):\n\n"
                    + "\n".join(b_lines)
                    + "\n\nيمكنك متابعة حالة الحجز أو الدفع عبر المحافظ الإلكترونية من قسم الحجوزات بالتطبيق."
                )
            elif bookings_res.get("authenticated"):
                reply_text = "ليس لديك أي حجوزات مسجلة حالياً في المنصة. تصفح الدورات المتاحة واحجز مقعدك الأول اليوم!"
            else:
                reply_text = "عزيزي الطالب، يرجى تسجيل الدخول إلى حسابك أولاً لتتمكن من استعراض تفاصيل وحالة حجوزاتك."

        elif any(w in q_lower for w in ["مسار", "انصح", "اقترح", "محتار", "ايش ادرس", "ماذا ادرس", "توجيه", "نصيحة"]):
            rec_res = AVAILABLE_TOOLS["get_recommended_courses"](db=db, interests=user_text, limit=4)
            accumulated_cards.extend(rec_res.get("_cards", []))
            reply_text = (
                "يسعدني جداً توجيهك! 🌟 لاختيار المسار الأكاديمي والمهني الأنسب لك في اليمن، إليك أهم التخصصات الأكثر طلباً:\n\n"
                "💻 **البرمجة وتقنية المعلومات**: تطوير تطبيقات الموبايل والمواقع والذكاء الاصطناعي.\n"
                "🗣️ **اللغات الأجنبية (الإنجليزية المكثفة)**: متطلب أساسي في كافة الشركات والمنظمات.\n"
                "🏥 **المجال الطبي والصحي**: دورات التمريض ومساعد صيدلي والإسعافات الأولية.\n"
                "📊 **المجال المالي والإداري**: المحاسبة الإلكترونية وإدارة الأعمال والتسويق الرقمي.\n\n"
                "إليك بعض الدورات المقترحة لك من معاهد المنصة أدناه، ويمكنك إخباري بأي مجال يثير اهتمامك لأقترح لك الأفضل!"
            )

        elif any(w in q_lower for w in ["معهد", "معاهد", "المعاهد"]):
            inst_res = AVAILABLE_TOOLS["search_institutes"](db=db, query=user_text, limit=4)
            accumulated_cards.extend(inst_res.get("_cards", []))
            if inst_res.get("found_count", 0) > 0:
                lines = [f"🏛️ **{i['name']}** ({i['category']}) - {i['location']}" for i in inst_res["institutes"]]
                reply_text = (
                    "تضم منصة خُطوة التعليمية نخبة من المعاهد والمراكز المعتمدة:\n\n"
                    + "\n".join(lines)
                    + "\n\nاختر أي معهد من البطاقات أدناه لتصفح فروعه وتفاصيل دوراته."
                )
            else:
                reply_text = "أهلاً بك في منصة خُطوة! يمكنك البحث عن أي معهد بالاسم أو التخصص لعرض كافة بياناته ودوراته."

        else:
            # Course search
            course_res = AVAILABLE_TOOLS["search_courses"](db=db, query=user_text, limit=4)
            accumulated_cards.extend(course_res.get("_cards", []))
            if course_res.get("found_count", 0) > 0:
                lines = [f"📚 **{c['title']}** لدى ({c['institute_name']}) - الرسوم: {c['price']:,.0f} ر.ي ({c['period']})" for c in course_res["courses"]]
                reply_text = (
                    "إليك أبرز الدورات التدريبية المتاحة حالياً والمطابقة لطلبك:\n\n"
                    + "\n".join(lines)
                    + "\n\nاضغط على بطاقة الدورة أدناه لعرض تفاصيلها وحجز مقعدك مباشرة!"
                )
            else:
                reply_text = (
                    "مرحباً بك في منصة خُطوة التعليمية! 🌟\n"
                    "أنا مرشدك الذكي، متصل مباشرة بقاعدة بيانات المعاهد والدورات المعتمدة في اليمن.\n\n"
                    "يمكنك سؤالي عن:\n"
                    "• الدورات المتاحة وأسعارها ومواعيدها.\n"
                    "• المعاهد القريبة من موقعك الجغرافي.\n"
                    "• متابعة حجوزاتك وحالتها.\n"
                    "• نصائح لاختيار المسار التعليمي الأنسب لك."
                )

    # 7. Save Assistant reply & cards metadata to DB
    meta_json = json.dumps({"cards": accumulated_cards}, ensure_ascii=False) if accumulated_cards else None
    bot_msg_db = ChatMessage(
        id=uuid.uuid4(),
        conversation_id=conv.id,
        role="assistant",
        content=reply_text,
        metadata_json=meta_json
    )
    db.add(bot_msg_db)
    conv.updated_at = datetime.utcnow()
    db.commit()

    return SendMessageResponse(
        status="success",
        conversation_id=str(conv.id),
        conversation_title=conv.title,
        reply=reply_text,
        cards=accumulated_cards,
        engine=engine_used,
        timestamp=datetime.utcnow().isoformat()
    )


@router.get("/conversations", response_model=List[ConversationSummary])
def get_conversations(
    guest_session_id: Optional[str] = None,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    auth_student_id = extract_student_id_from_auth(authorization)
    q = db.query(ChatConversation)

    if auth_student_id:
        try:
            s_uuid = uuid.UUID(auth_student_id)
            q = q.filter(ChatConversation.student_id == s_uuid)
        except Exception:
            q = q.filter(ChatConversation.guest_session_id == guest_session_id)
    elif guest_session_id:
        q = q.filter(ChatConversation.guest_session_id == guest_session_id)
    else:
        return []

    convs = q.order_by(desc(ChatConversation.updated_at)).limit(30).all()

    result = []
    for c in convs:
        last_msg = (
            db.query(ChatMessage)
            .filter(ChatMessage.conversation_id == c.id)
            .order_by(desc(ChatMessage.created_at))
            .first()
        )
        snippet = last_msg.content[:60] if last_msg else None
        result.append(ConversationSummary(
            id=str(c.id),
            title=c.title,
            created_at=c.created_at.isoformat() if c.created_at else "",
            updated_at=c.updated_at.isoformat() if c.updated_at else "",
            last_message=snippet
        ))
    return result


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation_detail(
    conversation_id: str,
    db: Session = Depends(get_db)
):
    try:
        c_uuid = uuid.UUID(conversation_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف المحادثة غير صحيح.")

    conv = db.query(ChatConversation).filter(ChatConversation.id == c_uuid).first()
    if not conv:
        raise HTTPException(status_code=404, detail="المحادثة غير موجودة.")

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )

    msg_details = []
    for m in messages:
        cards = []
        if m.metadata_json:
            try:
                parsed = json.loads(m.metadata_json)
                cards = parsed.get("cards", [])
            except Exception:
                pass
        msg_details.append(MessageDetail(
            id=str(m.id),
            role=m.role,
            content=m.content,
            cards=cards,
            created_at=m.created_at.isoformat() if m.created_at else ""
        ))

    return ConversationDetail(
        id=str(conv.id),
        title=conv.title,
        created_at=conv.created_at.isoformat() if conv.created_at else "",
        messages=msg_details
    )


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db)
):
    try:
        c_uuid = uuid.UUID(conversation_id)
    except Exception:
        raise HTTPException(status_code=400, detail="معرف المحادثة غير صحيح.")

    conv = db.query(ChatConversation).filter(ChatConversation.id == c_uuid).first()
    if not conv:
        raise HTTPException(status_code=404, detail="المحادثة غير موجودة.")

    db.delete(conv)
    db.commit()
    return {"status": "success", "message": "تم حذف المحادثة بنجاح."}


@router.post("/conversations")
def create_conversation(
    payload: CreateConversationRequest,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    auth_student_id = extract_student_id_from_auth(authorization)
    student_uuid = None
    if auth_student_id:
        try:
            student_uuid = uuid.UUID(auth_student_id)
        except Exception:
            pass

    conv = ChatConversation(
        id=uuid.uuid4(),
        student_id=student_uuid,
        guest_session_id=payload.guest_session_id or ("guest_" + str(uuid.uuid4())[:8]),
        title=payload.title or "محادثة جديدة"
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    return {
        "status": "success",
        "conversation_id": str(conv.id),
        "title": conv.title
    }


@router.get("/status")
def get_ai_status(db: Session = Depends(get_db)):
    key, model = get_gemini_config(db)
    return {
        "status": "active",
        "gemini_api_configured": bool(key),
        "active_model": model,
        "available_tools": list(AVAILABLE_TOOLS.keys()),
        "total_tools": len(AVAILABLE_TOOLS),
        "haversine_gps_support": True
    }
