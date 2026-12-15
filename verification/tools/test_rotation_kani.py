"""Command tests; run at the repository root inside nix develop."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class RotationKani(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        result = subprocess.run(
            ["just", "verify::rotation-kani"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        cls.record = json.loads(result.stdout)

    def test_current_and_stale_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "rotation.json"
            saved.write_text(json.dumps(self.record))
            audit = self.audit(saved)
            self.assertEqual(audit["status"], "bounded")
            self.assertEqual(audit["tool"], "audit:kani")
            self.assertIn("audit", audit["identity"])
            self.assertIn("temporary master gap", str(audit["diagnostics"]))
            self.assertIn("50 retained accepted", str(audit["diagnostics"]))

            stale = json.loads(saved.read_text())
            stale["identity"]["source"] = "stale"
            saved.write_text(json.dumps(stale))
            self.assertIn("identity", str(self.audit(saved, False)["diagnostics"]))

    def audit(self, path: Path, success: bool = True) -> dict:
        result = subprocess.run(
            ["just", "verify::audit-rotation-kani", "--evidence", path],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_v1_retained_boundary(self) -> None:
        record = self.record
        self.assertEqual(record["bounds"]["boundary_slots"], 51)
        self.assertEqual(record["bounds"]["v1_limit"], 50)
        log = "\n".join(record["diagnostics"])
        self.assertIn("ROT.LIMIT", log)
        self.assertIn("50 retained accepted", log)
        self.assertIn("50 active but 51 retained rejected", log)

    def test_shared_mutations(self) -> None:
        witnesses = {
            "missing-final-master": "non_master_replacement",
            "reuse-id": "reserved_id",
            "partial-commit": "late_failure",
            "reject-rotation": "replace_last_master",
        }
        mutations = self.record["mutations"]
        self.assertCountEqual([entry["id"] for entry in mutations], witnesses)
        for entry in mutations:
            self.assertEqual(entry["outcome"], "detected")
            self.assertEqual(entry["clean_rerun"], "bounded")
            name = witnesses[entry["id"]]
            self.assertIn(f"kani_concrete_playback_{name}_", entry["diagnostic"])
            self.assertIn("0 passed; 1 failed", entry["diagnostic"])

    def test_ordered_batch(self) -> None:
        record = self.record
        self.assertEqual(record["status"], "bounded")
        self.assertEqual(record["rule"], "ROT.ATOMIC")
        self.assertEqual(record["target"], "rotation")
        self.assertEqual(record["tool"], "kani")
        self.assertEqual(record["bounds"]["slots"], 4)
        self.assertEqual(record["bounds"]["max_actions"], 3)
        log = "\n".join(record["diagnostics"])
        for witness in (
            "temporary master gap",
            "reuse after removal",
            "late failure",
            "no final master",
            "retained overflow",
        ):
            self.assertIn(witness, log)


class RotationIntegrity(unittest.TestCase):
    def test_rejects_decision_only_claim(self) -> None:
        # Leaving assertion labels, covers and catalogued names intact must not
        # let a weakened correspondence pass the independent audit command.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree("verification", root / "verification")
            for source in (
                Path("tools/just-recipes/verify.just"),
                Path("lib/did-prism/src/protocol/kernel/rotation.rs"),
            ):
                (root / source).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, root / source)
            driver = root / "verification/kani/rotation.rs"
            driver.write_text(
                driver.read_text().replace(
                    'assert!(agrees, "ROT.ATOMIC state mismatch")',
                    'assert!(accepted == expected, "ROT.ATOMIC state mismatch")',
                )
            )
            result = subprocess.run(
                [
                    "nix",
                    "develop",
                    "--ignore-environment",
                    "--keep",
                    "HOME",
                    Path("verification/kani").resolve(),
                    "--command",
                    "python3",
                    "-B",
                    "verification/tools/rotation_kani.py",
                    "--audit",
                ],
                cwd=root,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            record = json.loads(result.stdout)
            self.assertEqual(record["status"], "unresolved")
            self.assertIn("unreviewed", str(record["diagnostics"]))


if __name__ == "__main__":
    unittest.main()
