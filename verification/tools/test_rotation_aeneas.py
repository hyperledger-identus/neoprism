"""Run from the repository root in nix develop."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


class RotationAeneas(unittest.TestCase):
    def test_retained_kernel(self) -> None:
        result = subprocess.run(
            ["just", "verify::rotation-aeneas"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        record = json.loads(result.stdout)
        self.assertEqual(record["tool"], "aeneas")
        self.assertEqual(record["rule"], "ROT.ATOMIC")
        self.assertEqual(record["status"], "proven")
        self.assertIsNone(record["bounds"])
        self.assertIn("retained", record["domain"])
        self.assertEqual(set(record["identity"]), {"source", "spec", "harness"})
        self.assertIn("update_refines", " ".join(record["diagnostics"]))
        expected = {
            "missing-final-master": "non_master_replacement: Ok(())",
            "reuse-id": "reserved_id: Ok(())",
            "partial-commit": "late_failure: Ok(())",
            "reject-rotation": "replace_last_master: Err(NoMaster)",
        }
        self.assertCountEqual([m["id"] for m in record["mutations"]], expected.keys())
        for mutation in record["mutations"]:
            self.assertEqual(mutation["outcome"], "detected")
            self.assertEqual(mutation["clean_rerun"], "proven")
            self.assertIn(expected[mutation["id"]], mutation["diagnostic"])

        with tempfile.TemporaryDirectory(dir="target/verification") as directory:
            proof = Path(directory) / "proof.json"
            proof.write_text(result.stdout)
            command = [
                "just",
                "verify::rotation-aeneas",
                "--audit",
                "--evidence",
                proof,
            ]
            fresh = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(fresh.returncode, 0, fresh.stdout + fresh.stderr)
            audited = json.loads(fresh.stdout)
            self.assertEqual(audited["tool"], "audit:aeneas")
            self.assertEqual(audited["status"], "proven")
            self.assertIn("audit", audited["identity"])
            self.assertFalse(audited["mutations"])
            self.assertIn(
                "checked Prism.Refinement.Rotation.uniqueIds",
                " ".join(audited["diagnostics"]),
            )

            record["identity"]["source"] = "stale"
            proof.write_text(json.dumps(record))
            stale = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertNotEqual(stale.returncode, 0)
            self.assertIn(
                "stale source", " ".join(json.loads(stale.stdout)["diagnostics"])
            )


if __name__ == "__main__":
    unittest.main()
