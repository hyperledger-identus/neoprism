import Lean.Elab.Command
import Lean.Util.CollectAxioms

open Lean Elab.Command

namespace Checks

def checkAxioms (decl : Name) : CommandElabM (Array Name) := do
  let axioms ← collectAxioms decl
  unless axioms.all (#[``propext, ``Classical.choice, ``Quot.sound].contains ·) do
    throwError "{decl} has unexpected axioms among: {axioms}"
  return axioms

-- An opaque Rust function can translate to a well-typed Lean axiom.
def checkDefinition (fn : Name) : CommandElabM Unit := do
  let some (.defnInfo _) := (← getEnv).find? fn
    | throwError "{fn} is not a definition"
  discard <| checkAxioms fn

end Checks
