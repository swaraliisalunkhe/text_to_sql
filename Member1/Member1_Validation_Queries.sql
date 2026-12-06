/*
MEMBER 1 – READ-ONLY VALIDATION QUERIES
Database: lending_sample | Schema: public
Run only SELECT statements. Do not modify company data.
*/

-- Exact row counts
SELECT 'outlets' AS table_name, COUNT(*) AS row_count FROM outlets
UNION ALL SELECT 'staff', COUNT(*) FROM staff
UNION ALL SELECT 'group_loans', COUNT(*) FROM group_loans
UNION ALL SELECT 'individual_loans', COUNT(*) FROM individual_loans
UNION ALL SELECT 'outlet_targets', COUNT(*) FROM outlet_targets
UNION ALL SELECT 'staff_attendance', COUNT(*) FROM staff_attendance
UNION ALL SELECT 'overdue_daily', COUNT(*) FROM overdue_daily
ORDER BY table_name;

-- Candidate key checks
SELECT 'outlets.outlet_code' AS key_name, COUNT(*) AS total_rows,
       COUNT(DISTINCT outlet_code) AS unique_keys FROM outlets
UNION ALL
SELECT 'group_loans.loan_ref', COUNT(*), COUNT(DISTINCT loan_ref) FROM group_loans
UNION ALL
SELECT 'individual_loans.app_no', COUNT(*), COUNT(DISTINCT app_no) FROM individual_loans;

SELECT 'outlet_targets' AS table_name, COUNT(*) AS total_rows,
       COUNT(DISTINCT (outlet_code, target_day)) AS unique_keys FROM outlet_targets
UNION ALL
SELECT 'overdue_daily', COUNT(*),
       COUNT(DISTINCT (outlet_code, loan_type, as_of_date)) FROM overdue_daily
UNION ALL
SELECT 'staff_attendance', COUNT(*),
       COUNT(DISTINCT (staff_no, attendance_date)) FROM staff_attendance;

-- Loan to outlet matching
SELECT COUNT(*) AS total_rows, COUNT(o.outlet_code) AS matched,
       COUNT(*) - COUNT(o.outlet_code) AS unmatched
FROM group_loans g LEFT JOIN outlets o ON g.outlet_code=o.outlet_code;

SELECT COUNT(*) AS total_rows, COUNT(o.outlet_code) AS matched,
       COUNT(*) - COUNT(o.outlet_code) AS unmatched
FROM individual_loans i LEFT JOIN outlets o ON i.outlet_id=o.outlet_code;

-- Staff manager/outlet matching
SELECT COUNT(*) AS staff_with_manager, COUNT(s2.staff_no) AS valid_manager_references,
       COUNT(*)-COUNT(s2.staff_no) AS unmatched_manager_references
FROM staff s1 LEFT JOIN staff s2 ON s1.manager_id=s2.staff_no
WHERE s1.manager_id IS NOT NULL;

SELECT COUNT(*) AS staff_with_outlet, COUNT(o.outlet_code) AS valid_outlet_references,
       COUNT(*)-COUNT(o.outlet_code) AS unmatched_outlet_references
FROM staff s LEFT JOIN outlets o ON s.outlet_code=o.outlet_code
WHERE s.outlet_code IS NOT NULL;

SELECT COUNT(*) AS total_attendance_records, COUNT(s.staff_no) AS matched_staff_records,
       COUNT(*)-COUNT(s.staff_no) AS unmatched_staff_records
FROM staff_attendance a LEFT JOIN staff s ON a.staff_no=s.staff_no;

SELECT COUNT(*) AS total_target_records, COUNT(o.outlet_code) AS matched_outlet_records,
       COUNT(*)-COUNT(o.outlet_code) AS unmatched_outlet_records
FROM outlet_targets t LEFT JOIN outlets o ON t.outlet_code=o.outlet_code;

-- Staff exceptions and distributions
SELECT COUNT(*) AS total_staff,
       COUNT(*) FILTER (WHERE outlet_code IS NULL) AS missing_outlet_code,
       COUNT(*) FILTER (WHERE manager_id IS NULL) AS missing_manager_id,
       COUNT(*) FILTER (WHERE joined_on IS NULL) AS missing_joined_on,
       COUNT(*) FILTER (WHERE position IS NULL) AS missing_position,
       COUNT(*) FILTER (WHERE staff_status IS NULL) AS missing_staff_status
FROM staff;

SELECT staff_no, position, staff_status, outlet_code
FROM staff WHERE manager_id IS NULL;

SELECT position, staff_status, COUNT(*) AS employees_without_outlet
FROM staff WHERE outlet_code IS NULL
GROUP BY position, staff_status ORDER BY position, staff_status;

SELECT position, staff_status, COUNT(*) AS employee_count
FROM staff GROUP BY position, staff_status ORDER BY position, staff_status;

-- Attendance profile
SELECT attendance_code, COUNT(*) AS record_count
FROM staff_attendance GROUP BY attendance_code ORDER BY attendance_code;

SELECT MIN(attendance_date) AS first_date, MAX(attendance_date) AS last_date,
       COUNT(DISTINCT attendance_date) AS distinct_dates
FROM staff_attendance;

-- Targets
SELECT MIN(target_day) AS first_date, MAX(target_day) AS last_date,
       COUNT(DISTINCT target_day) AS distinct_dates
FROM outlet_targets;

SELECT COUNT(*) AS total_records,
       COUNT(*) FILTER (WHERE group_target IS NULL) AS missing_group_targets,
       COUNT(*) FILTER (WHERE indiv_target IS NULL) AS missing_indiv_targets,
       COUNT(*) FILTER (WHERE group_target < 0) AS negative_group_targets,
       COUNT(*) FILTER (WHERE indiv_target < 0) AS negative_indiv_targets
FROM outlet_targets;

-- Overdue daily
SELECT loan_type, COUNT(*) AS total_records,
       COUNT(DISTINCT outlet_code) AS outlets,
       COUNT(DISTINCT as_of_date) AS dates,
       COUNT(*) FILTER (WHERE opening_current IS NULL) AS missing_opening_current,
       COUNT(*) FILTER (WHERE overdue_accounts IS NULL) AS missing_overdue_accounts,
       COUNT(*) FILTER (WHERE opening_current < 0 OR overdue_accounts < 0
                         OR new_overdue < 0 OR cured_today < 0 OR dues_today < 0)
           AS negative_value_records
FROM overdue_daily GROUP BY loan_type ORDER BY loan_type;

SELECT MIN(as_of_date) AS first_date, MAX(as_of_date) AS last_date,
       COUNT(DISTINCT as_of_date) AS distinct_dates,
       COUNT(DISTINCT loan_type) AS loan_type_count
FROM overdue_daily;

-- Loan core completeness and date ranges
SELECT COUNT(*) AS total_group_loans, MIN(created_ts) AS first_created,
       MAX(created_ts) AS last_created,
       COUNT(*) FILTER (WHERE loan_ref IS NULL) AS missing_loan_ref,
       COUNT(*) FILTER (WHERE outlet_code IS NULL) AS missing_outlet_code,
       COUNT(*) FILTER (WHERE stage IS NULL) AS missing_stage,
       COUNT(*) FILTER (WHERE stage_status IS NULL) AS missing_stage_status,
       COUNT(*) FILTER (WHERE created_ts IS NULL) AS missing_created_ts
FROM group_loans;

SELECT COUNT(*) AS total_individual_loans, MIN(applied_at) AS first_applied,
       MAX(applied_at) AS last_applied,
       COUNT(*) FILTER (WHERE app_no IS NULL) AS missing_app_no,
       COUNT(*) FILTER (WHERE outlet_id IS NULL) AS missing_outlet_id,
       COUNT(*) FILTER (WHERE applied_at IS NULL) AS missing_applied_at,
       COUNT(*) FILTER (WHERE stage IS NULL) AS missing_stage,
       COUNT(*) FILTER (WHERE file_status IS NULL) AS missing_file_status
FROM individual_loans;

-- Workflow distributions
SELECT stage, stage_status, COUNT(*) AS record_count
FROM group_loans GROUP BY stage, stage_status ORDER BY stage, stage_status;

SELECT stage, file_status, COUNT(*) AS record_count
FROM individual_loans GROUP BY stage, file_status ORDER BY stage, file_status;

/*
Company rules to preserve:
Group payout = stage 'Payout' AND stage_status 'Settled'.
Individual payout = stage 'PAYOUT' AND file_status 'DONE'.
Use event timestamps for event counts, not just current stage.
Loan amounts are rupees; targets and portfolio are crores.
overdue_accounts is daily stock; do not sum across dates.
Ignore individual_loans.summary_status.
Attendance credits/exclusions follow the company's supplied code definitions.
*/
