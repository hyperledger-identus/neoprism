"""Fresh Aeneas refinement of the retained-limit key-only kernel."""

import argparse
import os
import resource
import subprocess
import tempfile
import time
from pathlib import Path

import audit
import eligibility
import rotation
from campaign import Mutation, campaign, stage
from eligibility import LEAN, ROOT, RULES, compile_lean, run
from evidence import Evidence, fingerprint

PROBES = LEAN / "Prism/Examples/AeneasRotation.lean"
PROOF = LEAN / "Prism/Refinement/Rotation.lean"
CHECK = LEAN / "Audit/RotationRefinement.lean"
CHECKS = [ROOT / "tools/audit.py", audit.AUDIT, CHECK]


def identity(auditing: bool = False) -> dict[str, str]:
    result = {
        "spec": fingerprint([RULES, *rotation.SPECS]),
        "source": fingerprint(rotation.SOURCE),
        "harness": fingerprint(
            [
                *rotation.HARNESS,
                ROOT / "tools/rotation_aeneas.py",
                ROOT / "flake.nix",
                ROOT / "flake.lock",
                eligibility.BACKEND,
                rotation.DRIVER,
                rotation.TESTS,
                PROOF,
                PROBES,
                *CHECKS,
            ]
        ),
    }
    if auditing:
        result["audit"] = fingerprint(CHECKS)
    return result


def extract(record: Evidence, work: Path) -> None:
    record.status = "extraction_failed"
    run(
        "charon",
        "rustc",
        "--sysroot",
        "default",
        "--preset=aeneas",
        "--error-on-warnings",
        "--start-from",
        "crate::rotation::update",
        "--",
        "--edition=2024",
        "--crate-type=lib",
        rotation.DRIVER,
        cwd=work,
    )
    run("aeneas", "-no-progress-bar", "-backend", "lean", "rotation.llbc", cwd=work)
    run(
        "lean",
        "-DwarningAsError=true",
        "-o",
        "Rotation.olean",
        "Rotation.lean",
        cwd=work,
    )
    record.status = "unresolved"


def check(record: Evidence, out: Path, evidence: Path | None) -> None:
    auditing = record.tool == "audit:aeneas"
    record.identity = identity(auditing)
    rule = audit.catalogue(record)
    if rule["spec"] != "Prism.Rotation.step":
        raise audit.Gap("expected Prism.Rotation.step")
    record.domain = (
        "One key-only V1 kernel update, retained limit only. Arbitrary representable "
        "action slices with in-range slots, initial maps up to permutation and usize limits. "
        "Not the full processor, active-limit policy, conflict codes or histories."
    )
    record.assumptions = [
        *rule["assumptions"],
        "Lean kernel, Rust compiler, Charon/Aeneas translation and backend.",
        "Reviewed opaque Lean runtime and Aeneas scalar wrappers in Audit.RotationRefinement.",
    ]
    record.versions.update(
        lean=run("lean", "--version"),
        rustc=run("rustc", "--version"),
        charon=run("charon", "version"),
        aeneas=run("aeneas", "-version"),
    )
    record.status = "unresolved"
    if evidence:
        audit.check_evidence(evidence, record, "aeneas")
    os.environ["LEAN_PATH"] = str(out.resolve())
    for source in [*rotation.SPECS, audit.AUDIT]:
        compile_lean(source, out)
    record.status = "tool_error"
    backend = run("bash", eligibility.BACKEND)

    def prove(work: Path, mutation: Mutation | None) -> str:
        os.environ["LEAN_PATH"] = f"{out.resolve()}:{work.resolve()}:{backend}"
        extract(record, work)
        if not auditing:
            # Probe generated Rust semantics, not compiler error text. Check the
            # selected witness (other decisions can also flip for this mutant).
            log = compile_lean(PROBES, work)
            for key, (case, actual, expected) in rotation.WITNESSES.items():
                if mutation and key != mutation.id:
                    continue
                decision = actual if mutation else expected
                witness = f'Aeneas.Std.Result.ok "{case}: {decision}"'
                if log.splitlines().count(witness) != 1:
                    raise audit.Gap(f"expected {witness}, got {log}")
        if mutation:
            case, actual, expected = rotation.WITNESSES[mutation.id]
            try:
                compile_lean(PROOF, work)
            except subprocess.CalledProcessError as error:
                if error.returncode != 1 or f"{PROOF}:" not in error.stdout:
                    raise
                return (
                    f"generated update: {case}: {actual}, expected {expected}; "
                    f"proof rejected: {error.stdout.splitlines()[0]}"
                )
            raise audit.Gap(f"{mutation.id} survived refinement")
        report = compile_lean(PROOF, out)
        audit.check_declarations(
            record,
            out,
            CHECK,
            "rotation.rotation.update",
            [rule["refinement"], rule["representation"]],
        )
        return report

    if auditing:
        stage(out / "audit", rotation.FILES)
        record.diagnostics.append(prove(out / "audit", None))
    else:
        campaign(record, out, rotation.FILES, rotation.MUTATIONS, prove, "proven")
    if record.identity != identity(auditing):
        raise audit.Gap("inputs changed during verification")
    record.status = "proven"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--audit", action="store_true", help="fresh clean proof only")
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if args.evidence and not args.audit:
        parser.error("--evidence requires --audit")
    record = Evidence(
        rule=rotation.RULE,
        target="rotation",
        tool="audit:aeneas" if args.audit else "aeneas",
    )
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="rotation-aeneas.", delete=not args.keep
        ) as directory:
            if args.keep:
                record.artifacts = directory
            check(record, Path(directory), args.evidence)
    except subprocess.CalledProcessError as error:
        if record.status == "not_run":
            record.status = "tool_error"
        record.diagnostics.append(f"{error}\n{error.stdout}{error.stderr}")
    except audit.Gap as error:
        if record.status != "unsupported":
            record.status = "unresolved"
        record.diagnostics.append(str(error))
    except (OSError, ValueError, KeyError, TypeError) as error:
        record.status = "tool_error"
        record.diagnostics.append(repr(error))
    record.measurements.update(
        wall_seconds=time.monotonic() - start,
        max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    )
    record.emit()
    return int(record.status != "proven")


if __name__ == "__main__":
    raise SystemExit(main())
