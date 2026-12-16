import Prism.Refinement.History

namespace Prism.Examples.AeneasHistory
open Aeneas.Std rotation rotation.rotation.Action Prism.Refinement.Rotation

/-- Replay the retained example through the generated kernel and check the
    outgoing and incoming master records as well as decisions and head. -/
private def probe : Result String := do
  let initial : rotation.State Nat Nat Nat :=
    ⟨7, .from [some ⟨11, true, 1, none⟩, none, none] (by scalar_tac)⟩
  let calls : List (Call Nat Nat Nat) := [
    ⟨.from [Remove 0#usize, Add 1#usize 13 true, Remove 2#usize] (by scalar_tac), 2, 8⟩,
    ⟨.from [Remove 0#usize, Add 1#usize 13 true] (by scalar_tac), 3, 9⟩,
    ⟨.from [Add 0#usize 14 true] (by scalar_tac), 4, 10⟩,
    ⟨.from [Remove 1#usize, Add 2#usize 15 true] (by scalar_tac), 5, 11⟩
  ]
  let (trace, final) ← runKernel (BuiltinCopy _) (BuiltinCopy _) (BuiltinCopy _) 2#usize initial calls
  match trace, final.head, final.keys.val with
  | [false, true, false, false], 9, [some ⟨11, true, 1, some 3⟩, some ⟨13, true, 3, none⟩, none] =>
    .ok "kernel_reject_then_rotate: retained F T F F"
  | _, _, _ => .ok "unexpected trace or state"

#eval probe

end Prism.Examples.AeneasHistory
