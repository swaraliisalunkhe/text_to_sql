import tempfile, unittest
from evaluation.contracts import AdapterAvailability, EvaluationContext
from evaluation.registry import default_registry

class RegistryTests(unittest.TestCase):
    def test_default_adapters_and_missing_artifacts(self):
        r=default_registry(); self.assertEqual({x.metadata.member for x in r.all()},{"member1","member2","member3","integrated"})
        c=EvaluationContext(tempfile.mkdtemp()); self.assertEqual(r.get("member1").availability(c)[0],AdapterAvailability.NOT_AVAILABLE)
        self.assertEqual(r.get("member2").availability(c)[0],AdapterAvailability.NOT_AVAILABLE)
        self.assertEqual(r.get("integrated").availability(c)[0],AdapterAvailability.NOT_AVAILABLE)


