import tempfile, unittest
from pathlib import Path
from evaluation.contracts import AdapterAvailability, AdapterMetadata, EvaluationResult
from evaluation.reporting.report_generator import write_run

class ReportingTests(unittest.TestCase):
    def test_unique_report_layout(self):
        with tempfile.TemporaryDirectory() as d:
            result=EvaluationResult(AdapterMetadata("x","memberx"),AdapterAvailability.SKIPPED,"skipped")
            p=write_run(d,"test-run",[result],{}); self.assertTrue((p/"summary.md").exists()); self.assertTrue((p/"environment_metadata.json").exists())


