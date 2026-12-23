"""Integrity gate for the ROT.ATOMIC bounded Kani checks."""

from pathlib import Path

import rotation
from audit import Gap
from eligibility import ROOT
from evidence import fingerprint


def check_claim(driver: Path) -> None:
    # Native reports name properties but do not export their terms. Review
    # the correspondence, domain, runner flags and expected obligations before
    # repinning. Recheck production itself, rather than pinning an old version.
    claim = fingerprint(
        [
            driver,
            rotation.DRIVER,
            *rotation.SPECS,
            ROOT / "tools/kani.py",
            ROOT / "tools/rotation_kani.py",
            ROOT / "tools/rotation.py",
        ]
    )
    if claim != "c9872f33ec172c1346fd4396a255bf7e9a487d134aa62f055bc96edce809af2e":
        raise Gap("unreviewed ROT.ATOMIC harness or spec; review bindings and domain")
