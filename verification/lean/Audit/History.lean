import Audit
import Prism.Theorems.History

namespace Audit.History
open Prism.Rotation

def single : Prop :=
  ∀ (p : Profile) (limit : Nat) (s : State) (b : Batch) (_ : Safe p limit s),
    let result := step p s b.actions b.now b.next limit
    Safe p limit result.2 ∧ Reserved s.keys result.2.keys ∧
      (if result.1 then result.2.head = b.next else result.2 = s)

def many : Prop :=
  ∀ (p : Profile) (limit : Nat) (s : State) (bs : List Batch) (_ : Safe p limit s),
    let result := history p limit s bs
    result.1.length = bs.length ∧ Safe p limit result.2 ∧ Reserved s.keys result.2.keys

def noReuse : Prop :=
  ∀ (p : Profile) (limit : Nat) (s : State) (bs : List Batch)
    (_ : Safe p limit s) (r : Record) (_ : r ∈ s.keys)
    (prior rest : List Action) (key now next : Nat) (usage : Prism.Usage),
    let after := (history p limit s bs).2
    step p after (prior ++ .add r.id key usage :: rest) now next limit = (false, after)

run_cmd do
  Audit.checkDefinition `Prism.Rotation.history `Prism.Spec.History
  unless (← Lean.findModuleOf? `Prism.Rotation.step) == some `Prism.Spec.Rotation do
    throwError "expected independent Prism.Rotation.step"
  Audit.requireDependencies `Prism.Rotation.history #[`Prism.Rotation.step]
  Audit.requireDependencies `Prism.Rotation.history_preserves #[`Prism.Rotation.step_preserves]
  let approved := #[``propext, ``Classical.choice, ``Quot.sound]
  Audit.checkTheorem `Prism.Rotation.step_preserves ``single approved
  Audit.checkTheorem `Prism.Rotation.history_preserves ``many approved
  Audit.checkTheorem `Prism.Rotation.reserved_add_rejected ``noReuse approved

end Audit.History
