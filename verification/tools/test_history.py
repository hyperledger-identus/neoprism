"""Run from the repository root in nix develop."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


class History(unittest.TestCase):
    def test_independent_histories(self) -> None:
        result = subprocess.run(
            ["just", "verify::history-spec"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        record = json.loads(result.stdout)
        self.assertEqual(record["rule"], "ROT.HISTORY")
        self.assertEqual(record["tool"], "lean")
        self.assertEqual(record["status"], "proven")
        self.assertIsNone(record["bounds"])
        self.assertNotIn("source", record["identity"])
        checked = " ".join(record["diagnostics"])
        self.assertIn("checked Prism.Rotation.history_preserves", checked)
        self.assertIn("checked Prism.Rotation.reserved_add_rejected", checked)
        self.assertIn("reject_then_rotate", checked)
        self.check_audit("history-spec", record)

    def test_kernel_histories(self) -> None:
        result = subprocess.run(
            ["just", "verify::history-aeneas"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        record = json.loads(result.stdout)
        self.assertEqual(record["rule"], "ROT.HISTORY")
        self.assertEqual(record["tool"], "aeneas")
        self.assertEqual(record["status"], "proven")
        self.assertIsNone(record["bounds"])
        self.assertIn("source", record["identity"])
        self.assertIn("retained", record["domain"])
        checked = " ".join(record["diagnostics"])
        for theorem in ("update_refines", "history_preserves", "history_refines"):
            self.assertIn(theorem, checked)
        self.assertIn("kernel_reject_then_rotate", checked)
        self.check_audit("history-aeneas", record)

    def check_audit(self, recipe: str, record: dict) -> None:
        with tempfile.TemporaryDirectory(dir="target/verification") as directory:
            path = Path(directory) / "proof.json"
            command = ["just", f"verify::{recipe}", "--audit", "--evidence", path]
            path.write_text(json.dumps(record))
            fresh = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(fresh.returncode, 0, fresh.stdout + fresh.stderr)
            audited = json.loads(fresh.stdout)
            self.assertEqual(audited["status"], "proven")
            self.assertEqual(audited["tool"], f"audit:{record['tool']}")
            self.assertIn("audit", audited["identity"])

            record["identity"]["spec"] = "stale"
            path.write_text(json.dumps(record))
            stale = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertNotEqual(stale.returncode, 0)
            gap = json.loads(stale.stdout)
            self.assertEqual(gap["status"], "unresolved")
            self.assertIn("stale spec", " ".join(gap["diagnostics"]))


if __name__ == "__main__":
    unittest.main()
