"""Stage fresh inputs and require a clean run on either side of the mutants."""

import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from evidence import Evidence, Status


@dataclass(frozen=True)
class Mutation:
    id: str
    path: Path
    original: str
    replacement: str


def stage(work: Path, files: Iterable[Path], mutation: Mutation | None = None) -> None:
    work.mkdir()
    for path in files:
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"not a repository-relative path: {path}")
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, work / path)
    if mutation:
        path = work / mutation.path
        source = path.read_text()
        if source.count(mutation.original) != 1:
            raise ValueError(f"{mutation.id} does not apply uniquely")
        path.write_text(source.replace(mutation.original, mutation.replacement))


def campaign(
    record: Evidence,
    out: Path,
    files: list[Path],
    mutations: Iterable[Mutation],
    check: Callable[[Path, Mutation | None], str],
    success: Status,
) -> None:
    """check returns diagnostics; must raise unless clean or the expected failure."""
    for name, mutation in [
        ("baseline", None),
        *((m.id, m) for m in mutations),
        ("clean", None),
    ]:
        work = out / name
        record.status = "tool_error"
        if mutation:
            entry = {"id": name, "outcome": "error", "clean_rerun": "not_run"}
            record.mutations.append(entry)
        stage(work, files, mutation)
        diagnostic = check(work, mutation)
        if mutation:
            entry.update(outcome="detected", diagnostic=diagnostic)
        else:
            record.diagnostics.append(f"{name}: {diagnostic}")
    for entry in record.mutations:
        entry["clean_rerun"] = success
    record.status = success
