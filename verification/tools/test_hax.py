"""Run inside nix develop from the repository root."""

import json
import subprocess
import tempfile
import unittest

import authorization


class Hax(unittest.TestCase):
    def test_authorization(self) -> None:
        result = subprocess.run(
            ["just", "verify::authorization-hax"],
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        record = json.loads(result.stdout)
        self.assertEqual(record["tool"], "hax")
        self.assertEqual(record["rule"], "AUTH.SIGNED")
        self.assertEqual(record["status"], "proven")
        self.assertEqual(set(record["identity"]), {"source", "spec", "harness"})
        control = authorization.identity("rust")
        for key in ("source", "spec"):
            self.assertEqual(record["identity"][key], control[key])
        diagnostics = "\n".join(record["diagnostics"])
        self.assertIn("checked Prism.authorized_iff;", diagnostics)
        self.assertEqual(
            diagnostics.count("checked Prism.Refinement.authorize_refines;"), 2
        )
        self.assertCountEqual(
            [m["id"] for m in record["mutations"]],
            ["accept-revoked", "master-on-storage", "vdr-on-method", "reject-master"],
        )
        for mutation in record["mutations"]:
            self.assertEqual(mutation["outcome"], "detected")
            self.assertEqual(mutation["clean_rerun"], "proven")
            self.assertIn("⊢ False", mutation["diagnostic"])

    def test_stale_proof_is_not_audited_as_current(self) -> None:
        with tempfile.NamedTemporaryFile(mode="w") as evidence:
            json.dump(
                {
                    "tool": "hax",
                    "rule": "AUTH.SIGNED",
                    "target": "authorization",
                    "status": "proven",
                    "identity": {"source": "stale"},
                },
                evidence,
            )
            evidence.flush()
            result = subprocess.run(
                [
                    "just",
                    "verify::authorization-hax",
                    "--audit",
                    "--evidence",
                    evidence.name,
                ],
                stdout=subprocess.PIPE,
                text=True,
                check=False,
            )
        self.assertNotEqual(result.returncode, 0)
        record = json.loads(result.stdout)
        self.assertEqual(record["tool"], "audit:hax")
        self.assertEqual(record["status"], "unresolved")
        self.assertIn("stale source", record["diagnostics"][-1])
        self.assertIn("audit", record["identity"])


if __name__ == "__main__":
    unittest.main()
