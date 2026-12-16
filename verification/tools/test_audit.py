"""Exercise audit commands with real Lean declarations, not proof log fixtures."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class Audit(unittest.TestCase):
    def fixture(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        shutil.copytree("verification", root / "verification")
        for path in (
            Path("lib/did-prism/src/protocol/kernel/mod.rs"),
            Path("lib/did-prism/src/protocol/kernel/authorization.rs"),
            Path("tools/just-recipes/verify.just"),
            Path("lib/did-prism/src/did/operation/usage.rs"),
        ):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, root / path)
        return root

    def assert_gap(
        self, root: Path, message: str, *args: str, status: str | None = None
    ) -> None:
        result = subprocess.run(
            [
                "nix",
                "develop",
                "--ignore-environment",
                "--keep",
                "HOME",
                f"{Path('verification').resolve()}#{'aeneas' if args and '--spec' not in args else 'lean'}",
                "--command",
                "python3",
                "-B",
                "verification/tools/audit.py",
                *(args or ["--spec"]),
            ],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertTrue(result.stdout, result.stderr)
        evidence = json.loads(result.stdout)
        self.assertNotEqual(evidence["status"], "proven")
        if status:
            self.assertEqual(evidence["status"], status)
        self.assertIn(message, "\n".join(evidence["diagnostics"]))

    def test_weaker_conclusion_builds_but_is_not_the_claim(self) -> None:
        root = self.fixture()
        path = root / "verification/lean/Prism/Theorems/Eligibility.lean"
        path.write_text(
            path.read_text().replace(
                " ∧ eligible .vdr .storage = true := by\n  constructor <;> rfl",
                " := by rfl",
            )
        )
        self.assert_gap(root, "Prism.eligible_positive: theorem type mismatch")

    def test_unapproved_axiom_behind_helper(self) -> None:
        root = self.fixture()
        path = root / "verification/lean/Prism/Theorems/Eligibility.lean"
        path.write_text(
            path.read_text()
            .replace(
                "namespace Prism",
                "namespace Prism\naxiom trustMe : False\ntheorem helper : False := trustMe",
            )
            .replace("constructor <;> rfl", "exact helper.elim")
        )
        self.assert_gap(root, "unapproved axiom Prism.trustMe")

    def test_opaque_dependency_of_implementation(self) -> None:
        root = self.fixture()
        path = root / "verification/lean/Prism/Spec/Eligibility.lean"
        path.write_text(
            path.read_text()
            .replace(
                "namespace Prism", "namespace Prism\nopaque substitute : Bool := true"
            )
            .replace("  decide", "  let _ := substitute\n  decide")
        )
        self.assert_gap(root, "opaque dependency Prism.substitute")

    def test_production_refinement(self) -> None:
        result = subprocess.run(
            ["just", "verify::audit"], text=True, capture_output=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["tool"], "audit:aeneas")
        self.assertEqual(evidence["status"], "proven")
        self.assertIn("source", evidence["identity"])
        checks = "\n".join(evidence["diagnostics"])
        self.assertIn("Prism.Refinement.eligible_refines", checks)
        self.assertIn("propext", checks)
        self.assertIn("Quot.sound", checks)

    def test_a_proven_record_requires_real_mutation_evidence(self) -> None:
        root = self.fixture()
        record = json.loads(
            subprocess.check_output(["just", "verify::aeneas"], text=True)
        )
        record["mutations"] = []
        (root / "proof.json").write_text(json.dumps(record))
        self.assert_gap(root, "incomplete mutation", "--evidence", "proof.json")

    def test_catalogue_drops_obligation(self) -> None:
        root = self.fixture()
        path = root / "verification/rules.toml"
        path.write_text(path.read_text().replace(', "Prism.eligible_negative"', ""))
        self.assert_gap(root, "AUTH.ROLE: declaration mismatch")

    def test_missing_catalogue_rule(self) -> None:
        root = self.fixture()
        path = root / "verification/rules.toml"
        path.write_text(path.read_text().replace("AUTH.ROLE", "OTHER"))
        self.assert_gap(root, "expected exactly one AUTH.ROLE")

    def test_stale_rust_rejected_even_if_proof_would_still_pass(self) -> None:
        root = self.fixture()
        result = subprocess.run(
            ["just", "verify::aeneas"], text=True, capture_output=True, check=True
        )
        (root / "proof.json").write_text(result.stdout)
        kernel = root / "lib/did-prism/src/protocol/kernel/mod.rs"
        kernel.write_text(kernel.read_text() + "\n// unrelated edit\n")
        self.assert_gap(root, "stale source", "--evidence", "proof.json")

    def test_unsupported_record_never_upgraded(self) -> None:
        root = self.fixture()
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
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(json.loads(result.stdout)["status"], "unsupported")
        (root / "proof.json").write_text(result.stdout)
        self.assert_gap(
            root, "status unsupported", "--evidence", "proof.json", status="unsupported"
        )

    def test_authorization_rejects_weakened_claim(self) -> None:
        root = self.fixture()
        path = root / "verification/lean/Prism/Theorems/Authorization.lean"
        path.write_text(
            "import Prism.Spec.Authorization\n"
            "theorem Prism.authorized_iff : True := by trivial\n"
        )
        self.assert_gap(
            root,
            "Prism.authorized_iff: theorem type mismatch",
            "--rule",
            "AUTH.SIGNED",
            "--spec",
        )

    def test_authorization_rejects_opaque_model(self) -> None:
        root = self.fixture()
        path = root / "verification/lean/Prism/Spec/Authorization.lean"
        path.write_text(
            path.read_text()
            .replace("namespace Prism", "namespace Prism\nopaque bypass : Bool := true")
            .replace("  match signer", "  let _ := bypass\n  match signer")
        )
        self.assert_gap(
            root, "opaque dependency Prism.bypass", "--rule", "AUTH.SIGNED", "--spec"
        )

    def test_authorization_refinement(self) -> None:
        result = subprocess.run(
            ["just", "verify::audit", "--rule", "AUTH.SIGNED"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["target"], "authorization")
        self.assertEqual(evidence["status"], "proven")
        checks = "\n".join(evidence["diagnostics"])
        self.assertIn("Prism.authorized_iff", checks)
        self.assertIn("Prism.Refinement.authorize_refines", checks)

    def test_unaudited_rule_not_credited_for_eligibility(self) -> None:
        self.assert_gap(
            self.fixture(),
            "no audit for AUTH.UNKNOWN",
            "--rule",
            "AUTH.UNKNOWN",
            status="unsupported",
        )

    def test_admission_despite_local_warning_override(self) -> None:
        root = self.fixture()
        path = root / "verification/lean/Prism/Theorems/Eligibility.lean"
        path.write_text(
            path.read_text()
            .replace(
                "namespace Prism", "namespace Prism\nset_option warningAsError false"
            )
            .replace("constructor <;> rfl", "sorry")
        )
        self.assert_gap(root, "unapproved axiom sorryAx")

    def test_missing_expected_theorem_despite_successful_build(self) -> None:
        root = self.fixture()
        path = root / "verification/lean/Prism/Theorems/Eligibility.lean"
        path.write_text(path.read_text().replace("eligible_negative", "renamed"))
        self.assert_gap(root, "Prism.eligible_negative", status="unresolved")

    def test_independent_spec(self) -> None:
        root = self.fixture()
        proof = root / "proof.json"
        proof.write_text(subprocess.check_output(["just", "verify::spec"], text=True))
        result = subprocess.run(
            ["just", "verify::audit", "--spec", "--evidence", proof],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["rule"], "AUTH.ROLE")
        self.assertEqual(evidence["tool"], "audit:lean")
        self.assertEqual(evidence["status"], "proven")
        self.assertNotIn("source", evidence["identity"])
        checks = "\n".join(evidence["diagnostics"])
        self.assertIn("Prism.eligible_positive", checks)
        self.assertIn("Prism.eligible_negative", checks)


if __name__ == "__main__":
    unittest.main()
