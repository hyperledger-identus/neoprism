"""Reproduce hax legacy-lean ROT.ATOMIC blockers; never credit partial output."""

import argparse
import os
import re
import resource
import subprocess
import tempfile
import time
from pathlib import Path

import audit
import hax
import rotation
from campaign import Mutation, attempt, prepare, stage
from eligibility import LEAN, ROOT, RULES, compile_lean, run
from evidence import Evidence, Status, fingerprint

MANIFEST = hax.HAX / "rotation/Cargo.toml"
FILES = [*rotation.FILES, MANIFEST]
PROOF = LEAN / "Prism/Refinement/HaxValidation.lean"
PROOF_AUDIT = LEAN / "Audit/HaxValidation.lean"
CHECKS = [ROOT / "tools/audit.py", audit.AUDIT, PROOF_AUDIT]


def identity(auditing: bool = False) -> dict[str, str]:
    groups = {
        "source": fingerprint(rotation.SOURCE),
        "spec": fingerprint([RULES, *rotation.SPECS]),
        "harness": fingerprint(
            [
                *rotation.HARNESS,
                *hax.SETTINGS,
                ROOT / "tools/rotation_hax.py",
                rotation.DRIVER,
                rotation.TESTS,
                MANIFEST,
                PROOF,
                *CHECKS,
            ]
        ),
    }
    if auditing:
        groups["audit"] = fingerprint(CHECKS)
    return groups


def diagnostic(error: subprocess.CalledProcessError) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", f"{error}\n{error.stdout}{error.stderr}")


def update(
    record: Evidence, work: Path, mutation: Mutation | None
) -> tuple[Status, str]:
    stage(work, FILES, mutation)
    try:
        hax.extract(record, work, MANIFEST, "rotation::rotation::update")
    except subprocess.CalledProcessError as error:
        log = diagnostic(error)
        if not all(marker in log for marker in ("HAX0003", "HAX0010", "DirectAndMut")):
            raise
        # hax can emit a broken module even on failure. Inspect it, never import it.
        if not mutation:
            try:
                run("lean", "-DwarningAsError=true", "rotation.lean", cwd=work)
            except subprocess.CalledProcessError as lean:
                log += "\n" + "\n".join(
                    line for line in diagnostic(lean).splitlines() if "error" in line
                )
            if not all(
                marker in log
                for marker in (
                    "declaration uses `sorry`",
                    "Unknown identifier `rust_primitives.hax.while_loop_return`",
                )
            ):
                raise ValueError(f"unexpected hax update diagnostics: {log}")
        return "extraction_failed", log
    return "unresolved", "update extracted; still no step or history proof"


def validator(record: Evidence, out: Path) -> None:
    work = out / "validator"
    stage(work, FILES)
    hax.extract(record, work, MANIFEST, "rotation::rotation::validate")
    os.environ["LEAN_PATH"] = (
        f"{out.resolve()}:{work.resolve()}:{os.environ['HAX_LEAN_PATH']}"
    )
    record.diagnostics.append("validator only: " + compile_lean(PROOF, out))
    audit.check_declarations(
        record,
        out,
        PROOF_AUDIT,
        "rotation.rotation.validate",
        ["Prism.HaxValidation.validate_refines"],
    )


def check(record: Evidence, out: Path) -> None:
    auditing = record.tool == "audit:hax"
    record.identity = identity(auditing)
    rule = audit.catalogue(record)
    record.domain = (
        rule["domain"]
        + " Attempt: retained-limit update and finite histories; no established refinement."
    )
    record.assumptions = [
        *rule["assumptions"],
        "Lean kernel, Rust compiler, hax THIR, patched legacy-lean printer and hax library models (64-bit usize).",
        "Validator only: reviewed Lean String.Internal.append from Init.Data.String.Bootstrap (panic formatting).",
    ]
    record.diagnostics.append(
        "ROT.LIMIT: replacing the only master among 50 live keys leaves 50 active "
        "(method accepts) but 51 retained (V1 rejects). No active-limit equivalence."
    )
    os.environ["CARGO_HOME"] = str(out.resolve() / "cargo")
    os.environ["CARGO_NET_OFFLINE"] = "true"
    record.versions.update(
        hax=run("cargo", "hax", "--version"),
        hax_revision=os.environ["HAX_REVISION"],
        rustc=run("rustc", "--version"),
        cargo=run("cargo", "--version"),
        lean=run("lean", "--version"),
    )
    os.environ["LEAN_PATH"] = str(out.resolve())
    for module in [*rotation.SPECS, audit.AUDIT]:
        compile_lean(module, out)
    os.environ["LEAN_PATH"] = os.environ["HAX_LEAN_PATH"]

    # campaign() requires a passing baseline. Collect every failed attempt
    # instead; none of these failures is a semantic mutation detection.
    status, log = update(record, out / "baseline", None)
    record.diagnostics.append(f"baseline: {status}: {log}")
    if not auditing:
        prepare(record, rotation.MUTATIONS)

        def blocked(mutation: Mutation) -> str:
            outcome, diagnostic = update(record, out / mutation.id, mutation)
            if outcome != "extraction_failed":
                raise ValueError(f"unexpected {outcome}: {diagnostic}")
            return f"{outcome}: {diagnostic}"

        reproduced = attempt(record, rotation.MUTATIONS, blocked, expected="error")
        clean, log = update(record, out / "clean", None)
        record.diagnostics.append(f"clean: {clean}: {log}")
        for entry in record.mutations:
            entry["clean_rerun"] = clean
        if not reproduced or clean != status:
            status = "tool_error"
    validator(record, out)
    record.diagnostics.append(
        "Unproved: update totality, ordered ID handling, acceptance in both directions, "
        "post-state and rollback equality, invariant preservation and arbitrary finite histories."
    )
    if record.identity != identity(auditing):
        raise ValueError("inputs changed during verification")
    record.status = status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument(
        "--audit", action="store_true", help="regenerate clean inputs only"
    )
    args = parser.parse_args()
    record = Evidence(
        rule=rotation.RULE, target="rotation", tool="audit:hax" if args.audit else "hax"
    )
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="rotation-hax.", delete=not args.keep
        ) as directory:
            if args.keep:
                record.artifacts = directory
            check(record, Path(directory))
    except subprocess.CalledProcessError as error:
        record.status = "tool_error"
        record.diagnostics.append(diagnostic(error))
    except (OSError, KeyError, ValueError) as error:
        record.status = "tool_error"
        record.diagnostics.append(repr(error))
    record.measurements.update(
        wall_seconds=time.monotonic() - start,
        max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    )
    record.emit()
    return 1  # This is a reproducer, not an update proof.


if __name__ == "__main__":
    raise SystemExit(main())
