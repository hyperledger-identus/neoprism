"""Run from the repository root in nix develop."""

import json
import subprocess
import unittest


class Rotation(unittest.TestCase):
    def check_examples(self, command: str, tool: str) -> dict:
        result = subprocess.run(
            ["just", f"verify::{command}"], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        record = json.loads(result.stdout)
        self.assertEqual(record["tool"], tool)
        self.assertEqual(record["rule"], "ROT.ATOMIC")
        self.assertEqual(record["target"], "rotation")
        self.assertEqual(record["status"], "bounded")
        self.assertGreater(record["bounds"]["examples"], 0)
        self.assertIn("ROT.LIMIT", " ".join(record["diagnostics"]))
        return record

    def test_lean_examples(self) -> None:
        record = self.check_examples("rotation-spec", "lean")
        self.assertEqual(set(record["identity"]), {"spec", "harness"})
        self.assertFalse(record["mutations"])
        self.assertIn("method_accepts_50_active", record["diagnostics"][-1])
        self.assertIn("v1_rejects_51_retained", record["diagnostics"][-1])
        self.assertIn("no_self_authorization", record["diagnostics"][-1])

    def test_rust_examples(self) -> None:
        record = self.check_examples("rotation", "rust")
        self.assertEqual(set(record["identity"]), {"source", "spec", "harness"})
        self.assertCountEqual(
            [m["id"] for m in record["mutations"]],
            ["missing-final-master", "reuse-id", "partial-commit", "reject-rotation"],
        )
        for mutation in record["mutations"]:
            self.assertEqual(mutation["outcome"], "detected")
            self.assertEqual(mutation["clean_rerun"], "bounded")
            self.assertIn("FAILED", mutation["diagnostic"])


if __name__ == "__main__":
    unittest.main()
