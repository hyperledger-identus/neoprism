"""Fresh AUTH.ROLE checks in the pinned verification shell."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

from evidence import Evidence, fingerprint

ROOT = Path("verification")
LEAN = ROOT / "lean"
SPEC = LEAN / "Prism/Spec/Eligibility.lean"
THEOREMS = LEAN / "Prism/Theorems/Eligibility.lean"
RULES = ROOT / "rules.toml"
PROOF = LEAN / "Prism/Refinement/Eligibility.lean"
DRIVER = ROOT / "aeneas/eligibility.rs"
BACKEND = ROOT / "aeneas/lean-path.sh"
KERNEL = Path("lib/did-prism/src/protocol/kernel/mod.rs")
USAGE = Path("lib/did-prism/src/did/operation/usage.rs")
SOURCE = [KERNEL, USAGE]
HARNESS = [
    ROOT / "flake.nix",
    ROOT / "flake.lock",
    ROOT / "tools/eligibility.py",
    ROOT / "tools/evidence.py",
]


def identity(tool: str) -> dict[str, str]:
    groups = {"spec": [SPEC, RULES], "harness": [*HARNESS, THEOREMS]}
    if tool == "aeneas":
        groups["source"] = SOURCE
        groups["harness"].extend([PROOF, DRIVER, BACKEND])
    return {key: fingerprint(paths) for key, paths in groups.items()}


def run(*args: str | Path, cwd: Path = Path(".")) -> str:
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True)
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    return result.stdout.strip()


def compile_lean(source: Path, out: Path) -> str:
    module = out / source.relative_to(LEAN).with_suffix(".olean")
    module.parent.mkdir(parents=True, exist_ok=True)
    return run("lean", "-DwarningAsError=true", "-R", LEAN, "-o", module, source)


def extract(record: Evidence, out: Path, driver: Path) -> None:
    record.status = "extraction_failed"
    out.mkdir(exist_ok=True)
    run(
        "charon",
        "rustc",
        "--sysroot",
        "default",
        "--preset=aeneas",
        "--error-on-warnings",
        "--start-from",
        "crate::kernel::is_eligible",
        "--",
        "--edition=2024",
        "--crate-type=lib",
        driver.resolve(),
        cwd=out,
    )
    run("aeneas", "-no-progress-bar", "-backend", "lean", "eligibility.llbc", cwd=out)
    run(
        "lean",
        "-DwarningAsError=true",
        "-o",
        "Eligibility.olean",
        "Eligibility.lean",
        cwd=out,
    )
    record.status = "unresolved"


def mutate(out: Path) -> Path:
    for path in [DRIVER, *SOURCE]:
        (out / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, out / path)
    kernel = out / KERNEL
    source = kernel.read_text()
    original = "(KeyUsage::MasterKey, OperationClass::NonStorage)"
    if source.count(original) != 1:
        raise ValueError("master eligibility mutation does not apply uniquely")
    kernel.write_text(source.replace(original, "(KeyUsage::MasterKey, _)"))
    return out / DRIVER


def refine(record: Evidence, out: Path, theorem: str) -> None:
    record.assumptions.append("Rust compiler, Charon/Aeneas translation and backend")
    if not shutil.which("aeneas"):
        record.status = "unsupported"
        record.diagnostics.append(
            "aeneas unavailable; use just verify::aeneas on x86_64-linux"
        )
        return
    record.status = "tool_error"
    record.versions.update(
        rustc=run("rustc", "--version"),
        charon=run("charon", "version"),
        aeneas=run("aeneas", "-version"),
    )
    backend = run("bash", BACKEND)
    for name in ("baseline", "mutant", "clean"):
        work = out / name
        os.environ["LEAN_PATH"] = f"{out.resolve()}:{work.resolve()}:{backend}"
        if name == "mutant":
            mutation = {
                "id": "master-on-storage",
                "outcome": "error",
                "clean_rerun": "not_run",
            }
            record.mutations.append(mutation)
            extract(record, work, mutate(work))
            try:
                compile_lean(PROOF, work)
            except subprocess.CalledProcessError as error:
                log = error.stdout + error.stderr
                if not (
                    log.count("error:") == 1
                    and "error: Tactic `rfl` failed" in log
                    and "case MasterKey.Storage" in log
                    and theorem in log
                ):
                    raise
                mutation.update(outcome="detected", diagnostic=log)
            else:
                mutation["outcome"] = "survived"
                raise ValueError("master-on-storage mutation survived")
        else:
            extract(record, work, DRIVER)
            report = compile_lean(PROOF, work)
            record.diagnostics.append(f"{name}: {report}")
            if f"'{theorem}' depends on axioms: [propext, Quot.sound]" not in report:
                raise ValueError(f"missing or unexpected dependencies: {theorem}")
    record.mutations[0]["clean_rerun"] = "proven"


def check(record: Evidence, out: Path) -> None:
    rules = tomllib.loads(RULES.read_text())["rules"]
    rule = next(r for r in rules if r["id"] == record.rule)
    record.domain = rule["domain"]
    record.assumptions = ["Lean kernel", *rule["assumptions"]]
    record.identity = identity(record.tool)
    record.versions["lean"] = run("lean", "--version")
    os.environ["LEAN_PATH"] = str(out.resolve())
    record.status = "unresolved"
    compile_lean(SPEC, out)
    report = compile_lean(THEOREMS, out)
    record.diagnostics.append(report)
    for name in rule["theorems"]:
        if f"'{name}' does not depend on any axioms" not in report:
            raise ValueError(f"missing or unexpected dependencies: {name}")
    if record.tool == "aeneas":
        refine(record, out, rule["refinement"])
        if record.status == "unsupported":
            return
    if identity(record.tool) != record.identity:
        raise ValueError("inputs changed during verification")
    record.status = "proven"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["spec", "aeneas"])
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    record = Evidence(
        rule="AUTH.ROLE",
        target="eligibility",
        tool="lean" if args.mode == "spec" else "aeneas",
    )
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="eligibility.", delete=not args.keep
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
    return int(record.status != "proven")


if __name__ == "__main__":
    raise SystemExit(main())
