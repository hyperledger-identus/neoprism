"""Insert ghost code and verification attributes into a staged V1 kernel."""

from pathlib import Path

import rotation

SPEC = Path("verification/verus/rotation.vrs")


def annotate(work: Path) -> None:
    path = work / rotation.DECISION
    source = path.read_text()

    def insert(anchor: str, *, before: str = "", after: str = "") -> None:
        nonlocal source
        if source.count(anchor) != 1:
            raise ValueError(f"expected one {anchor} in {path}")
        source = source.replace(anchor, before + anchor + after)

    for item in ("struct Record", "struct State", "enum Action", "enum Conflict"):
        insert(f"pub(crate) {item}", before="#[vstd::prelude::verus_verify]\n")

    # Name each return value without substituting its type or function body.
    insert("now: T) -> ", after="(result: ")
    insert("limit: usize) -> ", after="(result: ")
    insert("\n) -> ", after="(result: ")
    insert(
        "now: T) -> (result: Result<(), Conflict>",
        after=""")
    ensures
        result.is_ok() == change(old(keys)@, action, now).is_some() &&
        final(keys)@ == change(old(keys)@, action, now).unwrap_or(old(keys)@),""",
    )
    insert(
        "limit: usize) -> (result: Result<(), Conflict>",
        after=""")
    ensures
        result.is_ok() == valid(keys@, limit),""",
    )
    insert(
        "while j < keys.len()",
        after="""
        invariant
            retained <= j <= keys.len(),
            retained == self::retained(keys@, j as nat),
            live_master == has_master(keys@, j as nat),
        decreases keys.len() - j,""",
    )

    # Keep the entry snapshot in scope on early returns inside the action loop.
    insert("pub(crate) fn update", before="#[verifier::loop_isolation(false)]\n")
    insert(
        "(result: Result<State<K, T, H>, Conflict>",
        after=""")
    ensures
        observe(snapshot(candidate), result) == step(snapshot(candidate), actions@, now, next, limit),""",
    )
    insert("candidate.head = next;", before="let ghost before = candidate.keys@;\n    ")
    insert(
        "while i < actions.len()",
        after="""
        invariant
            i <= actions.len(),
            candidate.head == next,
            prefix(before, actions@, now, i as nat) == Some(candidate.keys@),
        decreases actions.len() - i,""",
    )
    insert(
        "decreases actions.len() - i, {",
        after="""
        proof {
            failed_prefix(before, actions@, now, i as nat + 1nat, actions@.len());
        }""",
    )
    insert(
        "fn apply<",
        before="use vstd::prelude::*;\nverus! {\n" + (work / SPEC).read_text() + "\n",
    )
    path.write_text(source + "\n}\n")
