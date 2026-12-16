"""Check AUTH.SIGNED on staged production Rust with Verus."""

import argparse
import json
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import audit
import authorization as auth
import eligibility
from campaign import Mutation, Survived, campaign, stage
from eligibility import run
from evidence import Evidence, fingerprint

ROOT = Path("verification/verus")
AUTHORIZE = ROOT / "authorize.attr"
ELIGIBLE = ROOT / "eligible.attr"
WITNESS = ROOT / "witness.rs"
ANNOTATIONS = [AUTHORIZE, ELIGIBLE, WITNESS]
# Review both sides of the manual mapping, reachability and module linkage
# together. Successful SMT queries alone can't detect narrowed coverage.
REVIEW_INPUTS = [*ANNOTATIONS, auth.DRIVER, eligibility.SPEC, auth.SPEC]
REVIEWED = "251e182a777336e56344446145d1dd563536fa8c904739d76633cd00300f02d3"
FILES = [*auth.FILES, *ANNOTATIONS]
AUDIT = [Path("verification/tools/verus.py"), Path("verification/tools/audit.py")]
HARNESS = [
    *auth.HARNESS,
    auth.DRIVER,
    auth.TESTS,
    *ANNOTATIONS,
    ROOT / "flake.nix",
    ROOT / "flake.lock",
    *AUDIT,
]


def identity(auditing: bool = False) -> dict[str, str]:
    groups = {
        "source": fingerprint(auth.SOURCE),
        "spec": fingerprint([auth.RULES, eligibility.SPEC, auth.SPEC]),
        "harness": fingerprint(HARNESS),
    }

    if auditing:
        groups["audit"] = fingerprint(AUDIT)
    return groups


def describe(record: Evidence) -> None:
    record.identity = identity(record.tool == "audit:verus")
    rule = audit.catalogue(record)
    if rule["spec"] != "Prism.authorized":
        raise audit.Gap("expected AUTH.SIGNED to map to Prism.authorized")
    if fingerprint(REVIEW_INPUTS) != REVIEWED:
        raise audit.Gap(
            "unreviewed Verus contracts, Lean specs, witnesses or module linkage"
        )
    record.domain = rule["domain"]
    record.assumptions = [
        *rule["assumptions"],
        "Rust compiler, Verus, vstd models (including external exec_nonstatic_call) and Z3.",
        "Callback and implicit drops terminate normally. No local external bodies or admissions.",
        "Manual mapping to Prism.authorized; no machine-checked correspondence to Lean.",
    ]
    record.versions = versions()


def versions() -> dict[str, str]:
    return {
        "rustc": run("rustc", "--version"),
        "verus": json.loads(run("verus", "--version", "--output-json"))["verus"][
            "version"
        ],
        "z3": run("z3", "--version"),
    }


def annotate(work: Path) -> None:
    for path, needle, addition in (
        (
            auth.DRIVER,
            '#[path = "../lib/did-prism/src/did/operation/usage.rs"]',
            "use vstd::prelude::*;",
        ),
        (auth.DRIVER, "#[cfg(test)]", '#[path = "verus/witness.rs"]\nmod witness;'),
        (auth.USAGE, "#[derive", "#[vstd::prelude::verus_verify]"),
        (auth.KERNEL, "pub(super) enum", "#[vstd::prelude::verus_verify]"),
        (auth.KERNEL, "pub(super) fn is_eligible", (work / ELIGIBLE).read_text()),
        (auth.DECISION, "pub(crate) enum Kind", "#[vstd::prelude::verus_verify]"),
        (auth.DECISION, "pub(crate) struct Signer", "#[vstd::prelude::verus_verify]"),
        (auth.DECISION, "#[derive", "#[vstd::prelude::verus_verify]"),
        (
            auth.DECISION,
            "pub(crate) fn authorize",
            "use vstd::prelude::*;\n" + (work / AUTHORIZE).read_text(),
        ),
    ):
        src = work / path
        source = src.read_text()
        if source.count(needle) != 1:
            raise ValueError(f"expected one {needle} in {path}")
        src.write_text(source.replace(needle, addition + "\n" + needle))


OBLIGATIONS = {
    "authorization::authorization::authorize",
    "authorization::kernel::is_eligible",
    "authorization::witness::matches_tuple",
    "authorization::witness::reach_accept_and_reject",
}


def verify(
    work: Path,
    driver: Path,
    obligations: set[str],
    failure: str | None,
    *,
    proofs: frozenset[str] = frozenset(),
    expected_error: str = "postcondition not satisfied",
) -> str:
    """Require actual SMT queries, not just declarations in Verus's func-details."""
    result = subprocess.run(
        [
            "verus",
            "--crate-type=lib",
            "--edition=2024",
            "--no-cheating",
            "--time-expanded",
            "--output-json",
            driver,
        ],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )
    (work / "verus.json").write_text(result.stdout)
    try:
        report = json.loads(result.stdout)
        summary = report["verification-results"]
        runs = report["times-ms"]["smt"]["smt-run-module-times"]
    except (ValueError, KeyError) as error:
        raise ValueError(f"no Verus proof results: {result.stderr}") from error
    queries = [f for module in runs for f in module["function-breakdown"]]
    # The pinned Verus release spells this field "mode:" (including colon).
    checked = {f["function"] for f in queries if f["mode:"] == "exec"}
    proved = {f["function"] for f in queries if f["mode:"] == "proof"}
    failures = [f["function"] for f in queries if not f["success"]]
    if not (
        summary["is-verifying-entire-crate"]
        and not summary["encountered-vir-error"]
        and obligations <= checked
        and proofs <= proved
    ):
        raise audit.Gap(
            f"incomplete verification: {summary} {checked} {proved}\n{result.stderr}"
        )
    if failure:
        if (
            not result.returncode
            and summary["success"]
            and not failures
            and not summary["errors"]
        ):
            raise Survived(f"{work.name} survived verification")
        if (
            result.returncode == 1
            and not summary["success"]
            and summary["errors"] == 1
            and failures == [failure]
            and result.stderr.count(f"error: {expected_error}") == 1
        ):
            return f"{failure}: {result.stderr}"
        raise audit.Gap(
            f"expected only '{expected_error}' in {failure}: {summary}\n{result.stderr}"
        )
    if result.returncode or not summary["success"] or failures or summary["errors"]:
        raise audit.Gap(f"verification failed: {summary}\n{result.stderr}")
    return f"verified: {sorted(obligations | proofs)}"


def check(work: Path, mutation: Mutation | None) -> str:
    # Run the actual examples before adding any attributes to the snapshot.
    cases = auth.rust(work, mutation)
    annotate(work)
    failure = None
    if mutation:
        failure = (
            "authorization::kernel::is_eligible"
            if mutation.path == auth.KERNEL
            else "authorization::authorization::authorize"
        )
    return verify(work, auth.DRIVER, OBLIGATIONS, failure) + "\n" + cases


def command(
    *,
    rule: str,
    target: str,
    files: list[Path],
    mutations: list[Mutation],
    describe: Callable[[Evidence], None],
    identity: Callable[[bool], dict[str, str]],
    check: Callable[[Path, Mutation | None], str],
) -> int:
    parser = argparse.ArgumentParser(
        description=f"Check {rule} on staged production Rust with Verus."
    )
    parser.add_argument("--keep", action="store_true")
    parser.add_argument(
        "--audit", action="store_true", help="regenerate and check clean proof only"
    )
    parser.add_argument(
        "--evidence",
        type=Path,
        help="also require matching Verus evidence in audit mode",
    )
    args = parser.parse_args()
    if args.evidence and not args.audit:
        parser.error("--evidence requires --audit")
    record = Evidence(
        rule=rule,
        target=target,
        tool="audit:verus" if args.audit else "verus",
    )
    start = time.monotonic()
    try:
        describe(record)
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="verus.", delete=not args.keep
        ) as directory:
            if args.keep:
                record.artifacts = directory
            if args.audit:
                if args.evidence:
                    audit.check_evidence(args.evidence, record, "verus")
                work = Path(directory) / "audit"
                stage(work, files)
                record.diagnostics.append(check(work, None))
                record.status = "proven"
            else:
                campaign(record, Path(directory), files, mutations, check, "proven")
        if record.identity != identity(args.audit):
            raise ValueError("inputs changed during verification")
    except audit.Gap as error:
        if record.status != "unsupported":
            record.status = "unresolved"
        record.diagnostics.append(str(error))
    except subprocess.CalledProcessError as error:
        record.status = "unresolved"
        record.diagnostics.append(f"{error}\n{error.stderr}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        record.status = "tool_error"
        record.diagnostics.append(repr(error))
    record.measurements["wall_seconds"] = time.monotonic() - start
    record.emit()
    return int(record.status != "proven")


if __name__ == "__main__":
    raise SystemExit(
        command(
            rule="AUTH.SIGNED",
            target="authorization",
            files=FILES,
            mutations=auth.MUTATIONS,
            describe=describe,
            identity=identity,
            check=check,
        )
    )
