import Lean

namespace Audit
open Lean

/-- Lean's axiom summary does not flag opaque declarations with bodies. -/
private partial def checkTransparent (name : Name) (reviewed : Array (Name × Name)) (seen : NameSet := {}) :
    Elab.Command.CommandElabM NameSet := do
  if seen.contains name then return seen
  let info ← getConstInfo name
  if let .opaqueInfo _ := info then
    -- Backend primitives must be approved by both declaration and defining
    -- module. Still inspect their dependencies and collect transitive axioms.
    let some origin ← findModuleOf? name | throwError "opaque dependency {name}"
    unless reviewed.contains (name, origin) do throwError "opaque dependency {name}"
  let mut seen := seen.insert name
  for dep in info.getUsedConstantsAsSet do
    seen ← checkTransparent dep reviewed seen
  return seen

/-- Check a required link even through compiler-generated recursors. -/
def requireDependencies (name : Name) (required : Array Name) (reviewed : Array (Name × Name) := #[]) :
    Elab.Command.CommandElabM Unit := do
  let deps ← checkTransparent name reviewed
  for dep in required do
    unless deps.contains dep do throwError "{name}: missing dependency {dep}"

def checkDefinition (name origin : Name) : Elab.Command.CommandElabM Unit := do
  let .defnInfo _ ← getConstInfo name
    | throwError "{name}: expected a transparent definition"
  unless (← findModuleOf? name) == some origin do
    throwError "{name}: expected definition from module {origin}"
  IO.println (toJson name.toString).compress

def checkTheorem (name expected : Name) (approved : Array Name := #[])
    (reviewed : Array (Name × Name) := #[]) : Elab.Command.CommandElabM Unit := do
  let info ← getConstInfo name
  let .thmInfo _ := info
    | throwError "{name}: expected a theorem"
  let .defnInfo claim ← getConstInfo expected
    | throwError "{expected}: expected a proposition definition"
  -- Compare elaborated expressions without unfolding away the functions under test.
  unless info.type == claim.value do
    throwError "{name}: theorem type mismatch; expected {claim.value}, got {info.type}"
  let axioms ← collectAxioms name
  for ax in axioms do
    if ax == ``sorryAx || !approved.contains ax then
      throwError "{name}: unapproved axiom {ax}"
  discard <| checkTransparent name reviewed
  IO.println (toJson (name.toString, axioms.map Name.toString)).compress

end Audit
