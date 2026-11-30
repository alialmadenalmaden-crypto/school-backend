# -*- coding: utf-8 -*-
"""
System diagnostics, debug and maintenance router.
Extracted from main.py to keep the application modular, clean, and maintainable.
"""
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text, inspect
import os
import json

from app.db.session import engine, SessionLocal, get_db

router = APIRouter(tags=["System & Debug"])

@router.get("/api/db-status")
def db_status():
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    
    db = SessionLocal()
    users_info = []
    students_info = []
    institutes_info = []
    admins_info = []
    try:
        if "users" in tables:
            from app.models.tables import User, Role, UserRole
            users = db.query(User).all()
            for u in users:
                roles = db.query(Role).join(UserRole).filter(UserRole.user_id == u.id).all()
                role_names = [r.code for r in roles]
                users_info.append({
                    "email": u.email,
                    "phone": u.phone,
                    "status": u.status,
                    "roles": role_names
                })
        if "institutes" in tables:
            from app.models.tables import Institute
            insts = db.query(Institute).all()
            for i in insts:
                institutes_info.append({
                    "name": i.name,
                    "slug": i.slug,
                    "manager_phone": i.manager_phone,
                    "is_active": i.is_active
                })
        if "institute_admins" in tables:
            from app.models.tables import InstituteAdmin
            admins = db.query(InstituteAdmin).all()
            admins_info = [{
                "email": a.email,
                "name": a.name,
                "phone": a.phone,
                "institute_id": str(a.institute_id),
                "is_active": a.is_active
            } for a in admins]
        if "students" in tables:
            from app.models.tables import Student
            studs = db.query(Student).all()
            for s in studs:
                students_info.append({
                    "email": s.email,
                    "full_name": s.full_name,
                    "phone": s.phone,
                    "is_email_verified": s.is_email_verified,
                    "fcm_token": s.fcm_token
                })
    except Exception as e:
        users_info = f"Error: {e}"
    finally:
        db.close()
        
    return {
        "tables": tables,
        "users": users_info,
        "students": students_info,
        "institutes": institutes_info,
        "institute_admins": admins_info,
        "database_type": engine.name
    }

@router.post("/api/admin/clear-dummy-data")
def clear_dummy_data(db: Session = Depends(get_db)):
    delete_statements = [
        "TRUNCATE TABLE bookings CASCADE;",
        "TRUNCATE TABLE reviews CASCADE;",
        "TRUNCATE TABLE notifications CASCADE;",
        "TRUNCATE TABLE audit_logs CASCADE;",
        "TRUNCATE TABLE promotions CASCADE;",
        "TRUNCATE TABLE courses CASCADE;",
        "TRUNCATE TABLE course_programs CASCADE;",
        "TRUNCATE TABLE levels CASCADE;",
        "TRUNCATE TABLE curriculums CASCADE;",
        "TRUNCATE TABLE banners CASCADE;",
        "TRUNCATE TABLE super_admin_requests CASCADE;",
        "TRUNCATE TABLE institute_branches CASCADE;",
        "TRUNCATE TABLE institute_admins CASCADE;",
        "TRUNCATE TABLE institute_members CASCADE;",
        "TRUNCATE TABLE institutes CASCADE;",
        "TRUNCATE TABLE students CASCADE;",
        "DELETE FROM user_roles WHERE user_id IN (SELECT id FROM users WHERE email != 'admin@msaar.app');",
        "DELETE FROM users WHERE email != 'admin@msaar.app';"
    ]
    try:
        for sql in delete_statements:
            db.execute(text(sql))
        db.commit()
        return {"status": "success", "message": "All dummy data has been successfully deleted from PostgreSQL!"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/api/smtp-debug")
def smtp_debug():
    from app.core.email_helper import CONFIG_FILE
    
    file_exists = os.path.exists(CONFIG_FILE)
    file_content = {}
    if file_exists:
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                file_content = json.load(f)
                if "smtp_password" in file_content:
                    file_content["smtp_password"] = "SET (LENGTH: " + str(len(file_content["smtp_password"])) + ")"
        except Exception as e:
            file_content = {"error": str(e)}
            
    env_password = os.getenv("SMTP_PASSWORD", "")
    env_password_masked = "NOT_SET"
    if env_password:
        env_password_masked = f"SET (LENGTH: {len(env_password)}, STARTS_WITH: {env_password[:4]}, CONTAINS_TEMPLATE_TEXT: {'ضع_كلمة_مرور' in env_password})"
        
    return {
        "file_exists": file_exists,
        "file_path": CONFIG_FILE,
        "file_config": file_content,
        "env_username": os.getenv("SMTP_USERNAME", "NOT_SET"),
        "env_password_masked": env_password_masked,
        "default_username": "msaar.student@gmail.com"
    }

@router.get("/api/get-otp")
def get_otp(email: str):
    from app.core.email_helper import CODES_FILE
    if os.path.exists(CODES_FILE):
        try:
            with open(CODES_FILE, 'r', encoding='utf-8') as f:
                codes = json.load(f)
            if email in codes:
                return {"email": email, "code": codes[email]["code"], "expires_at": codes[email]["expires_at"]}
        except Exception as e:
            return {"error": str(e)}
    return {"message": f"No OTP code found for {email}!"}

@router.get("/api/fcm-status")
def fcm_status():
    from app.core.fcm_helper import _firebase_initialized
    cred_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_KEY")
    if not cred_path:
        cred_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "serviceAccountKey.json")
    return {
        "firebase_initialized": _firebase_initialized,
        "env_key_set": "FIREBASE_SERVICE_ACCOUNT_KEY" in os.environ,
        "key_file_exists": os.path.exists(cred_path),
        "cred_path_checked": cred_path
    }

@router.get("/api/system/migrate")
def run_system_migration():
    statements = [
        "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS graduated_batches INTEGER DEFAULT 0;",
        "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS total_graduates INTEGER DEFAULT 0;",
        "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS latitude FLOAT;",
        "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS longitude FLOAT;",
        "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS about_us TEXT;",
        "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS features TEXT;",
        "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS accreditations TEXT;",
        "ALTER TABLE categories ADD COLUMN IF NOT EXISTS image_url VARCHAR(500);",
        "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS fcm_token VARCHAR(255);",
        "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS phone VARCHAR(30);",
        "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS role VARCHAR(30) DEFAULT 'admin';",
        "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS permissions VARCHAR(255) DEFAULT 'all';",
        "ALTER TABLE courses ADD COLUMN IF NOT EXISTS class_time VARCHAR(100) DEFAULT '08:00 - 10:00';",
        "ALTER TABLE courses ADD COLUMN IF NOT EXISTS category_name VARCHAR(100);",
        "ALTER TABLE courses ADD COLUMN IF NOT EXISTS period VARCHAR(50);",
        "CREATE TABLE IF NOT EXISTS chat_conversations (id UUID PRIMARY KEY, student_id UUID REFERENCES students(id) ON DELETE CASCADE, guest_session_id VARCHAR(100), title VARCHAR(200) NOT NULL DEFAULT 'محادثة جديدة', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
        "CREATE TABLE IF NOT EXISTS chat_messages (id UUID PRIMARY KEY, conversation_id UUID NOT NULL REFERENCES chat_conversations(id) ON DELETE CASCADE, role VARCHAR(30) NOT NULL, content TEXT NOT NULL, metadata_json TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
        "ALTER TABLE courses ADD COLUMN IF NOT EXISTS branch_id UUID REFERENCES institute_branches(id) ON DELETE SET NULL;",
        "CREATE INDEX IF NOT EXISTS idx_courses_branch_id ON courses(branch_id);",
        "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS branch_id UUID REFERENCES institute_branches(id) ON DELETE SET NULL;",
    ]
    results = {}
    for st in statements:
        try:
            with engine.connect() as conn:
                conn.execute(text(st))
                conn.commit()
            results[st] = "success"
        except Exception as e:
            results[st] = str(e)
            
    inspector = inspect(engine)
    inst_cols = [c["name"] for c in inspector.get_columns("institutes")]
    return {
        "status": "completed",
        "results": results,
        "institutes_columns": inst_cols
    }

@router.get("/api/test-email")
def test_email(to: str = "khatwa.platform.ye@gmail.com"):
    import smtplib
    from app.core.email_helper import send_otp_email

    result = {}
    try:
        s = smtplib.SMTP("smtp.gmail.com", 587, timeout=8)
        s.ehlo()
        s.starttls()
        result["smtp_587_connect"] = "SUCCESS"
        s.quit()
    except Exception as e:
        result["smtp_587_connect"] = f"FAILED: {type(e).__name__}: {str(e)}"

    try:
        s = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=8)
        s.ehlo()
        result["smtp_465_ssl_connect"] = "SUCCESS"
        s.quit()
    except Exception as e:
        result["smtp_465_ssl_connect"] = f"FAILED: {type(e).__name__}: {str(e)}"

    try:
        sent = send_otp_email(to, "777888")
        result["send_otp_email_result"] = sent
    except Exception as e:
        result["send_otp_email_exception"] = f"{type(e).__name__}: {str(e)}"

    return result

@router.get("/api/admin/clear-all-students")
@router.post("/api/admin/clear-all-students")
def clear_all_students():
    """
    Safely deletes all student records, student user devices, and student user accounts.
    Frees up all student emails completely while keeping admin/institute/courses 100% intact.
    """
    statements = [
        "DELETE FROM user_devices;",
        "DELETE FROM chat_messages;",
        "DELETE FROM chat_conversations;",
        "DELETE FROM inquiries;",
        "DELETE FROM certificate_requests;",
        "DELETE FROM student_activity_logs;",
        "DELETE FROM bookings;",
        "DELETE FROM reviews WHERE user_id IN (SELECT id FROM users WHERE email NOT IN ('admin@msaar.com', 'msaar.student@gmail.com', 'admin@msaar.app'));",
        "DELETE FROM notifications WHERE user_id IN (SELECT id FROM users WHERE email NOT IN ('admin@msaar.com', 'msaar.student@gmail.com', 'admin@msaar.app'));",
        "DELETE FROM audit_logs WHERE user_id IN (SELECT id FROM users WHERE email NOT IN ('admin@msaar.com', 'msaar.student@gmail.com', 'admin@msaar.app'));",
        "DELETE FROM students;",
        "DELETE FROM user_roles WHERE role_id IN (SELECT id FROM roles WHERE code = 'student');",
        "DELETE FROM user_roles WHERE user_id IN (SELECT id FROM users WHERE email NOT IN ('admin@msaar.com', 'msaar.student@gmail.com', 'admin@msaar.app'));",
        "DELETE FROM users WHERE email NOT IN ('admin@msaar.com', 'msaar.student@gmail.com', 'admin@msaar.app');",
    ]
    results = {}
    for st in statements:
        try:
            with engine.begin() as conn:
                res = conn.execute(text(st))
                results[st] = f"success ({getattr(res, 'rowcount', 0)} rows)"
        except Exception as e:
            results[st] = str(e)

    # Clear any cached verification OTP codes
    codes_file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "verification_codes.json")
    if os.path.exists(codes_file):
        try:
            with open(codes_file, "w", encoding="utf-8") as f:
                json.dump({}, f)
        except Exception:
            pass

    return {
        "status": "success",
        "message": "All student accounts, devices, and emails have been completely deleted from the database!",
        "details": results
    }

