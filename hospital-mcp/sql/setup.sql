-- =====================================================================
-- City Care Hospital: tables, demo data and tool functions for the Hospital MCP server.
--
-- HOW TO RUN: Supabase dashboard -> SQL Editor -> New query -> paste this WHOLE file -> Run.
--   If Supabase warns about "destructive operations", click "Run this query" (it only drops this demo's own tables).
--   Afterwards: Table Editor (schema "public") shows patients, doctors, slots, appointments, ...
-- Run it again any time to RESET the demo with fresh dates around today.
--
-- How the server uses it: every MCP tool is a Postgres function below (e.g. book_appointment).
-- server.py calls them through Supabase's REST API (POST /rest/v1/rpc/<function>) with your project URL + key.
-- The tables themselves are locked (row level security, no policies): the key can only call these functions.
-- =====================================================================
BEGIN;
SET LOCAL search_path TO public;
SET LOCAL timezone TO 'Asia/Kolkata';

-- ---------- clean up an earlier run (only this demo's objects) ----------
DROP SCHEMA IF EXISTS hospital CASCADE;   -- from the first version of this project
DROP FUNCTION IF EXISTS hospital_clock, hospital_overview, hospital_stats, find_patients, patient_summary,
  find_available_slots, check_insurance, book_appointment, list_appointments, cancel_appointment,
  list_beds, allocate_bed, release_bed, search_medicines, low_stock_medicines, receive_stock,
  list_invoices, record_payment, submit_claim, list_claims CASCADE;
DROP TABLE IF EXISTS stock_receipts, claims, invoices, appointments, slots, policies, beds, medicines, doctors, patients CASCADE;
DROP SEQUENCE IF EXISTS appointment_no, invoice_no, claim_no;

-- =====================================================================
-- 1. TABLES
-- =====================================================================
CREATE SEQUENCE appointment_no START 1001;
CREATE SEQUENCE invoice_no START 5001;
CREATE SEQUENCE claim_no START 9001;

CREATE TABLE patients (
  id    text PRIMARY KEY,                    -- PAT-001
  name  text NOT NULL,
  age   int  NOT NULL,
  city  text NOT NULL
);

CREATE TABLE doctors (
  id        text PRIMARY KEY,                -- DOC-01
  name      text NOT NULL,
  specialty text NOT NULL,
  fee_inr   numeric(10,2) NOT NULL
);

CREATE TABLE policies (                      -- one demo insurance policy per patient
  id               text PRIMARY KEY,
  patient_id       text NOT NULL UNIQUE REFERENCES patients(id),
  insurer          text NOT NULL,
  active           boolean NOT NULL,
  valid_from       date NOT NULL,
  valid_until      date NOT NULL,
  specialties      text[] NOT NULL,          -- specialties this policy covers
  coverage_percent int NOT NULL CHECK (coverage_percent BETWEEN 0 AND 100)
);

CREATE TABLE slots (                         -- bookable 1-hour doctor slots
  id        text PRIMARY KEY,                -- S-01-20261207-09
  doctor_id text NOT NULL REFERENCES doctors(id),
  starts_at timestamptz NOT NULL,
  UNIQUE (doctor_id, starts_at)
);

CREATE TABLE appointments (
  id         text PRIMARY KEY DEFAULT 'APT-' || nextval('appointment_no'),
  patient_id text NOT NULL REFERENCES patients(id),
  doctor_id  text NOT NULL REFERENCES doctors(id),
  slot_id    text NOT NULL REFERENCES slots(id),
  starts_at  timestamptz NOT NULL,
  status     text NOT NULL CHECK (status IN ('booked', 'completed', 'cancelled')),
  created_at timestamptz NOT NULL DEFAULT now()
);
-- A slot can be used once, and a patient cannot be in two places at the same time.
CREATE UNIQUE INDEX one_appointment_per_slot ON appointments (slot_id) WHERE status <> 'cancelled';
CREATE UNIQUE INDEX one_booking_per_patient_time ON appointments (patient_id, starts_at) WHERE status = 'booked';

CREATE TABLE invoices (
  id                 text PRIMARY KEY DEFAULT 'INV-' || nextval('invoice_no'),
  patient_id         text NOT NULL REFERENCES patients(id),
  appointment_id     text NOT NULL UNIQUE REFERENCES appointments(id),
  total_inr          numeric(10,2) NOT NULL,
  insurer_amount_inr numeric(10,2) NOT NULL,
  patient_amount_inr numeric(10,2) NOT NULL,
  status             text NOT NULL DEFAULT 'issued' CHECK (status IN ('issued', 'paid', 'void')),
  payment_reference  text UNIQUE,
  created_at         timestamptz NOT NULL DEFAULT now(),
  CHECK (total_inr = insurer_amount_inr + patient_amount_inr)
);

CREATE TABLE claims (                        -- demo insurance claims (no real insurer is called)
  id         text PRIMARY KEY DEFAULT 'CLM-' || nextval('claim_no'),
  invoice_id text NOT NULL UNIQUE REFERENCES invoices(id),
  amount_inr numeric(10,2) NOT NULL CHECK (amount_inr > 0),
  status     text NOT NULL CHECK (status IN ('submitted', 'approved')),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE beds (
  id             text PRIMARY KEY,           -- BED-01
  ward           text NOT NULL,
  daily_rate_inr numeric(10,2) NOT NULL,
  patient_id     text UNIQUE REFERENCES patients(id)   -- NULL = free
);

CREATE TABLE medicines (                     -- pharmacy inventory (stock only, no prescribing)
  id             text PRIMARY KEY,           -- MED-001
  name           text NOT NULL,
  category       text NOT NULL,
  stock          int NOT NULL CHECK (stock >= 0),
  reorder_level  int NOT NULL,
  unit_price_inr numeric(10,2) NOT NULL
);

CREATE TABLE stock_receipts (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  medicine_id text NOT NULL REFERENCES medicines(id),
  quantity    int NOT NULL CHECK (quantity > 0),
  created_at  timestamptz NOT NULL DEFAULT now()
);

-- =====================================================================
-- 2. FICTIONAL DATA (dates are relative to today, IST)
-- =====================================================================

-- 40 patients
INSERT INTO patients
SELECT 'PAT-' || lpad(i::text, 3, '0'),
       (ARRAY['Aarav','Vivaan','Aditya','Ananya','Diya','Ishaan','Kavya','Rohan','Saanvi','Arjun',
              'Meera','Kabir','Riya','Vihaan','Nisha','Aryan','Pooja','Siddharth','Tara','Dev'])[(i - 1) % 20 + 1]
       || ' ' ||
       (ARRAY['Sharma','Iyer','Reddy','Patel','Gupta','Nair','Singh','Das','Joshi','Menon'])[(i * 3 + (i - 1) / 20) % 10 + 1],
       18 + (i * 37) % 62,
       (ARRAY['Bengaluru','Mumbai','Delhi','Pune','Chennai','Hyderabad'])[(i - 1) % 6 + 1]
FROM generate_series(1, 40) i;

-- 15 doctors, 3 per specialty
INSERT INTO doctors VALUES
  ('DOC-01', 'Dr. Asha Rao',             'Cardiology',        800),
  ('DOC-02', 'Dr. Vikram Sethi',         'Cardiology',        900),
  ('DOC-03', 'Dr. Leena Thomas',         'Cardiology',        750),
  ('DOC-04', 'Dr. Rahul Bhat',           'Orthopedics',       700),
  ('DOC-05', 'Dr. Sana Qureshi',         'Orthopedics',       650),
  ('DOC-06', 'Dr. Manoj Pillai',         'Orthopedics',       700),
  ('DOC-07', 'Dr. Neha Kulkarni',        'Dermatology',       600),
  ('DOC-08', 'Dr. Imran Sheikh',         'Dermatology',       550),
  ('DOC-09', 'Dr. Priya Bose',           'Dermatology',       600),
  ('DOC-10', 'Dr. Karthik Subramanian',  'Neurology',        1000),
  ('DOC-11', 'Dr. Ritu Malhotra',        'Neurology',         950),
  ('DOC-12', 'Dr. Arvind Chawla',        'Neurology',        1100),
  ('DOC-13', 'Dr. Sunita Verma',         'General Medicine',  400),
  ('DOC-14', 'Dr. Joseph D''Souza',      'General Medicine',  350),
  ('DOC-15', 'Dr. Harpreet Gill',        'General Medicine',  400);

-- One policy per patient. Some are inactive, expired, or cover General Medicine only (to demo "not covered").
INSERT INTO policies
SELECT 'POL-' || lpad(i::text, 3, '0'),
       'PAT-' || lpad(i::text, 3, '0'),
       (ARRAY['Suraksha Health', 'Arogya Shield', 'CareFirst Mutual'])[i % 3 + 1],
       i % 9 <> 0,
       current_date - 200,
       CASE WHEN i % 13 = 0 THEN current_date - 1 ELSE current_date + 365 END,
       CASE WHEN i % 5 = 0 THEN ARRAY['General Medicine']
            ELSE ARRAY['Cardiology','Orthopedics','Dermatology','Neurology','General Medicine'] END,
       (ARRAY[70, 80, 90])[i % 3 + 1]
FROM generate_series(1, 40) i;

-- Slots: every doctor, 60 days ago to 14 days ahead, 6 per day.
INSERT INTO slots
SELECT 'S-' || right(d.id, 2) || '-' || to_char(day, 'YYYYMMDD') || '-' || lpad(h::text, 2, '0'),
       d.id,
       (day + make_time(h, 0, 0)) AT TIME ZONE 'Asia/Kolkata'
FROM doctors d
CROSS JOIN generate_series(-60, 14) AS offset_days
CROSS JOIN LATERAL (SELECT (now() AT TIME ZONE 'Asia/Kolkata')::date + offset_days AS day) x
CROSS JOIN unnest(ARRAY[9, 10, 11, 12, 15, 16]) AS h;

-- Appointments: about 1 in 4 past slots were used (completed, a few cancelled);
-- about 1 in 6 slots from the day after tomorrow on are booked. Tomorrow stays open for the live demo.
-- Inserted in time order, so APT-1001 is the oldest.
INSERT INTO appointments (patient_id, doctor_id, slot_id, starts_at, status)
SELECT * FROM (
  SELECT DISTINCT ON (patient_id, starts_at) patient_id, doctor_id, slot_id, starts_at, status
  FROM (
    SELECT 'PAT-' || lpad((abs(hashtext(s.id || 'patient')) % 40 + 1)::text, 3, '0') AS patient_id,
           s.doctor_id, s.id AS slot_id, s.starts_at,
           CASE WHEN s.starts_at > now() THEN 'booked'
                WHEN abs(hashtext(s.id || 'cancel')) % 12 = 0 THEN 'cancelled'
                ELSE 'completed' END AS status
    FROM slots s
    WHERE (s.starts_at < now() AND abs(hashtext(s.id)) % 4 = 0)
       OR (s.starts_at >= ((now() AT TIME ZONE 'Asia/Kolkata')::date + 2) AT TIME ZONE 'Asia/Kolkata'
           AND abs(hashtext(s.id)) % 6 = 0)
  ) x
  ORDER BY patient_id, starts_at
) y
ORDER BY starts_at, slot_id;

-- Invoices for completed and booked appointments, with insurance share where the policy covers it.
INSERT INTO invoices (patient_id, appointment_id, total_inr, insurer_amount_inr, patient_amount_inr, status, payment_reference, created_at)
SELECT a.patient_id, a.id, d.fee_inr, cov.insurer, d.fee_inr - cov.insurer,
       CASE WHEN a.status = 'completed' AND abs(hashtext(a.id)) % 7 <> 0 THEN 'paid' ELSE 'issued' END,
       CASE WHEN a.status = 'completed' AND abs(hashtext(a.id)) % 7 <> 0
            THEN 'UPI-' || upper(substr(md5(a.id), 1, 10)) END,
       CASE WHEN a.status = 'completed' THEN a.starts_at ELSE now() END
FROM appointments a
JOIN doctors d ON d.id = a.doctor_id
JOIN policies p ON p.patient_id = a.patient_id
CROSS JOIN LATERAL (
  SELECT CASE WHEN p.active
               AND (a.starts_at AT TIME ZONE 'Asia/Kolkata')::date BETWEEN p.valid_from AND p.valid_until
               AND d.specialty = ANY (p.specialties)
              THEN round(d.fee_inr * p.coverage_percent / 100.0, 2) ELSE 0 END AS insurer
) cov
WHERE a.status <> 'cancelled'
ORDER BY a.starts_at;

-- Older insured visits already have approved claims.
INSERT INTO claims (invoice_id, amount_inr, status, created_at)
SELECT i.id, i.insurer_amount_inr, 'approved', i.created_at + interval '2 days'
FROM invoices i
WHERE i.insurer_amount_inr > 0 AND i.created_at < now() - interval '14 days' AND abs(hashtext(i.id)) % 3 <> 0
ORDER BY i.created_at;

-- 30 beds; every third one is occupied.
INSERT INTO beds
SELECT 'BED-' || lpad(i::text, 2, '0'),
       CASE WHEN i <= 15 THEN 'General' WHEN i <= 24 THEN 'Private' ELSE 'ICU' END,
       CASE WHEN i <= 15 THEN 1500 WHEN i <= 24 THEN 4000 ELSE 12000 END,
       CASE WHEN i % 3 = 0 THEN 'PAT-' || lpad(i::text, 3, '0') END
FROM generate_series(1, 30) i;

-- 30 inventory items; 10 are at or below their reorder level.
INSERT INTO medicines VALUES
  ('MED-001', 'Paracetamol 500 mg tablet',       'Analgesic',     420, 100,    2.00),
  ('MED-002', 'Ibuprofen 400 mg tablet',         'Analgesic',      35,  80,    3.50),
  ('MED-003', 'Amoxicillin 500 mg capsule',      'Antibiotic',    210, 100,    8.00),
  ('MED-004', 'Azithromycin 500 mg tablet',      'Antibiotic',     12,  50,   25.00),
  ('MED-005', 'Cetirizine 10 mg tablet',         'Antihistamine', 300,  60,    1.50),
  ('MED-006', 'Metformin 500 mg tablet',         'Diabetes',      540, 150,    2.50),
  ('MED-007', 'Insulin glargine pen',            'Diabetes',        8,  20,  650.00),
  ('MED-008', 'Atorvastatin 20 mg tablet',       'Cardiac',       260, 100,    6.00),
  ('MED-009', 'Amlodipine 5 mg tablet',          'Cardiac',        95, 100,    3.00),
  ('MED-010', 'Aspirin 75 mg tablet',            'Cardiac',       600, 150,    1.00),
  ('MED-011', 'Pantoprazole 40 mg tablet',       'Gastro',        180,  80,    5.00),
  ('MED-012', 'Ondansetron 4 mg tablet',         'Gastro',         40,  50,    7.00),
  ('MED-013', 'ORS sachet',                      'Gastro',        150, 100,   20.00),
  ('MED-014', 'Salbutamol inhaler',              'Respiratory',    22,  25,  180.00),
  ('MED-015', 'Budesonide inhaler',              'Respiratory',    30,  20,  420.00),
  ('MED-016', 'Normal saline 500 ml',            'IV Fluids',      75,  60,   45.00),
  ('MED-017', 'Ringer lactate 500 ml',           'IV Fluids',      18,  60,   55.00),
  ('MED-018', 'Dextrose 5% 500 ml',              'IV Fluids',      64,  40,   50.00),
  ('MED-019', 'Ceftriaxone 1 g injection',       'Antibiotic',     44,  40,   60.00),
  ('MED-020', 'Heparin 5000 IU injection',       'Cardiac',         9,  15,  140.00),
  ('MED-021', 'Vitamin D3 60000 IU capsule',     'Supplement',    220,  50,   30.00),
  ('MED-022', 'Iron + folic acid tablet',        'Supplement',    380, 100,    1.20),
  ('MED-023', 'Calcium 500 mg tablet',           'Supplement',    150,  80,    2.00),
  ('MED-024', 'Lidocaine 2% injection',          'Anaesthetic',    26,  30,   35.00),
  ('MED-025', 'Povidone-iodine 10% solution',    'Antiseptic',     48,  20,   95.00),
  ('MED-026', 'Surgical gloves (pair)',          'Consumable',    900, 300,   12.00),
  ('MED-027', 'Syringe 5 ml',                    'Consumable',   1200, 400,    6.00),
  ('MED-028', 'Cotton roll 500 g',               'Consumable',     35,  20,  160.00),
  ('MED-029', 'N95 mask',                        'Consumable',    140, 200,   45.00),
  ('MED-030', 'Hand sanitizer 500 ml',           'Consumable',     60,  40,  150.00);

-- =====================================================================
-- 3. TOOL FUNCTIONS (one per MCP tool; each returns JSON; errors are plain sentences)
--    SECURITY DEFINER: they run as the table owner, so they can read the locked tables.
--    timezone = Asia/Kolkata: dates and times in the answers are IST.
-- =====================================================================

-- ---------- overview ----------
CREATE FUNCTION hospital_clock() RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT jsonb_build_object('now', to_char(now(), 'YYYY-MM-DD HH24:MI'), 'today', current_date,
                            'tomorrow', current_date + 1, 'weekday', trim(to_char(now(), 'Day')),
                            'timezone', 'Asia/Kolkata (IST)')
$$;

CREATE FUNCTION hospital_overview() RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT jsonb_build_object(
    'patients',                  (SELECT count(*) FROM patients),
    'doctors',                   (SELECT count(*) FROM doctors),
    'appointments_today',        (SELECT count(*) FROM appointments WHERE status <> 'cancelled' AND starts_at::date = current_date),
    'upcoming_appointments',     (SELECT count(*) FROM appointments WHERE status = 'booked' AND starts_at > now()),
    'beds_total',                (SELECT count(*) FROM beds),
    'beds_occupied',             (SELECT count(*) FROM beds WHERE patient_id IS NOT NULL),
    'medicines_low_stock',       (SELECT count(*) FROM medicines WHERE stock <= reorder_level),
    'unpaid_invoices',           (SELECT count(*) FROM invoices WHERE status = 'issued'),
    'unpaid_patient_amount_inr', (SELECT coalesce(sum(patient_amount_inr), 0) FROM invoices WHERE status = 'issued'),
    'claims_pending',            (SELECT count(*) FROM claims WHERE status = 'submitted'))
$$;

CREATE FUNCTION hospital_stats(p_group_by text DEFAULT 'month', p_months int DEFAULT 3, p_specialty text DEFAULT NULL) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_key    text := lower(coalesce(nullif(trim(p_group_by), ''), 'month'));
  v_months int  := greatest(1, least(coalesce(p_months, 3), 3));
  v_rows   jsonb;
BEGIN
  IF v_key NOT IN ('month', 'specialty', 'doctor', 'city') THEN
    RAISE EXCEPTION 'group_by must be one of: month, specialty, doctor, city.';
  END IF;
  SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY CASE WHEN v_key = 'month' THEN x.key END, x.revenue_inr DESC), '[]')
  INTO v_rows
  FROM (
    SELECT CASE v_key WHEN 'month' THEN to_char(a.starts_at, 'YYYY-MM') WHEN 'specialty' THEN d.specialty
                      WHEN 'doctor' THEN d.name ELSE p.city END AS key,
           count(*) AS visits,
           sum(i.total_inr) AS revenue_inr,
           sum(i.insurer_amount_inr) AS insurer_share_inr,
           sum(i.patient_amount_inr) AS patient_share_inr
    FROM appointments a
    JOIN doctors d ON d.id = a.doctor_id
    JOIN patients p ON p.id = a.patient_id
    JOIN invoices i ON i.appointment_id = a.id
    WHERE a.status = 'completed' AND a.starts_at >= now() - make_interval(months => v_months)
      AND (p_specialty IS NULL OR d.specialty ILIKE trim(p_specialty))
    GROUP BY 1
  ) x;
  RETURN jsonb_build_object('group_by', v_key, 'months', v_months, 'rows', v_rows);
END $$;

-- ---------- patients ----------
CREATE FUNCTION find_patients(p_name text DEFAULT '', p_city text DEFAULT NULL) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.id), '[]')
  FROM (SELECT id, name, age, city FROM patients
        WHERE name ILIKE '%' || coalesce(trim(p_name), '') || '%'
          AND (p_city IS NULL OR city ILIKE trim(p_city))
        ORDER BY id LIMIT 25) x
$$;

CREATE FUNCTION patient_summary(p_patient_id text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_id  text := upper(trim(p_patient_id));
  v_out jsonb;
BEGIN
  SELECT to_jsonb(pt) INTO v_out FROM patients pt WHERE pt.id = v_id;
  IF v_out IS NULL THEN
    RAISE EXCEPTION 'No patient "%". Use find_patients.', p_patient_id;
  END IF;
  RETURN v_out || jsonb_build_object(
    'policy', (SELECT to_jsonb(x) FROM (SELECT id, insurer, active, valid_until, specialties, coverage_percent
                                        FROM policies WHERE patient_id = v_id) x),
    'bed', (SELECT to_jsonb(x) FROM (SELECT id, ward FROM beds WHERE patient_id = v_id) x),
    'upcoming_appointments', (SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.starts_at), '[]')
                              FROM (SELECT a.id, a.starts_at, d.name AS doctor, d.specialty
                                    FROM appointments a JOIN doctors d ON d.id = a.doctor_id
                                    WHERE a.patient_id = v_id AND a.status = 'booked') x),
    'unpaid_invoices', (SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.created_at), '[]')
                        FROM (SELECT id, total_inr, patient_amount_inr, created_at
                              FROM invoices WHERE patient_id = v_id AND status = 'issued') x),
    'completed_visits', (SELECT count(*) FROM appointments WHERE patient_id = v_id AND status = 'completed'));
END $$;

-- ---------- appointments ----------
CREATE FUNCTION find_available_slots(p_specialty text, p_on_date date, p_doctor_id text DEFAULT NULL) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.starts_at, x.doctor_id), '[]')
  FROM (SELECT s.id AS slot_id, d.id AS doctor_id, d.name AS doctor, d.specialty, d.fee_inr, s.starts_at
        FROM slots s JOIN doctors d ON d.id = s.doctor_id
        WHERE d.specialty ILIKE trim(p_specialty)
          AND s.starts_at::date = p_on_date
          AND s.starts_at > now()
          AND (p_doctor_id IS NULL OR d.id = upper(trim(p_doctor_id)))
          AND NOT EXISTS (SELECT 1 FROM appointments a WHERE a.slot_id = s.id AND a.status <> 'cancelled')
        ORDER BY s.starts_at, d.id LIMIT 40) x
$$;

CREATE FUNCTION check_insurance(p_patient_id text, p_specialty text, p_service_date date) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_id     text := upper(trim(p_patient_id));
  v_pol    policies;
  v_reason text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM patients WHERE id = v_id) THEN
    RAISE EXCEPTION 'No patient "%". Use find_patients.', p_patient_id;
  END IF;
  SELECT * INTO v_pol FROM policies WHERE patient_id = v_id;
  IF NOT FOUND THEN
    v_reason := 'no insurance policy';
  ELSIF NOT v_pol.active THEN
    v_reason := 'policy is inactive';
  ELSIF p_service_date NOT BETWEEN v_pol.valid_from AND v_pol.valid_until THEN
    v_reason := format('policy is not valid on %s (valid until %s)', p_service_date, v_pol.valid_until);
  ELSIF NOT EXISTS (SELECT 1 FROM unnest(v_pol.specialties) sp WHERE lower(sp) = lower(trim(p_specialty))) THEN
    v_reason := format('policy does not cover %s', p_specialty);
  END IF;
  RETURN jsonb_build_object(
    'patient_id', v_id, 'specialty', p_specialty, 'service_date', p_service_date,
    'eligible', v_reason IS NULL,
    'reason', coalesce(v_reason, format('covered at %s%%', v_pol.coverage_percent)),
    'coverage_percent', CASE WHEN v_reason IS NULL THEN v_pol.coverage_percent ELSE 0 END,
    'policy_id', v_pol.id, 'insurer', v_pol.insurer);
END $$;

CREATE FUNCTION book_appointment(p_patient_id text, p_slot_id text, p_payment_mode text DEFAULT 'insurance') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_id      text := upper(trim(p_patient_id));
  v_mode    text := lower(trim(coalesce(p_payment_mode, 'insurance')));
  v_name    text;
  v_slot    record;
  v_cover   jsonb;
  v_pct     int;
  v_insurer numeric;
  v_apt     text;
  v_inv     record;
BEGIN
  IF v_mode NOT IN ('insurance', 'self_pay') THEN
    RAISE EXCEPTION 'payment_mode must be insurance or self_pay.';
  END IF;
  SELECT name INTO v_name FROM patients WHERE id = v_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No patient "%". Use find_patients.', p_patient_id;
  END IF;
  -- Lock the slot row: two people booking the same slot at once are handled one after the other.
  SELECT s.id, s.starts_at, d.id AS doctor_id, d.name AS doctor, d.specialty, d.fee_inr INTO v_slot
  FROM slots s JOIN doctors d ON d.id = s.doctor_id WHERE s.id = trim(p_slot_id) FOR UPDATE OF s;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No slot "%". Use find_available_slots.', p_slot_id;
  END IF;
  IF v_slot.starts_at <= now() THEN
    RAISE EXCEPTION 'That slot is in the past.';
  END IF;
  IF EXISTS (SELECT 1 FROM appointments WHERE slot_id = v_slot.id AND status <> 'cancelled') THEN
    RAISE EXCEPTION 'That slot is already taken. Call find_available_slots again.';
  END IF;
  IF EXISTS (SELECT 1 FROM appointments WHERE patient_id = v_id AND starts_at = v_slot.starts_at AND status = 'booked') THEN
    RAISE EXCEPTION 'The patient already has an appointment at that time.';
  END IF;
  v_cover := check_insurance(v_id, v_slot.specialty, v_slot.starts_at::date);
  IF v_mode = 'insurance' AND NOT (v_cover ->> 'eligible')::boolean THEN
    RAISE EXCEPTION 'Not covered by insurance: %. Ask the user whether to book as self_pay.', v_cover ->> 'reason';
  END IF;
  v_pct := CASE WHEN v_mode = 'insurance' THEN (v_cover ->> 'coverage_percent')::int ELSE 0 END;
  v_insurer := round(v_slot.fee_inr * v_pct / 100.0, 2);

  INSERT INTO appointments (patient_id, doctor_id, slot_id, starts_at, status)
  VALUES (v_id, v_slot.doctor_id, v_slot.id, v_slot.starts_at, 'booked') RETURNING id INTO v_apt;
  INSERT INTO invoices (patient_id, appointment_id, total_inr, insurer_amount_inr, patient_amount_inr)
  VALUES (v_id, v_apt, v_slot.fee_inr, v_insurer, v_slot.fee_inr - v_insurer)
  RETURNING id, total_inr, insurer_amount_inr, patient_amount_inr INTO v_inv;

  RETURN jsonb_build_object('booked', v_apt, 'patient', v_name, 'doctor', v_slot.doctor, 'specialty', v_slot.specialty,
                            'starts_at', v_slot.starts_at, 'payment_mode', v_mode, 'invoice', to_jsonb(v_inv));
END $$;

CREATE FUNCTION list_appointments(p_patient_id text DEFAULT NULL, p_doctor_id text DEFAULT NULL, p_on_date date DEFAULT NULL,
                                  p_status text DEFAULT NULL, p_limit int DEFAULT 25) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.starts_at DESC), '[]')
  FROM (SELECT a.id, a.starts_at, a.status, p.id AS patient_id, p.name AS patient, d.name AS doctor, d.specialty
        FROM appointments a JOIN patients p ON p.id = a.patient_id JOIN doctors d ON d.id = a.doctor_id
        WHERE (p_patient_id IS NULL OR a.patient_id = upper(trim(p_patient_id)))
          AND (p_doctor_id IS NULL OR a.doctor_id = upper(trim(p_doctor_id)))
          AND (p_on_date IS NULL OR a.starts_at::date = p_on_date)
          AND (p_status IS NULL OR a.status = lower(trim(p_status)))
        ORDER BY a.starts_at DESC
        LIMIT greatest(1, least(coalesce(p_limit, 25), 100))) x
$$;

CREATE FUNCTION cancel_appointment(p_appointment_id text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_id  text := upper(trim(p_appointment_id));
  v_apt appointments;
  v_inv invoices;
BEGIN
  SELECT * INTO v_apt FROM appointments WHERE id = v_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No appointment "%".', p_appointment_id;
  END IF;
  IF v_apt.status <> 'booked' THEN
    RAISE EXCEPTION 'Only booked appointments can be cancelled; this one is %.', v_apt.status;
  END IF;
  SELECT * INTO v_inv FROM invoices WHERE appointment_id = v_id FOR UPDATE;
  IF FOUND AND (v_inv.status = 'paid' OR EXISTS (SELECT 1 FROM claims WHERE invoice_id = v_inv.id)) THEN
    RAISE EXCEPTION 'This appointment is already paid or claimed; it needs manual handling.';
  END IF;
  UPDATE appointments SET status = 'cancelled' WHERE id = v_id;
  UPDATE invoices SET status = 'void' WHERE appointment_id = v_id;
  RETURN jsonb_build_object('cancelled', v_id, 'invoice_voided', v_inv.id);
END $$;

-- ---------- beds ----------
CREATE FUNCTION list_beds(p_ward text DEFAULT NULL, p_free_only boolean DEFAULT true) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT jsonb_build_object(
    'by_ward', (SELECT jsonb_agg(to_jsonb(x) ORDER BY x.ward)
                FROM (SELECT ward, count(*) AS total, count(patient_id) AS occupied, count(*) - count(patient_id) AS free
                      FROM beds GROUP BY ward) x),
    'beds', (SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.id), '[]')
             FROM (SELECT b.id, b.ward, b.daily_rate_inr, b.patient_id, p.name AS patient
                   FROM beds b LEFT JOIN patients p ON p.id = b.patient_id
                   WHERE (p_ward IS NULL OR b.ward ILIKE trim(p_ward))
                     AND (NOT coalesce(p_free_only, true) OR b.patient_id IS NULL)) x))
$$;

CREATE FUNCTION allocate_bed(p_patient_id text, p_bed_id text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_pid  text := upper(trim(p_patient_id));
  v_bid  text := upper(trim(p_bed_id));
  v_bed  beds;
  v_curr text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM patients WHERE id = v_pid) THEN
    RAISE EXCEPTION 'No patient "%". Use find_patients.', p_patient_id;
  END IF;
  SELECT * INTO v_bed FROM beds WHERE id = v_bid FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No bed "%". Use list_beds.', p_bed_id;
  END IF;
  IF v_bed.patient_id IS NOT NULL THEN
    RAISE EXCEPTION '% is occupied by %.', v_bid, v_bed.patient_id;
  END IF;
  SELECT id INTO v_curr FROM beds WHERE patient_id = v_pid;
  IF FOUND THEN
    RAISE EXCEPTION '% is already in %. Release that bed first.', v_pid, v_curr;
  END IF;
  UPDATE beds SET patient_id = v_pid WHERE id = v_bid;
  RETURN jsonb_build_object('bed', v_bid, 'ward', v_bed.ward, 'patient_id', v_pid, 'status', 'allocated');
END $$;

CREATE FUNCTION release_bed(p_bed_id text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_bid text := upper(trim(p_bed_id));
  v_bed beds;
BEGIN
  SELECT * INTO v_bed FROM beds WHERE id = v_bid FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No bed "%". Use list_beds.', p_bed_id;
  END IF;
  IF v_bed.patient_id IS NULL THEN
    RAISE EXCEPTION '% is already free.', v_bid;
  END IF;
  UPDATE beds SET patient_id = NULL WHERE id = v_bid;
  RETURN jsonb_build_object('bed', v_bid, 'released_patient', v_bed.patient_id, 'status', 'free');
END $$;

-- ---------- pharmacy (inventory only) ----------
CREATE FUNCTION search_medicines(p_query text DEFAULT '', p_category text DEFAULT NULL) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT coalesce(jsonb_agg(to_jsonb(m) ORDER BY m.id), '[]')
  FROM (SELECT * FROM medicines
        WHERE name ILIKE '%' || coalesce(trim(p_query), '') || '%'
          AND (p_category IS NULL OR category ILIKE trim(p_category))
        ORDER BY id LIMIT 40) m
$$;

CREATE FUNCTION low_stock_medicines() RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.stock::float / greatest(x.reorder_level, 1), x.id), '[]')
  FROM (SELECT id, name, category, stock, reorder_level, unit_price_inr,
               reorder_level * 2 - stock AS suggested_order_qty
        FROM medicines WHERE stock <= reorder_level) x
$$;

CREATE FUNCTION receive_stock(p_medicine_id text, p_quantity int) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_id  text := upper(trim(p_medicine_id));
  v_med medicines;
BEGIN
  IF p_quantity IS NULL OR p_quantity < 1 OR p_quantity > 10000 THEN
    RAISE EXCEPTION 'quantity must be between 1 and 10000.';
  END IF;
  UPDATE medicines SET stock = stock + p_quantity WHERE id = v_id RETURNING * INTO v_med;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No medicine "%". Use search_medicines.', p_medicine_id;
  END IF;
  INSERT INTO stock_receipts (medicine_id, quantity) VALUES (v_id, p_quantity);
  RETURN jsonb_build_object('received', p_quantity, 'id', v_med.id, 'name', v_med.name,
                            'stock', v_med.stock, 'reorder_level', v_med.reorder_level);
END $$;

-- ---------- billing and claims (demo only) ----------
CREATE FUNCTION list_invoices(p_patient_id text DEFAULT NULL, p_status text DEFAULT NULL, p_limit int DEFAULT 25) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.created_at DESC, x.id DESC), '[]')
  FROM (SELECT i.id, i.patient_id, p.name AS patient, i.appointment_id, i.total_inr, i.insurer_amount_inr,
               i.patient_amount_inr, i.status, i.payment_reference, i.created_at
        FROM invoices i JOIN patients p ON p.id = i.patient_id
        WHERE (p_patient_id IS NULL OR i.patient_id = upper(trim(p_patient_id)))
          AND (p_status IS NULL OR i.status = lower(trim(p_status)))
        ORDER BY i.created_at DESC, i.id DESC
        LIMIT greatest(1, least(coalesce(p_limit, 25), 100))) x
$$;

CREATE FUNCTION record_payment(p_invoice_id text, p_reference text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_id  text := upper(trim(p_invoice_id));
  v_ref text := trim(coalesce(p_reference, ''));
  v_inv invoices;
BEGIN
  IF length(v_ref) NOT BETWEEN 3 AND 60 THEN
    RAISE EXCEPTION 'reference must be 3-60 characters.';
  END IF;
  SELECT * INTO v_inv FROM invoices WHERE id = v_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No invoice "%".', p_invoice_id;
  END IF;
  IF v_inv.status <> 'issued' THEN
    RAISE EXCEPTION 'Only unpaid (issued) invoices can be paid; this one is %.', v_inv.status;
  END IF;
  IF EXISTS (SELECT 1 FROM invoices WHERE payment_reference = v_ref) THEN
    RAISE EXCEPTION 'Payment reference % was already used.', v_ref;
  END IF;
  UPDATE invoices SET status = 'paid', payment_reference = v_ref WHERE id = v_id;
  RETURN jsonb_build_object('invoice', v_id, 'status', 'paid', 'amount_inr', v_inv.patient_amount_inr, 'reference', v_ref);
END $$;

CREATE FUNCTION submit_claim(p_invoice_id text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
DECLARE
  v_id    text := upper(trim(p_invoice_id));
  v_inv   invoices;
  v_claim claims;
BEGIN
  SELECT * INTO v_inv FROM invoices WHERE id = v_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'No invoice "%".', p_invoice_id;
  END IF;
  IF v_inv.status = 'void' THEN
    RAISE EXCEPTION 'Cannot claim a void invoice.';
  END IF;
  IF v_inv.insurer_amount_inr <= 0 THEN
    RAISE EXCEPTION 'This invoice has no insurance share to claim.';
  END IF;
  SELECT * INTO v_claim FROM claims WHERE invoice_id = v_id;
  IF FOUND THEN
    RAISE EXCEPTION 'Already claimed: % (%).', v_claim.id, v_claim.status;
  END IF;
  INSERT INTO claims (invoice_id, amount_inr, status) VALUES (v_id, v_inv.insurer_amount_inr, 'submitted')
  RETURNING * INTO v_claim;
  RETURN jsonb_build_object('invoice', v_id, 'claim', v_claim.id, 'amount_inr', v_claim.amount_inr, 'status', v_claim.status);
END $$;

CREATE FUNCTION list_claims(p_patient_id text DEFAULT NULL, p_status text DEFAULT NULL, p_limit int DEFAULT 25) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public SET timezone = 'Asia/Kolkata' AS $$
  SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.created_at DESC, x.id DESC), '[]')
  FROM (SELECT c.id, c.invoice_id, i.patient_id, p.name AS patient, c.amount_inr, c.status, c.created_at
        FROM claims c JOIN invoices i ON i.id = c.invoice_id JOIN patients p ON p.id = i.patient_id
        WHERE (p_patient_id IS NULL OR i.patient_id = upper(trim(p_patient_id)))
          AND (p_status IS NULL OR c.status = lower(trim(p_status)))
        ORDER BY c.created_at DESC, c.id DESC
        LIMIT greatest(1, least(coalesce(p_limit, 25), 100))) x
$$;

-- =====================================================================
-- 4. SECURITY
--    Tables: row level security ON and no policies, and no direct access for the API keys,
--            so nobody can read or change rows through the REST API directly.
--    Functions: callable by the API keys (anon = publishable key, service_role = secret key).
-- =====================================================================
DO $$
DECLARE
  t text;
  f text;
BEGIN
  FOREACH t IN ARRAY ARRAY['patients','doctors','policies','slots','appointments','invoices','claims','beds','medicines','stock_receipts'] LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC, anon, authenticated', t);
  END LOOP;
  FOREACH f IN ARRAY ARRAY['hospital_clock','hospital_overview','hospital_stats','find_patients','patient_summary',
      'find_available_slots','check_insurance','book_appointment','list_appointments','cancel_appointment',
      'list_beds','allocate_bed','release_bed','search_medicines','low_stock_medicines','receive_stock',
      'list_invoices','record_payment','submit_claim','list_claims'] LOOP
    EXECUTE format('REVOKE ALL ON FUNCTION public.%I FROM PUBLIC', f);
    -- Using the SECRET key (sb_secret_...) in the server? Then drop "anon, authenticated, " below,
    -- so that the publishable key alone can no longer call the tools.
    EXECUTE format('GRANT EXECUTE ON FUNCTION public.%I TO anon, authenticated, service_role', f);
  END LOOP;
END $$;

COMMIT;

-- Tell Supabase's REST API about the new functions right away.
NOTIFY pgrst, 'reload schema';

-- Quick check: you should see rows in every table.
SELECT 'patients' AS table_name, count(*) FROM patients
UNION ALL SELECT 'doctors', count(*) FROM doctors
UNION ALL SELECT 'slots', count(*) FROM slots
UNION ALL SELECT 'appointments', count(*) FROM appointments
UNION ALL SELECT 'invoices', count(*) FROM invoices
UNION ALL SELECT 'claims', count(*) FROM claims
UNION ALL SELECT 'beds', count(*) FROM beds
UNION ALL SELECT 'medicines', count(*) FROM medicines;
