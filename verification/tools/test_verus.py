"""Exercise the public Verus command from the repository root in nix develop."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import authorization


class Verus(unittest.TestCase):
    def run_command(self, *args: str, success: bool = True) -> dict:
        result = subprocess.run(
            ["just", "verify::authorization-verus", *args],
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout)
        return json.loads(result.stdout)

    def assert_audit_gap(self, path: Path, old: str, new: str, message: str) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree("verification", root / "verification")
            for source in [
                *authorization.SOURCE,
                Path("tools/just-recipes/verify.just"),
            ]:
                (root / source).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, root / source)
            target = root / path
            self.assertEqual(target.read_text().count(old), 1)
            target.write_text(target.read_text().replace(old, new))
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
                    "verification/tools/verus.py",
                    "--audit",
                ],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            record = json.loads(result.stdout)
            self.assertNotEqual(record["status"], "proven")
            self.assertIn(message, record["diagnostics"][0])

    def test_unreviewed_premise_cannot_narrow_coverage(self) -> None:
        self.assert_audit_gap(
            Path("verification/verus/authorize.attr"),
            "requires\n",
            "requires signer.is_some(),\n",
            "unreviewed",
        )

    def test_external_production_body_is_not_a_proof(self) -> None:
        self.assert_audit_gap(
            authorization.KERNEL,
            "pub(super) fn",
            "#[cfg_attr(verus_keep_ghost, verifier::external_body)]\npub(super) fn",
            "not allowed with `--no-cheating`",
        )

    def test_authorization(self) -> None:
        record = self.run_command()
        self.assertEqual(record["rule"], "AUTH.SIGNED")
        self.assertEqual(record["tool"], "verus")
        self.assertEqual(record["status"], "proven")
        self.assertIsNone(record["bounds"])
        for key in ("source", "spec"):
            self.assertEqual(
                record["identity"][key], authorization.identity("rust")[key]
            )
        self.assertTrue(record["identity"]["harness"])
        self.assertEqual(set(record["versions"]), {"rustc", "verus", "z3"})
        self.assertTrue(record["assumptions"])
        self.assertTrue(record["domain"])
        self.assertIn("authorize", record["diagnostics"][0])
        self.assertIn("reach_accept_and_reject", record["diagnostics"][0])
        self.assertCountEqual(
            [m["id"] for m in record["mutations"]],
            ["accept-revoked", "master-on-storage", "vdr-on-method", "reject-master"],
        )
        for mutation in record["mutations"]:
            self.assertEqual(mutation["outcome"], "detected")
            self.assertEqual(mutation["clean_rerun"], "proven")
            self.assertIn("postcondition not satisfied", mutation["diagnostic"])
            self.assertIn("authorization_tests::", mutation["diagnostic"])

        with tempfile.TemporaryDirectory(dir="target/verification") as directory:
            path = Path(directory) / "proof.json"
            path.write_text(json.dumps(record))
            audit = self.run_command("--audit", "--evidence", str(path))
            self.assertEqual(audit["tool"], "audit:verus")
            self.assertEqual(audit["status"], "proven")
            self.assertIn("audit", audit["identity"])
            self.assertIn("reach_accept_and_reject", audit["diagnostics"][0])
            record["identity"]["source"] = "stale"
            path.write_text(json.dumps(record))
            gap = self.run_command("--audit", "--evidence", str(path), success=False)
            self.assertEqual(gap["status"], "unresolved")
            self.assertIn("stale source", gap["diagnostics"][0])


if __name__ == "__main__":
    unittest.main()
