"""Public suite commands in disposable checkouts. Run at the repository root."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class Suite(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for path in ("tools/just-recipes", "verification", "lib/did-prism/src", "nix"):
            shutil.copytree(path, self.root / path)
        for path in ("justfile", "flake.nix", "flake.lock"):
            shutil.copyfile(path, self.root / path)

    def command(self, recipe: str, *args: str, success: bool = True) -> str:
        result = subprocess.run(
            ["just", "verify::" + recipe, *args],
            cwd=self.root,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr + result.stdout)
        return result.stdout

    def test_missing_is_not_coverage(self) -> None:
        report = json.loads(self.command("report-json", success=False))
        rows = report["rows"]
        for rule in ("AUTH.SIGNED", "ROT.ATOMIC"):
            self.assertEqual(
                {row["tool"] for row in rows if row["rule"] == rule},
                {"lean", "rust", "aeneas", "hax", "verus", "kani"},
            )
        self.assertIn("ROT.HISTORY", {row["rule"] for row in rows})
        self.assertEqual({row["status"] for row in rows}, {"not_run"})

    def test_current_cache_tracks_inputs_not_proof_files(self) -> None:
        args = ("--only", "authorization")
        self.command("all", *args)
        first = json.loads(self.command("report-json", *args))["rows"][0]
        self.assertEqual(first["status"], "bounded")
        self.assertEqual(first["check"]["bounds"]["examples"], 17)
        self.assertEqual(len(first["check"]["mutations"]), 4)
        self.command("all", "--cached", *args)
        self.assertEqual(
            json.loads(self.command("report-json", *args))["rows"][0], first
        )
        for name in (
            "lib/did-prism/src/protocol/kernel/authorization.rs",
            "verification/rules.toml",
            "verification/lean/Prism/Spec/Authorization.lean",
            "verification/authorization_tests.rs",
            "tools/just-recipes/verify.just",
            "flake.lock",
        ):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                stale = json.loads(self.command("report-json", *args, success=False))[
                    "rows"
                ][0]
                self.assertEqual(stale["status"], "not_run")
                self.assertIn("stale", str(stale["check"]["diagnostics"]))
                self.assertFalse(stale["check"]["mutations"])
                path.write_bytes(original)

    def test_independent_proof_requires_current_audit(self) -> None:
        args = ("--only", "authorization-spec")
        self.command("all", *args)
        row = json.loads(self.command("report-json", *args))["rows"][0]
        self.assertEqual(row["status"], "proven")
        self.assertEqual(row["audit"]["status"], "proven")
        self.assertNotIn("source", row["check"]["identity"])
        self.assertNotIn("rustc", row["check"]["versions"])
        (self.root / "verification/lean/Audit/Authorization.lean").write_text(
            "invalid\n"
        )
        row = json.loads(self.command("report-json", *args, success=False))["rows"][0]
        self.assertEqual(row["status"], "unresolved")
        self.assertEqual(row["audit"]["status"], "not_run")
        self.command("audit-all", *args, success=False)
        row = json.loads(self.command("report-json", *args, success=False))["rows"][0]
        self.assertEqual(row["status"], "unresolved")
        self.assertEqual(row["audit"]["status"], "unresolved")

    def test_terminal_and_json_agree_across_the_hax_gap(self) -> None:
        args = ("--only", "rotation-hax", "rotation-verus")
        self.command("mutations", *args, success=False)
        data = json.loads(self.command("report-json", *args, success=False))
        text = self.command("report", *args, success=False)
        hax, verus = data["rows"]
        self.assertEqual(hax["status"], "extraction_failed")
        self.assertEqual(hax["audit"]["status"], "extraction_failed")
        self.assertIn("HAX0003", text)
        self.assertIn("validator only", text)
        self.assertEqual(verus["status"], "proven")
        self.assertIn("Manual mapping", text)
        for row, outcome in [(hax, "error"), (verus, "detected")]:
            self.assertIn(
                f"{row['rule']} {row['target']} {row['tool']}: {row['status']} "
                f"(check={row['check']['status']}, audit={row['audit']['status']})",
                text,
            )
            self.assertIn(row["scope"], text)
            self.assertIn(row["check"]["domain"], text)
            self.assertIn(row["check"]["versions"]["rustc"], text)
            self.assertEqual(len(row["check"]["mutations"]), 4)
            for m in row["check"]["mutations"]:
                self.assertEqual(m["outcome"], outcome)
                self.assertIn(f"{m['id']}: {outcome}, clean={m['clean_rerun']}", text)

    def test_measurement_rechecks_without_reusing_claims(self) -> None:
        args = ("--only", "authorization-verus")
        measured = json.loads(self.command("audit-all", "--measure", "--json", *args))
        self.assertEqual(measured["rows"][0]["status"], "not_run")
        row = json.loads(self.command("report-json", *args, success=False))["rows"][0]
        self.assertEqual(row["status"], "not_run")
        self.assertEqual(row["audit"]["status"], "proven")
        for key in (
            "wall_seconds",
            "max_child_rss_kib",
            "incremental_wall_seconds",
            "incremental_max_child_rss_kib",
        ):
            self.assertGreater(row["audit"]["measurements"][key], 0)
        for key in ("source", "spec", "proof"):
            self.assertGreater(sum(row["lines"][key].values()), 0)
        self.assertIn("verification/verus/authorize.attr", row["lines"]["proof"])
        self.assertIn(
            "incremental_wall_seconds", self.command("report", *args, success=False)
        )

    def test_cache_damage_and_startup_failure_cannot_keep_old_success(self) -> None:
        args = ("--only", "rotation")
        self.command("all", *args)
        # Exercise the disposable evidence boundary, not internal proof files.
        cache = self.root / "target/verification/results/rotation.json"
        cache.write_text("null")
        row = json.loads(self.command("report-json", *args, success=False))["rows"][0]
        self.assertEqual(row["status"], "not_run")
        self.assertIn("invalid", str(row["check"]["diagnostics"]))
        recipe = self.root / "tools/just-recipes/verify.just"
        recipe.write_text(
            recipe.read_text().replace(
                'python3 -B verification/tools/rotation.py rust "$@"', "exit 7"
            )
        )
        self.command("all", "--cached", *args, success=False)
        row = json.loads(self.command("report-json", *args, success=False))["rows"][0]
        self.assertEqual(row["status"], "tool_error")
        self.assertFalse(row["check"]["mutations"])

    def test_failed_baseline_marks_all_mutations_skipped(self) -> None:
        source = self.root / "lib/did-prism/src/protocol/kernel/authorization.rs"
        with source.open("a") as kernel:
            kernel.write('\ncompile_error!("broken baseline");\n')
        record = json.loads(self.command("authorization", success=False))
        self.assertEqual(len(record["mutations"]), 4)
        for entry in record["mutations"]:
            self.assertEqual(entry["outcome"], "not_run")
            self.assertEqual(entry["clean_rerun"], "not_run")

    def test_mutant_failures_are_distinct_and_do_not_skip_the_clean_rerun(self) -> None:
        script = self.root / "verification/tools/authorization.py"
        script.write_text(
            script.read_text()
            .replace('"if false {"', '"if signer.revoked && true {"')
            .replace(
                '"(KeyUsage::MasterKey, OperationClass::NonStorage)"',
                '"missing needle"',
            )
            .replace('"(KeyUsage::VdrKey, _)"', '"invalid syntax"')
        )
        record = json.loads(self.command("authorization", success=False))
        self.assertEqual(record["status"], "tool_error")
        self.assertEqual(
            {m["id"]: m["outcome"] for m in record["mutations"]},
            {
                "accept-revoked": "survived",
                "master-on-storage": "invalid",
                "vdr-on-method": "error",
                "reject-master": "detected",
            },
        )
        for entry in record["mutations"]:
            self.assertTrue(entry["diagnostic"])
            self.assertEqual(entry["clean_rerun"], "bounded")
        self.assertIn("clean: ", str(record["diagnostics"]))

    def test_empty_mutation_registry_cannot_remove_a_required_job(self) -> None:
        script = self.root / "verification/tools/authorization.py"
        script.write_text(
            script.read_text().replace(
                'if __name__ == "__main__":',
                'MUTATIONS.clear()\nif __name__ == "__main__":',
            )
        )
        row = json.loads(
            self.command(
                "mutations", "--json", "--only", "authorization", success=False
            )
        )["rows"][0]
        self.assertEqual(row["status"], "tool_error")
        self.assertIn("incomplete mutation", str(row["check"]["diagnostics"]))

    def test_partial_successful_stdout_is_not_a_certificate(self) -> None:
        # Simulate a runner omitting a required witness despite a zero exit.
        script = self.root / "verification/tools/rotation.py"
        script.write_text(
            script.read_text().replace(
                "record.emit()", "record.mutations.pop(); record.emit()"
            )
        )
        row = json.loads(
            self.command("all", "--json", "--only", "rotation", success=False)
        )["rows"][0]
        self.assertEqual(row["status"], "tool_error")
        self.assertIn("incomplete mutation", str(row["check"]["diagnostics"]))
        self.assertFalse(row["check"]["mutations"])

    def test_malformed_command_evidence_is_a_printable_gap(self) -> None:
        recipe = self.root / "tools/just-recipes/verify.just"
        original = recipe.read_text()
        for patch in ('{"bounds":{"examples":-1}}', '{"diagnostics":true}'):
            with self.subTest(patch=patch):
                recipe.write_text(
                    original.replace(
                        'python3 -B verification/tools/rotation.py rust "$@"',
                        'python3 -B verification/tools/rotation.py rust "$@" | jq \'. + '
                        + patch
                        + "'",
                    )
                )
                args = ("--only", "rotation")
                row = json.loads(self.command("all", "--json", *args, success=False))[
                    "rows"
                ][0]
                self.assertEqual(row["status"], "tool_error")
                self.assertIn(
                    "tool_error", self.command("report", *args, success=False)
                )

    def test_mismatched_compiler_not_credited(self) -> None:
        runner = self.root / "verification/tools/authorization.py"
        runner.write_text(
            runner.read_text().replace(
                "record.emit()", 'record.versions["rustc"] = "other"; record.emit()'
            )
        )
        row = json.loads(
            self.command("all", "--json", "--only", "authorization", success=False)
        )["rows"][0]
        self.assertEqual(row["status"], "tool_error")
        self.assertIn("rustc", str(row["check"]["diagnostics"]))


if __name__ == "__main__":
    unittest.main()
