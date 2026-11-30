--
-- PostgreSQL database dump
--

\restrict LmbHiRvyBXsSJu1NXsEOH35NMNYiGt781tgKBADbC0gxYldNFF7vcYbbD3LkglC

-- Dumped from database version 17.10
-- Dumped by pg_dump version 17.10

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: public; Type: SCHEMA; Schema: -; Owner: postgres
--

-- *not* creating schema, since initdb creates it


ALTER SCHEMA public OWNER TO postgres;

--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: postgres
--

COMMENT ON SCHEMA public IS '';


--
-- Name: pgcrypto; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;


--
-- Name: EXTENSION pgcrypto; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION pgcrypto IS 'cryptographic functions';


--
-- Name: uuid-ossp; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA public;


--
-- Name: EXTENSION "uuid-ossp"; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION "uuid-ossp" IS 'generate universally unique identifiers (UUIDs)';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: assignment_submissions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.assignment_submissions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    assignment_id uuid NOT NULL,
    student_id uuid NOT NULL,
    submission_text text,
    file_url character varying(500),
    file_base64 text,
    grade numeric(5,2),
    teacher_feedback text,
    graded_by character varying(150),
    graded_at timestamp with time zone,
    status character varying(30) DEFAULT 'submitted'::character varying NOT NULL,
    submitted_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.assignment_submissions OWNER TO postgres;

--
-- Name: assignments; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.assignments (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    course_id uuid NOT NULL,
    institute_id uuid NOT NULL,
    title character varying(200) NOT NULL,
    description text,
    attachment_url character varying(500),
    max_grade numeric(5,2) DEFAULT 100.0 NOT NULL,
    due_date timestamp with time zone NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.assignments OWNER TO postgres;

--
-- Name: audit_logs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.audit_logs (
    id uuid NOT NULL,
    user_id uuid,
    action character varying(100) NOT NULL,
    target_table character varying(100),
    target_id character varying(100),
    details text,
    ip_address character varying(45),
    created_at timestamp without time zone
);


ALTER TABLE public.audit_logs OWNER TO postgres;

--
-- Name: banners; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.banners (
    id uuid NOT NULL,
    title character varying(200) NOT NULL,
    image_url text NOT NULL,
    category character varying(50) NOT NULL,
    target_url character varying(255),
    is_active boolean,
    created_at timestamp without time zone
);


ALTER TABLE public.banners OWNER TO postgres;

--
-- Name: bookings; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.bookings (
    id uuid NOT NULL,
    student_id uuid NOT NULL,
    course_id uuid NOT NULL,
    registration_type character varying(20) NOT NULL,
    seats integer NOT NULL,
    student_name character varying(150) NOT NULL,
    student_phone character varying(20) NOT NULL,
    payment_method character varying(20) NOT NULL,
    payment_status character varying(20),
    transaction_id character varying(100),
    receipt_image_url character varying(255),
    terms_accepted boolean NOT NULL,
    cancellation_reason text,
    refunded_amount numeric(10,2),
    notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    deleted_at timestamp without time zone
);


ALTER TABLE public.bookings OWNER TO postgres;

--
-- Name: categories; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.categories (
    id uuid NOT NULL,
    name_ar character varying(100) NOT NULL,
    name_en character varying(100) NOT NULL,
    icon character varying(50) NOT NULL,
    created_at timestamp without time zone,
    image_url character varying(500),
    color character varying(50) DEFAULT '#2563EB'::character varying
);


ALTER TABLE public.categories OWNER TO postgres;

--
-- Name: certificate_requests; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.certificate_requests (
    id uuid NOT NULL,
    student_id uuid NOT NULL,
    institute_id uuid NOT NULL,
    course_id uuid NOT NULL,
    student_name_ar character varying(150) NOT NULL,
    student_name_en character varying(150),
    identity_number character varying(50),
    student_phone character varying(20) NOT NULL,
    certificate_type character varying(30) NOT NULL,
    delivery_type character varying(30) NOT NULL,
    fee_amount numeric(10,2) NOT NULL,
    payment_method character varying(50) NOT NULL,
    wallet_name character varying(50),
    transaction_id character varying(100),
    receipt_image_url character varying(500),
    payment_status character varying(30) NOT NULL,
    status character varying(30) NOT NULL,
    certificate_pdf_url character varying(500),
    verification_code character varying(100),
    notes text,
    admin_notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    issued_at timestamp without time zone,
    pdf_base64 text,
    receipt_base64 text
);


ALTER TABLE public.certificate_requests OWNER TO postgres;

--
-- Name: chat_conversations; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.chat_conversations (
    id uuid NOT NULL,
    student_id uuid,
    guest_session_id character varying(100),
    title character varying(200) DEFAULT 'محادثة جديدة'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.chat_conversations OWNER TO postgres;

--
-- Name: chat_messages; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.chat_messages (
    id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    role character varying(30) NOT NULL,
    content text NOT NULL,
    metadata_json text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.chat_messages OWNER TO postgres;

--
-- Name: cities; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.cities (
    id uuid NOT NULL,
    country_id uuid NOT NULL,
    name_ar character varying(120) NOT NULL,
    name_en character varying(120),
    status character varying(20) NOT NULL
);


ALTER TABLE public.cities OWNER TO postgres;

--
-- Name: countries; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.countries (
    id uuid NOT NULL,
    name_ar character varying(100) NOT NULL,
    name_en character varying(100),
    iso_code character varying(2) NOT NULL,
    phone_code character varying(10),
    status character varying(20) NOT NULL
);


ALTER TABLE public.countries OWNER TO postgres;

--
-- Name: course_programs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.course_programs (
    id uuid NOT NULL,
    category_id uuid NOT NULL,
    language_id uuid,
    name_ar character varying(200) NOT NULL,
    name_en character varying(200),
    slug character varying(220) NOT NULL,
    description_ar text,
    description_en text,
    program_type character varying(30) NOT NULL,
    status character varying(20) NOT NULL,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    institute_id uuid,
    duration_months integer DEFAULT 6,
    price numeric(12,2)
);


ALTER TABLE public.course_programs OWNER TO postgres;

--
-- Name: courses; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.courses (
    id uuid NOT NULL,
    institute_id uuid NOT NULL,
    category_id uuid NOT NULL,
    program_id uuid,
    level_id uuid,
    curriculum_id uuid,
    language_id uuid,
    category_name character varying(100),
    title character varying(200) NOT NULL,
    description text,
    instructor_name character varying(150),
    price numeric(10,2) NOT NULL,
    image_url character varying(255),
    is_published boolean,
    seats_available integer,
    registration_deadline character varying(100),
    start_date character varying(100),
    end_date character varying(100),
    class_time character varying(100),
    created_at timestamp without time zone,
    period character varying(50),
    is_intensive boolean DEFAULT false,
    attendance_type character varying(50) DEFAULT 'in_person'::character varying,
    meeting_url character varying(500),
    branch_id uuid
);


ALTER TABLE public.courses OWNER TO postgres;

--
-- Name: curriculums; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.curriculums (
    id uuid NOT NULL,
    name character varying(200) NOT NULL,
    publisher character varying(200),
    edition character varying(100),
    description_ar text,
    description_en text,
    cover_image_id uuid,
    external_url character varying(500),
    status character varying(20) NOT NULL,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


ALTER TABLE public.curriculums OWNER TO postgres;

--
-- Name: districts; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.districts (
    id uuid NOT NULL,
    city_id uuid NOT NULL,
    name_ar character varying(120) NOT NULL,
    name_en character varying(120),
    status character varying(20) NOT NULL
);


ALTER TABLE public.districts OWNER TO postgres;

--
-- Name: inquiries; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.inquiries (
    id uuid NOT NULL,
    name character varying(150) NOT NULL,
    email character varying(255),
    phone character varying(50),
    subject character varying(200) NOT NULL,
    message text NOT NULL,
    status character varying(30) DEFAULT 'new'::character varying NOT NULL,
    reply text,
    replied_by character varying(150),
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    answered_at timestamp without time zone
);


ALTER TABLE public.inquiries OWNER TO postgres;

--
-- Name: institute_admins; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.institute_admins (
    id uuid NOT NULL,
    institute_id uuid NOT NULL,
    name character varying(100) NOT NULL,
    email character varying(150) NOT NULL,
    password_hash character varying(255) NOT NULL,
    is_active boolean,
    fcm_token character varying(255),
    created_at timestamp without time zone,
    phone character varying(30),
    role character varying(30) DEFAULT 'admin'::character varying,
    permissions character varying(255) DEFAULT 'all'::character varying
);


ALTER TABLE public.institute_admins OWNER TO postgres;

--
-- Name: institute_branches; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.institute_branches (
    id uuid NOT NULL,
    institute_id uuid NOT NULL,
    name_ar character varying(200) NOT NULL,
    name_en character varying(200),
    description_ar text,
    description_en text,
    phone character varying(30),
    whatsapp_number character varying(30),
    email character varying(255),
    country_id uuid,
    city_id uuid,
    district_id uuid,
    address_line text,
    latitude numeric(10,7),
    longitude numeric(10,7),
    is_main_branch boolean,
    status character varying(30) NOT NULL,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    deleted_at timestamp without time zone
);


ALTER TABLE public.institute_branches OWNER TO postgres;

--
-- Name: institute_members; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.institute_members (
    id uuid NOT NULL,
    institute_id uuid NOT NULL,
    user_id uuid NOT NULL,
    role_id uuid NOT NULL,
    status character varying(30) NOT NULL,
    invited_by uuid,
    joined_at timestamp without time zone,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


ALTER TABLE public.institute_members OWNER TO postgres;

--
-- Name: institutes; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.institutes (
    id uuid NOT NULL,
    owner_user_id uuid,
    name character varying(150) NOT NULL,
    slug character varying(100) NOT NULL,
    description_ar text,
    description_en text,
    logo_url character varying(255),
    logo_id uuid,
    cover_image_id uuid,
    location character varying(200),
    manager_phone character varying(20),
    jeep_number character varying(50),
    category character varying(100),
    is_active boolean,
    status character varying(30) NOT NULL,
    verification_status character varying(30) NOT NULL,
    publishing_policy character varying(30) NOT NULL,
    rating_average numeric(3,2),
    ratings_count integer,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    deleted_at timestamp without time zone,
    latitude double precision,
    longitude double precision,
    about_us text,
    features text,
    accreditations text,
    graduated_batches integer DEFAULT 0,
    total_graduates integer DEFAULT 0
);


ALTER TABLE public.institutes OWNER TO postgres;

--
-- Name: languages; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.languages (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    code character varying(50) NOT NULL,
    flag_path character varying(255),
    is_active boolean,
    created_at timestamp without time zone
);


ALTER TABLE public.languages OWNER TO postgres;

--
-- Name: levels; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.levels (
    id uuid NOT NULL,
    program_id uuid NOT NULL,
    name_ar character varying(150) NOT NULL,
    name_en character varying(150),
    code character varying(50),
    description_ar text,
    description_en text,
    level_order integer NOT NULL,
    minimum_age integer,
    status character varying(20) NOT NULL,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


ALTER TABLE public.levels OWNER TO postgres;

--
-- Name: media; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.media (
    id uuid NOT NULL,
    uploaded_by uuid,
    file_name character varying(255) NOT NULL,
    original_name character varying(255) NOT NULL,
    mime_type character varying(150) NOT NULL,
    file_size integer NOT NULL,
    storage_path character varying(600) NOT NULL,
    public_url character varying(1000),
    media_type character varying(30) NOT NULL,
    status character varying(20) NOT NULL,
    created_at timestamp without time zone
);


ALTER TABLE public.media OWNER TO postgres;

--
-- Name: notifications; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.notifications (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    title character varying(200) NOT NULL,
    body text NOT NULL,
    notification_type character varying(50) NOT NULL,
    is_read boolean NOT NULL,
    created_at timestamp without time zone,
    read_at timestamp without time zone
);


ALTER TABLE public.notifications OWNER TO postgres;

--
-- Name: permissions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.permissions (
    id uuid NOT NULL,
    name_ar character varying(150) NOT NULL,
    name_en character varying(150),
    code character varying(150) NOT NULL,
    module character varying(100) NOT NULL,
    description text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


ALTER TABLE public.permissions OWNER TO postgres;

--
-- Name: program_curriculums; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.program_curriculums (
    program_id uuid NOT NULL,
    curriculum_id uuid NOT NULL,
    created_at timestamp without time zone
);


ALTER TABLE public.program_curriculums OWNER TO postgres;

--
-- Name: promotions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.promotions (
    id uuid NOT NULL,
    code character varying(50) NOT NULL,
    discount_type character varying(20) NOT NULL,
    discount_value numeric(10,2) NOT NULL,
    min_order_value numeric(10,2),
    max_discount_value numeric(10,2),
    start_date timestamp without time zone NOT NULL,
    end_date timestamp without time zone NOT NULL,
    usage_limit integer,
    used_count integer NOT NULL,
    status character varying(20) NOT NULL,
    created_at timestamp without time zone
);


ALTER TABLE public.promotions OWNER TO postgres;

--
-- Name: reviews; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.reviews (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    course_id uuid,
    institute_id uuid,
    rating integer NOT NULL,
    comment text,
    status character varying(20) NOT NULL,
    created_at timestamp without time zone
);


ALTER TABLE public.reviews OWNER TO postgres;

--
-- Name: role_permissions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.role_permissions (
    role_id uuid NOT NULL,
    permission_id uuid NOT NULL,
    created_at timestamp without time zone
);


ALTER TABLE public.role_permissions OWNER TO postgres;

--
-- Name: roles; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.roles (
    id uuid NOT NULL,
    name_ar character varying(100) NOT NULL,
    name_en character varying(100),
    code character varying(100) NOT NULL,
    description text,
    scope character varying(30) NOT NULL,
    is_system boolean NOT NULL,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


ALTER TABLE public.roles OWNER TO postgres;

--
-- Name: social_media_links; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.social_media_links (
    id uuid NOT NULL,
    platform_key character varying(50) NOT NULL,
    name character varying(100) NOT NULL,
    url character varying(500) NOT NULL,
    icon_url character varying(500),
    display_order integer DEFAULT 0 NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.social_media_links OWNER TO postgres;

--
-- Name: student_activity_logs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.student_activity_logs (
    id uuid NOT NULL,
    student_id character varying(100),
    student_name character varying(150),
    device_brand character varying(100),
    device_model character varying(100),
    os_version character varying(100),
    app_version character varying(50),
    action_type character varying(100) NOT NULL,
    action_target character varying(255),
    details text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.student_activity_logs OWNER TO postgres;

--
-- Name: students; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.students (
    id uuid NOT NULL,
    full_name character varying(150) NOT NULL,
    email character varying(150) NOT NULL,
    phone character varying(20) NOT NULL,
    is_email_verified boolean,
    is_active boolean,
    fcm_token character varying(255),
    created_at timestamp without time zone
);


ALTER TABLE public.students OWNER TO postgres;

--
-- Name: super_admin_requests; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.super_admin_requests (
    id uuid NOT NULL,
    institute_id uuid,
    request_type character varying(50) NOT NULL,
    title character varying(200),
    details text,
    image_url character varying(255),
    status character varying(20),
    created_at timestamp without time zone
);


ALTER TABLE public.super_admin_requests OWNER TO postgres;

--
-- Name: super_admins; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.super_admins (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    email character varying(150) NOT NULL,
    password_hash character varying(255) NOT NULL,
    created_at timestamp without time zone,
    role character varying(50) DEFAULT 'super_admin'::character varying,
    phone character varying(30),
    is_active boolean DEFAULT true
);


ALTER TABLE public.super_admins OWNER TO postgres;

--
-- Name: system_settings; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.system_settings (
    id uuid NOT NULL,
    key character varying(100) NOT NULL,
    value text NOT NULL,
    description character varying(255),
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.system_settings OWNER TO postgres;

--
-- Name: user_devices; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.user_devices (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid,
    student_id uuid,
    device_id character varying(255) NOT NULL,
    device_name character varying(150),
    device_model character varying(100),
    instant_token_hash character varying(255),
    student_name character varying(150),
    student_email character varying(150),
    is_active boolean DEFAULT true NOT NULL,
    last_used_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.user_devices OWNER TO postgres;

--
-- Name: user_roles; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.user_roles (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    role_id uuid NOT NULL,
    institute_id uuid,
    branch_id uuid,
    assigned_by uuid,
    expires_at timestamp without time zone,
    created_at timestamp without time zone
);


ALTER TABLE public.user_roles OWNER TO postgres;

--
-- Name: users; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users (
    id uuid NOT NULL,
    first_name character varying(100) NOT NULL,
    last_name character varying(100),
    email character varying(255),
    phone character varying(30) NOT NULL,
    password_hash character varying(255) NOT NULL,
    profile_image_id uuid,
    gender character varying(20),
    birth_date date,
    status character varying(30) NOT NULL,
    preferred_language character varying(10) NOT NULL,
    phone_verified_at timestamp without time zone,
    email_verified_at timestamp without time zone,
    last_login_at timestamp without time zone,
    last_login_ip character varying(45),
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    deleted_at timestamp without time zone
);


ALTER TABLE public.users OWNER TO postgres;

--
-- Data for Name: assignment_submissions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.assignment_submissions (id, assignment_id, student_id, submission_text, file_url, file_base64, grade, teacher_feedback, graded_by, graded_at, status, submitted_at, updated_at) FROM stdin;
\.


--
-- Data for Name: assignments; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.assignments (id, course_id, institute_id, title, description, attachment_url, max_grade, due_date, is_active, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: audit_logs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.audit_logs (id, user_id, action, target_table, target_id, details, ip_address, created_at) FROM stdin;
\.


--
-- Data for Name: banners; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.banners (id, title, image_url, category, target_url, is_active, created_at) FROM stdin;
48d7e698-dae5-4bf4-bfc8-cd8bc7ac8045	خصم 50% بمناسبة عيد الأضحى المبارك	https://images.unsplash.com/photo-1546410531-bb4caa6b424d?q=80&w=800&auto=format&fit=crop	news	yali	t	2026-10-29 17:26:12.459897
aaa0fc24-12af-4dd7-9319-88389a5c509c	تخفيضات الصيف الكبرى 40%	https://images.unsplash.com/photo-1546410531-bb4caa6b424d?q=80&w=800	discount		t	2026-07-27 14:12:39.044712
\.


--
-- Data for Name: bookings; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.bookings (id, student_id, course_id, registration_type, seats, student_name, student_phone, payment_method, payment_status, transaction_id, receipt_image_url, terms_accepted, cancellation_reason, refunded_amount, notes, created_at, updated_at, deleted_at) FROM stdin;
9806a3f7-e4eb-45d6-85df-d99c9f3754e1	1f7a0031-310f-4618-824f-015b93717282	00be027b-9c09-483a-b364-375ebced9200	personal	1	صالح أحمد صالح	777888999	electronic	pending	TXN99887766	https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=400	t	\N	\N	\N	2026-07-27 14:12:39.029908	2026-07-27 14:12:39.029908	\N
7acb47d6-b240-46a9-ac7f-a420e9e1afbc	89c3091c-b5f8-4f0c-b5ab-d65c2e9290e4	3f1f7fe4-6d2d-431b-ae94-6d14f11da4d4	personal	1	رانيا محمد يحيى	777000111	cash	confirmed	\N	\N	t	\N	\N	\N	2026-07-27 14:12:39.029908	2026-07-27 14:12:39.029908	\N
503623b0-d3e7-42c8-9e63-8c9a2fc2dcbf	1f7a0031-310f-4618-824f-015b93717282	00be027b-9c09-483a-b364-375ebced9200	personal	1	أحمد محمد علي العولقي	771234567	electronic	pending	JB-98421057	https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=600	t	\N	\N	سداد الرسوم (35,000 ريال) عبر محفظة جيب إلى حساب المعهد 123456789	2026-10-20 20:53:49.013352	2026-10-20 20:53:49.013352	\N
775010e5-356a-4d22-8ba2-f866ea70face	1f7a0031-310f-4618-824f-015b93717282	3f1f7fe4-6d2d-431b-ae94-6d14f11da4d4	personal	1	صالح أحمد صالح	777000111	electronic	confirmed	\N	\N	t	\N	\N	\N	2026-11-24 21:49:44.784156	\N	\N
e0c28bec-6644-433e-bf67-afa114f15196	1f7a0031-310f-4618-824f-015b93717282	3f1f7fe4-6d2d-431b-ae94-6d14f11da4d4	personal	1	صالح أحمد صالح	777000111	electronic	confirmed	\N	\N	t	\N	\N	\N	2026-11-24 21:51:11.207808	\N	\N
4b6e7a73-75b0-4d97-9932-91e1367b61d6	1f7a0031-310f-4618-824f-015b93717282	3f1f7fe4-6d2d-431b-ae94-6d14f11da4d4	personal	1	صالح أحمد صالح	777000111	electronic	confirmed	\N	\N	t	\N	\N	\N	2026-11-24 21:52:06.441298	\N	\N
44ec9238-90eb-4bd9-9fb9-8ac463cd964d	1f7a0031-310f-4618-824f-015b93717282	3f1f7fe4-6d2d-431b-ae94-6d14f11da4d4	personal	1	صالح أحمد صالح	777000111	electronic	confirmed	\N	\N	t	\N	\N	\N	2026-11-24 21:53:22.033843	\N	\N
9da9abfa-d1c3-4cb1-998e-f3d2d898c7ab	1f7a0031-310f-4618-824f-015b93717282	3f1f7fe4-6d2d-431b-ae94-6d14f11da4d4	personal	1	صالح أحمد صالح	777000111	electronic	confirmed	\N	\N	t	\N	\N	\N	2026-11-24 21:55:03.227054	\N	\N
6eaad98b-b1cc-40e6-8ebc-1c14d99a1d94	1f7a0031-310f-4618-824f-015b93717282	3f1f7fe4-6d2d-431b-ae94-6d14f11da4d4	personal	1	صالح أحمد صالح	777000111	electronic	confirmed	\N	\N	t	\N	\N	\N	2026-11-24 21:55:28.080017	\N	\N
\.


--
-- Data for Name: categories; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.categories (id, name_ar, name_en, icon, created_at, image_url, color) FROM stdin;
28a51119-d68c-44b9-a6af-4969e29570e4	اللغات	Languages	language	2026-07-27 14:12:37.851772	\N	#2563EB
99d59e49-dba4-4167-9c88-8d3196520944	الحاسوب	Computer Science	computer	2026-07-27 14:12:37.851772	\N	#2563EB
daa9499a-59a4-48ce-85ba-aff59a755b34	التقوية الدراسي	School Tutoring	school	2026-07-27 14:12:37.851772	\N	#2563EB
\.


--
-- Data for Name: certificate_requests; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.certificate_requests (id, student_id, institute_id, course_id, student_name_ar, student_name_en, identity_number, student_phone, certificate_type, delivery_type, fee_amount, payment_method, wallet_name, transaction_id, receipt_image_url, payment_status, status, certificate_pdf_url, verification_code, notes, admin_notes, created_at, updated_at, issued_at, pdf_base64, receipt_base64) FROM stdin;
\.


--
-- Data for Name: chat_conversations; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.chat_conversations (id, student_id, guest_session_id, title, created_at, updated_at) FROM stdin;
0557655d-51e5-45e0-a5db-327fb8bc06af	\N	test_guest_35	اقترح لي مساراً تعليمياً للبرمجة	2026-11-04 22:33:10.492499	2026-11-04 22:33:22.686153
\.


--
-- Data for Name: chat_messages; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.chat_messages (id, conversation_id, role, content, metadata_json, created_at) FROM stdin;
5b03df21-37eb-4271-add0-59525846895b	0557655d-51e5-45e0-a5db-327fb8bc06af	user	اقترح لي مساراً تعليمياً للبرمجة	\N	2026-11-04 22:33:10.504375
d9373b2a-a438-452f-a18b-74f315cd8f88	0557655d-51e5-45e0-a5db-327fb8bc06af	assistant	أهلاً بك! بصفتي مرشدك الأكاديمي والمهني في منصة «خُطوة»، يسعدني جداً اهتمامك بمجال البرمجة؛ فهو من أكثر التخصصات طلباً ومستقبلاً في سوق العمل اليمني والعالمي.\n\nلبناء أساس قوي ومحترف في عالم البرمجة، نقترح عليك السير وفق **المسار التعليمي المرحلي** التالي:\n\n1. **المرحلة الأولى: التأسيس والتفكير المنصجي (Fundamentals)**\n   - البدء بتعلم أساسيات علوم الكمبيوتر ومنطق التفكير البرمجي (Logic & Problem Solving).\n   - تعلم لغة برمجة سهلة ومرنة للتأسيس مثل **Python** أو **JavaScript**.\n\n2. **المرحلة الثانية: التخصص وتطوير المهارات (Specialization)**\n   - اختيار المجال الذي يستهويك وتعميق المعرفة فيه، مثل:\n     - **تطوير الويب (Web Development):** HTML, CSS, JavaScript والتركيز على أطر العمل مثل React أو Node.js.\n     - **تطوير تطبيقات الهاتف (Mobile Apps):** Flutter أو React Native.\n     - **تحليلات البيانات (Data Science & AI).**\n\n3. **المرحلة الثالثة: التطبيق العملي والمشاريع (Portfolio)**\n   - بناء مشاريع حقيقية وعملية لتطبيق ما تعلمته ووضعها في معرض أعمالك (Portfolio).\n   - البدء بالتدريب العملي أو العمل الحر (Freelancing).\n\n💡 **نصيحة خُطوة:** \nيمكنك استعراض أحدث دورات البرمجة والتقنية المتاحة حالياً لدى أفضل المعاهد عبر البحث عنها في المنصة، وحجز مقعدك بكل لُطف وسهولة والدفع عبر المحافظ الإلكترونية المتاحة في اليمن (جيب، فلوسك، ون كاش...). \n\nهل تود أن نبحث لك عن دورة برمجية معينة لنقترحها عليك الآن؟	\N	2026-11-04 22:33:22.692644
\.


--
-- Data for Name: cities; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.cities (id, country_id, name_ar, name_en, status) FROM stdin;
38e3448f-1100-4c42-9982-7666a0103540	ebed2b93-cee5-4581-a36d-097a6b4ddcad	صنعاء	Sanaa	active
\.


--
-- Data for Name: countries; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.countries (id, name_ar, name_en, iso_code, phone_code, status) FROM stdin;
ebed2b93-cee5-4581-a36d-097a6b4ddcad	اليمن	Yemen	YE	+967	active
\.


--
-- Data for Name: course_programs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.course_programs (id, category_id, language_id, name_ar, name_en, slug, description_ar, description_en, program_type, status, created_at, updated_at, institute_id, duration_months, price) FROM stdin;
c9b749b8-8b86-4a7c-9b0d-4dbe0db26bf1	99d59e49-dba4-4167-9c88-8d3196520944	\N	تطوير واجهات الويب الشامل	Front-End Web Development	web-dev	\N	\N	computer	active	2026-07-27 14:12:38.541067	2026-07-27 14:12:38.541067	\N	6	\N
\.


--
-- Data for Name: courses; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.courses (id, institute_id, category_id, program_id, level_id, curriculum_id, language_id, category_name, title, description, instructor_name, price, image_url, is_published, seats_available, registration_deadline, start_date, end_date, class_time, created_at, period, is_intensive, attendance_type, meeting_url, branch_id) FROM stdin;
3f1f7fe4-6d2d-431b-ae94-6d14f11da4d4	2caaed7b-384e-4b1d-8a5e-d10248d51dcf	99d59e49-dba4-4167-9c88-8d3196520944	c9b749b8-8b86-4a7c-9b0d-4dbe0db26bf1	\N	\N	\N	الحاسوب	تطوير واجهات الويب الشامل (Front-End Web Dev)	تعلم بناء وتصميم مواقع الويب المتجاوبة والحديثة باستخدام HTML5, CSS3, JavaScript, و React من الصفر.	أ. علي الرماح	55000.00	https://images.unsplash.com/photo-1517694712202-14dd9538aa97?q=80&w=600	t	30	2026-08-14	2026-08-20	2026-10-20	10:00 - 12:00 صباحاً	2026-07-27 14:12:38.5708	\N	f	in_person	\N	\N
2897d58a-acfc-4782-a439-59ed89525bc7	bc74f19e-bcee-4610-b6ac-749cac73fddf	28a51119-d68c-44b9-a6af-4969e29570e4	\N	\N	\N	\N	اللغات	محادثة إنجليزية متقدمة (English Conversation)	دورة مكثفة تركز بشكل كامل على الاستماع والتحدث وطلاقة اللسان ومواجهة الجمهور بنطق صحيح وسليم.	أ. سوزان ويلسون	45000.00	https://images.unsplash.com/photo-1524178232363-1fb2b075b655?q=80&w=600	t	15	2026-08-12	2026-08-18	2026-09-18	04:00 - 06:00 مساءً	2026-07-27 14:12:38.5708	\N	f	in_person	\N	\N
bf579c79-e387-4135-9bfa-c346f82fd46a	e9eab012-9929-4f0d-bb78-d40e4d2499fc	28a51119-d68c-44b9-a6af-4969e29570e4	\N	\N	\N	\N	اللغات	توفل وأيلتس التحضيرية (TOEFL & IELTS Prep)	أقوى برنامج تحضيري لاجتياز اختبارات اللغة الإنجليزية الدولية بكفاءة مع نماذج اختبارات حقيقية وتدريب مكثف.	د. أحمد الشامي	60000.00	https://images.unsplash.com/photo-1434030216411-0b793f4b4173?q=80&w=600	t	20	2026-08-05	2026-08-10	2026-10-10	06:00 - 08:00 مساءً	2026-07-27 14:12:38.5708	\N	f	in_person	\N	\N
00be027b-9c09-483a-b364-375ebced9200	bc74f19e-bcee-4610-b6ac-749cac73fddf	28a51119-d68c-44b9-a6af-4969e29570e4	\N	\N	f445bcb7-ad70-4367-a952-fad4cba805ed	\N	اللغات	دبلوم اللغة الإنجليزية - المستوى الأول (English Level 1)	دورة أساسية لتعلم قواعد النطق، الجرامر البسيط، والمفردات اليومية العامة بطرق تفاعلية رائعة.	د. محمد الحبيشي	35000.00	https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?q=80&w=600	t	25	2026-08-10	2026-08-15	2026-09-15	08:00 - 10:00 صباحاً	2026-07-27 14:12:38.5708	\N	f	in_person	\N	\N
\.


--
-- Data for Name: curriculums; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.curriculums (id, name, publisher, edition, description_ar, description_en, cover_image_id, external_url, status, created_at, updated_at) FROM stdin;
f445bcb7-ad70-4367-a952-fad4cba805ed	Interchange	Cambridge University Press	5th Edition	\N	\N	\N	\N	active	2026-07-27 14:12:38.553961	2026-07-27 14:12:38.553961
\.


--
-- Data for Name: districts; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.districts (id, city_id, name_ar, name_en, status) FROM stdin;
886fcb0e-1a04-4534-addd-1180b1ffd898	38e3448f-1100-4c42-9982-7666a0103540	حدة	Hadda	active
66ffa60b-8096-49d5-a345-cfe56deb8bdb	38e3448f-1100-4c42-9982-7666a0103540	السبعين	Al-Sabeen	active
9a74bcca-b796-41bd-ad08-22404b6d397b	38e3448f-1100-4c42-9982-7666a0103540	التحرير	Al-Tahrir	active
\.


--
-- Data for Name: inquiries; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.inquiries (id, name, email, phone, subject, message, status, reply, replied_by, created_at, answered_at) FROM stdin;
\.


--
-- Data for Name: institute_admins; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.institute_admins (id, institute_id, name, email, password_hash, is_active, fcm_token, created_at, phone, role, permissions) FROM stdin;
d63d31b9-2aa4-417f-92cb-646301ea44b2	62e9e524-de2c-4e98-a764-f8ea14926db8	مدير المعهد	alaz@alaz.com	$2b$12$7AK8/NsXmDJ/.Ib.VgrLQeFg/ZlPP5J.nQdWCCdEE9c4Ph8JCKtZO	t	\N	2026-07-31 17:43:00.650717	7729939932	admin	all
6b7a80e7-417b-482d-9cf1-182d7fc7437c	e9eab012-9929-4f0d-bb78-d40e4d2499fc	مدير فلاي	fly@msaar.com	$2b$12$rqxvoJ4yyo9SJP.prRK2YOHMfivDvuWpJ8Auc9YQ/9/UbZtCjocxq	t	\N	2026-07-27 14:12:38.519338	777333444	admin	all
85c8779b-d573-4b4b-ac05-a73b58147e56	bc74f19e-bcee-4610-b6ac-749cac73fddf	مدير يالي	yali@msaar.com	$2b$12$6m9crb1u/ibtJ0FCwROWJePa4o7CXmhktFBArFPV7fR4w2JATEn/G	t	\N	2026-07-27 14:12:38.519338	777111222	admin	all
86e2f437-37dd-49c2-8a77-2553f91a8a07	2caaed7b-384e-4b1d-8a5e-d10248d51dcf	مدير الاتصالات	telecom@msaar.com	$2b$12$A9ovhGUVv2Kbl9nT2PTj6OnMnz6saMa14BV08.7Erx.DcTen7Qe8m	t	\N	2026-07-27 14:12:38.519338	777555666	admin	all
c4a671c4-5794-40e9-af9d-9fadb28a6910	3e07f8ce-492e-4064-9f8f-7dbb5ff6ae86	مدير المعهد	dskvsdvn	$2b$12$GvOtyC9zHd0M8NBZ0iuGP.6DW6mBDZ9Ghwy4pVARjlzeO7K3kjeBO	t	\N	2026-10-29 17:14:38.159381	776225879	admin	all
\.


--
-- Data for Name: institute_branches; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.institute_branches (id, institute_id, name_ar, name_en, description_ar, description_en, phone, whatsapp_number, email, country_id, city_id, district_id, address_line, latitude, longitude, is_main_branch, status, created_at, updated_at, deleted_at) FROM stdin;
953f7465-d270-441b-b758-99337e624493	bc74f19e-bcee-4610-b6ac-749cac73fddf	الفرع الرئيسي - شارع بغداد	Main Branch - Baghdad St	\N	\N	777111222	\N	\N	ebed2b93-cee5-4581-a36d-097a6b4ddcad	38e3448f-1100-4c42-9982-7666a0103540	9a74bcca-b796-41bd-ad08-22404b6d397b	صنعاء - شارع بغداد خلف مستشفى يالي	\N	\N	t	active	2026-07-27 14:12:37.867897	2026-07-27 14:12:37.867897	\N
f8ce2497-855e-47c9-8ee1-f3ab8fa55203	e9eab012-9929-4f0d-bb78-d40e4d2499fc	الفرع الرئيسي - حدة	Main Branch - Hadda	\N	\N	777333444	\N	\N	ebed2b93-cee5-4581-a36d-097a6b4ddcad	38e3448f-1100-4c42-9982-7666a0103540	886fcb0e-1a04-4534-addd-1180b1ffd898	صنعاء - حدة المدينة السياحية	\N	\N	t	active	2026-07-27 14:12:37.867897	2026-07-27 14:12:37.867897	\N
7d1ae70d-e792-4a7d-a572-05f598c4b7ed	2caaed7b-384e-4b1d-8a5e-d10248d51dcf	الفرع الرئيسي - الجراف	Main Branch - Al-Jaraf	\N	\N	777555666	\N	\N	ebed2b93-cee5-4581-a36d-097a6b4ddcad	38e3448f-1100-4c42-9982-7666a0103540	66ffa60b-8096-49d5-a345-cfe56deb8bdb	صنعاء - الجراف المطار القديم	\N	\N	t	active	2026-07-27 14:12:37.867897	2026-07-27 14:12:37.867897	\N
d3c46400-63d5-4d3d-ac97-fd0bccc94610	62e9e524-de2c-4e98-a764-f8ea14926db8	الفرع الرئيسي	\N	\N	\N	\N	\N	\N	\N	\N	\N	حبجج	15.0000000	48.0000000	t	active	2026-07-31 17:43:00.652333	2026-07-31 17:43:00.652333	\N
\.


--
-- Data for Name: institute_members; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.institute_members (id, institute_id, user_id, role_id, status, invited_by, joined_at, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: institutes; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.institutes (id, owner_user_id, name, slug, description_ar, description_en, logo_url, logo_id, cover_image_id, location, manager_phone, jeep_number, category, is_active, status, verification_status, publishing_policy, rating_average, ratings_count, created_at, updated_at, deleted_at, latitude, longitude, about_us, features, accreditations, graduated_batches, total_graduates) FROM stdin;
2caaed7b-384e-4b1d-8a5e-d10248d51dcf	12448c41-888a-4edd-9e45-7b2c26c937d8	المعهد العام للاتصالات	telecom	\N	\N	https://api.dicebear.com/7.x/initials/png?seed=telecom	\N	\N	صنعاء - الجراف	777555666	112233445	الحاسوب	t	active	verified	manual_review	0.00	0	2026-07-27 14:12:37.859396	2026-11-24 21:55:28.385039	\N	\N	\N	\N	\N	\N	0	0
bc74f19e-bcee-4610-b6ac-749cac73fddf	12448c41-888a-4edd-9e45-7b2c26c937d8	معهد يالي (إنجليزي)	yali	\N	{"jeeb": "777000111", "onecash": "777111333", "floosak": "888444555", "jawali": "733666777", "mobile_money": "770888999", "saba_cash": "990111222", "yemen_wallet": "334333444", "cash": "445555666", "al_mutakamil": "556777888", "easy": "667999000"}	https://api.dicebear.com/7.x/initials/png?seed=yali	\N	\N	صنعاء - شارع بغداد	777111222	777000111	اللغات	t	active	verified	manual_review	0.00	0	2026-07-27 14:12:37.859396	2026-11-24 21:40:16.868259	\N	\N	\N	\N	\N	\N	0	0
3e07f8ce-492e-4064-9f8f-7dbb5ff6ae86	\N	فلاي	fln	\N	\N	https://api.dicebear.com/7.x/initials/png?seed=fln	\N	\N	شارع بغداد	776225879	\N	اللغات - اللغة الإنجليزية	t	draft	unverified	manual_review	0.00	0	2026-10-29 17:14:37.846115	2026-11-24 21:45:07.849697	\N	\N	\N	\N	\N	\N	0	0
62e9e524-de2c-4e98-a764-f8ea14926db8	\N	علاذ	alaz	\N	\N	https://api.dicebear.com/7.x/initials/png?seed=alaz	\N	\N	حبجج	7729939932	\N	اللغات	t	draft	unverified	manual_review	0.00	0	2026-07-31 17:43:00.438362	2026-11-24 21:47:45.110727	\N	\N	\N	\N	\N	\N	0	0
e9eab012-9929-4f0d-bb78-d40e4d2499fc	12448c41-888a-4edd-9e45-7b2c26c937d8	معهد فلاي (إنجليزي)	fly	\N	{"whatsapp": "967771122334", "institute_email": "info@testinstitute.edu", "social_media": {"facebook": "https://facebook.com/myinstitute", "instagram": "https://instagram.com/myinstitute", "telegram": "https://t.me/myinstitute", "x": "https://x.com/myinstitute", "website": "https://myinstitute.edu"}}	https://api.dicebear.com/7.x/initials/png?seed=fly	\N	\N	صنعاء - حدة	771122334	987654321	اللغات	t	active	verified	manual_review	0.00	0	2026-07-27 14:12:37.859396	2026-11-24 21:49:00.222943	\N	\N	\N	هذه نبذة تجريبية مخصصة للمعهد تم تحديثها بنجاح!	معامل لغات متطورة\nكادر تدريسي حاصل على الماجستير\nشهادات دولية معتمدة	ترخيص وزارة التعليم الفني رقم 452\nاعتماد سيسكو الدولي	30	8500
\.


--
-- Data for Name: languages; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.languages (id, name, code, flag_path, is_active, created_at) FROM stdin;
7799eecc-3b3d-4a89-b860-cf3ee62e3e1e	اللغة الهندية	hn	🇮🇳	t	2026-10-28 20:54:38.275963
d09aabf2-92e5-4beb-9304-b6eac49a49d2	اللغة الروسيه	ru	🇷🇺	t	2026-10-28 21:24:42.95342
27f9b834-5a04-4655-b5db-487a20d9e0d4	اللغة الإنجليزية	en	🇺🇸	t	2026-10-28 21:11:23.253089
b5fdf95c-a080-4c83-9d63-a8e1a6d96407	التركية	tr	🇹🇷	t	2026-10-29 17:29:21.592608
\.


--
-- Data for Name: levels; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.levels (id, program_id, name_ar, name_en, code, description_ar, description_en, level_order, minimum_age, status, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: media; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.media (id, uploaded_by, file_name, original_name, mime_type, file_size, storage_path, public_url, media_type, status, created_at) FROM stdin;
\.


--
-- Data for Name: notifications; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.notifications (id, user_id, title, body, notification_type, is_read, created_at, read_at) FROM stdin;
e4377d9e-caaa-42ea-a530-8aaf9e18b59c	e95037ad-3a22-4a79-a277-50922aafcbd6	مرحباً بك في مسار!	تم تسجيل حسابك وتفعيله بنجاح. تصفح الكورسات وابدأ رحلتك التعليمية الآن!	general	f	2026-07-27 14:12:39.070821	\N
\.


--
-- Data for Name: permissions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.permissions (id, name_ar, name_en, code, module, description, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: program_curriculums; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.program_curriculums (program_id, curriculum_id, created_at) FROM stdin;
\.


--
-- Data for Name: promotions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.promotions (id, code, discount_type, discount_value, min_order_value, max_discount_value, start_date, end_date, usage_limit, used_count, status, created_at) FROM stdin;
00839fe6-086c-450b-8863-fcfdd24ff9f7	WELCOME10	fixed	1000.00	\N	\N	2026-07-27 14:12:39.051629	2027-12-31 00:00:00	\N	0	active	2026-07-27 14:12:39.053257
0438387c-2535-453a-8c0c-31bf78662173	MSAAR50	percentage	50.00	\N	\N	2026-07-27 14:12:39.052714	2027-12-31 00:00:00	\N	0	active	2026-07-27 14:12:39.053257
\.


--
-- Data for Name: reviews; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.reviews (id, user_id, course_id, institute_id, rating, comment, status, created_at) FROM stdin;
0321e1fc-c4ec-4296-bd00-de6bf2aa5f72	e95037ad-3a22-4a79-a277-50922aafcbd6	00be027b-9c09-483a-b364-375ebced9200	bc74f19e-bcee-4610-b6ac-749cac73fddf	5	دورة ممتازة جداً والمدرس متعاون للغاية. أنصح بها الجميع!	approved	2026-07-27 14:12:39.062988
\.


--
-- Data for Name: role_permissions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.role_permissions (role_id, permission_id, created_at) FROM stdin;
\.


--
-- Data for Name: roles; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.roles (id, name_ar, name_en, code, description, scope, is_system, created_at, updated_at) FROM stdin;
60929dfc-1e57-4c06-8412-aa3d1876231c	مشرف عام المنصة	Super Admin	super_admin	\N	platform	t	2026-07-27 14:12:37.39992	2026-07-27 14:12:37.39992
a4201e40-af10-4cb0-a2ae-a07ddf5a0234	مدير المنصة	Platform Admin	platform_admin	\N	platform	t	2026-07-27 14:12:37.401181	2026-07-27 14:12:37.401181
90d3cc31-3487-43ef-8c34-23e95789e6e9	مالك المعهد	Institute Owner	institute_owner	\N	institute	t	2026-07-27 14:12:37.402554	2026-07-27 14:12:37.402554
837510c7-b515-4b07-8e51-7707212a1471	مدير المعهد	Institute Admin	institute_admin	\N	institute	t	2026-07-27 14:12:37.403741	2026-07-27 14:12:37.403741
d2920d9d-dce8-40f4-9113-74f68f630476	موظف المعهد	Institute Staff	institute_staff	\N	branch	t	2026-07-27 14:12:37.404919	2026-07-27 14:12:37.404919
7b69359b-2c2a-4b2f-886d-79535a57276c	طالب	Student	student	\N	user	t	2026-07-27 14:12:37.406113	2026-07-27 14:12:37.406113
\.


--
-- Data for Name: social_media_links; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.social_media_links (id, platform_key, name, url, icon_url, display_order, is_active, created_at, updated_at) FROM stdin;
9977cf80-b221-4611-9bf4-5a6a1c16a873	facebook	فيسبوك	https://facebook.com/khatwa_ye	\N	0	t	2026-11-08 20:30:04.301135	2026-11-08 20:30:04.301135
ffd1e008-973e-479e-918a-e456253c8f63	instagram	انستجرام	https://instagram.com/khatwa_ye	\N	1	t	2026-11-08 20:30:04.301135	2026-11-08 20:30:04.301135
96c9f70b-87e8-4e84-8a87-0baf02af250e	youtube	يوتيوب	https://youtube.com/@khatwa_ye	\N	2	t	2026-11-08 20:30:04.301135	2026-11-08 20:30:04.301135
638afecb-de17-49a1-b592-685e80a3aab0	tiktok	تيك توك	https://tiktok.com/@khatwa_ye	\N	3	t	2026-11-08 20:30:04.301135	2026-11-08 20:30:04.301135
64474584-e4f8-4793-9942-959fa9b55c62	x	اكس	https://x.com/khatwa_ye	\N	4	t	2026-11-08 20:30:04.301135	2026-11-08 20:30:04.301135
2f47d103-3739-4e9d-a210-536cda5518ab	threads	ثريدز	https://threads.net/@khatwa_ye	\N	5	t	2026-11-08 20:30:04.301135	2026-11-08 20:30:04.301135
\.


--
-- Data for Name: student_activity_logs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.student_activity_logs (id, student_id, student_name, device_brand, device_model, os_version, app_version, action_type, action_target, details, created_at) FROM stdin;
\.


--
-- Data for Name: students; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.students (id, full_name, email, phone, is_email_verified, is_active, fcm_token, created_at) FROM stdin;
1f7a0031-310f-4618-824f-015b93717282	صالح أحمد صالح	saleh@test.com	777888999	t	t	\N	2026-07-27 14:12:38.578718
89c3091c-b5f8-4f0c-b5ab-d65c2e9290e4	رانيا محمد يحيى	rania@test.com	777000111	t	t	\N	2026-07-27 14:12:38.578718
cba3f2ba-62e0-4ca8-bb86-f72ed6016c3a	يههي عيعثع ككص عيعيه	alialmadenalmaden@gmail.com	7994643136	t	t	cRtHOmCTSPayK5NiVZpZ2Y:APA91bGU2kmi_u89OTCYR9-cwvZto_dX-Aoad8ouMfw3J3zNsIXmw8pqxD2wnEOv6tLGS2PKCYHXS1L_o4ktuV1eBCexxhUO5YvkmXxsFGSbvVyWMxh23KA	2026-10-28 14:19:03.767486
4f8524cb-a146-423d-9d50-0b794e2669a4	علس  نينس تيتي عبت	aliabdulrhman8v@gmail.com	434364616	t	t	cTzB3evKRd2Bxap1UT4ki3:APA91bHtu8Mfdq7xu60nGv90aX1btbtwhGgKhLUXI28V26wb_Vc2RYSkLfHlmew-_35I8dzKcM8Zssl5uE-SmNjVhk-hSHRFiqP6RKtzb_YvHMpPWGjcCrM	2026-10-28 16:14:23.219136
4afb2c7c-120c-4ceb-a28a-f0c66bb92d0d	زرزر ينتي صنثن قتتق	majesticstor24@gmail.com	64646161633	t	t	cY2D6Vc6Qmqg608k7SAS2y:APA91bEKLAapvo4Oj-vYeZ8HtKLyI4j3I04sq2gJGh3mL57q7oQ3k_W-3kkJpCq57EJuzqcZEpTp_JXXd6mN1xWwnsb4RveTZUhVk_iBXDIphWnBKe0OPho	2026-10-28 16:46:45.476101
\.


--
-- Data for Name: super_admin_requests; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.super_admin_requests (id, institute_id, request_type, title, details, image_url, status, created_at) FROM stdin;
7febb9c3-6169-4686-b083-073c2549c70c	bc74f19e-bcee-4610-b6ac-749cac73fddf	category	الذكاء الاصطناعي وهندسة البيانات	Artificial Intelligence & Data Engineering	\N	pending	2026-07-27 14:12:39.039224
302d5437-4784-494b-a0be-00aa8a9ad7b1	bc74f19e-bcee-4610-b6ac-749cac73fddf	ad	خصم 50% بمناسبة عيد الأضحى المبارك	يرجى الموافقة على نشر هذا البانر الترويجي لجميع طلاب المنصة للإعلان عن خصم 50% على كافة دورات اللغات المبتدئة والمتقدمة.	https://images.unsplash.com/photo-1546410531-bb4caa6b424d?q=80&w=800&auto=format&fit=crop	approved	2026-07-27 14:12:39.039224
\.


--
-- Data for Name: super_admins; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.super_admins (id, name, email, password_hash, created_at, role, phone, is_active) FROM stdin;
5b49cb3a-ded1-4b17-98da-23015d91b9ef	مدير المنصة العام	admin@khatwa.com	$2b$12$R/Xj3uc9.cGT8HGzgAQhzOIZbCLjtm3K/VfLn82GcrpgwPpILck0q	2026-10-27 19:30:15.034576	super_admin	\N	t
\.


--
-- Data for Name: system_settings; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.system_settings (id, key, value, description, updated_at) FROM stdin;
\.


--
-- Data for Name: user_devices; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.user_devices (id, user_id, student_id, device_id, device_name, device_model, instant_token_hash, student_name, student_email, is_active, last_used_at, created_at) FROM stdin;
\.


--
-- Data for Name: user_roles; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.user_roles (id, user_id, role_id, institute_id, branch_id, assigned_by, expires_at, created_at) FROM stdin;
d7b1b030-c9c1-46cd-8759-cc6154171115	50c95b94-0de0-4131-9a2a-3312d81fe553	60929dfc-1e57-4c06-8412-aa3d1876231c	\N	\N	\N	\N	2026-07-27 14:12:37.628248
e6f474ee-c7ba-4dc2-95e0-d25a241bab65	12448c41-888a-4edd-9e45-7b2c26c937d8	90d3cc31-3487-43ef-8c34-23e95789e6e9	\N	\N	\N	\N	2026-07-27 14:12:37.844118
331bcf52-73b8-425a-bbb3-69d6ea91b8b7	e95037ad-3a22-4a79-a277-50922aafcbd6	7b69359b-2c2a-4b2f-886d-79535a57276c	\N	\N	\N	\N	2026-07-27 14:12:39.017384
5fc0914d-774d-4871-ae6b-1ca8a21ac5f1	52ec8504-3b57-46d2-b392-7d90d11f8ba7	7b69359b-2c2a-4b2f-886d-79535a57276c	\N	\N	\N	\N	2026-07-27 14:12:39.017384
f93c0bbf-8ae5-4b40-b18d-9d884ddb3f69	fc875cbd-4da4-4bbc-a233-4b8425d0ee44	60929dfc-1e57-4c06-8412-aa3d1876231c	\N	\N	\N	\N	2026-10-27 19:30:15.057826
1993e9af-bf70-4026-8103-ef8ddfaf462c	2094a625-9d25-404f-bcf3-7b9b2111bb6f	7b69359b-2c2a-4b2f-886d-79535a57276c	\N	\N	\N	\N	2026-10-28 14:19:03.776756
28205516-a898-4bff-b2eb-be18936ea74f	e24d9189-6d12-46ca-a6e0-8c2cb785fe8f	7b69359b-2c2a-4b2f-886d-79535a57276c	\N	\N	\N	\N	2026-10-28 16:14:23.226707
181a6970-14b0-4f5d-85e4-ad38cd9c8470	db11601c-10a3-4633-98e3-95893c05eb05	7b69359b-2c2a-4b2f-886d-79535a57276c	\N	\N	\N	\N	2026-10-28 16:46:45.481123
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.users (id, first_name, last_name, email, phone, password_hash, profile_image_id, gender, birth_date, status, preferred_language, phone_verified_at, email_verified_at, last_login_at, last_login_ip, created_at, updated_at, deleted_at) FROM stdin;
50c95b94-0de0-4131-9a2a-3312d81fe553	المشرف	العام	admin@msaar.com	+967777777777	$2b$12$bSzxQB0GUzz5zPrO5ZUuaOlug3M2LQw4p/a3U7zlZDIdOWea6nFcq	\N	male	\N	active	ar	2026-07-27 14:12:37.621172	\N	\N	\N	2026-07-27 14:12:37.622707	2026-07-27 14:12:37.622707	\N
12448c41-888a-4edd-9e45-7b2c26c937d8	علي عبدالرحمن	المعدن	msaar.student@gmail.com	+967776225879	$2b$12$bsX2rp6jS/219iXsd1tiz.CsVaOFudZcg0a4UJeRcXNQsMzV9pWbO	\N	male	\N	active	ar	2026-07-27 14:12:37.841261	\N	\N	\N	2026-07-27 14:12:37.841889	2026-07-27 14:12:37.841889	\N
e95037ad-3a22-4a79-a277-50922aafcbd6	صالح	صالح	saleh@test.com	+967777888999	$2b$12$Qie6rmjtVQfCl2YMZSWb8u6cRBaKTRZUJhlGDu.ny9zumIdbDo6Iq	\N	\N	\N	active	ar	2026-07-27 14:12:38.798601	\N	\N	\N	2026-07-27 14:12:39.012425	2026-07-27 14:12:39.012425	\N
52ec8504-3b57-46d2-b392-7d90d11f8ba7	رانيا	يحيى	rania@test.com	+967777000111	$2b$12$g/zVHnLPL5FruxBq3quW1erCJHcLaYL3.cb8eESxFXqxovRtRcUT.	\N	\N	\N	active	ar	2026-07-27 14:12:39.011412	\N	\N	\N	2026-07-27 14:12:39.012425	2026-07-27 14:12:39.012425	\N
fc875cbd-4da4-4bbc-a233-4b8425d0ee44	مدير	المنصة العام	admin@khatwa.com	777777777	$2b$12$R/Xj3uc9.cGT8HGzgAQhzOIZbCLjtm3K/VfLn82GcrpgwPpILck0q	\N	\N	\N	active	ar	\N	\N	\N	\N	2026-10-27 19:30:15.040587	2026-10-27 19:30:15.046437	\N
2094a625-9d25-404f-bcf3-7b9b2111bb6f	يههي	عيعثع ككص عيعيه	alialmadenalmaden@gmail.com	+9677994643136	$2b$12$ySZd7HghLoC5tBx4F..JaehcK5/Xqv4TrkL7epNBkcSbs7D5HXmYC	\N	\N	\N	active	ar	2026-10-28 14:19:10.887052	2026-10-28 14:19:10.887052	\N	\N	2026-10-28 14:19:03.769322	2026-10-28 14:19:10.902203	\N
e24d9189-6d12-46ca-a6e0-8c2cb785fe8f	علس	نينس تيتي عبت	aliabdulrhman8v@gmail.com	+967434364616	$2b$12$hn/HJJbLsgjluNdaOWZoe.3GzHvqpWqgyZClaBzVC.w2VG17Jfrs6	\N	\N	\N	active	ar	2026-10-28 16:14:27.372062	2026-10-28 16:14:27.372062	\N	\N	2026-10-28 16:14:23.2211	2026-10-28 16:14:27.375098	\N
db11601c-10a3-4633-98e3-95893c05eb05	زرزر	ينتي صنثن قتتق	majesticstor24@gmail.com	+96764646161633	$2b$12$aRFKLGqkqHJ3HXpqNhf0xeQbvrgqzfcdfmlGNGH/FocsZKH/SPJGC	\N	\N	\N	active	ar	2026-10-28 16:46:55.98821	2026-10-28 16:46:55.98821	\N	\N	2026-10-28 16:46:45.477776	2026-10-28 16:46:55.989207	\N
\.


--
-- Name: assignment_submissions assignment_submissions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.assignment_submissions
    ADD CONSTRAINT assignment_submissions_pkey PRIMARY KEY (id);


--
-- Name: assignments assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.assignments
    ADD CONSTRAINT assignments_pkey PRIMARY KEY (id);


--
-- Name: audit_logs audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_pkey PRIMARY KEY (id);


--
-- Name: banners banners_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.banners
    ADD CONSTRAINT banners_pkey PRIMARY KEY (id);


--
-- Name: bookings bookings_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.bookings
    ADD CONSTRAINT bookings_pkey PRIMARY KEY (id);


--
-- Name: categories categories_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_pkey PRIMARY KEY (id);


--
-- Name: certificate_requests certificate_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.certificate_requests
    ADD CONSTRAINT certificate_requests_pkey PRIMARY KEY (id);


--
-- Name: chat_conversations chat_conversations_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_conversations
    ADD CONSTRAINT chat_conversations_pkey PRIMARY KEY (id);


--
-- Name: chat_messages chat_messages_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_messages
    ADD CONSTRAINT chat_messages_pkey PRIMARY KEY (id);


--
-- Name: cities cities_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.cities
    ADD CONSTRAINT cities_pkey PRIMARY KEY (id);


--
-- Name: countries countries_iso_code_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.countries
    ADD CONSTRAINT countries_iso_code_key UNIQUE (iso_code);


--
-- Name: countries countries_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.countries
    ADD CONSTRAINT countries_pkey PRIMARY KEY (id);


--
-- Name: course_programs course_programs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.course_programs
    ADD CONSTRAINT course_programs_pkey PRIMARY KEY (id);


--
-- Name: courses courses_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_pkey PRIMARY KEY (id);


--
-- Name: curriculums curriculums_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.curriculums
    ADD CONSTRAINT curriculums_pkey PRIMARY KEY (id);


--
-- Name: districts districts_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.districts
    ADD CONSTRAINT districts_pkey PRIMARY KEY (id);


--
-- Name: inquiries inquiries_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inquiries
    ADD CONSTRAINT inquiries_pkey PRIMARY KEY (id);


--
-- Name: institute_admins institute_admins_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_admins
    ADD CONSTRAINT institute_admins_pkey PRIMARY KEY (id);


--
-- Name: institute_branches institute_branches_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_branches
    ADD CONSTRAINT institute_branches_pkey PRIMARY KEY (id);


--
-- Name: institute_members institute_members_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_members
    ADD CONSTRAINT institute_members_pkey PRIMARY KEY (id);


--
-- Name: institutes institutes_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institutes
    ADD CONSTRAINT institutes_pkey PRIMARY KEY (id);


--
-- Name: languages languages_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.languages
    ADD CONSTRAINT languages_pkey PRIMARY KEY (id);


--
-- Name: levels levels_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.levels
    ADD CONSTRAINT levels_pkey PRIMARY KEY (id);


--
-- Name: media media_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.media
    ADD CONSTRAINT media_pkey PRIMARY KEY (id);


--
-- Name: notifications notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (id);


--
-- Name: permissions permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.permissions
    ADD CONSTRAINT permissions_pkey PRIMARY KEY (id);


--
-- Name: program_curriculums program_curriculums_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.program_curriculums
    ADD CONSTRAINT program_curriculums_pkey PRIMARY KEY (program_id, curriculum_id);


--
-- Name: promotions promotions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.promotions
    ADD CONSTRAINT promotions_pkey PRIMARY KEY (id);


--
-- Name: reviews reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_pkey PRIMARY KEY (id);


--
-- Name: role_permissions role_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_pkey PRIMARY KEY (role_id, permission_id);


--
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);


--
-- Name: social_media_links social_media_links_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.social_media_links
    ADD CONSTRAINT social_media_links_pkey PRIMARY KEY (id);


--
-- Name: student_activity_logs student_activity_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.student_activity_logs
    ADD CONSTRAINT student_activity_logs_pkey PRIMARY KEY (id);


--
-- Name: students students_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT students_pkey PRIMARY KEY (id);


--
-- Name: super_admin_requests super_admin_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.super_admin_requests
    ADD CONSTRAINT super_admin_requests_pkey PRIMARY KEY (id);


--
-- Name: super_admins super_admins_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.super_admins
    ADD CONSTRAINT super_admins_pkey PRIMARY KEY (id);


--
-- Name: system_settings system_settings_key_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.system_settings
    ADD CONSTRAINT system_settings_key_key UNIQUE (key);


--
-- Name: system_settings system_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.system_settings
    ADD CONSTRAINT system_settings_pkey PRIMARY KEY (id);


--
-- Name: assignment_submissions uq_assignment_student; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.assignment_submissions
    ADD CONSTRAINT uq_assignment_student UNIQUE (assignment_id, student_id);


--
-- Name: user_devices user_devices_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_devices
    ADD CONSTRAINT user_devices_pkey PRIMARY KEY (id);


--
-- Name: user_roles user_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_pkey PRIMARY KEY (id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: idx_assignment_submissions_assign; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_assignment_submissions_assign ON public.assignment_submissions USING btree (assignment_id);


--
-- Name: idx_assignments_course; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_assignments_course ON public.assignments USING btree (course_id);


--
-- Name: idx_submissions_assignment; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_submissions_assignment ON public.assignment_submissions USING btree (assignment_id);


--
-- Name: idx_submissions_student; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_submissions_student ON public.assignment_submissions USING btree (student_id);


--
-- Name: idx_user_devices_device_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_user_devices_device_id ON public.user_devices USING btree (device_id);


--
-- Name: ix_certificate_requests_course_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_certificate_requests_course_id ON public.certificate_requests USING btree (course_id);


--
-- Name: ix_certificate_requests_institute_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_certificate_requests_institute_id ON public.certificate_requests USING btree (institute_id);


--
-- Name: ix_certificate_requests_student_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_certificate_requests_student_id ON public.certificate_requests USING btree (student_id);


--
-- Name: ix_certificate_requests_verification_code; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_certificate_requests_verification_code ON public.certificate_requests USING btree (verification_code);


--
-- Name: ix_course_programs_slug; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_course_programs_slug ON public.course_programs USING btree (slug);


--
-- Name: ix_institute_admins_email; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_institute_admins_email ON public.institute_admins USING btree (email);


--
-- Name: ix_institutes_slug; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_institutes_slug ON public.institutes USING btree (slug);


--
-- Name: ix_languages_code; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_languages_code ON public.languages USING btree (code);


--
-- Name: ix_permissions_code; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_permissions_code ON public.permissions USING btree (code);


--
-- Name: ix_promotions_code; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_promotions_code ON public.promotions USING btree (code);


--
-- Name: ix_roles_code; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_roles_code ON public.roles USING btree (code);


--
-- Name: ix_students_email; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_students_email ON public.students USING btree (email);


--
-- Name: ix_super_admins_email; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_super_admins_email ON public.super_admins USING btree (email);


--
-- Name: ix_users_email; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_users_email ON public.users USING btree (email);


--
-- Name: ix_users_phone; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_users_phone ON public.users USING btree (phone);


--
-- Name: assignment_submissions assignment_submissions_assignment_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.assignment_submissions
    ADD CONSTRAINT assignment_submissions_assignment_id_fkey FOREIGN KEY (assignment_id) REFERENCES public.assignments(id) ON DELETE CASCADE;


--
-- Name: assignment_submissions assignment_submissions_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.assignment_submissions
    ADD CONSTRAINT assignment_submissions_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE CASCADE;


--
-- Name: assignments assignments_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.assignments
    ADD CONSTRAINT assignments_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: assignments assignments_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.assignments
    ADD CONSTRAINT assignments_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: audit_logs audit_logs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: bookings bookings_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.bookings
    ADD CONSTRAINT bookings_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: bookings bookings_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.bookings
    ADD CONSTRAINT bookings_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE CASCADE;


--
-- Name: certificate_requests certificate_requests_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.certificate_requests
    ADD CONSTRAINT certificate_requests_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: certificate_requests certificate_requests_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.certificate_requests
    ADD CONSTRAINT certificate_requests_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: certificate_requests certificate_requests_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.certificate_requests
    ADD CONSTRAINT certificate_requests_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE CASCADE;


--
-- Name: chat_conversations chat_conversations_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_conversations
    ADD CONSTRAINT chat_conversations_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE CASCADE;


--
-- Name: chat_messages chat_messages_conversation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_messages
    ADD CONSTRAINT chat_messages_conversation_id_fkey FOREIGN KEY (conversation_id) REFERENCES public.chat_conversations(id) ON DELETE CASCADE;


--
-- Name: cities cities_country_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.cities
    ADD CONSTRAINT cities_country_id_fkey FOREIGN KEY (country_id) REFERENCES public.countries(id) ON DELETE CASCADE;


--
-- Name: course_programs course_programs_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.course_programs
    ADD CONSTRAINT course_programs_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.categories(id) ON DELETE CASCADE;


--
-- Name: course_programs course_programs_language_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.course_programs
    ADD CONSTRAINT course_programs_language_id_fkey FOREIGN KEY (language_id) REFERENCES public.languages(id) ON DELETE CASCADE;


--
-- Name: courses courses_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.categories(id) ON DELETE CASCADE;


--
-- Name: courses courses_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES public.curriculums(id) ON DELETE SET NULL;


--
-- Name: courses courses_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: courses courses_language_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_language_id_fkey FOREIGN KEY (language_id) REFERENCES public.languages(id) ON DELETE SET NULL;


--
-- Name: courses courses_level_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_level_id_fkey FOREIGN KEY (level_id) REFERENCES public.levels(id) ON DELETE SET NULL;


--
-- Name: courses courses_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.course_programs(id) ON DELETE SET NULL;


--
-- Name: curriculums curriculums_cover_image_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.curriculums
    ADD CONSTRAINT curriculums_cover_image_id_fkey FOREIGN KEY (cover_image_id) REFERENCES public.media(id) ON DELETE SET NULL;


--
-- Name: districts districts_city_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.districts
    ADD CONSTRAINT districts_city_id_fkey FOREIGN KEY (city_id) REFERENCES public.cities(id) ON DELETE CASCADE;


--
-- Name: users fk_user_profile_image; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_user_profile_image FOREIGN KEY (profile_image_id) REFERENCES public.media(id) ON DELETE SET NULL;


--
-- Name: institute_admins institute_admins_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_admins
    ADD CONSTRAINT institute_admins_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: institute_branches institute_branches_city_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_branches
    ADD CONSTRAINT institute_branches_city_id_fkey FOREIGN KEY (city_id) REFERENCES public.cities(id) ON DELETE RESTRICT;


--
-- Name: institute_branches institute_branches_country_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_branches
    ADD CONSTRAINT institute_branches_country_id_fkey FOREIGN KEY (country_id) REFERENCES public.countries(id) ON DELETE RESTRICT;


--
-- Name: institute_branches institute_branches_district_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_branches
    ADD CONSTRAINT institute_branches_district_id_fkey FOREIGN KEY (district_id) REFERENCES public.districts(id) ON DELETE RESTRICT;


--
-- Name: institute_branches institute_branches_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_branches
    ADD CONSTRAINT institute_branches_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: institute_members institute_members_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_members
    ADD CONSTRAINT institute_members_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: institute_members institute_members_invited_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_members
    ADD CONSTRAINT institute_members_invited_by_fkey FOREIGN KEY (invited_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: institute_members institute_members_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_members
    ADD CONSTRAINT institute_members_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE CASCADE;


--
-- Name: institute_members institute_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institute_members
    ADD CONSTRAINT institute_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: institutes institutes_cover_image_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institutes
    ADD CONSTRAINT institutes_cover_image_id_fkey FOREIGN KEY (cover_image_id) REFERENCES public.media(id) ON DELETE SET NULL;


--
-- Name: institutes institutes_logo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institutes
    ADD CONSTRAINT institutes_logo_id_fkey FOREIGN KEY (logo_id) REFERENCES public.media(id) ON DELETE SET NULL;


--
-- Name: institutes institutes_owner_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.institutes
    ADD CONSTRAINT institutes_owner_user_id_fkey FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: levels levels_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.levels
    ADD CONSTRAINT levels_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.course_programs(id) ON DELETE CASCADE;


--
-- Name: media media_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.media
    ADD CONSTRAINT media_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: notifications notifications_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: program_curriculums program_curriculums_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.program_curriculums
    ADD CONSTRAINT program_curriculums_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES public.curriculums(id) ON DELETE CASCADE;


--
-- Name: program_curriculums program_curriculums_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.program_curriculums
    ADD CONSTRAINT program_curriculums_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.course_programs(id) ON DELETE CASCADE;


--
-- Name: reviews reviews_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: reviews reviews_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: reviews reviews_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: role_permissions role_permissions_permission_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_permission_id_fkey FOREIGN KEY (permission_id) REFERENCES public.permissions(id) ON DELETE CASCADE;


--
-- Name: role_permissions role_permissions_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE CASCADE;


--
-- Name: super_admin_requests super_admin_requests_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.super_admin_requests
    ADD CONSTRAINT super_admin_requests_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: user_devices user_devices_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_devices
    ADD CONSTRAINT user_devices_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE CASCADE;


--
-- Name: user_devices user_devices_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_devices
    ADD CONSTRAINT user_devices_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_roles user_roles_assigned_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_assigned_by_fkey FOREIGN KEY (assigned_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: user_roles user_roles_branch_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_branch_id_fkey FOREIGN KEY (branch_id) REFERENCES public.institute_branches(id) ON DELETE CASCADE;


--
-- Name: user_roles user_roles_institute_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_institute_id_fkey FOREIGN KEY (institute_id) REFERENCES public.institutes(id) ON DELETE CASCADE;


--
-- Name: user_roles user_roles_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE CASCADE;


--
-- Name: user_roles user_roles_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: SCHEMA public; Type: ACL; Schema: -; Owner: postgres
--

REVOKE USAGE ON SCHEMA public FROM PUBLIC;


--
-- PostgreSQL database dump complete
--

\unrestrict LmbHiRvyBXsSJu1NXsEOH35NMNYiGt781tgKBADbC0gxYldNFF7vcYbbD3LkglC

