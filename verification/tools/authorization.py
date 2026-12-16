"""AUTH.SIGNED examples and shared mutation inputs. Run at the repository root."""

import argparse
import os
import re
import shutil
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

import eligibility
from campaign import Mutation, Survived, campaign
from eligibility import KERNEL, ROOT, RULES, USAGE, compile_lean, run
from evidence import Evidence, fingerprint

SPEC = eligibility.SPEC.with_name("Authorization.lean")
THEOREMS = eligibility.THEOREMS.with_name("Authorization.lean")
PROOF = eligibility.PROOF.with_name("Authorization.lean")
DECISION = KERNEL.with_name("authorization.rs")
DRIVER = ROOT / "authorization.rs"
TESTS = ROOT / "authorization_tests.rs"
SOURCE = [DECISION, KERNEL, USAGE]
FILES = [*SOURCE, DRIVER, TESTS]
HARNESS = [
    ROOT / "tools/authorization.py",
    ROOT / "tools/campaign.py",
    ROOT / "tools/eligibility.py",
    ROOT / "tools/evidence.py",
    Path("tools/just-recipes/verify.just"),
]
MUTATIONS = [
    Mutation("accept-revoked", DECISION, "if signer.revoked {", "if false {"),
    Mutation(
        "master-on-storage",
        KERNEL,
        "(KeyUsage::MasterKey, OperationClass::NonStorage)",
        "(KeyUsage::MasterKey, _)",
    ),
    Mutation(
        "vdr-on-method",
        KERNEL,
        "(KeyUsage::VdrKey, OperationClass::Storage)",
        "(KeyUsage::VdrKey, _)",
    ),
    Mutation(
        "reject-master",
        DECISION,
        "if !is_eligible(",
        "if matches!(signer.usage, KeyUsage::MasterKey) || !is_eligible(",
    ),
]

# Test name and exact observable change (actual, expected).
WITNESSES = {
    "accept-revoked": ("revoked", "Ok(())", "Err(Revoked)"),
    "master-on-storage": ("master_on_storage", "Ok(())", "Err(InvalidKey(MasterKey))"),
    "vdr-on-method": ("vdr_on_method", "Ok(())", "Err(InvalidKey(VdrKey))"),
    "reject-master": ("valid_master", "Err(InvalidKey(MasterKey))", "Ok(())"),
}


def identity(tool: str) -> dict[str, str]:
    groups = {"spec": [RULES, eligibility.SPEC, SPEC], "harness": HARNESS.copy()}
    if tool != "lean":
        groups["source"] = SOURCE
        groups["harness"].extend([DRIVER, TESTS])
    if tool == "rust":
        groups["harness"].extend([Path("flake.nix"), Path("flake.lock")])
    else:
        groups["harness"].extend([THEOREMS, ROOT / "flake.nix", ROOT / "flake.lock"])
    if tool == "aeneas":
        groups["harness"].extend([PROOF, eligibility.BACKEND])
    return {key: fingerprint(paths) for key, paths in groups.items()}


def rust(work: Path, mutation: Mutation | None) -> str:
    run("rustc", "--edition=2024", "--test", DRIVER, "-o", "cases", cwd=work)
    if not mutation:
        log = run("./cases", cwd=work)
        if "test result: ok. 7 passed; 0 failed" not in log:
            raise ValueError(f"incomplete example set: {log}")
        return log
    name, actual, expected = WITNESSES[mutation.id]
    test = f"authorization_tests::{name}"
    try:
        run("./cases", "--exact", test, cwd=work)
    except subprocess.CalledProcessError as error:
        log = error.stdout + error.stderr
        if not (
            error.returncode == 101
            and f"test {test} ... FAILED" in log
            and f"left: {actual}" in log
            and f"right: {expected}" in log
        ):
            raise
        return log
    raise Survived(f"{mutation.id} survived")


def mutant_failure(
    log: str, mutation: Mutation, theorem: str, *, some: str = "some"
) -> bool:
    method = ["CreateDid", "UpdateDid", "DeactivateDid", "ProtocolVersionUpdate"]
    storage = ["CreateStorage", "UpdateStorage", "DeactivateStorage"]
    changes = {
        "accept-revoked": [("true.MasterKey", method), ("true.VdrKey", storage)],
        "master-on-storage": [("false.MasterKey", storage)],
        "vdr-on-method": [("false.VdrKey", method)],
        "reject-master": [("false.MasterKey", method)],
    }
    expected = [
        f"{some}.{some}.{signer}.{kind}.true"
        for signer, kinds in changes[mutation.id]
        for kind in kinds
    ]
    return (
        log.count("error:") == 1
        and "error: unsolved goals" in log
        and theorem in log
        and re.findall(r"^case (.+)$", log, re.MULTILINE) == expected
        and log.count("hv : verify k m signature = true\n⊢ False") == len(expected)
    )


def extract(record: Evidence, work: Path, driver: Path) -> None:
    record.status = "extraction_failed"
    run(
        "charon",
        "rustc",
        "--sysroot",
        "default",
        "--preset=aeneas",
        "--error-on-warnings",
        "--start-from",
        "crate::authorization::authorize",
        "--",
        "--edition=2024",
        "--crate-type=lib",
        driver.resolve(),
        cwd=work,
    )
    run(
        "aeneas",
        "-no-progress-bar",
        "-backend",
        "lean",
        "authorization.llbc",
        cwd=work,
    )
    run(
        "lean",
        "-DwarningAsError=true",
        "-o",
        "Authorization.olean",
        "Authorization.lean",
        cwd=work,
    )
    record.status = "unresolved"


def refine(record: Evidence, out: Path, theorem: str) -> None:
    record.status = "tool_error"
    record.assumptions.append("Rust compiler, Charon/Aeneas translation and backend")
    if not shutil.which("aeneas"):
        record.status = "unsupported"
        record.diagnostics.append(
            "use just verify::authorization-aeneas on x86_64-linux"
        )
        return
    record.versions.update(
        rustc=run("rustc", "--version"),
        charon=run("charon", "version"),
        aeneas=run("aeneas", "-version"),
    )
    backend = run("bash", eligibility.BACKEND)

    def prove(work: Path, mutation: Mutation | None) -> str:
        os.environ["LEAN_PATH"] = f"{out.resolve()}:{work.resolve()}:{backend}"
        extract(record, work, work / DRIVER)
        try:
            report = compile_lean(PROOF, work)
        except subprocess.CalledProcessError as error:
            log = error.stdout + error.stderr
            if mutation and mutant_failure(log, mutation, theorem):
                return log
            raise
        if mutation:
            raise Survived(f"{mutation.id} survived")
        expected = (
            f"'{theorem}' depends on axioms: [propext, Classical.choice, Quot.sound]"
        )
        if expected not in report:
            raise ValueError(f"missing or unexpected dependencies: {theorem}")
        return report

    campaign(record, out, FILES, MUTATIONS, prove, "proven")


def independent(record: Evidence, out: Path, theorems: list[str]) -> None:
    record.assumptions.insert(0, "Lean kernel")
    record.versions["lean"] = run("lean", "--version")
    os.environ["LEAN_PATH"] = str(out.resolve())
    record.status = "unresolved"
    compile_lean(eligibility.SPEC, out)
    compile_lean(SPEC, out)
    report = compile_lean(THEOREMS, out)
    record.diagnostics.append(report)
    for name in theorems:
        if f"'{name}' depends on axioms: [propext, Quot.sound]" not in report:
            raise ValueError(f"missing or unexpected dependencies: {name}")
    record.status = "proven"


def check(record: Evidence, out: Path) -> None:
    rules = tomllib.loads(RULES.read_text())["rules"]
    rule = next(r for r in rules if r["id"] == record.rule)
    record.domain = rule["domain"]
    record.assumptions = rule["assumptions"]
    record.identity = identity(record.tool)
    if record.tool == "rust":
        record.versions["rustc"] = run("rustc", "--version")
        record.domain = "Selected authorization examples with a tuple-matching verifier"
        record.bounds = {"examples": 17, "accepted_verifier_tuples": 1}
        campaign(record, out, FILES, MUTATIONS, rust, "bounded")
    else:
        independent(record, out, rule["theorems"])
        if record.tool == "aeneas":
            refine(record, out, rule["refinement"])
    if identity(record.tool) != record.identity:
        raise ValueError("inputs changed during verification")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=["rust", "lean", "aeneas"])
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    record = Evidence(rule="AUTH.SIGNED", target="authorization", tool=args.tool)
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="authorization.", delete=not args.keep
        ) as directory:
            if args.keep:
                record.artifacts = directory
            check(record, Path(directory))
    except subprocess.CalledProcessError as error:
        if record.status == "not_run":
            record.status = "tool_error"
        record.diagnostics.append(f"{error}\n{error.stdout}{error.stderr}")
    except (OSError, ValueError, KeyError, StopIteration) as error:
        record.status = "tool_error"
        record.diagnostics.append(repr(error))
    record.measurements["wall_seconds"] = time.monotonic() - start
    record.emit()
    return int(record.status not in ("bounded", "proven"))


if __name__ == "__main__":
    raise SystemExit(main())
