"""Fresh AUTH.SIGNED extraction, refinement and integrity audit via hax."""

import argparse
import os
import subprocess
from pathlib import Path

import audit
import authorization as auth
import eligibility
from campaign import Mutation, Survived, campaign, stage
from eligibility import LEAN, ROOT, RULES, compile_lean, run
from evidence import Evidence, fingerprint

HAX = ROOT / "hax"
MANIFEST = HAX / "Cargo.toml"
SETTINGS = [HAX / "flake.nix", HAX / "flake.lock", ROOT / "tools/hax.py"]
SPEC_AUDIT = LEAN / "Audit/Authorization.lean"
PROOF = LEAN / "Prism/Refinement/HaxAuthorization.lean"
PROOF_AUDIT = LEAN / "Audit/HaxAuthorization.lean"
CHECKS = [ROOT / "tools/audit.py", audit.AUDIT, SPEC_AUDIT, PROOF_AUDIT]


def identity(auditing: bool = False) -> dict[str, str]:
    groups = {
        "source": fingerprint(auth.SOURCE),
        "spec": fingerprint([RULES, eligibility.SPEC, auth.SPEC]),
        "harness": fingerprint(
            [
                *auth.HARNESS,
                *SETTINGS,
                auth.DRIVER,
                auth.TESTS,
                MANIFEST,
                auth.THEOREMS,
                PROOF,
                *CHECKS,
            ]
        ),
    }
    if auditing:
        groups["audit"] = fingerprint(CHECKS)
    return groups


def extract(record: Evidence, work: Path, manifest: Path, entry: str) -> None:
    record.status = "extraction_failed"
    run(
        "cargo",
        "hax",
        "into",
        "-i",
        f"-** +{entry}",
        "--output-dir",
        work.resolve(),
        "legacy-lean",
        cwd=work / manifest.parent,
    )
    crate = entry.split("::")[0]
    run(
        "lean",
        "-DwarningAsError=true",
        "-o",
        f"{crate}.olean",
        f"{crate}.lean",
        cwd=work,
    )
    record.status = "unresolved"


def check(record: Evidence, out: Path, evidence: Path | None) -> None:
    auditing = record.tool == "audit:hax"
    record.identity = identity(auditing)
    rule = audit.catalogue(record)
    record.domain = rule["domain"]
    record.assumptions = [
        *rule["assumptions"],
        "Rust compiler, hax THIR and legacy-lean translation, local identifier quoting patch, hax core models",
    ]
    os.environ["CARGO_NET_OFFLINE"] = "true"
    os.environ["CARGO_HOME"] = str(out.resolve() / "cargo")
    record.versions.update(
        hax=run("cargo", "hax", "--version"),
        hax_revision=os.environ["HAX_REVISION"],
        rustc=run("rustc", "--version"),
        cargo=run("cargo", "--version"),
    )
    auth.independent(record, out, rule["theorems"])
    record.status = "unresolved"
    if evidence:
        audit.check_evidence(evidence, record, "hax")
    compile_lean(audit.AUDIT, out)
    audit.check_declarations(record, out, SPEC_AUDIT, rule["spec"], rule["theorems"])

    def prove(work: Path, mutation: Mutation | None) -> str:
        os.environ["LEAN_PATH"] = (
            f"{out.resolve()}:{work.resolve()}:{os.environ['HAX_LEAN_PATH']}"
        )
        extract(record, work, MANIFEST, "authorization::authorization::authorize")
        try:
            report = compile_lean(PROOF, out)
        except subprocess.CalledProcessError as error:
            log = error.stdout + error.stderr
            if mutation and auth.mutant_failure(
                log, mutation, rule["refinement"], some="Some"
            ):
                return log
            raise
        if mutation:
            raise Survived(f"{mutation.id} survived")
        audit.check_declarations(
            record,
            out,
            PROOF_AUDIT,
            "authorization.authorization.authorize",
            [rule["refinement"]],
        )
        return report

    files = [*auth.FILES, MANIFEST]
    if auditing:
        stage(out / "audit", files)
        record.diagnostics.append(prove(out / "audit", None))
        record.status = "proven"
    else:
        campaign(record, out, files, auth.MUTATIONS, prove, "proven")
    if record.identity != identity(auditing):
        raise ValueError("inputs changed during verification")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument(
        "--audit", action="store_true", help="regenerate and check the clean proof only"
    )
    parser.add_argument(
        "--evidence", type=Path, help="also check saved proof provenance in audit mode"
    )
    args = parser.parse_args()
    if args.evidence and not args.audit:
        parser.error("--evidence requires --audit")
    record = Evidence(
        rule="AUTH.SIGNED",
        target="authorization",
        tool="audit:hax" if args.audit else "hax",
    )
    return audit.run_proof(
        record, "hax", args.keep, lambda out: check(record, out, args.evidence)
    )


if __name__ == "__main__":
    raise SystemExit(main())
