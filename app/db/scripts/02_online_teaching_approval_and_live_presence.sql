-- Migration 02: Online Teaching Approval & Live Doctor-Controlled Attendance
-- Platform: PostgreSQL 17 / Khatwa Platform

-- 1. Add Online Teaching Approval columns to institutes table (if not added)
ALTER TABLE institutes
    ADD COLUMN IF NOT EXISTS is_online_enabled BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS online_feature_status VARCHAR(30) DEFAULT 'not_requested',
    ADD COLUMN IF NOT EXISTS online_approved_at TIMESTAMP NULL,
    ADD COLUMN IF NOT EXISTS online_notes TEXT NULL;

-- 2. Create institute_online_requests table (Table #44)
CREATE TABLE IF NOT EXISTS institute_online_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institute_id UUID NOT NULL,
    status VARCHAR(30) DEFAULT 'pending', -- 'pending', 'approved', 'rejected'
    request_notes TEXT NULL,
    rejection_reason TEXT NULL,
    requested_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TIMESTAMP WITH TIME ZONE NULL,
    reviewed_by VARCHAR(36) NULL,
    CONSTRAINT fk_online_req_institute FOREIGN KEY (institute_id) REFERENCES institutes(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_online_req_inst ON institute_online_requests(institute_id);
CREATE INDEX IF NOT EXISTS idx_online_req_status ON institute_online_requests(status);

-- 3. Enhance live_attendance table for Real-Time Presence & Doctor Snapshot
ALTER TABLE live_attendance
    ADD COLUMN IF NOT EXISTS is_currently_active BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    ADD COLUMN IF NOT EXISTS is_officially_marked BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS marked_at TIMESTAMP WITH TIME ZONE NULL,
    ADD COLUMN IF NOT EXISTS marked_by VARCHAR(36) NULL;

CREATE INDEX IF NOT EXISTS idx_live_att_active ON live_attendance(session_id, is_currently_active);
CREATE INDEX IF NOT EXISTS idx_live_att_marked ON live_attendance(session_id, is_officially_marked);
