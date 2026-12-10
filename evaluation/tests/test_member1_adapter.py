import tempfile, unittest
from pathlib import Path
from evaluation.adapters.member1_database import Member1DatabaseAdapter
from evaluation.contracts import EvaluationContext

class Member1AdapterTests(unittest.TestCase):
    def test_offline_validation_uses_artifacts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); m=root/"Member1";m.mkdir()
            (m/"schema_columns.csv").write_text("table_name,column_name,data_type,nullable\nstaff,staff_id,integer,false\ngroup_loans,loan_id,integer,false\nindividual_loans,loan_id,integer,false\noutlets,outlet_id,integer,false\noutlet_targets,outlet_id,integer,false\noverdue_daily,report_date,date,false\nstaff_attendance,staff_id,integer,false\n")
            (m/"table_row_counts.csv").write_text("table,row_count\nstaff,1\n")
            (m/"Member1_Validation_Queries.sql").write_text("SELECT staff_id FROM staff")
            result=Member1DatabaseAdapter().evaluate(EvaluationContext(str(root)))
            self.assertEqual(result.status,"completed")
            self.assertTrue(any(x.case_id=="m1.validation_queries.read_only" and x.status=="pass" for x in result.cases))


