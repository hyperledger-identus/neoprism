"""Exercise the verification commands from the repository root (requires Nix)."""

import json
import subprocess
import unittest


class Eligibility(unittest.TestCase):
    def test_spec(self) -> None:
        result = subprocess.run(
            ["just", "verify::spec"], stdout=subprocess.PIPE, text=True, check=True
        )
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["rule"], "AUTH.ROLE")
        self.assertEqual(evidence["tool"], "lean")
        self.assertEqual(evidence["status"], "proven")
        self.assertNotIn("aeneas", evidence["versions"])

    def test_unsupported_toolchain_emits_gap_with_provenance(self) -> None:
        # The independent Lean shell deliberately has no Aeneas toolchain.
        result = subprocess.run(
            [
                "nix",
                "develop",
                "--ignore-environment",
                "--keep",
                "HOME",
                "./verification#lean",
                "--command",
                "python3",
                "-B",
                "verification/tools/eligibility.py",
                "aeneas",
            ],
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["status"], "unsupported")
        self.assertEqual(set(evidence["identity"]), {"source", "spec", "harness"})
        self.assertIn("aeneas", evidence["diagnostics"][-1])

    def test_refinement_detects_crossed_role_and_rechecks_clean_source(self) -> None:
        result = subprocess.run(
            ["just", "verify::aeneas"], stdout=subprocess.PIPE, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["status"], "proven")
        self.assertEqual(evidence["mutations"][0]["outcome"], "detected")
        self.assertEqual(evidence["mutations"][0]["clean_rerun"], "proven")
        self.assertIn("source", evidence["identity"])


if __name__ == "__main__":
    unittest.main()
