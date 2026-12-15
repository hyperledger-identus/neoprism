# On-demand verification evidence

Run inside `nix develop` at the repository root on x86_64-linux. In scripts
redirect stdout **inside** the shell; shell startup can print a banner.

```bash
just verify::all                       # fresh checks, campaigns and audits
just verify::mutations                 # only campaigns with mutants + audits
just verify::audit-all                 # regenerate clean audits only
just verify::report                    # read-only; --verbose for full diagnostics
just verify::report-json               # same rows, full evidence, stdout
just verify::all --only authorization-spec authorization-kani
just verify::report-json --only authorization-spec authorization-kani
python3 -B verification/tools/test_suite.py
```

Runs continue after failures. All commands above, except the test runner,
return nonzero for gaps in the selection. In particular, **expect a nonzero
full run and reports** while hax cannot extract the rotation update.
The validator-only theorem is not batch coverage or mutant detection.
Do not chain reports to the run with `&&`.

Use `just verify::hax`, `just verify::verus` or `just verify::kani` for both
targets with one tool. Use `--only` with campaign recipe names (see
`just verify::all --help`) to select any subset, including `history-spec`
and `history-aeneas`. All run commands accept `--json`. Existing standalone
recipes such as `verify::aeneas --keep` and `verify::audit` still emit
individual [Evidence](tools/evidence.py) objects; they do not populate
the suite cache.

## Reading a report

Use each row's **status** for coverage. Read its rule in
[rules.toml](rules.toml) together with scope, domain, bounds and assumptions.
`check` and `audit` are separate backend records, not two claims. Only the
examples lack audits. `audit-all` exits according to the selected audits,
not coverage: a passing audit without a current campaign cannot fill a row.

- `proven` applies only within scope. Independent Lean is not a Rust proof.
  Verus uses a manual Lean mapping; history invariants there are part of its
  rotation contract, not another Lean refinement.
- `bounded` includes selected examples and finite Kani searches. Consult
  bounds, reachability and native replay diagnostics.
- `counterexample` concerns the unmutated implementation. `unresolved`,
  `extraction_failed`, `unsupported`, `tool_error` and `not_run` do not
  establish defects. Mutations are separate: look for the expected witness,
  `detected` and a successful clean rerun. A checked mutant that passes
  is `survived`; an inapplicable edit is `invalid`; extraction, compilation
  and unexpected tool failures are `error`. A failed baseline leaves the
  dependent checks `not_run`. After a passing baseline, a bad mutant
  does not suppress later mutants or the clean rerun. The required IDs
  are [independent](tools/evidence.py) of the edits each runner stages.
- A successful row requires a zero exit, current evidence, complete applicable
  mutations and a matching successful audit where available. A failed check
  or missing audit cannot be rescued by a previous run or generated files.

The disposable cache is `target/verification/results/`. Delete that directory
to start without run evidence. `--cached` reuses only valid matching
successes and retries gaps. Reports never rerun verifiers. Freshness uses
content hashes, including uncommitted edits, not Git cleanliness. It binds
each backend's inputs and pinned Nix environment, suite settings, platform
and production compiler. Trust local commands, toolchain pins, the Nix
store and dependency caches. Checksums catch accidental damage, not forged
evidence. Regenerate in a trusted checkout for review.

## Measurements

Preinstall dependencies before timing, particularly the Aeneas Lake cache.
Run sequentially on an otherwise idle host. For a like-for-like comparison
without mutants use:

```bash
just verify::audit-all --measure --json --only \
  authorization-aeneas authorization-hax authorization-verus authorization-kani \
  rotation-aeneas rotation-hax rotation-verus rotation-kani
```

Compare `audit.measurements` across tools, not against `check.measurements`
(which include mutants and clean rechecks for campaigns). `wall_seconds`
is a clean regeneration excluding Nix startup; `incremental_wall_seconds`
is the immediate repeat with warm dependencies in the same checkout.
Both use fresh temporary outputs; no incremental proof reuse is assumed.
`max_child_rss_kib` and its incremental counterpart are the largest child
RSS on Linux, not the sum of concurrent processes. Failed extraction costs
are not proof timings. `--cached` is a separate evidence lookup, not a
benchmark.

`lines` gives physical lines including comments per authored file: production
kernel inputs, shared Lean specs, theorem/refinement or Verus contract files
(including rotation annotation insertion code), and bounded harnesses.
Do not add shared files twice. Excludes generated definitions, common
drivers, audit machinery and packaging. In particular, hax rotation proof
size concerns the validator alone.
