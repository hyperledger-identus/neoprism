"""Run key-only V1 examples at the repository root, independently of extraction."""

import argparse
import os
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

import authorization
import eligibility
from campaign import Mutation, Survived, campaign
from eligibility import KERNEL, LEAN, ROOT, RULES, compile_lean, run
from evidence import Evidence, fingerprint

RULE = "ROT.ATOMIC"
SPEC = LEAN / "Prism/Spec/Rotation.lean"
SPECS = [eligibility.SPEC, authorization.SPEC, SPEC]
EXAMPLES = LEAN / "Prism/Examples/Rotation.lean"
DECISION = KERNEL.with_name("rotation.rs")
DRIVER = ROOT / "rotation.rs"
TESTS = ROOT / "rotation_tests.rs"
SOURCE = [DECISION]
FILES = [*SOURCE, DRIVER, TESTS]
HARNESS = [
    ROOT / "tools/rotation.py",
    ROOT / "tools/campaign.py",
    ROOT / "tools/eligibility.py",
    ROOT / "tools/authorization.py",
    ROOT / "tools/evidence.py",
    Path("tools/just-recipes/verify.just"),
]

APPLY = "apply(&mut candidate.keys, actions[i], now)"
MUTATIONS = [
    Mutation(
        "missing-final-master",
        DECISION,
        "if record.master && record.revoked.is_none()",
        "if record.master",
    ),
    Mutation(
        "reuse-id",
        DECISION,
        "if slot.is_some()",
        # Shared reborrow: Verus rejects the implicit ref mut binding in a match guard.
        "if matches!(&*slot, Some(record) if record.revoked.is_none())",
    ),
    Mutation(
        "partial-commit",
        DECISION,
        APPLY + "?;",
        "if let Err(_) = " + APPLY + " { return Ok(candidate); }",
    ),
    Mutation(
        "reject-rotation",
        DECISION,
        APPLY + "?;",
        APPLY + "?; validate(&candidate.keys, limit)?;",
    ),
]

# Test name, observed result with mutation, expected unmutated result.
WITNESSES = {
    "missing-final-master": ("non_master_replacement", "Ok(())", "Err(NoMaster)"),
    "reuse-id": ("reserved_id", "Ok(())", "Err(Duplicate(0))"),
    "partial-commit": ("late_failure", "Ok(())", "Err(Missing(3))"),
    "reject-rotation": ("replace_last_master", "Err(NoMaster)", "Ok(())"),
}
RUST_CASES = [case[0] for case in WITNESSES.values()] + [
    "retained_limit",
    "ordered_actions",
]


def identity(tool: str) -> dict[str, str]:
    groups = {"spec": [RULES, *SPECS], "harness": HARNESS.copy()}
    if tool == "rust":
        groups["source"] = SOURCE
        groups["harness"].extend([DRIVER, TESTS, Path("flake.nix"), Path("flake.lock")])
    else:
        groups["harness"].extend([EXAMPLES, ROOT / "flake.nix", ROOT / "flake.lock"])
    return {key: fingerprint(paths) for key, paths in groups.items()}


def rust(work: Path, mutation: Mutation | None) -> str:
    run("rustc", "--edition=2024", "--test", DRIVER, "-o", "cases", cwd=work)
    if not mutation:
        log = run("./cases", cwd=work)
        for name in RUST_CASES:
            if f"test rotation_tests::{name} ... ok" not in log.splitlines():
                raise ValueError(f"missing passing example {name}: {log}")
        return log

    name, actual, expected = WITNESSES[mutation.id]
    test = f"rotation_tests::{name}"
    try:
        run("./cases", "--exact", test, cwd=work)
    except subprocess.CalledProcessError as error:
        log = error.stdout + error.stderr
        if not (
            error.returncode == 101
            and f"test {test} ... FAILED" in log
            and f"left: {actual}\n right: {expected}\n" in log
        ):
            raise
        return log
    raise Survived(f"{mutation.id} survived")


def check(record: Evidence, out: Path) -> None:
    rules = tomllib.loads(RULES.read_text())["rules"]
    (rule,) = [
        r for r in rules if r["id"] == record.rule and r["target"] == record.target
    ]
    record.domain = rule["domain"]
    record.assumptions = rule["assumptions"]
    record.assumptions.append(
        "Selected examples only, not exhaustive search, refinement or history proofs."
    )
    record.identity = identity(record.tool)
    record.diagnostics.append(
        "ROT.LIMIT disagreement: 50 live keys, replace the sole master: "
        "method accepts (50 active); V1 rejects (51 retained)."
    )
    if record.tool == "rust":
        record.domain += " Rust: retained-count kernel only, no processor adapters."
        record.versions["rustc"] = run("rustc", "--version")
        record.bounds = {"examples": len(RUST_CASES), "max_slots": 51, "max_actions": 3}
        campaign(record, out, FILES, MUTATIONS, rust, "bounded")
    else:
        record.domain += (
            " Independent Lean: both profiles and typed input examples, no Rust."
        )
        record.versions["lean"] = run("lean", "--version")
        os.environ["LEAN_PATH"] = str(out.resolve())
        for spec in SPECS:
            compile_lean(spec, out)
        log = compile_lean(EXAMPLES, out)
        if len(set(log.splitlines())) != 16:
            raise ValueError(f"incomplete Lean examples: {log}")
        record.diagnostics.append(log)
        record.bounds = {"examples": 16, "max_keys": 51, "max_actions": 3}
        record.status = "bounded"
    if identity(record.tool) != record.identity:
        raise ValueError("inputs changed during verification")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=["rust", "lean"])
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    record = Evidence(rule=RULE, target="rotation", tool=args.tool)
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="rotation.", delete=not args.keep
        ) as directory:
            if args.keep:
                record.artifacts = directory
            check(record, Path(directory))
    except subprocess.CalledProcessError as error:
        record.status = "tool_error"
        record.diagnostics.append(f"{error}\n{error.stdout}{error.stderr}")
    except (OSError, ValueError, KeyError) as error:
        record.status = "tool_error"
        record.diagnostics.append(repr(error))
    record.measurements["wall_seconds"] = time.monotonic() - start
    record.emit()
    return int(record.status != "bounded")


if __name__ == "__main__":
    raise SystemExit(main())
