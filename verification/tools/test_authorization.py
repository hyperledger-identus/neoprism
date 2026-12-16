"""Run from the repository root inside nix develop."""

import json
import subprocess
import unittest


class Authorization(unittest.TestCase):
    def check_campaign(self, command: str, status: str) -> None:
        result = subprocess.run(
            ["just", f"verify::{command}"],
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        record = json.loads(result.stdout)
        self.assertEqual(record["status"], status)
        self.assertEqual(record["rule"], "AUTH.SIGNED")
        self.assertEqual(set(record["identity"]), {"source", "spec", "harness"})
        self.assertCountEqual(
            [m["id"] for m in record["mutations"]],
            ["accept-revoked", "master-on-storage", "vdr-on-method", "reject-master"],
        )
        for mutation in record["mutations"]:
            self.assertEqual(mutation["outcome"], "detected")
            self.assertEqual(mutation["clean_rerun"], status)
            self.assertTrue(mutation["diagnostic"])

    def test_independent_spec(self) -> None:
        result = subprocess.run(
            ["just", "verify::authorization-spec"],
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        record = json.loads(result.stdout)
        self.assertEqual(record["status"], "proven")
        self.assertEqual(record["tool"], "lean")
        self.assertNotIn("source", record["identity"])
        self.assertIn("Prism.authorized_iff", record["diagnostics"][0])

    def test_production_refinement(self) -> None:
        self.check_campaign("authorization-aeneas", "proven")

    def test_rust_examples_without_extraction(self) -> None:
        self.check_campaign("authorization", "bounded")


if __name__ == "__main__":
    unittest.main()
