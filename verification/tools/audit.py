"""Regenerate and audit Lean proofs from source. No trust in proof logs or cached oleans."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

import authorization
import eligibility
from eligibility import LEAN, RULES, compile_lean, run
from evidence import Evidence, fingerprint

AUDIT = LEAN / "Audit.lean"
# The expected declarations are maintained separately from the rule catalogue.
MODELS = {
    "AUTH.ROLE": (eligibility, "Eligibility", "eligibility.kernel.is_eligible"),
    "AUTH.SIGNED": (
        authorization,
        "Authorization",
        "authorization.authorization.authorize",
    ),
}


class Gap(ValueError):
    """The expected claim has no acceptable evidence."""


def check_declarations(
    record: Evidence, out: Path, module: Path, definition: str, theorems: list[str]
) -> None:
    # Read only the independent auditor's results, never stdout from the proof modules.
    declarations = compile_lean(module, out).splitlines()
    if not declarations:
        raise Gap(f"{module}: no declarations audited")
    actual = json.loads(declarations[0])
    checked = [json.loads(line) for line in declarations[1:]]
    names = [name for name, _ in checked]
    if actual != definition or not names or sorted(names) != sorted(theorems):
        raise Gap(
            f"{record.rule}: declaration mismatch: catalogue expects {definition}, {theorems}; audited {actual}, {names}"
        )
    for name, axioms in checked:
        record.diagnostics.append(f"checked {name}; axioms: {axioms}")


def catalogue(record: Evidence) -> dict:
    rules = tomllib.loads(RULES.read_text()).get("rules", [])
    matches = [rule for rule in rules if rule["id"] == record.rule]
    if len(matches) != 1 or matches[0]["target"] != record.target:
        raise Gap(f"{RULES}: expected exactly one {record.rule} for {record.target}")
    return matches[0]


def check_evidence(path: Path, record: Evidence, tool: str) -> None:
    prior = Evidence.ingest(json.loads(path.read_bytes()))
    if (prior.rule, prior.target, prior.tool) != (record.rule, record.target, tool):
        raise Gap(f"{path}: expected {record.rule}/{record.target}/{tool}")
    if prior.status != "proven":
        if prior.status == "unsupported":
            record.status = "unsupported"
        raise Gap(f"{path}: {tool} status {prior.status}, expected proven")
    prior.require_campaign()
    expected = {k: v for k, v in record.identity.items() if k != "audit"}
    if prior.identity != expected:
        changed = [
            key for key, digest in expected.items() if prior.identity.get(key) != digest
        ]
        raise Gap(
            f"{path}: stale {', '.join(changed) or 'identity'}; regenerate {tool} evidence"
        )
    for field in ("versions", "assumptions", "domain", "bounds"):
        if getattr(prior, field) != getattr(record, field):
            raise Gap(f"{path}: mismatched {field}; regenerate {tool} evidence")


def identity(tool: str, rule: str = "AUTH.ROLE") -> dict[str, str]:
    model, name, _ = MODELS[rule]
    checks = [Path("verification/tools/audit.py"), AUDIT, LEAN / f"Audit/{name}.lean"]
    if tool == "aeneas":
        checks.append(LEAN / f"Audit/{name}Refinement.lean")
    return {**model.identity(tool), "audit": fingerprint(checks)}


def audit_lean(record: Evidence, out: Path, tool: str, evidence: Path | None) -> None:
    model, name, implementation = MODELS[record.rule]
    record.identity = identity(tool, record.rule)
    rule = catalogue(record)
    record.domain = rule["domain"]
    record.assumptions = ["Lean kernel", *rule["assumptions"]]
    record.versions["lean"] = run("lean", "--version")
    if tool == "aeneas":
        if not shutil.which("aeneas"):
            record.status = "unsupported"
            record.diagnostics.append(
                "Aeneas unavailable; use just verify::audit on x86_64-linux"
            )
            return
        record.assumptions.append(
            "Rust compiler, Charon/Aeneas translation and backend"
        )
        record.status = "tool_error"
        record.versions.update(
            rustc=run("rustc", "--version"),
            charon=run("charon", "version"),
            aeneas=run("aeneas", "-version"),
        )
    record.status = "unresolved"
    if evidence:
        check_evidence(evidence, record, tool)
    os.environ["LEAN_PATH"] = str(out.resolve())
    if model is authorization:
        compile_lean(eligibility.SPEC, out)
    for module in (model.SPEC, model.THEOREMS, AUDIT):
        compile_lean(module, out)
    check_declarations(
        record, out, LEAN / f"Audit/{name}.lean", rule["spec"], rule["theorems"]
    )
    if tool == "aeneas":
        record.status = "tool_error"
        backend = run("bash", eligibility.BACKEND)
        os.environ["LEAN_PATH"] = f"{out.resolve()}:{backend}"
        model.extract(record, out, model.DRIVER)
        compile_lean(model.PROOF, out)
        check_declarations(
            record,
            out,
            LEAN / f"Audit/{name}Refinement.lean",
            implementation,
            [rule["refinement"]],
        )
    if record.identity != identity(tool, record.rule):
        raise ValueError("inputs changed during audit; regenerate evidence")
    record.status = "proven"


TARGETS = {"AUTH.ROLE": "eligibility", "AUTH.SIGNED": "authorization"}
AUDITS = {(rule, tool): audit_lean for rule in MODELS for tool in ("lean", "aeneas")}


def run_proof(
    record: Evidence, prefix: str, keep: bool, check: Callable[[Path], None]
) -> int:
    """Run a Lean check with fresh artifacts and one fail-closed evidence record."""
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix=prefix + ".", delete=not keep
        ) as directory:
            if keep:
                record.artifacts = directory
            check(Path(directory))
    except subprocess.CalledProcessError as error:
        if record.status not in ("unresolved", "extraction_failed"):
            record.status = "tool_error"
        record.diagnostics.append(f"{error}\n{error.stdout}{error.stderr}")
    except Gap as error:
        if record.status != "unsupported":
            record.status = "unresolved"
        record.diagnostics.append(str(error))
    except (OSError, ValueError, KeyError, TypeError) as error:
        record.status = "tool_error"
        record.diagnostics.append(repr(error))
    record.measurements["wall_seconds"] = time.monotonic() - start
    record.emit()
    return int(record.status != "proven")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rule", default="AUTH.ROLE")
    parser.add_argument("--spec", action="store_true")
    parser.add_argument(
        "--evidence", type=Path, help="also require a matching proof record (JSON)"
    )
    args = parser.parse_args()
    tool = "lean" if args.spec else "aeneas"
    record = Evidence(
        rule=args.rule, target=TARGETS.get(args.rule, "unknown"), tool=f"audit:{tool}"
    )

    def check(out: Path) -> None:
        audit = AUDITS.get((record.rule, tool))
        if audit is None:
            record.status = "unsupported"
            raise Gap(
                f"no audit for {record.rule}/{tool}; not covered by the Lean audit"
            )
        audit(record, out, tool, args.evidence)

    return run_proof(record, "audit", False, check)


if __name__ == "__main__":
    raise SystemExit(main())
