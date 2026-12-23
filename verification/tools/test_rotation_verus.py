"""Run from the repository root inside nix develop."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import rotation
import rotation_verus


class RotationVerus(unittest.TestCase):
    def run_command(self, *args: str, success: bool = True) -> dict:
        result = subprocess.run(
            ["just", "verify::rotation-verus", *args],
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout)
        return json.loads(result.stdout)

    def test_clean_production_audit(self) -> None:
        record = self.run_command("--audit")
        self.assertEqual(record["rule"], "ROT.ATOMIC")
        self.assertEqual(record["target"], "rotation")
        self.assertEqual(record["tool"], "audit:verus")
        self.assertEqual(record["status"], "proven")
        self.assertIsNone(record["bounds"])
        for key in ("source", "spec"):
            self.assertEqual(record["identity"][key], rotation.identity("rust")[key])
        self.assertTrue(record["identity"]["audit"])
        for function in ("apply", "validate", "update"):
            self.assertIn(f"rotation::rotation::{function}", record["diagnostics"][-1])
        self.assertIn("retained", record["domain"])
        self.assertIn("51 retained", record["diagnostics"][0])

    def test_stateful_mutations(self) -> None:
        record = self.run_command()
        self.assertEqual(record["status"], "proven")
        self.assertEqual(record["tool"], "verus")
        self.assertCountEqual(
            [m["id"] for m in record["mutations"]],
            ["missing-final-master", "reuse-id", "partial-commit", "reject-rotation"],
        )
        for mutation in record["mutations"]:
            self.assertEqual(mutation["outcome"], "detected")
            self.assertEqual(mutation["clean_rerun"], "proven")
            name = mutation["id"]
            self.assertIn(
                f"rotation_tests::{rotation.WITNESSES[name][0]}", mutation["diagnostic"]
            )
            self.assertIn(
                "invariant not satisfied"
                if name == "missing-final-master"
                else "postcondition not satisfied",
                mutation["diagnostic"],
            )

        with tempfile.TemporaryDirectory(dir="target/verification") as directory:
            path = Path(directory) / "proof.json"
            path.write_text(json.dumps(record))
            audit = self.run_command("--audit", "--evidence", str(path))
            self.assertEqual(audit["status"], "proven")
            record["identity"]["harness"] = "stale"
            path.write_text(json.dumps(record))
            gap = self.run_command("--audit", "--evidence", str(path), success=False)
            self.assertEqual(gap["status"], "unresolved")
            self.assertIn("stale harness", gap["diagnostics"][-1])

    def test_audit_rejects_vacuous_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for source in {
                *rotation_verus.FILES,
                *rotation_verus.HARNESS,
                *rotation.SPECS,
                rotation.RULES,
            }:
                (root / source).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, root / source)
            spec = root / rotation_verus.SPEC
            spec.write_text(
                spec.read_text().replace(
                    "requires n <= batches.len()", "requires false"
                )
            )
            result = subprocess.run(
                [
                    "nix",
                    "develop",
                    "--ignore-environment",
                    "--keep",
                    "HOME",
                    str(Path("verification/verus").resolve()),
                    "--command",
                    "python3",
                    "-B",
                    "verification/tools/rotation_verus.py",
                    "--audit",
                ],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            gap = json.loads(result.stdout)
            self.assertEqual(gap["status"], "unresolved")
            self.assertIn("unreviewed", gap["diagnostics"][-1])

    def test_history_is_inductive_not_unwound(self) -> None:
        audit = self.run_command("--audit")
        self.assertIn("arbitrary finite", audit["domain"])
        self.assertIn("initially valid", audit["domain"])
        for proof in ("history_preserves", "prefix_preserves"):
            self.assertIn(f"rotation::rotation::{proof}", audit["diagnostics"][-1])

    def test_valid_replacement_and_full_limit_are_reachable(self) -> None:
        audit = self.run_command("--audit")
        self.assertIn("rotation::rotation::replacement", audit["diagnostics"][-1])


if __name__ == "__main__":
    unittest.main()
