"""Check AUTH.SIGNED with the standalone Kani driver.

From the repository root inside nix develop:
    mkdir -p target/verification
    just verify::authorization-kani --keep > target/verification/kani.json
    just verify::audit-kani --evidence target/verification/kani.json

The campaign replays each counterexample automatically. For manual replay
use the retained mutation directory and expect exactly one test failure:
    work=$(jq -r .artifacts target/verification/kani.json)/accept-revoked
    nix develop --ignore-environment --keep HOME ./verification/kani --command \\
        bash -c 'cd "$1" && kani-driver playback -Z concrete-playback verification/kani/replay.rs -- kani_concrete_playback_signed_decision_' _ "$work"

The audit checks fresh native obligations and a pinned correspondence, not
translation fidelity or the authenticity of historical mutation logs.
"""

import argparse
import json
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import authorization
import eligibility
from audit import Gap, catalogue
from campaign import Mutation, Survived, campaign, stage
from eligibility import ROOT, run
from evidence import Evidence, add_evidence_argument, fingerprint

KANI = ROOT / "kani"
DRIVER = KANI / "authorization.rs"
FILES = [*authorization.FILES, DRIVER]
COVERS = {
    "valid master",
    "valid vdr",
    "missing key",
    "revoked key",
    "missing operation",
    "invalid signature",
    "master on storage",
    "vdr on method",
    "other purpose",
}
ASSERTION = "AUTH.SIGNED decision mismatch"


def identity(audit: bool = False) -> dict[str, str]:
    groups = {
        "source": fingerprint(authorization.SOURCE),
        "spec": fingerprint([eligibility.RULES, eligibility.SPEC, authorization.SPEC]),
        "harness": fingerprint(
            [
                *authorization.HARNESS,
                authorization.DRIVER,
                authorization.TESTS,
                DRIVER,
                KANI / "flake.nix",
                KANI / "flake.lock",
                ROOT / "tools/audit.py",
                ROOT / "tools/kani.py",
            ]
        ),
    }
    if audit:
        groups["audit"] = fingerprint([ROOT / "tools/audit_kani.py"])
    return groups


class Counterexample(ValueError):
    """A decision failure reproduced by native Rust playback."""


def replay(work: Path, driver: Path, harness: str, assertion: str, log: str) -> str:
    # Kani deduplicates identical traces. A cover may own the only copy of
    # the failing input. Never credit it without the same native panic.
    blocks = log.split("```")[1::2]
    failures = [b for b in blocks if f'Check for `assertion`: ""{assertion}""' in b]
    candidates = failures or [b for b in blocks if "Check for `cover`:" in b]
    for test in candidates:
        result = playback(work, driver, harness, test)
        if result.returncode == 0 and not failures:
            continue
        source = driver.with_name("replay.rs")
        if (
            result.returncode == 1
            and f"test kani_concrete_playback_{harness}_" in result.stdout
            and f"panicked at {source}:" in result.stdout
            and f"\n{assertion}\n" in result.stdout
            and "test result: FAILED. 0 passed; 1 failed;" in result.stdout
        ):
            return test + result.stdout
        raise ValueError(f"unexpected playback: {result.stdout}{result.stderr}")
    raise ValueError(f"{harness}: counterexample not reproduced: {assertion}")


def playback(
    work: Path, driver: Path, harness: str, test: str
) -> subprocess.CompletedProcess[str]:
    source = driver.with_name("replay.rs")
    (work / source).write_text((work / driver).read_text() + test)
    return subprocess.run(
        [
            "kani-driver",
            "playback",
            "-Z",
            "concrete-playback",
            source,
            "--",
            f"kani_concrete_playback_{harness}_",
        ],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )


@dataclass(frozen=True, kw_only=True)
class Search:
    harness: str
    unwind: int
    assertion: str
    covers: frozenset[str] = frozenset()
    unreachable: frozenset[tuple[str, str]] = frozenset()


def verify(work: Path, driver: Path, search: Search, *, mutant: bool = False) -> str:
    """Require exactly one decision assertion, every witness and all default safety checks."""
    harness, assertion = search.harness, search.assertion
    command = [
        "kani-driver",
        "--harness",
        harness,
        "--exact",
        "--unwind",
        str(search.unwind),
        "--solver",
        "cadical",
        "-Z",
        "unstable-options",
        "--export-json",
        "results.json",
        "-Z",
        "concrete-playback",
        "--concrete-playback",
        "print",
    ]
    result = subprocess.run(
        [*command, driver], cwd=work, capture_output=True, text=True, check=False
    )
    log = result.stdout + result.stderr
    (work / "kani.log").write_text(log)
    if result.returncode not in (0, 1) or not (work / "results.json").exists():
        raise ValueError(f"unexpected Kani exit {result.returncode}: {log}")

    report = json.loads((work / "results.json").read_text())
    (metadata,) = report["harness_metadata"]
    (outcome,) = report["verification_results"]["results"]
    checks = outcome["checks"]
    witnesses = [c["description"] for c in checks if c["category"] == "cover"]
    decisions = [
        c
        for c in checks
        if c["function"] == harness
        and c["category"] == "assertion"
        and c["description"] == f'"{assertion}"'
    ]
    status = "Failure" if result.returncode else "Success"
    if (
        metadata["pretty_name"] != harness
        or metadata["source"]["file"] != str(driver)
        or metadata["attributes"] != {"kind": "Proof", "should_panic": False}
        or outcome["harness_id"] != harness
        or outcome["status"] != status
        or sorted(witnesses) != sorted(search.covers)
        or len(decisions) != 1
    ):
        raise ValueError(f"unexpected obligations for {harness}: {log}")
    unreachable_checks = []
    for check in checks:
        # Some library assertions are statically unreachable for concrete types.
        # Only permit explicitly reviewed sites, never a decision or cover.
        site = (check["function"], check["description"])
        if (
            check["category"] == "assertion"
            and check["status"] == "Unreachable"
            and check != decisions[0]
            and site in search.unreachable
        ):
            unreachable_checks.append(site)
            continue
        expected = "Satisfied" if check["category"] == "cover" else "Success"
        if check["status"] != (status if check == decisions[0] else expected):
            raise ValueError(f"unexpected Kani property: {check}")
    if result.returncode:
        diagnostic = replay(work, driver, harness, assertion, log)
        if not mutant:
            raise Counterexample(diagnostic)
        return diagnostic
    if mutant:
        raise Survived(f"{work.name} survived")
    summary = result.stdout.split("SUMMARY:")[-1].split("Concrete playback unit test")[
        0
    ]
    return (
        f"{harness}: {len(checks)} checks; covers: {witnesses}\n"
        f"Unreachable library assertions: {unreachable_checks}\n{summary.strip()}"
    )


def check(record: Evidence, out: Path, evidence: Path | None) -> None:
    audit = record.tool == "audit:kani"
    record.identity = identity(audit)
    rule = catalogue(record)
    if rule["spec"] != "Prism.authorized":
        raise Gap("expected AUTH.SIGNED to name Prism.authorized")
    record.domain = (
        "Exhaustive finite AUTH.SIGNED decision domain: optional live/revoked signer, "
        "optional operation, Boolean key, message and signature, all total predicates "
        "on those triples. Bounded only; no arbitrary types or histories."
    )
    record.bounds = {
        "unwind": 1,
        "usages": 8,
        "kinds": 7,
        "key_values": 2,
        "message_values": 2,
        "signature_values": 2,
        "predicates": 256,
        "input_bits": 19,
    }
    record.assumptions = [
        *rule["assumptions"],
        "Rust compiler, Kani translation and models, CBMC and CaDiCaL.",
        "Manual transcription of Prism.authorized and Prism.eligible; no harness assumes or stubs.",
        "Loop-free decision; default safety, unwinding and assertion reachability checks enabled.",
    ]
    record.versions = {
        "rustc": run("rustc", "--version"),
        "kani": run("kani-driver", "--version"),
        "cbmc": run("cbmc", "--version"),
    }

    search = Search(
        harness="signed_decision",
        unwind=record.bounds["unwind"],
        assertion=ASSERTION,
        covers=frozenset(COVERS),
    )

    def decision(work: Path, mutation: Mutation | None) -> str:
        return verify(work, DRIVER, search, mutant=mutation is not None)

    if audit:
        from audit_kani import check_claim, check_evidence

        check_claim(DRIVER)
        if evidence:
            check_evidence(evidence, record)
        work = out / "baseline"
        stage(work, FILES)
        record.diagnostics.append(decision(work, None))
        record.status = "bounded"
    else:
        campaign(record, out, FILES, authorization.MUTATIONS, decision, "bounded")
    if identity(audit) != record.identity:
        raise ValueError("inputs changed during verification")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--audit", action="store_true")
    add_evidence_argument(parser)
    args = parser.parse_args()
    if args.evidence and not args.audit:
        parser.error("--evidence is for audit-kani")
    record = Evidence(
        rule="AUTH.SIGNED",
        target="authorization",
        tool="audit:kani" if args.audit else "kani",
    )
    start = time.monotonic()
    try:
        Path("target/verification").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir="target/verification", prefix="kani.", delete=not args.keep
        ) as directory:
            if args.keep:
                record.artifacts = directory
            check(record, Path(directory), args.evidence)
    except Counterexample as error:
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
