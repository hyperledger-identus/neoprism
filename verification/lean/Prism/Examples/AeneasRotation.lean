import Rotation

namespace Prism.Examples.AeneasRotation
open Aeneas.Std rotation rotation.rotation.Action

/-- Executable probes of generated code, not assumptions or proof dependencies.
    Same inputs and observable decisions as verification/rotation_tests.rs. -/
private def probe (label : String) (actions : Slice (rotation.Action Nat))
    (extraSlot : Bool := false) : Result String := do
  let slots : List (Option (rotation.Record Nat Nat)) :=
    [some ⟨11, true, 1, none⟩, none, some ⟨12, false, 2, none⟩] ++ if extraSlot then [none] else []
  let keys := alloc.vec.Vec.from slots (by cases extraSlot <;> simp [slots] <;> scalar_tac)
  let result ← rotation.update (BuiltinCopy _) (BuiltinCopy _) (BuiltinCopy _)
    ⟨7, keys⟩ actions 3 8 50#usize
  let outcome := match result with
    | .Ok _ => "Ok(())"
    | .Err .NoMaster => "Err(NoMaster)"
    | .Err (.Duplicate i) => s!"Err(Duplicate({i.val}))"
    | .Err (.Missing i) => s!"Err(Missing({i.val}))"
    | .Err _ => "unexpected conflict"
  .ok s!"{label}: {outcome}"

#eval probe "non_master_replacement" (.from [Remove 0#usize, Add 1#usize 13 false] (by scalar_tac))
#eval probe "reserved_id" (.from [Remove 0#usize, Add 0#usize 13 true] (by scalar_tac))
#eval probe "late_failure" (.from [Remove 0#usize, Add 1#usize 13 true, Remove 3#usize] (by scalar_tac)) true
#eval probe "replace_last_master" (.from [Remove 0#usize, Add 1#usize 13 true] (by scalar_tac))

end Prism.Examples.AeneasRotation
