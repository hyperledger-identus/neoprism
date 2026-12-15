"""Run ROT.ATOMIC on the production key-only transition with Kani."""

import argparse
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import kani
import rotation
from audit import Gap, catalogue
from campaign import Mutation, campaign, stage
from eligibility import ROOT, RULES, run
from evidence import Evidence, fingerprint

DRIVER = kani.KANI / "rotation.rs"
FILES = [*rotation.FILES, DRIVER]
UNREACHABLE = frozenset(
    {
        ("core::ub_checks::is_valid_allocation_size", "attempt to divide by zero"),
        (
            "std::ptr::const_ptr::<impl *const ()>::is_aligned_to",
            "attempt to subtract with overflow",
        ),
        ("std::fmt::Arguments::<'_>::from_str", "attempt to shift left with overflow"),
    }
)
COVERS = {
    "empty decoded batch",
    "temporary master gap",
    "reuse after removal",
    "late failure",
    "no final master",
    "retained overflow",
}


def identity(audit: bool = False) -> dict[str, str]:
    groups = {
        "source": fingerprint(rotation.SOURCE),
        "spec": fingerprint([RULES, *rotation.SPECS]),
        "harness": fingerprint(
            [
                *rotation.HARNESS,
                rotation.DRIVER,
                rotation.TESTS,
                DRIVER,
                kani.KANI / "flake.nix",
                kani.KANI / "flake.lock",
                ROOT / "tools/audit.py",
                ROOT / "tools/kani.py",
                ROOT / "tools/rotation_kani.py",
            ]
        ),
    }
    if audit:
        groups["audit"] = fingerprint(
            [
                ROOT / "tools/audit_kani.py",
                ROOT / "tools/audit_rotation_kani.py",
            ]
        )
    return groups


def check(record: Evidence, out: Path, evidence: Path | None) -> None:
    audit = record.tool == "audit:kani"
    record.identity = identity(audit)
    rule = catalogue(record)
    if rule["spec"] != "Prism.Rotation.step":
        raise Gap("expected ROT.ATOMIC to name Prism.Rotation.step")
    record.domain = (
        "One ordered batch from arbitrary valid 4-slot states. V1 retained policy, "
        "u8 material, timestamps and heads, Boolean master. Separate sole-master "
        "replacement at 49/50 live keys; no adapter or history proof."
    )
    record.bounds = {
        "slots": 4,
        "max_actions": 3,
        "history": 1,
        "unwind": 5,
        "scaled_limit_max": 4,
        "v1_limit": 50,
        "boundary_slots": 51,
        "boundary_actions": 2,
        "boundary_unwind": 52,
    }
    record.assumptions = [
        *rule["assumptions"],
        "Rust compiler, Kani translation and models, CBMC and CaDiCaL.",
        "Manual characterization of Prism.Rotation.step; Err denotes unchanged input.",
        "Valid input: live master and retained size within limit. No stubs or harness assumes.",
        "Default safety, unwinding and assertion reachability checks enabled. Only three reviewed library assertions may be unreachable.",
    ]
    record.versions = {
        "rustc": run("rustc", "--version"),
        "kani": run("kani-driver", "--version"),
        "cbmc": run("cbmc", "--version"),
    }
    record.diagnostics.append(
        "ROT.LIMIT discrepancy: replacing the sole master among 50 live keys "
        "leaves 50 active (method accepts), but 51 retained (V1 rejects)."
    )

    def focused(work: Path, mutation: Mutation, mutant: bool) -> str:
        harness = rotation.WITNESSES[mutation.id][0]
        return kani.verify(
            work,
            DRIVER,
            harness,
            record.bounds["unwind"],
            "ROT.ATOMIC replacement mismatch",
            set(),
            mutant,
            UNREACHABLE,
        )

    def verify(work: Path, mutation: Mutation | None) -> str:
        if mutation:
            return focused(work, mutation, True)

        # Keep fresh JSON reports and playback roots per harness. Run the two
        # larger, independent searches concurrently; mutations remain isolated.
        logs = []
        for case in rotation.MUTATIONS:
            case_work = work / case.id
            stage(case_work, FILES)
            logs.append(focused(case_work, case, False))
        boundary = work / "boundary"
        stage(boundary, FILES)
        with ThreadPoolExecutor(max_workers=2) as pool:
            edge = pool.submit(
                kani.verify,
                boundary,
                DRIVER,
                "retained_boundary",
                record.bounds["boundary_unwind"],
                "ROT.LIMIT retained boundary mismatch",
                {"50 retained accepted", "50 active but 51 retained rejected"},
                False,
                UNREACHABLE,
            )
            logs.append(
                kani.verify(
                    work,
                    DRIVER,
                    "ordered_batch",
                    record.bounds["unwind"],
                    "ROT.ATOMIC state mismatch",
                    COVERS,
                    False,
                    UNREACHABLE,
                )
            )
            logs.append(edge.result())
        return "\n".join(logs)

    if audit:
        from audit_kani import check_evidence
        from audit_rotation_kani import check_claim

        check_claim(DRIVER)
        if evidence:
            check_evidence(evidence, record)
        work = out / "baseline"
        stage(work, FILES)
        record.diagnostics.append(verify(work, None))
    else:
        campaign(record, out, FILES, rotation.MUTATIONS, verify, "bounded")
    if identity(audit) != record.identity:
        raise Gap("inputs changed during verification")
    record.status = "bounded"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if args.evidence and not args.audit:
        parser.error("--evidence is for audit-rotation-kani")
    record = Evidence(
        rule=rotation.RULE,
        target="rotation",
        tool="audit:kani" if args.audit else "kani",
    )
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="rotation-kani.", delete=not args.keep
        ) as directory:
            if args.keep:
                record.artifacts = directory
            check(record, Path(directory), args.evidence)
    except kani.Counterexample as error:
        record.status = "counterexample"
        record.diagnostics.append(str(error))
    except Gap as error:
        record.status = "unresolved"
        record.diagnostics.append(str(error))
    except subprocess.CalledProcessError as error:
        record.status = "tool_error"
        record.diagnostics.append(f"{error}\n{error.stdout}{error.stderr}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        record.status = "tool_error"
        record.diagnostics.append(repr(error))
    record.measurements["wall_seconds"] = time.monotonic() - start
    record.emit()
    return int(record.status != "bounded")


if __name__ == "__main__":
    raise SystemExit(main())
