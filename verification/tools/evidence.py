"""One JSON record per rule, target and tool. Run from the repository root."""

import hashlib
import json
import resource
from collections.abc import Iterable
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

from pydantic import BaseModel, ConfigDict, NonNegativeFloat, NonNegativeInt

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


# Review this contract independently of the runners' edits and witness tables.
REQUIRED_MUTATIONS = {
    "AUTH.ROLE": ("master-on-storage",),
    "AUTH.SIGNED": (
        "accept-revoked",
        "master-on-storage",
        "vdr-on-method",
        "reject-master",
    ),
    "ROT.ATOMIC": (
        "missing-final-master",
        "reuse-id",
        "partial-commit",
        "reject-rotation",
    ),
    "ROT.HISTORY": (),
}


def required_mutations(rule: str, tool: str) -> tuple[str, ...]:
    if tool == "lean" or tool.startswith("audit:"):
        return ()
    return REQUIRED_MUTATIONS[rule]


class MutationResult(TypedDict):
    id: str
    outcome: Literal["detected", "survived", "invalid", "error", "not_run"]
    diagnostic: NotRequired[str]
    clean_rerun: Status


class Evidence(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    rule: str
    target: str
    tool: str
    domain: str = ""
    bounds: dict[str, NonNegativeInt] | None = None
    versions: dict[str, str] = {}
    identity: dict[str, str] = {}
    status: Status = "not_run"
    assumptions: list[str] = []
    diagnostics: list[str] = []
    mutations: list[MutationResult] = []
    measurements: dict[str, NonNegativeFloat] = {}
    artifacts: str | None = None

    @classmethod
    def ingest(cls, data: object) -> "Evidence":
        # Defaults are for building a record, not for filling holes in a saved one.
        record = cls.model_validate(data)
        missing = cls.model_fields.keys() - record.model_fields_set
        if missing:
            raise ValueError(f"incomplete evidence: missing {sorted(missing)}")
        if record.status in ("bounded", "proven") and not (
            record.domain
            and record.assumptions
            and record.diagnostics
            and record.versions
            and record.identity
            and {"wall_seconds", "max_child_rss_kib"} <= record.measurements.keys()
        ):
            raise ValueError("incomplete successful evidence")
        return record

    def require_campaign(self) -> None:
        expected = required_mutations(self.rule, self.tool)
        if sorted(m["id"] for m in self.mutations) != sorted(expected):
            raise ValueError(f"incomplete mutation campaign: expected {expected}")
        for entry in self.mutations:
            if (
                entry["outcome"] != "detected"
                or not entry.get("diagnostic", "").strip()
                or entry["clean_rerun"] != self.status
            ):
                raise ValueError(f"invalid detection: {entry['id']}")

    def emit(self) -> None:
        self.measurements.setdefault(
            "max_child_rss_kib", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        )
        print(json.dumps(self.model_dump(), sort_keys=True, allow_nan=False))
