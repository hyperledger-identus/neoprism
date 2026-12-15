"""Run and report production verification commands from the repository root."""

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import audit
import authorization
import eligibility
import hax
import history
import kani
import rotation
import rotation_aeneas
import rotation_hax
import rotation_kani
import rotation_verus
import verus
from evidence import Evidence, Status, fingerprint, required_mutations

CACHE = Path("target/verification/results")
SUCCESS = ("bounded", "proven")
BACKENDS = {
    "authorization-hax": hax,
    "authorization-kani": kani,
    "authorization-verus": verus,
    "rotation-aeneas": rotation_aeneas,
    "rotation-hax": rotation_hax,
    "rotation-kani": rotation_kani,
    "rotation-verus": rotation_verus,
}


def production_rust(record: Evidence) -> None:
    if record.versions["rustc"] != eligibility.run("rustc", "--version"):
        raise ValueError("mismatched production rustc")


def native_replays(record: Evidence) -> None:
    for entry in record.mutations:
        name, assertion = "signed_decision", kani.ASSERTION
        if record.rule == rotation.RULE:
            name = rotation.WITNESSES[entry["id"]][0]
            assertion = "ROT.ATOMIC replacement mismatch"
        markers = (f"kani_concrete_playback_{name}_", assertion, "0 passed; 1 failed")
        if not all(marker in entry["diagnostic"] for marker in markers):
            raise ValueError(f"missing native replay: {entry['id']}")


@dataclass(frozen=True, kw_only=True)
class Policy:
    scope: str
    versions: tuple[str, ...]
    claim: Status | None = "proven"
    audit: tuple[str, ...] = ("{name}", "--audit")
    validate: Callable[[Evidence], None] | None = None


REFINEMENT = "Generated kernel refinement to independent Lean; no adapters or histories"
POLICIES = {
    "rust": Policy(
        scope="Production Rust selected examples only",
        versions=("rustc",),
        claim="bounded",
        audit=(),
        validate=production_rust,
    ),
    "lean": Policy(
        scope="Independent protocol theorem; no Rust linkage",
        versions=("lean",),
        audit=("audit", "--rule", "{rule}", "--spec"),
    ),
    "aeneas": Policy(
        scope=REFINEMENT,
        versions=("rustc", "charon", "aeneas", "lean"),
        audit=("audit", "--rule", "{rule}"),
    ),
    "hax": Policy(
        scope=REFINEMENT,
        versions=("rustc", "hax", "hax_revision", "lean", "cargo"),
    ),
    "verus": Policy(
        scope="Production contract; manual Lean mapping",
        versions=("rustc", "verus", "z3"),
    ),
    "kani": Policy(
        scope="Bounded production assertions; manual Lean mapping, no history proof",
        versions=("rustc", "kani", "cbmc"),
        claim="bounded",
        audit=("audit-kani",),
        validate=native_replays,
    ),
}

# A small number of targets diverge from their backend's default claim or recipe.
INLINE_AUDIT = ("{name}", "--audit")
OVERRIDES = {
    "rotation-spec": replace(
        POLICIES["lean"],
        scope="Independent Lean selected examples only",
        claim="bounded",
        audit=(),
    ),
    "history-spec": replace(POLICIES["lean"], audit=INLINE_AUDIT),
    "history-aeneas": replace(
        POLICIES["aeneas"],
        audit=INLINE_AUDIT,
        scope="Arbitrary finite histories of generated kernel calls; retained policy, not resolver replay",
    ),
    "rotation-aeneas": replace(POLICIES["aeneas"], audit=INLINE_AUDIT),
    "rotation-hax": replace(
        POLICIES["hax"],
        claim=None,
        scope="Attempted update; validator only is separate, no batch or history claim",
    ),
    "rotation-verus": replace(
        POLICIES["verus"],
        scope=POLICIES["verus"].scope + "; retained step and history invariant",
    ),
    "rotation-kani": replace(POLICIES["kani"], audit=("audit-rotation-kani",)),
}


@dataclass(frozen=True)
class Job:
    name: str
    rule: str
    target: str
    tool: str

    @property
    def policy(self) -> Policy:
        return OVERRIDES.get(self.name, POLICIES[self.tool])

    @property
    def examples(self) -> bool:
        return not self.policy.audit

    def command(self, auditing: bool) -> list[str]:
        recipe, *args = self.policy.audit if auditing else (self.name,)
        return [
            "just",
            "verify::" + recipe.format(name=self.name),
            *(arg.format(rule=self.rule) for arg in args),
        ]

    def identity(self, auditing: bool) -> dict[str, str]:
        if self.name in BACKENDS:
            return BACKENDS[self.name].identity(auditing)
        if self.rule == "ROT.HISTORY":
            return history.identity(self.tool, auditing)
        if auditing:
            return audit.identity(self.tool, self.rule)
        model = rotation if self.rule == rotation.RULE else audit.MODELS[self.rule][0]
        return model.identity(self.tool)


JOBS = [
    Job("spec", "AUTH.ROLE", "eligibility", "lean"),
    Job("aeneas", "AUTH.ROLE", "eligibility", "aeneas"),
    *(
        Job(target + suffix, rule, target, tool)
        for rule, target in (
            ("AUTH.SIGNED", "authorization"),
            ("ROT.ATOMIC", "rotation"),
        )
        for tool, suffix in (
            ("rust", ""),
            ("lean", "-spec"),
            ("aeneas", "-aeneas"),
            ("hax", "-hax"),
            ("verus", "-verus"),
            ("kani", "-kani"),
        )
    ),
    Job("history-spec", "ROT.HISTORY", "rotation", "lean"),
    Job("history-aeneas", "ROT.HISTORY", "rotation", "aeneas"),
]


def lines(job: Job) -> dict[str, dict[str, int]]:
    """Physical lines per authored file, including comments and shared inputs."""
    source, spec = {
        "AUTH.ROLE": (eligibility.SOURCE, [eligibility.SPEC]),
        "AUTH.SIGNED": (authorization.SOURCE, [eligibility.SPEC, authorization.SPEC]),
        "ROT.ATOMIC": (rotation.SOURCE, rotation.SPECS),
        "ROT.HISTORY": (rotation.SOURCE, history.SPECS),
    }[job.rule]
    proof = {
        "spec": [eligibility.THEOREMS],
        "aeneas": [eligibility.PROOF],
        "authorization-spec": [authorization.THEOREMS],
        "authorization-aeneas": [authorization.PROOF],
        "authorization-hax": [hax.PROOF],
        "authorization-verus": verus.ANNOTATIONS,
        "rotation-aeneas": [rotation_aeneas.PROOF],
        "rotation-hax": [rotation_hax.PROOF],
        "rotation-verus": [rotation_verus.SPEC, rotation_verus.ANNOTATIONS],
        "history-spec": [history.THEOREMS],
        "history-aeneas": [history.PROOF, rotation_aeneas.PROOF],
    }
    examples = {
        "authorization": [authorization.TESTS],
        "authorization-kani": [kani.DRIVER],
        "rotation": [rotation.TESTS],
        "rotation-kani": [rotation_kani.DRIVER],
        "rotation-spec": [rotation.EXAMPLES],
    }
    groups = {
        "source": [] if job.tool == "lean" else source,
        "spec": spec,
        "proof": proof.get(job.name, []),
        "harness": examples.get(job.name, []),
    }
    return {
        key: {str(p): len(p.read_bytes().splitlines()) for p in paths if p.is_file()}
        for key, paths in groups.items()
    }


def environment() -> dict[str, str]:
    return {
        "platform": platform.system() + "-" + platform.machine(),
        "python": platform.python_version(),
        "rustc": eligibility.run("rustc", "--version"),
        "settings": fingerprint(
            [
                Path("flake.nix"),
                Path("flake.lock"),
                *Path("nix").rglob("*.nix"),
                Path("justfile"),
                Path("tools/just-recipes/verify.just"),
                Path("verification/tools/suite.py"),
            ]
        ),
    }


def validate(job: Job, auditing: bool, record: Evidence, exit_code: int) -> None:
    tool = "audit:" + job.tool if auditing else job.tool
    if (record.rule, record.target, record.tool) != (job.rule, job.target, tool):
        raise ValueError("unexpected command identity")
    if type(exit_code) is not int or (record.status in SUCCESS) != (exit_code == 0):
        raise ValueError(f"exit {exit_code} inconsistent with {record.status}")
    if record.status not in SUCCESS:
        return
    policy = job.policy
    if record.status != policy.claim:
        raise ValueError("unsupported claim")
    if not all(record.versions[key] for key in policy.versions):
        raise ValueError("missing toolchain version")
    bounded = policy.claim == "bounded"
    if (bounded and not record.bounds) or (not bounded and record.bounds is not None):
        raise ValueError("unexpected bounds")
    record.require_campaign()
    if policy.validate:
        policy.validate(record)


def checksum(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def execute(job: Job, auditing: bool, identity: dict) -> tuple[Evidence, int]:
    command = job.command(auditing)
    print(" ".join(command), file=sys.stderr)
    process = subprocess.run(command, text=True, capture_output=True, check=False)
    try:
        record = Evidence.ingest(json.loads(process.stdout))
        validate(job, auditing, record, process.returncode)
        if record.identity != identity or job.identity(auditing) != identity:
            raise ValueError("inputs changed during verification")
        return record, process.returncode
    except (OSError, TypeError, ValueError, KeyError) as exc:
        tool = "audit:" + job.tool if auditing else job.tool
        return Evidence(
            rule=job.rule,
            target=job.target,
            tool=tool,
            status="tool_error",
            diagnostics=[f"{exc}\n{process.stdout}\n{process.stderr}"],
        ), 1


def result(
    job: Job, env: dict, run: bool, args: argparse.Namespace, *, auditing: bool = False
) -> Evidence:
    path = CACHE / (job.name + (".audit.json" if auditing else ".json"))
    tool = "audit:" + job.tool if auditing else job.tool
    gap = Evidence(rule=job.rule, target=job.target, tool=tool)
    try:
        inputs = {"environment": env, "identity": job.identity(auditing)}
    except OSError as exc:
        gap.diagnostics.append(f"missing input: {exc}")
        return gap

    if not run or args.cached:
        try:
            saved = json.loads(path.read_text())
            if not isinstance(saved, dict) or saved.pop("checksum") != checksum(saved):
                raise ValueError("corrupt evidence")
            if saved["inputs"] != inputs:
                gap.diagnostics.append("stale inputs; rerun verification")
            else:
                record = Evidence.ingest(saved["evidence"])
                validate(job, auditing, record, saved["exit_code"])
                if record.status in SUCCESS and record.identity != inputs["identity"]:
                    raise ValueError("mismatched evidence identity")
                if not run or record.status in SUCCESS:
                    return record
        except FileNotFoundError:
            gap.diagnostics.append("missing evidence")
        except (OSError, TypeError, KeyError, ValueError) as exc:
            gap.diagnostics.append(f"invalid cache: {exc}")
        if not run:
            return gap

    CACHE.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    record, code = execute(job, auditing, inputs["identity"])
    if args.measure and (
        record.status in SUCCESS or record.status == "extraction_failed"
    ):
        repeat, repeat_code = execute(job, auditing, inputs["identity"])
        if repeat.status != record.status or repeat.versions != record.versions:
            if repeat.status not in SUCCESS:
                record, code = repeat, repeat_code
            else:
                record.status, code = "tool_error", 1
            record.diagnostics.append("inconsistent incremental run")
        else:
            for key, value in repeat.measurements.items():
                record.measurements["incremental_" + key] = value
    saved = {"inputs": inputs, "exit_code": code, "evidence": record.model_dump()}
    saved["checksum"] = checksum(saved)
    with tempfile.NamedTemporaryFile(dir=CACHE, delete=False, mode="w") as output:
        json.dump(saved, output)
    Path(output.name).replace(path)
    return record


def coverage(check: Evidence, review: Evidence | None) -> Status:
    if review is None:
        return check.status
    if review.status == "counterexample":
        return review.status
    if check.status not in SUCCESS:
        return check.status
    if review.status not in SUCCESS:
        return "unresolved"
    for field in ("status", "versions", "domain", "bounds", "assumptions"):
        if getattr(check, field) != getattr(review, field):
            review.diagnostics.append(f"campaign/audit mismatch: {field}")
            return "unresolved"
    return check.status


def terminal(report: dict, verbose: bool) -> None:
    print("Verification:", report["action"], report["environment"])
    for note in report["boundaries"]:
        print(note)
    for row in report["rows"]:
        check, review = row["check"], row["audit"]
        audited = review["status"] if review else "n/a"
        print(
            f"\n{row['rule']} {row['target']} {row['tool']}: {row['status']} "
            f"(check={check['status']}, audit={audited})"
        )
        print("  Scope:", row["scope"])
        print("  Lines:", {k: sum(v.values()) for k, v in row["lines"].items()})
        for label, evidence in (("check", check), ("audit", review)):
            if not evidence:
                continue
            if verbose:
                print("  Fingerprints:", evidence["identity"])
            if label == "check" or any(
                evidence[k] != check[k]
                for k in ("domain", "assumptions", "versions", "bounds")
            ):
                print("  Domain:", evidence["domain"], "bounds:", evidence["bounds"])
                for assumption in evidence["assumptions"]:
                    print("  Assumes:", assumption)
                print("  Versions:", evidence["versions"])
            print(f"  {label}:", evidence["measurements"])
            for diagnostic in evidence["diagnostics"]:
                if verbose or len(diagnostic) <= 500:
                    print("   ", diagnostic)
                else:
                    print("   ", diagnostic.splitlines()[0][:250], "…")
                    for line in dict.fromkeys(diagnostic.splitlines()[1:]):
                        if "error:" in line:
                            print("   ", line[:250])
            for entry in evidence["mutations"]:
                print(
                    f"    {entry['id']}: {entry['outcome']}, clean={entry['clean_rerun']}"
                )
                if verbose:
                    print(entry.get("diagnostic", ""))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["all", "audit", "mutations", "report"])
    parser.add_argument("--only", nargs="+", choices=[job.name for job in JOBS])
    parser.add_argument("--json", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cached", action="store_true")
    mode.add_argument(
        "--measure",
        action="store_true",
        help="repeat with warm dependencies, regenerating all outputs",
    )
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    if args.action == "report" and (args.measure or args.cached):
        parser.error("reports only read current results")
    jobs = [
        job
        for job in JOBS
        if (not args.only or job.name in args.only)
        and (args.action != "audit" or not job.examples)
        and (args.action != "mutations" or required_mutations(job.rule, job.tool))
    ]
    if not jobs:
        parser.error("no applicable checks")
    if args.action != "report":
        env = environment()
        for job in jobs:
            if args.action != "audit":
                result(job, env, True, args)
            if not job.examples:
                result(job, env, True, args, auditing=True)

    # Even a long mixed run must present current evidence, not the state at startup.
    env = environment()
    rows = []
    for job in jobs:
        check = result(job, env, False, args)
        review = None if job.examples else result(job, env, False, args, auditing=True)
        rows.append(
            dict(
                vars(job),
                scope=job.policy.scope,
                lines=lines(job),
                status=coverage(check, review),
                check=check.model_dump(),
                audit=review.model_dump() if review else None,
            )
        )
    boundaries = [
        "Coverage is per named kernel or model only; no processor, codec, crypto or resolver proof."
    ]
    if any(job.target == "rotation" for job in jobs):
        boundaries.append(
            "ROT.INPUT is conditional. ROT.LIMIT: replacing the sole master among 50 live keys "
            "leaves 50 active (method permits) but 51 retained (V1 rejects)."
        )
    report = {
        "action": args.action,
        "environment": env,
        "boundaries": boundaries,
        "rows": rows,
    }
    if args.json:
        print(json.dumps(report))
    else:
        terminal(report, args.verbose)
    if args.action == "audit":
        return int(any(row["audit"]["status"] not in SUCCESS for row in rows))
    return int(any(row["status"] not in SUCCESS for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
