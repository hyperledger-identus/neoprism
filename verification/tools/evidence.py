"""One JSON record per rule, target and tool. Run from the repository root."""

import hashlib
import json
import resource
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

Status = Literal[
    "proven",
    "bounded",
    "counterexample",
    "unresolved",
    "extraction_failed",
    "unsupported",
    "tool_error",
    "not_run",
]


def fingerprint(paths: Iterable[Path]) -> str:
    """Bind file names as well as contents; include uncommitted changes."""
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path).encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


@dataclass(kw_only=True)
class Evidence:
    rule: str
    target: str
    tool: str
    domain: str = ""
    bounds: dict[str, int] | None = None
    versions: dict[str, str] = field(default_factory=dict)
    identity: dict[str, str] = field(default_factory=dict)
    status: Status = "not_run"
    assumptions: list[str] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    mutations: list[dict[str, str]] = field(default_factory=list)
    measurements: dict[str, float] = field(default_factory=dict)
    artifacts: str | None = None

    def emit(self) -> None:
        self.measurements.setdefault(
            "max_child_rss_kib", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        )
        print(json.dumps(asdict(self), sort_keys=True))
