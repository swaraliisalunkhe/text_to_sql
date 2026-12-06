MEMBER 1 DELIVERABLES

1. Member1_Database_and_Data_Quality_Report.docx
   Consolidated schema, relationship, key, quality and business-rule findings.

2. Member1_Validation_Queries.sql
   Read-only SELECT queries used for profiling and validation.

3. Member1_Company_Review_Talking_Points.docx
   Short speaking notes for the company review.

4. README.txt
   Handover notes.

Add the two CSV exports you created in DBeaver:
- schema_columns.csv
- table_row_counts.csv

Database: lending_sample (PostgreSQL), public schema.
Source access was read-only. No source records were changed.
Do not include credentials in the project folder, screenshots, or source control.

Items for company confirmation:
- 27 staff records have NULL outlet_code.
- One Head - Lending Business record has NULL manager_id.
- Two additional position labels appear: Head - Lending Business and Manager - Business MIS.

Business-rule reminders:
- Group payout: stage='Payout' AND stage_status='Settled'.
- Individual payout: stage='PAYOUT' AND file_status='DONE'.
- Use event timestamps for event counts.
- Loan amounts are rupees; targets and portfolio are crores.
- overdue_accounts is a daily stock measure; do not sum across dates.
- Ignore individual_loans.summary_status.
