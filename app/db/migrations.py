# -*- coding: utf-8 -*-
"""
Database startup migration and self-healing module.
Extracted from main.py to keep the application modular, clean, and maintainable.
"""
from sqlalchemy import text, inspect
import uuid

def run_startup_migrations(engine, Base):
    from app.db.session import SessionLocal

    try:
        # 1. Check if the new 'users' table exists and has data. If not, seed cleanly
        inspector = inspect(engine)
        db = SessionLocal()
        users_empty = True
        tables = []
        try:
            tables = inspector.get_table_names()
            if "users" in tables:
                from app.models.tables import User
                users_empty = (db.query(User).count() == 0)
        except Exception as e:
            print(f"Error checking users count or connecting to DB: {e}")
        finally:
            db.close()
            
        if "users" not in tables or users_empty:
            print("Forcing database re-initialization to fix schema drift...")
            print("New database structure ('users' table) not found or table is empty. Reinitializing schema...")
            try:
                # Drop all existing tables safely using SQLAlchemy metadata
                Base.metadata.drop_all(bind=engine)
                print("Successfully dropped all existing tables.")
                
                # Create all tables
                Base.metadata.create_all(bind=engine)
                print("Tables created successfully.")
                
                # Run the seeding script
                from init_db import seed_data
                seed_data()
                print("Database seeded successfully on startup.")
            except Exception as init_err:
                print(f"Error during automatic database initialization: {init_err}")
        else:
            # Create newly added tables if they don't exist
            Base.metadata.create_all(bind=engine)
    except Exception as db_init_err:
        print(f"Database connection or initialization warning on startup: {db_init_err}")
    
    try:
        with engine.begin() as conn:
            db_type = engine.name
            if db_type == "sqlite":
                result = conn.execute(text("PRAGMA table_info(courses);")).fetchall()
                cols = [r[1] for r in result]
                if "class_time" not in cols:
                    conn.execute(text("ALTER TABLE courses ADD COLUMN class_time VARCHAR(100) DEFAULT '08:00 - 10:00';"))
                if "category_name" not in cols:
                    conn.execute(text("ALTER TABLE courses ADD COLUMN category_name VARCHAR(100);"))
                if "period" not in cols:
                    conn.execute(text("ALTER TABLE courses ADD COLUMN period VARCHAR(50);"))
                result_banners = conn.execute(text("PRAGMA table_info(banners);")).fetchall()
                banners_cols = [r[1] for r in result_banners]
                if "is_active" not in banners_cols:
                    conn.execute(text("ALTER TABLE banners ADD COLUMN is_active BOOLEAN DEFAULT 1;"))
                
                # Check for fcm_token column in students & institute_admins
                student_cols = [r[1] for r in conn.execute(text("PRAGMA table_info(students);")).fetchall()]
                if "fcm_token" not in student_cols:
                    conn.execute(text("ALTER TABLE students ADD COLUMN fcm_token VARCHAR(255);"))
                admin_cols = [r[1] for r in conn.execute(text("PRAGMA table_info(institute_admins);")).fetchall()]
                if "fcm_token" not in admin_cols:
                    conn.execute(text("ALTER TABLE institute_admins ADD COLUMN fcm_token VARCHAR(255);"))
                if "phone" not in admin_cols:
                    conn.execute(text("ALTER TABLE institute_admins ADD COLUMN phone VARCHAR(30);"))
                if "role" not in admin_cols:
                    conn.execute(text("ALTER TABLE institute_admins ADD COLUMN role VARCHAR(30) DEFAULT 'admin';"))
                if "permissions" not in admin_cols:
                    conn.execute(text("ALTER TABLE institute_admins ADD COLUMN permissions VARCHAR(255) DEFAULT 'all';"))

                # Check for super_admins columns
                sa_cols = [r[1] for r in conn.execute(text("PRAGMA table_info(super_admins);")).fetchall()]
                if "role" not in sa_cols:
                    conn.execute(text("ALTER TABLE super_admins ADD COLUMN role VARCHAR(50) DEFAULT 'super_admin';"))
                if "phone" not in sa_cols:
                    conn.execute(text("ALTER TABLE super_admins ADD COLUMN phone VARCHAR(30);"))
                if "is_active" not in sa_cols:
                    conn.execute(text("ALTER TABLE super_admins ADD COLUMN is_active BOOLEAN DEFAULT 1;"))
                
                # Institutes extra columns check
                inst_cols = [r[1] for r in conn.execute(text("PRAGMA table_info(institutes);")).fetchall()]
                if "latitude" not in inst_cols:
                    conn.execute(text("ALTER TABLE institutes ADD COLUMN latitude REAL;"))
                if "longitude" not in inst_cols:
                    conn.execute(text("ALTER TABLE institutes ADD COLUMN longitude REAL;"))
                if "about_us" not in inst_cols:
                    conn.execute(text("ALTER TABLE institutes ADD COLUMN about_us TEXT;"))
                if "features" not in inst_cols:
                    conn.execute(text("ALTER TABLE institutes ADD COLUMN features TEXT;"))
                if "accreditations" not in inst_cols:
                    conn.execute(text("ALTER TABLE institutes ADD COLUMN accreditations TEXT;"))
                if "graduated_batches" not in inst_cols:
                    conn.execute(text("ALTER TABLE institutes ADD COLUMN graduated_batches INTEGER DEFAULT 0;"))
                if "total_graduates" not in inst_cols:
                    conn.execute(text("ALTER TABLE institutes ADD COLUMN total_graduates INTEGER DEFAULT 0;"))
                try:
                    cat_cols = [r[1] for r in conn.execute(text("PRAGMA table_info(categories);")).fetchall()]
                    if "image_url" not in cat_cols:
                        conn.execute(text("ALTER TABLE categories ADD COLUMN image_url VARCHAR(500);"))
                    if "color" not in cat_cols:
                        conn.execute(text("ALTER TABLE categories ADD COLUMN color VARCHAR(50) DEFAULT '#2563EB';"))
                    if "template_type" not in cat_cols:
                        conn.execute(text("ALTER TABLE categories ADD COLUMN template_type VARCHAR(50) DEFAULT 'institutes_list';"))
                except Exception:
                    pass

                prog_cols = [r[1] for r in conn.execute(text("PRAGMA table_info(course_programs);")).fetchall()]
                if "institute_id" not in prog_cols:
                    conn.execute(text("ALTER TABLE course_programs ADD COLUMN institute_id TEXT;"))
                if "duration_months" not in prog_cols:
                    conn.execute(text("ALTER TABLE course_programs ADD COLUMN duration_months INTEGER DEFAULT 6;"))
                if "price" not in prog_cols:
                    conn.execute(text("ALTER TABLE course_programs ADD COLUMN price REAL;"))
                if "status" not in prog_cols:
                    conn.execute(text("ALTER TABLE course_programs ADD COLUMN status TEXT DEFAULT 'active';"))
                if "rejection_reason" not in prog_cols:
                    conn.execute(text("ALTER TABLE course_programs ADD COLUMN rejection_reason TEXT;"))

                branch_cols = [r[1] for r in conn.execute(text("PRAGMA table_info(institute_branches);")).fetchall()]
                if "status" not in branch_cols:
                    conn.execute(text("ALTER TABLE institute_branches ADD COLUMN status TEXT DEFAULT 'active';"))
                if "rejection_reason" not in branch_cols:
                    conn.execute(text("ALTER TABLE institute_branches ADD COLUMN rejection_reason TEXT;"))
            else:
                pass
        
        # Run PostgreSQL migrations in separate connections
        if engine.name != "sqlite":
            alter_statements = [
                "ALTER TABLE courses ADD COLUMN IF NOT EXISTS class_time VARCHAR(100) DEFAULT '08:00 - 10:00';",
                "ALTER TABLE courses ADD COLUMN IF NOT EXISTS category_name VARCHAR(100);",
                "ALTER TABLE courses ADD COLUMN IF NOT EXISTS period VARCHAR(50);",
                "ALTER TABLE courses ADD COLUMN IF NOT EXISTS is_intensive BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE students ADD COLUMN IF NOT EXISTS fcm_token VARCHAR(255);",
                "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS fcm_token VARCHAR(255);",
                "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS phone VARCHAR(30);",
                "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS role VARCHAR(30) DEFAULT 'admin';",
                "ALTER TABLE institute_admins ADD COLUMN IF NOT EXISTS permissions VARCHAR(255) DEFAULT 'all';",
                "ALTER TABLE super_admin_requests ALTER COLUMN institute_id DROP NOT NULL;",
                "ALTER TABLE certificate_requests ADD COLUMN IF NOT EXISTS pdf_base64 TEXT;",
                "ALTER TABLE certificate_requests ADD COLUMN IF NOT EXISTS receipt_base64 TEXT;",
                "ALTER TABLE banners ALTER COLUMN image_url TYPE TEXT;",
                "ALTER TABLE banners ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;",
                "ALTER TABLE super_admins ADD COLUMN IF NOT EXISTS role VARCHAR(50) DEFAULT 'super_admin';",
                "ALTER TABLE super_admins ADD COLUMN IF NOT EXISTS phone VARCHAR(30);",
                "ALTER TABLE super_admins ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS graduated_batches INTEGER DEFAULT 0;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS total_graduates INTEGER DEFAULT 0;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS latitude FLOAT;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS longitude FLOAT;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS about_us TEXT;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS features TEXT;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS accreditations TEXT;",
                "ALTER TABLE categories ADD COLUMN IF NOT EXISTS image_url VARCHAR(500);",
                "ALTER TABLE categories ADD COLUMN IF NOT EXISTS color VARCHAR(50) DEFAULT '#2563EB';",
                "ALTER TABLE categories ADD COLUMN IF NOT EXISTS template_type VARCHAR(50) DEFAULT 'institutes_list';",
                "UPDATE categories SET template_type = 'languages' WHERE (name_en ILIKE '%language%' OR name_ar LIKE '%لغات%') AND (template_type IS NULL OR template_type = 'institutes_list');",
                "UPDATE categories SET template_type = 'support_stages' WHERE (name_en ILIKE '%support%' OR name_ar LIKE '%تقوي%') AND (template_type IS NULL OR template_type = 'institutes_list');",
                "ALTER TABLE course_programs ADD COLUMN IF NOT EXISTS institute_id UUID;",
                "ALTER TABLE course_programs ADD COLUMN IF NOT EXISTS duration_months INTEGER DEFAULT 6;",
                "ALTER TABLE course_programs ADD COLUMN IF NOT EXISTS price NUMERIC(12, 2);",
                "ALTER TABLE course_programs ADD COLUMN IF NOT EXISTS status VARCHAR(50) DEFAULT 'active';",
                "ALTER TABLE course_programs ADD COLUMN IF NOT EXISTS rejection_reason TEXT;",
                "ALTER TABLE institute_branches ADD COLUMN IF NOT EXISTS status VARCHAR(50) DEFAULT 'active';",
                "ALTER TABLE institute_branches ADD COLUMN IF NOT EXISTS rejection_reason TEXT;",
                "CREATE TABLE IF NOT EXISTS chat_conversations (id UUID PRIMARY KEY, student_id UUID REFERENCES students(id) ON DELETE CASCADE, guest_session_id VARCHAR(100), title VARCHAR(200) NOT NULL DEFAULT 'محادثة جديدة', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE TABLE IF NOT EXISTS chat_messages (id UUID PRIMARY KEY, conversation_id UUID NOT NULL REFERENCES chat_conversations(id) ON DELETE CASCADE, role VARCHAR(30) NOT NULL, content TEXT NOT NULL, metadata_json TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE TABLE IF NOT EXISTS social_media_links (id UUID PRIMARY KEY, platform_key VARCHAR(50) NOT NULL, name VARCHAR(100) NOT NULL, url VARCHAR(500) NOT NULL, icon_url VARCHAR(500), display_order INTEGER NOT NULL DEFAULT 0, is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE TABLE IF NOT EXISTS user_devices (id UUID PRIMARY KEY, user_id UUID REFERENCES users(id) ON DELETE CASCADE, student_id UUID REFERENCES students(id) ON DELETE CASCADE, device_id VARCHAR(255) NOT NULL, device_name VARCHAR(150), device_model VARCHAR(100), instant_token_hash VARCHAR(255), student_name VARCHAR(150), student_email VARCHAR(150), is_active BOOLEAN NOT NULL DEFAULT TRUE, last_used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE INDEX IF NOT EXISTS idx_user_devices_device_id ON user_devices(device_id);",
                "ALTER TABLE courses ADD COLUMN IF NOT EXISTS attendance_type VARCHAR(30) DEFAULT 'in_person';",
                "ALTER TABLE courses ADD COLUMN IF NOT EXISTS online_meeting_platform VARCHAR(50) DEFAULT 'khatwa_meet';",
                "ALTER TABLE courses ADD COLUMN IF NOT EXISTS max_online_students INT DEFAULT 100;",
                "ALTER TABLE courses ADD COLUMN IF NOT EXISTS branch_id UUID NULL;",
                "CREATE TABLE IF NOT EXISTS live_sessions (id UUID PRIMARY KEY, course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE, institute_id UUID NOT NULL REFERENCES institutes(id) ON DELETE CASCADE, instructor_name VARCHAR(150), title VARCHAR(255) NOT NULL, description TEXT, room_name VARCHAR(150) NOT NULL, scheduled_starts_at TIMESTAMP NOT NULL, scheduled_ends_at TIMESTAMP NOT NULL, actual_started_at TIMESTAMP, actual_ended_at TIMESTAMP, status VARCHAR(30) NOT NULL DEFAULT 'scheduled', is_muted_all BOOLEAN NOT NULL DEFAULT FALSE, allow_student_unmute BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE INDEX IF NOT EXISTS idx_live_sessions_course ON live_sessions(course_id);",
                "ALTER TABLE live_sessions ADD COLUMN IF NOT EXISTS room_name VARCHAR(150);",
                "ALTER TABLE live_sessions ADD COLUMN IF NOT EXISTS scheduled_starts_at TIMESTAMP;",
                "ALTER TABLE live_sessions ADD COLUMN IF NOT EXISTS scheduled_ends_at TIMESTAMP;",
                "ALTER TABLE live_sessions ADD COLUMN IF NOT EXISTS allow_student_unmute BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE live_sessions ALTER COLUMN scheduled_start_at DROP NOT NULL;",
                "ALTER TABLE live_sessions ALTER COLUMN scheduled_end_at DROP NOT NULL;",
                "ALTER TABLE live_sessions ALTER COLUMN room_code DROP NOT NULL;",
                "ALTER TABLE live_sessions ALTER COLUMN provider DROP NOT NULL;",
                "CREATE TABLE IF NOT EXISTS live_attendance (id UUID PRIMARY KEY, session_id UUID NOT NULL REFERENCES live_sessions(id) ON DELETE CASCADE, student_id UUID REFERENCES students(id) ON DELETE SET NULL, student_name VARCHAR(150) NOT NULL, first_joined_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, last_left_at TIMESTAMP, total_duration_minutes NUMERIC(8,2) DEFAULT 0.0, attendance_status VARCHAR(30) NOT NULL DEFAULT 'present', hand_raised BOOLEAN NOT NULL DEFAULT FALSE, is_speaking_allowed BOOLEAN NOT NULL DEFAULT FALSE, connection_drops_count INT DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, CONSTRAINT uq_session_student UNIQUE (session_id, student_id));",
                "CREATE INDEX IF NOT EXISTS idx_live_attendance_session ON live_attendance(session_id);",
                "CREATE TABLE IF NOT EXISTS assignments (id UUID PRIMARY KEY, course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE, institute_id UUID NOT NULL REFERENCES institutes(id) ON DELETE CASCADE, session_id UUID REFERENCES live_sessions(id) ON DELETE SET NULL, title VARCHAR(255) NOT NULL, description TEXT, attachment_url VARCHAR(500), max_grade NUMERIC(5,2) NOT NULL DEFAULT 100.0, due_date TIMESTAMP NOT NULL, is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE INDEX IF NOT EXISTS idx_assignments_course ON assignments(course_id);",
                "CREATE TABLE IF NOT EXISTS assignment_submissions (id UUID PRIMARY KEY, assignment_id UUID NOT NULL REFERENCES assignments(id) ON DELETE CASCADE, student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE, student_name VARCHAR(150) NOT NULL, submission_text TEXT, submission_file_url VARCHAR(500), submitted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, grade NUMERIC(5,2), teacher_feedback TEXT, graded_at TIMESTAMP, status VARCHAR(30) NOT NULL DEFAULT 'submitted', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, CONSTRAINT uq_assignment_student UNIQUE (assignment_id, student_id));",
                "CREATE INDEX IF NOT EXISTS idx_assignment_submissions_assign ON assignment_submissions(assignment_id);",
                "CREATE TABLE IF NOT EXISTS live_session_recordings (id UUID PRIMARY KEY, session_id UUID NOT NULL REFERENCES live_sessions(id) ON DELETE CASCADE, recording_title VARCHAR(255), recording_url VARCHAR(500) NOT NULL, duration_seconds INT DEFAULT 0, file_size_bytes BIGINT DEFAULT 0, status VARCHAR(30) NOT NULL DEFAULT 'available', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE TABLE IF NOT EXISTS live_session_materials (id UUID PRIMARY KEY, session_id UUID REFERENCES live_sessions(id) ON DELETE CASCADE, course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE, title VARCHAR(255) NOT NULL, file_url VARCHAR(500) NOT NULL, file_type VARCHAR(50) DEFAULT 'pdf', file_size_kb INT DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS is_online_enabled BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS online_feature_status VARCHAR(30) DEFAULT 'not_requested';",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS online_approved_at TIMESTAMP;",
                "ALTER TABLE institutes ADD COLUMN IF NOT EXISTS online_notes TEXT;",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS student_name VARCHAR(150) DEFAULT 'طالب مسجل';",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS hand_raised BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS is_speaking_allowed BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS connection_drops_count INT DEFAULT 0;",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS is_currently_active BOOLEAN DEFAULT TRUE;",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS is_officially_marked BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS marked_at TIMESTAMP;",
                "ALTER TABLE live_attendance ADD COLUMN IF NOT EXISTS marked_by UUID;",
                "CREATE TABLE IF NOT EXISTS uploaded_media (id UUID PRIMARY KEY, storage_path VARCHAR(500) UNIQUE NOT NULL, mime_type VARCHAR(100) NOT NULL DEFAULT 'image/webp', data_base64 TEXT NOT NULL, file_size INT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE INDEX IF NOT EXISTS idx_uploaded_media_path ON uploaded_media(storage_path);",
                "CREATE TABLE IF NOT EXISTS admin_activity_logs (id UUID PRIMARY KEY, admin_id UUID REFERENCES super_admins(id) ON DELETE SET NULL, admin_name VARCHAR(150) NOT NULL, admin_email VARCHAR(255), admin_role VARCHAR(50) NOT NULL DEFAULT 'super_admin', action_category VARCHAR(50) NOT NULL, action_type VARCHAR(80) NOT NULL, action_title VARCHAR(255) NOT NULL, target_type VARCHAR(80), target_id VARCHAR(100), target_name VARCHAR(255), details TEXT, ip_address VARCHAR(64), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);",
                "CREATE INDEX IF NOT EXISTS idx_admin_activity_logs_created_at ON admin_activity_logs(created_at DESC);",
                "CREATE INDEX IF NOT EXISTS idx_admin_activity_logs_admin_id ON admin_activity_logs(admin_id);",
                "CREATE INDEX IF NOT EXISTS idx_admin_activity_logs_category ON admin_activity_logs(action_category);",
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_student_course_booking ON bookings (student_id, course_id) WHERE payment_status IN ('pending', 'confirmed') AND deleted_at IS NULL;",
            ]
            for statement in alter_statements:
                try:
                    with engine.connect() as single_conn:
                        single_conn.execute(text(statement))
                        single_conn.commit()
                except Exception as err:
                    print(f"PostgreSQL migration note for '{statement}': {err}")
            print("Database migration completed: verified PostgreSQL column types.")
    except Exception as e:
        print(f"Database startup migration warning: {e}")

    # Self-healing password migration
    db = SessionLocal()
    try:
        from app.models.tables import SuperAdmin, InstituteAdmin
        from app.core.security import get_password_hash
        
        # 1. SuperAdmin
        super_admins = db.query(SuperAdmin).all()
        if not super_admins:
            default_sa = SuperAdmin(
                id=uuid.uuid4(),
                name="مدير المنصة العام",
                email="admin@khatwa.com",
                password_hash=get_password_hash("1234567"),
                role="super_admin",
                phone="777777777",
                is_active=True
            )
            db.add(default_sa)
            db.commit()
            print("Default root super admin created: admin@khatwa.com")
            super_admins = [default_sa]

        for sa in super_admins:
            if sa.password_hash and not (sa.password_hash.startswith("$2b$") or sa.password_hash.startswith("$2a$")):
                if sa.password_hash in ["hashed_password_for_super_admin", "superadmin"]:
                    sa.password_hash = get_password_hash("superadmin")
                else:
                    sa.password_hash = get_password_hash(sa.password_hash)
        
        # 2. InstituteAdmin
        inst_admins = db.query(InstituteAdmin).all()
        for ia in inst_admins:
            if ia.password_hash and not (ia.password_hash.startswith("$2b$") or ia.password_hash.startswith("$2a$")):
                ia.password_hash = get_password_hash(ia.password_hash)
            if not ia.phone and ia.institute:
                ia.phone = ia.institute.manager_phone
            if getattr(ia, 'role', None) == "manager" or not getattr(ia, 'role', None):
                ia.role = "admin"
        
        # 3. Ensure 'alaz' institute has a default category and branch
        from app.models.tables import Institute, InstituteBranch
        alaz_inst = db.query(Institute).filter(Institute.slug == "alaz").first()
        if alaz_inst:
            if not alaz_inst.category:
                alaz_inst.category = "اللغات"
            alaz_branch = db.query(InstituteBranch).filter(InstituteBranch.institute_id == alaz_inst.id).first()
            if not alaz_branch:
                new_branch = InstituteBranch(
                    id=uuid.uuid4(),
                    institute_id=alaz_inst.id,
                    name_ar="الفرع الرئيسي",
                    address_line="حبجج",
                    is_main_branch=True,
                    latitude=15.35,
                    longitude=44.20
                )
                db.add(new_branch)
                
        # 4. Ensure default social media links exist
        from app.models.tables import SocialMediaLink
        try:
            social_count = db.query(SocialMediaLink).count()
            if social_count == 0:
                default_links = [
                    SocialMediaLink(id=uuid.uuid4(), platform_key="facebook", name="فيسبوك", url="https://facebook.com/khatwa_ye", display_order=0, is_active=True),
                    SocialMediaLink(id=uuid.uuid4(), platform_key="instagram", name="انستجرام", url="https://instagram.com/khatwa_ye", display_order=1, is_active=True),
                    SocialMediaLink(id=uuid.uuid4(), platform_key="youtube", name="يوتيوب", url="https://youtube.com/@khatwa_ye", display_order=2, is_active=True),
                    SocialMediaLink(id=uuid.uuid4(), platform_key="tiktok", name="تيك توك", url="https://tiktok.com/@khatwa_ye", display_order=3, is_active=True),
                    SocialMediaLink(id=uuid.uuid4(), platform_key="x", name="اكس", url="https://x.com/khatwa_ye", display_order=4, is_active=True),
                    SocialMediaLink(id=uuid.uuid4(), platform_key="threads", name="ثريدز", url="https://threads.net/@khatwa_ye", display_order=5, is_active=True),
                ]
                for link in default_links:
                    db.add(link)
                db.commit()
                print("Default social media links seeded successfully (6 platforms).")
        except Exception as seed_err:
            print(f"Social media links seeding note: {seed_err}")

        # 5. Ensure 'online_learning' category exists
        from app.models.tables import Category
        from datetime import datetime
        try:
            online_cat = db.query(Category).filter(
                (Category.template_type == "online_learning") | 
                (Category.name_ar.ilike("%عن بعد%")) |
                (Category.name.ilike("%عن بعد%"))
            ).first()
            if not online_cat:
                online_cat = Category(
                    id=uuid.uuid4(),
                    name="التعليم عن بعد",
                    name_ar="التعليم عن بعد 🌐",
                    name_en="Online Learning",
                    color="#2563EB",
                    icon="cast_for_education_rounded",
                    template_type="online_learning",
                    courses_count=10,
                    created_at=datetime.utcnow()
                )
                db.add(online_cat)
                db.commit()
                print("Default 'online_learning' category seeded successfully.")
        except Exception as cat_err:
            print(f"Online category check/seed note: {cat_err}")
        
        db.commit()
        print("Database password, role, and branch migration completed successfully.")
    except Exception as e:
        db.rollback()
        print(f"Password encryption migration warning: {e}")
    finally:
        db.close()
