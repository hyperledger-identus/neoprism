"""Integrity policy for finite authorization checks; not another production proof."""

import json
from pathlib import Path

import authorization
import eligibility
from audit import Gap
from evidence import Evidence, fingerprint


def check_claim(driver: Path) -> None:
    # Kani exports labels, not the proposition. Keep the reviewed decoding, oracle
    # and production imports tied to these independent Lean definitions. Review
    # the correspondence again (including assumptions) before changing this pin.
    claim = fingerprint(
        [driver, authorization.DRIVER, eligibility.SPEC, authorization.SPEC]
    )
    if claim != "67db818a5d08b95ef3d1e666077e06d4a3be3e6c0759e8062bb911b4be690dbc":
        raise Gap("unreviewed AUTH.SIGNED harness or spec; review bindings and domain")


def check_evidence(path: Path, record: Evidence) -> None:
    saved = Evidence.ingest(json.loads(path.read_bytes()))
    if saved.status != "bounded" or saved.tool != "kani":
        raise Gap(f"{path}: expected bounded Kani evidence")
    saved.require_campaign()
    expected = {k: v for k, v in record.identity.items() if k != "audit"}
    if saved.identity != expected:
        raise Gap(f"{path}: stale Kani identity; regenerate evidence")
    for field in ("rule", "target", "versions", "domain", "bounds", "assumptions"):
        if getattr(saved, field) != getattr(record, field):
            raise Gap(f"{path}: mismatched {field}; regenerate evidence")
