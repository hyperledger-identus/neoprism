import NeoPrism.Generated.Fixture

open fixture

-- Check the interface without specifying the behavior of either function.
example : Option Actor → Aeneas.Std.Result Bool := eligible
example : State → Action → Option Actor →
    Aeneas.Std.Result (Aeneas.Std.core.result.Result State Error) := transition

-- An opaque Rust function can translate to a well-typed Lean axiom.
run_cmd do
  for fn in [``fixture.eligible, ``fixture.transition] do
    let some (.defnInfo _) := (← Lean.getEnv).find? fn
      | throwError "{fn} is not a definition"
    let axioms ← Lean.collectAxioms fn
    unless axioms.all (#[``propext, ``Classical.choice, ``Quot.sound].contains ·) do
      throwError "{fn} has unexpected axioms among: {axioms}"
