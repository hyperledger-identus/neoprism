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
    if claim != "bf4aadbb529a5d2885f1b88d53be3d5649aaaf95451202e01e972f8dd70b5372":
        raise Gap("unreviewed ROT.ATOMIC harness or spec; review bindings and domain")
