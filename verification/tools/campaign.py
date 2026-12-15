"""Stage fresh inputs and require a clean run on either side of the mutants."""

import shutil
import subprocess
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from evidence import Evidence, MutationResult, Status, required_mutations


class InvalidMutation(ValueError):
    """The specified edit did not produce a unique change."""


class Survived(ValueError):
    """A checked mutant passed instead of producing its required witness."""


@dataclass(frozen=True)
class Mutation:
    id: str
    path: Path
    original: str
    replacement: str
    directory: str | None = None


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
        if (
            source.count(mutation.original) != 1
            or mutation.original == mutation.replacement
        ):
            raise InvalidMutation(f"{mutation.id} does not apply uniquely")
        path.write_text(source.replace(mutation.original, mutation.replacement))


def prepare(record: Evidence, mutations: Iterable[Mutation]) -> None:
    expected = required_mutations(record.rule, record.tool)
    record.mutations = [
        MutationResult(id=name, outcome="not_run", clean_rerun="not_run")
        for name in expected
    ]
    if sorted(m.id for m in mutations) != sorted(expected):
        raise ValueError(f"incomplete mutation campaign: expected {expected}")


def attempt(
    record: Evidence,
    mutations: Iterable[Mutation],
    check: Callable[[Mutation], str],
    *,
    expected: Literal["detected", "error"] = "detected",
) -> bool:
    """Record all outcomes. The hax reproducer expects extraction errors, not kills."""
    complete = True
    entries = {entry["id"]: entry for entry in record.mutations}
    for mutation in mutations:
        entry = entries[mutation.id]
        try:
            diagnostic = check(mutation)
        except InvalidMutation as error:
            entry.update(outcome="invalid", diagnostic=str(error))
        except Survived as error:
            entry.update(outcome="survived", diagnostic=str(error))
        except subprocess.CalledProcessError as error:
            entry.update(
                outcome="error", diagnostic=f"{error}\n{error.stdout}{error.stderr}"
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            entry.update(outcome="error", diagnostic=str(error))
        else:
            entry.update(outcome=expected, diagnostic=diagnostic)
            continue
        complete = False
    return complete


def campaign(
    record: Evidence,
    out: Path,
    files: list[Path],
    mutations: list[Mutation],
    check: Callable[[Path, Mutation | None], str],
    success: Status,
) -> None:
    """Only a successful baseline permits mutation testing. Always recheck after the edits."""
    prepare(record, mutations)

    def run(name: str, mutation: Mutation | None = None) -> str:
        record.status = "tool_error"
        work = out / name
        stage(work, files, mutation)
        return check(work, mutation)

    record.diagnostics.append("baseline: " + run("baseline"))
    attempt(record, mutations, lambda m: run(m.directory or m.id, m))
    record.diagnostics.append("clean: " + run("clean"))
    for entry in record.mutations:
        entry["clean_rerun"] = success
    outcomes = {entry["outcome"] for entry in record.mutations}
    if outcomes == {"detected"}:
        record.status = success
    elif outcomes <= {"detected", "survived"}:
        record.status = "unresolved"
    else:
        record.status = "tool_error"
