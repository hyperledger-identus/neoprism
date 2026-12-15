"""Check arbitrary finite key-only histories, with a fresh dependency audit."""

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
import rotation_aeneas
from campaign import stage
from eligibility import LEAN, ROOT, RULES, compile_lean, run
from evidence import Evidence, fingerprint

SPECS = [*rotation.SPECS, LEAN / "Prism/Spec/History.lean"]
THEOREMS = LEAN / "Prism/Theorems/History.lean"
EXAMPLES = LEAN / "Prism/Examples/History.lean"
CHECK = LEAN / "Audit/History.lean"
PROOF = LEAN / "Prism/Refinement/History.lean"
KERNEL_CHECK = LEAN / "Audit/HistoryRefinement.lean"
PROBE = LEAN / "Prism/Examples/AeneasHistory.lean"


def identity(tool: str, auditing: bool = False) -> dict[str, str]:
    checks = [ROOT / "tools/audit.py", audit.AUDIT, CHECK]
    harness = [
        *rotation.HARNESS,
        ROOT / "tools/history.py",
        ROOT / "flake.nix",
        ROOT / "flake.lock",
        THEOREMS,
        EXAMPLES,
    ]
    result = {"spec": fingerprint([RULES, *SPECS])}
    if tool == "aeneas":
        result["source"] = fingerprint(rotation.SOURCE)
        checks.extend([rotation_aeneas.CHECK, KERNEL_CHECK])
        harness.extend(
            [
                ROOT / "tools/rotation_aeneas.py",
                eligibility.BACKEND,
                rotation.DRIVER,
                rotation.TESTS,
                rotation_aeneas.PROOF,
                PROOF,
                PROBE,
            ]
        )
    result["harness"] = fingerprint([*harness, *checks])
    if auditing:
        result["audit"] = fingerprint(checks)
    return result


def lift(record: Evidence, out: Path, kernel: dict, rule: dict) -> None:
    record.status = "tool_error"
    backend = run("bash", eligibility.BACKEND)
    work = out / "kernel"
    stage(work, rotation.FILES)
    os.environ["LEAN_PATH"] = f"{out.resolve()}:{work.resolve()}:{backend}"
    rotation_aeneas.extract(record, work)
    compile_lean(rotation_aeneas.PROOF, out)
    audit.check_declarations(
        record,
        out,
        rotation_aeneas.CHECK,
        "rotation.rotation.update",
        [kernel["refinement"], kernel["representation"]],
    )
    compile_lean(PROOF, out)
    audit.check_declarations(
        record,
        out,
        KERNEL_CHECK,
        "Prism.Refinement.Rotation.runKernel",
        [rule["refinement"]],
    )
    probe = compile_lean(PROBE, out)
    if probe != 'Aeneas.Std.Result.ok "kernel_reject_then_rotate: retained F T F F"':
        raise audit.Gap(f"unexpected generated history: {probe}")
    record.diagnostics.append(probe)


def check(record: Evidence, out: Path, evidence: Path | None) -> None:
    tool = record.tool.removeprefix("audit:")
    auditing = tool != record.tool
    record.identity = identity(tool, auditing)
    rule = audit.catalogue(record)
    record.domain = rule["domain"]
    record.assumptions = ["Lean kernel", *rule["assumptions"]]
    record.versions["lean"] = run("lean", "--version")
    if tool == "aeneas":
        kernel = audit.catalogue(
            Evidence(rule=rotation.RULE, target="rotation", tool=tool)
        )
        record.domain += (
            " Repeated generated kernel calls, retained only; arbitrary representable"
            " slices and fixed slot vector with all mentioned IDs in range."
        )
        record.assumptions.extend(
            [
                *kernel["assumptions"],
                "One injective slot naming, padded with vacancies. No proof of re-interning.",
                "Lean harness installs success only and continues on rejection.",
                "Rust compiler, Charon/Aeneas translation, backend and reviewed runtime primitives.",
            ]
        )
        record.versions.update(
            rustc=run("rustc", "--version"),
            charon=run("charon", "version"),
            aeneas=run("aeneas", "-version"),
        )
    else:
        record.domain += " Independent Lean model: active and retained."
    record.status = "unresolved"
    if evidence:
        audit.check_evidence(evidence, record, tool)
    os.environ["LEAN_PATH"] = str(out.resolve())
    for source in [*SPECS, THEOREMS, audit.AUDIT]:
        compile_lean(source, out)
    audit.check_declarations(record, out, CHECK, rule["spec"], rule["theorems"])
    trace = compile_lean(EXAMPLES, out)
    if trace != "reject_then_rotate: retained F T F F; active F T F T":
        raise audit.Gap(f"missing example traces: {trace}")
    record.diagnostics.append(f"model: {trace}")
    if tool == "aeneas":
        lift(record, out, kernel, rule)
    if record.identity != identity(tool, auditing):
        raise audit.Gap("inputs changed during verification")
    record.status = "proven"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=["lean", "aeneas"])
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if args.evidence and not args.audit:
        parser.error("--evidence requires --audit")
    record = Evidence(
        rule="ROT.HISTORY",
        target="rotation",
        tool=f"audit:{args.tool}" if args.audit else args.tool,
    )
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="history.", delete=not args.keep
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
