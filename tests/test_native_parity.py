import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import common as C
from native_parity import CONTACTS, PINS, case, validate_report


class NativeParityTests(unittest.TestCase):
    def test_detects_nonidentical_scores_with_equal_counts(self):
        baseline = {"days": 74, "edges": 400, "thresholds": [0.04, 0.08],
                    "class_counts": [100] * 4, "digests": {"topological_overlap": "same"}}
        mutated = baseline | {"digests": {"topological_overlap": "different"}}
        with self.assertRaisesRegex(RuntimeError, "roaring differs in digests"):
            case({"release": baseline, "roaring": mutated}, CONTACTS[0], C.P_RND)

    def test_public_report_requires_full_safe_aggregate_schema(self):
        row = {"days": 74, "edges": 400, "thresholds": [0.04, 0.08], "class_counts": [100] * 4}
        cases = [case({"release": row}, rule, p) for rule in CONTACTS for p in C.P_SENSITIVITY]
        report = {"build_revisions": PINS, "seed": C.SEED, "random_replicates": C.REPLICAS,
                  "min_encounter_minutes": C.MIN_ENCOUNTER_MIN, "cases": cases}
        validate_report(report)
        cases[0]["user_ids"] = [1, 2]
        with self.assertRaisesRegex(ValueError, "invalid native parity case fields"):
            validate_report(report)
        del cases[0]["user_ids"]
        cases.pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            validate_report(report)


if __name__ == "__main__":
    unittest.main()
