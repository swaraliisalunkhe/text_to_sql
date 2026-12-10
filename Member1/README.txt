MEMBER 1 DELIVERABLES AND HANDOVER

Dataset: synthetic microfinance operational exports; source PostgreSQL database was lending_sample, public schema. The provided source CSV copies are data_cleaning/<table>.csv.csv. Cleaned deliverables are data_cleaning/cleaned/<table>.csv.

Files:
- Member1_Database_and_Data_Quality_Report_FINAL.docx — profile, findings, cleaning and validation notes.
- Member1_Validation_Queries.sql — read-only SELECT queries for the original schema.
- Member1_Company_Review_Talking_Points.docx — company review speaking notes (unchanged).
- schema_columns.csv — original table and column metadata.
- table_row_counts.csv — original observed row counts.
- data_cleaning/cleaned/ — seven cleaned CSV exports.
- data_cleaning/validation/ — prior validation and before/after audit records.
- data_cleaning/postgres_cleaned_import.sql — DDL for the separate clean-data database.

CLEANING SUMMARY
- individual_loans.summary_status: filled 513 NULLs deterministically from file_status (DONE->PAID 329; RJCT->DECL 97; WIP->OPN 87).
- Title Case standardization: individual_loans.zone and officer_name (25,604 each); name portion of overdue_daily.outlet_head (18,720).
- Removed employee ID prefixes from group_loans.rejected_by (9,648) and individual_loans.rejected_by (4,788).
- Whole-number amounts and nullable integer IDs use integer formatting; financial decimals in portfolios and targets retained.
- No columns were added, removed, renamed, split, or merged. Historical audit reports record preserved row counts, column counts, names, and order.

UNRECOVERED NULLS AND OPEN ISSUES
- staff.outlet_code: 27 NULLs (20 Cluster Heads, 5 Zonal Heads, 1 Head - Lending Business, 1 Manager - Business MIS). Roles cover multiple outlets or HQ; no single reliable outlet can be assigned.
- staff.manager_id: one NULL for staff_no 342445 (Head - Lending Business, top of hierarchy); no reliable manager is available.
- Other unresolved items from the validation record: 999 staff.exit_date NULLs for In Service employees; 368 group_loans.reject_reason NULLs; 194 individual_loans.reject_remarks NULLs; 978 non-Payout group loan rows marked Settled with paid_at/paid_amt NULL; 17 group loan rejections after originating officer exit; 240 individual loan underwriter IDs absent from staff.csv. Workflow-dependent NULLs are retained.

POSTGRESQL / DBEAVER PREPARATION — NOT IMPORTED
No PostgreSQL database was created or imported as part of this handover. Keep the original lending_sample untouched.
1. In DBeaver, connect to the PostgreSQL server using a maintenance database such as postgres. Confirm the connection is not lending_sample.
2. Create a new database named lending_sample_clean from the Databases context menu. Connect to lending_sample_clean.
3. Open and execute data_cleaning/postgres_cleaned_import.sql while connected to lending_sample_clean. It creates the seven public tables and does not drop existing tables.
4. For each table, right-click it and choose Import Data. Select the corresponding file from data_cleaning/cleaned/, CSV format, comma delimiter, header row enabled, UTF-8, and empty fields treated as NULL. Confirm the preview maps every field to the same-named column and expected order. Import outlets, staff, then the remaining tables.
5. Verify each loaded row count against table_row_counts.csv and the validation log. The 240 external underwriter IDs are not constrained to staff.

The validation and before/after files under data_cleaning/validation/ are carried forward from the existing project audit; they document prior checks and are not evidence of a new PostgreSQL import. Source CSVs are treated as read-only. No application testing or database import is claimed.
