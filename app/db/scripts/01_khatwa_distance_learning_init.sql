-- =========================================================================
-- منصة خطوة (Khatwa) - سكريبت التحديث الشامل والمزامنة المحلية (Local First)
-- 1. مزامنة الجداول الحالية (جدول 37 والأعمدة الناقصة محلياً)
-- 2. تحديث جدول الدورات courses لدعم الدورات الأونلاين attendance_type
-- 3. إنشاء الجداول الـ 6 الجديدة للفصول الافتراضية والتكاليف والواجبات
-- الناتج الإجمالي: 43 جدولاً متكاملاً في قاعدة بيانات PostgreSQL
-- =========================================================================

-- تفعيل امتداد توليد معرّفات UUID
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- -------------------------------------------------------------------------
-- أولاً: مزامنة الحقول والجدول رقم 37 الناقص محلياً
-- -------------------------------------------------------------------------

-- 1. جدول أجهزة الطلاب وحفظ تسجيل الدخول السريع (الجدول رقم 37)
CREATE TABLE IF NOT EXISTS user_devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    student_id UUID REFERENCES students(id) ON DELETE CASCADE,
    device_id VARCHAR(255) NOT NULL,
    device_name VARCHAR(150),
    device_model VARCHAR(100),
    instant_token_hash VARCHAR(255),
    student_name VARCHAR(150),
    student_email VARCHAR(150),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_user_devices_device_id ON user_devices(device_id);

-- 2. تحديثات الحقول الناقصة محلياً
ALTER TABLE super_admin_requests ALTER COLUMN institute_id DROP NOT NULL;
ALTER TABLE certificate_requests ADD COLUMN IF NOT EXISTS pdf_base64 TEXT;
ALTER TABLE certificate_requests ADD COLUMN IF NOT EXISTS receipt_base64 TEXT;
ALTER TABLE banners ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;

-- -------------------------------------------------------------------------
-- ثانياً: تحديث جدول الدورات courses لدعم الدورات الأونلاين والحضورية
-- -------------------------------------------------------------------------
ALTER TABLE courses ADD COLUMN IF NOT EXISTS attendance_type VARCHAR(30) DEFAULT 'in_person';
ALTER TABLE courses ADD COLUMN IF NOT EXISTS online_meeting_platform VARCHAR(50) DEFAULT 'khatwa_meet';
ALTER TABLE courses ADD COLUMN IF NOT EXISTS max_online_students INT DEFAULT 100;

-- -------------------------------------------------------------------------
-- ثالثاً: الجداول الـ 6 الجديدة لنظام التعليم عن بعد والتكاليف
-- -------------------------------------------------------------------------

-- 1. جدول المحاضرات الافتراضية واللقاءات المباشرة (الجدول رقم 38)
CREATE TABLE IF NOT EXISTS live_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    institute_id UUID NOT NULL REFERENCES institutes(id) ON DELETE CASCADE,
    instructor_name VARCHAR(150),
    title VARCHAR(255) NOT NULL,
    description TEXT,
    room_name VARCHAR(150) NOT NULL,
    scheduled_starts_at TIMESTAMP NOT NULL,
    scheduled_ends_at TIMESTAMP NOT NULL,
    actual_started_at TIMESTAMP,
    actual_ended_at TIMESTAMP,
    status VARCHAR(30) NOT NULL DEFAULT 'scheduled', -- scheduled, live, completed, cancelled
    is_muted_all BOOLEAN NOT NULL DEFAULT FALSE,
    allow_student_unmute BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_live_sessions_course ON live_sessions(course_id);
CREATE INDEX IF NOT EXISTS idx_live_sessions_status ON live_sessions(status);

-- 2. جدول سجل الحضور الذكي في المحاضرات الافتراضية (الجدول رقم 39)
CREATE TABLE IF NOT EXISTS live_attendance (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES live_sessions(id) ON DELETE CASCADE,
    student_id UUID REFERENCES students(id) ON DELETE SET NULL,
    student_name VARCHAR(150) NOT NULL,
    first_joined_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_left_at TIMESTAMP,
    total_duration_minutes NUMERIC(8,2) DEFAULT 0.0,
    attendance_status VARCHAR(30) NOT NULL DEFAULT 'present', -- present, late, absent, left_early
    hand_raised BOOLEAN NOT NULL DEFAULT FALSE,
    is_speaking_allowed BOOLEAN NOT NULL DEFAULT FALSE,
    connection_drops_count INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_session_student UNIQUE (session_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_live_attendance_session ON live_attendance(session_id);

-- 3. جدول التكاليف والواجبات (الجدول رقم 40)
CREATE TABLE IF NOT EXISTS assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    institute_id UUID NOT NULL REFERENCES institutes(id) ON DELETE CASCADE,
    session_id UUID REFERENCES live_sessions(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    attachment_url VARCHAR(500),
    max_grade NUMERIC(5,2) NOT NULL DEFAULT 100.0,
    due_date TIMESTAMP NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_assignments_course ON assignments(course_id);

-- 4. جدول تسليمات الطلاب وتصحيح الدرجات (الجدول رقم 41)
CREATE TABLE IF NOT EXISTS assignment_submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    student_name VARCHAR(150) NOT NULL,
    submission_text TEXT,
    submission_file_url VARCHAR(500),
    submitted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    grade NUMERIC(5,2),
    teacher_feedback TEXT,
    graded_at TIMESTAMP,
    status VARCHAR(30) NOT NULL DEFAULT 'submitted', -- submitted, graded, late, resubmitted
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_assignment_student UNIQUE (assignment_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_assignment_submissions_assign ON assignment_submissions(assignment_id);

-- 5. جدول تسجيلات المحاضرات المكتملة (الجدول رقم 42)
CREATE TABLE IF NOT EXISTS live_session_recordings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES live_sessions(id) ON DELETE CASCADE,
    recording_title VARCHAR(255),
    recording_url VARCHAR(500) NOT NULL,
    duration_seconds INT DEFAULT 0,
    file_size_bytes BIGINT DEFAULT 0,
    status VARCHAR(30) NOT NULL DEFAULT 'available', -- processing, available, failed
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_recordings_session ON live_session_recordings(session_id);

-- 6. جدول المواد العلمية والملخصات والـ PDF (الجدول رقم 43)
CREATE TABLE IF NOT EXISTS live_session_materials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES live_sessions(id) ON DELETE CASCADE,
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    file_url VARCHAR(500) NOT NULL,
    file_type VARCHAR(50) DEFAULT 'pdf',
    file_size_kb INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_materials_session ON live_session_materials(session_id);
CREATE INDEX IF NOT EXISTS idx_materials_course ON live_session_materials(course_id);
