"""Check ROT.ATOMIC on staged production Rust with Verus."""

from pathlib import Path

import audit
import rotation
import verus
from annotate_rotation import SPEC, annotate
from campaign import Mutation
from evidence import Evidence, fingerprint

FILES = [*rotation.FILES, SPEC]
ANNOTATIONS = Path("verification/tools/annotate_rotation.py")
REVIEW_INPUTS = [SPEC, ANNOTATIONS, rotation.DRIVER, *rotation.SPECS]
REVIEWED = "cecfa39ec1b7dc54bdbde32cb610f6ea11c47e6b88e8780bd54c713f3f751da1"
AUDIT = [*verus.AUDIT, Path("verification/tools/rotation_verus.py")]
HARNESS = [
    *rotation.HARNESS,
    rotation.DRIVER,
    rotation.TESTS,
    ANNOTATIONS,
    SPEC,
    verus.ROOT / "flake.nix",
    verus.ROOT / "flake.lock",
    *AUDIT,
]
MODULE = "rotation::rotation::"
EXEC = {MODULE + name for name in ("apply", "update", "validate")}
PROOFS = frozenset(
    MODULE + name
    for name in (
        "failed_prefix",
        "prefix_preserves",
        "history_preserves",
        "replacement",
        "count_write",
    )
)


def identity(auditing: bool = False) -> dict[str, str]:
    groups = {
        "source": fingerprint(rotation.SOURCE),
        "spec": fingerprint([rotation.RULES, *rotation.SPECS]),
        "harness": fingerprint(HARNESS),
    }
    if auditing:
        groups["audit"] = fingerprint(AUDIT)
    return groups


def describe(record: Evidence) -> None:
    record.identity = identity(record.tool == "audit:verus")
    rule = audit.catalogue(record)
    if rule["spec"] != "Prism.Rotation.step":
        raise audit.Gap("expected ROT.ATOMIC to map to Prism.Rotation.step")
    if fingerprint(REVIEW_INPUTS) != REVIEWED:
        raise audit.Gap("unreviewed Verus contracts, Lean specs or module linkage")
    record.domain = rule["domain"] + (
        " Verus: all kernel inputs, retained limit only. Exact decision and "
        "head + slot sequence under Ok/install, Err/keep; not error variants. "
        "Live master to fresh master succeeds iff one retained entry fits. "
        "From initially valid slots, arbitrary finite histories of the contract preserve "
        "a live master, retained limit and existing associations (allowing revocation)."
    )
    record.assumptions = [
        *rule["assumptions"],
        "Rust compiler, Verus, vstd models (Vec, slice, get_mut, Option, Result and ?) and Z3.",
        "External operations and drops terminate normally. No local external bodies or admissions.",
        "History uses a stable slot assignment across batches; reindexing and initialization unproved.",
        "Manual mapping to Prism.Rotation.step .retained; no machine-checked correspondence to Lean.",
    ]
    record.versions = verus.versions()
    record.diagnostics.append(
        "ROT.LIMIT disagreement: 50 live keys, replace the sole master: "
        "method accepts (50 active); V1 rejects (51 retained)."
    )


def check(work: Path, mutation: Mutation | None) -> str:
    cases = rotation.rust(work, mutation)
    annotate(work)
    failure = None
    error = "postcondition not satisfied"
    if mutation:
        match mutation.id:
            case "missing-final-master":
                failure = MODULE + "validate"
                error = "invariant not satisfied at end of loop body"
            case "reuse-id":
                failure = MODULE + "apply"
            case "partial-commit" | "reject-rotation":
                failure = MODULE + "update"
            case _:
                raise ValueError(f"unknown mutation {mutation.id}")
    log = verus.verify(
        work, rotation.DRIVER, EXEC, failure, proofs=PROOFS, expected_error=error
    )
    if failure == MODULE + "validate" and "live_master == has_master(" not in log:
        raise audit.Gap(f"expected the live-master invariant: {log}")
    return log + "\n" + cases


if __name__ == "__main__":
    raise SystemExit(
        verus.command(
            rule=rotation.RULE,
            target="rotation",
            files=FILES,
            mutations=rotation.MUTATIONS,
            describe=describe,
            identity=identity,
            check=check,
        )
    )
