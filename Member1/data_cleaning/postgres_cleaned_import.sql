/*
  Clean-data PostgreSQL DDL for lending_sample_clean.
  Connect DBeaver to the separate lending_sample_clean database before running.
  This file creates tables only; it does not connect to or change lending_sample.
  Import each CSV with DBeaver's Import Data wizard after running this DDL.
  Keep source column names and order exactly as declared below.
*/

CREATE TABLE IF NOT EXISTS public.outlets (
  outlet_code TEXT PRIMARY KEY,
  outlet_name TEXT,
  state_name TEXT,
  cluster_name TEXT,
  zone_name TEXT,
  tier TEXT,
  opened_on DATE,
  group_portfolio NUMERIC(18, 2),
  indiv_portfolio NUMERIC(18, 2)
);

CREATE TABLE IF NOT EXISTS public.staff (
  staff_no BIGINT PRIMARY KEY,
  full_name TEXT,
  position TEXT,
  outlet_code TEXT,
  manager_id BIGINT,
  joined_on DATE,
  exit_date DATE,
  staff_status TEXT
);

CREATE TABLE IF NOT EXISTS public.outlet_targets (
  outlet_code TEXT NOT NULL,
  target_day DATE NOT NULL,
  group_target NUMERIC(18, 6),
  indiv_target NUMERIC(18, 6),
  PRIMARY KEY (outlet_code, target_day)
);

CREATE TABLE IF NOT EXISTS public.group_loans (
  loan_ref BIGINT PRIMARY KEY,
  outlet_code TEXT,
  outlet_name TEXT,
  zone_name TEXT,
  scheme TEXT,
  origin_type TEXT,
  requested_amt BIGINT,
  approved_amt BIGINT,
  stage TEXT,
  stage_status TEXT,
  created_ts TIMESTAMP WITHOUT TIME ZONE,
  officer_id BIGINT,
  officer_name TEXT,
  ready_at TIMESTAMP WITHOUT TIME ZONE,
  paid_at TIMESTAMP WITHOUT TIME ZONE,
  paid_amt BIGINT,
  rejected_at TIMESTAMP WITHOUT TIME ZONE,
  reject_reason TEXT,
  rejected_by BIGINT,
  outlet_head_id BIGINT,
  cluster_head_id BIGINT,
  zonal_head_id BIGINT
);

CREATE TABLE IF NOT EXISTS public.individual_loans (
  app_no BIGINT PRIMARY KEY,
  outlet_id TEXT,
  zone TEXT,
  loan_product TEXT,
  customer_segment TEXT,
  applied_at TIMESTAMP WITHOUT TIME ZONE,
  stage TEXT,
  file_status TEXT,
  summary_status TEXT,
  proposed_amt BIGINT,
  assessed_amt BIGINT,
  sanctioned_amt BIGINT,
  payout_at TIMESTAMP WITHOUT TIME ZONE,
  payout_amt BIGINT,
  officer_id BIGINT,
  officer_name TEXT,
  underwriter_id BIGINT,
  underwritten_at TIMESTAMP WITHOUT TIME ZONE,
  ready_at TIMESTAMP WITHOUT TIME ZONE,
  rejected_by BIGINT,
  reject_remarks TEXT,
  rejected_at TIMESTAMP WITHOUT TIME ZONE,
  outlet_head_id BIGINT,
  cluster_head_id BIGINT,
  zonal_head_id BIGINT
);

CREATE TABLE IF NOT EXISTS public.overdue_daily (
  outlet_code TEXT NOT NULL,
  loan_type TEXT NOT NULL,
  as_of_date DATE NOT NULL,
  opening_current BIGINT,
  dues_today BIGINT,
  dues_mtd BIGINT,
  new_overdue BIGINT,
  cured_today BIGINT,
  cured_mtd BIGINT,
  overdue_accounts BIGINT,
  opening_1_30 BIGINT,
  opening_31_60 BIGINT,
  opening_61_90 BIGINT,
  opening_90_plus BIGINT,
  outlet_head TEXT,
  PRIMARY KEY (outlet_code, loan_type, as_of_date)
);

CREATE TABLE IF NOT EXISTS public.staff_attendance (
  staff_no BIGINT NOT NULL,
  attendance_date DATE NOT NULL,
  attendance_code TEXT,
  PRIMARY KEY (staff_no, attendance_date)
);

-- Logical relationships can be added after import if desired. The CSV audit
-- reports 240 individual_loans.underwriter_id values without a staff match;
-- do not create a foreign key on underwriter_id.
