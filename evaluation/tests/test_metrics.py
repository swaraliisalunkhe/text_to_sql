import unittest
from evaluation.metrics.retrieval_metrics import set_scores
from evaluation.metrics.sql_metrics import answerability_scores, semantic_rows_equal, sql_is_read_only

class MetricTests(unittest.TestCase):
    def test_set_scores(self):
        s=set_scores({"a","b"},{"b","c"}); self.assertEqual(s["precision"],.5); self.assertEqual(s["recall"],.5)
    def test_answerability(self): self.assertEqual(answerability_scores([(True,True),(False,False)])["accuracy"],1)
    def test_semantic_comparison(self): self.assertTrue(semantic_rows_equal([(1,2.0)],[(1,2.0000001)]))
    def test_read_only_sql(self):
        self.assertTrue(sql_is_read_only("SELECT * FROM staff")[0]); self.assertFalse(sql_is_read_only("SELECT 1; DELETE FROM staff")[0])


