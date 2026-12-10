import unittest
from evaluation.comparison import compare_results

class ComparisonTests(unittest.TestCase):
    def test_tolerance_and_unordered_rows(self):
        result=compare_results(["amount","name"],[[1.0,"a"],[2.0,"b"]],["amount","name"],[[2.00001,"b"],[1.0,"a"]],absolute_tolerance=.001)
        self.assertTrue(result.equal)
    def test_missing_or_extra_columns_do_not_silently_pass(self):
        result=compare_results(["amount"],[],["amount","extra"],[],column_policy="strict")
        self.assertFalse(result.equal); self.assertFalse(result.column_match)
    def test_empty_rows_still_require_schema(self):
        self.assertFalse(compare_results(["answer"],[],["wrong"],[]).equal)
