"""Run from the repository root inside nix develop."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class Kani(unittest.TestCase):
    def test_authorization(self) -> None:
        result = subprocess.run(
            ["just", "verify::authorization-kani"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        record = json.loads(result.stdout)
        self.assertEqual(record["status"], "bounded")
        self.assertEqual(record["rule"], "AUTH.SIGNED")
        self.assertEqual(record["tool"], "kani")
        self.assertEqual(record["bounds"]["usages"], 8)
        self.assertEqual(record["bounds"]["kinds"], 7)
        self.assertEqual(set(record["identity"]), {"source", "spec", "harness"})
        self.assertIn("VERIFICATION:- SUCCESSFUL", record["diagnostics"][0])
        self.assertCountEqual(
            [m["id"] for m in record["mutations"]],
            ["accept-revoked", "master-on-storage", "vdr-on-method", "reject-master"],
        )
        for mutation in record["mutations"]:
            self.assertEqual(mutation["outcome"], "detected")
            self.assertEqual(mutation["clean_rerun"], "bounded")
            self.assertIn(
                "kani_concrete_playback_signed_decision_", mutation["diagnostic"]
            )
            self.assertIn("AUTH.SIGNED decision mismatch", mutation["diagnostic"])
            self.assertIn("0 passed; 1 failed", mutation["diagnostic"])

        with tempfile.TemporaryDirectory(dir="target/verification") as directory:
            saved = Path(directory) / "evidence.json"
            saved.write_text(result.stdout)
            for path in (saved, saved.relative_to(Path.cwd())):
                audit = self.audit(path)
                self.assertEqual(audit["status"], "bounded")
                self.assertEqual(audit["tool"], "audit:kani")
                self.assertIn("audit", audit["identity"])

            record["identity"]["source"] = "stale"
            saved.write_text(json.dumps(record))
            gap = self.audit(saved, success=False)
            self.assertIn("identity", str(gap["diagnostics"]))

    def fixture(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        shutil.copytree("verification", root / "verification")
        for source in (
            Path("tools/just-recipes/verify.just"),
            Path("lib/did-prism/src/protocol/kernel/mod.rs"),
            Path("lib/did-prism/src/protocol/kernel/authorization.rs"),
            Path("lib/did-prism/src/did/operation/usage.rs"),
        ):
            (root / source).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, root / source)
        return root

    def rejected_audit(self, root: Path) -> dict:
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
                "verification/tools/kani.py",
                "--audit",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        return json.loads(result.stdout)

    def test_rejects_weakened_assertion_even_with_all_covers(self) -> None:
        root = self.fixture()
        driver = root / "verification/kani/authorization.rs"
        driver.write_text(
            driver.read_text().replace("accepted == expected", "!accepted || expected")
        )
        self.assertIn("unreviewed", self.rejected_audit(root)["diagnostics"][0])

    def test_replays_a_real_decision_failure_outside_the_mutation_campaign(
        self,
    ) -> None:
        root = self.fixture()
        decision = root / "lib/did-prism/src/protocol/kernel/authorization.rs"
        decision.write_text(decision.read_text().replace("if !verify(", "if verify("))
        failure = self.rejected_audit(root)
        self.assertEqual(failure["status"], "counterexample")
        self.assertIn("0 passed; 1 failed", failure["diagnostics"][0])

    def audit(self, saved: Path, success: bool = True) -> dict:
        result = subprocess.run(
            ["just", "verify::audit-kani", "--evidence", saved],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertTrue(result.stdout, result.stderr)
        self.assertEqual(result.returncode == 0, success, result.stdout)
        return json.loads(result.stdout)


if __name__ == "__main__":
    unittest.main()
