"""Exercise the pinned hax blocker from the repository root inside nix develop."""

import json
import subprocess
import unittest

import rotation


class HaxRotation(unittest.TestCase):
    def test_update_and_all_shared_mutants_fail_extraction_not_refinement(self) -> None:
        result = subprocess.run(
            ["just", "verify::rotation-hax"],
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        record = json.loads(result.stdout)
        self.assertEqual(record["tool"], "hax")
        self.assertEqual(record["rule"], "ROT.ATOMIC")
        self.assertEqual(record["target"], "rotation")
        self.assertEqual(record["status"], "extraction_failed")
        self.assertEqual(set(record["identity"]), {"source", "spec", "harness"})
        for key in ("source", "spec"):
            self.assertEqual(record["identity"][key], rotation.identity("rust")[key])
        diagnostics = "\n".join(record["diagnostics"])
        for stage in ("baseline", "clean"):
            self.assertIn(f"{stage}: extraction_failed", diagnostics)
        self.assertIn("HAX0010", diagnostics)
        self.assertIn("while_loop_return", diagnostics)
        self.assertIn("declaration uses `sorry`", diagnostics)
        self.assertIn("HAX0003", diagnostics)
        self.assertCountEqual(
            [m["id"] for m in record["mutations"]], list(rotation.WITNESSES)
        )
        for mutation in record["mutations"]:
            self.assertEqual(mutation["outcome"], "error")
            self.assertEqual(mutation["clean_rerun"], "extraction_failed")
            self.assertIn("DirectAndMut", mutation["diagnostic"])

    def test_audit_never_credits_the_partial_validator(self) -> None:
        result = subprocess.run(
            ["just", "verify::rotation-hax", "--audit"],
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        record = json.loads(result.stdout)
        self.assertEqual(record["tool"], "audit:hax")
        self.assertEqual(record["status"], "extraction_failed")
        self.assertIn("audit", record["identity"])
        self.assertFalse(record["mutations"])
        diagnostics = "\n".join(record["diagnostics"])
        self.assertIn("HAX0003", diagnostics)
        self.assertIn("Prism.HaxValidation.validate_refines", diagnostics)
        self.assertIn("checked Prism.HaxValidation.validate_refines;", diagnostics)
        self.assertNotIn(
            "checked Prism.Refinement.Rotation.update_refines;", diagnostics
        )
        self.assertNotIn("sorryAx", diagnostics)


if __name__ == "__main__":
    unittest.main()
