import Audit.RotationRefinement
import Prism.Refinement.History

namespace Audit.History
open Prism.Rotation Prism.Refinement.Rotation Aeneas.Std rotation

def lifted : Prop :=
  ∀ {K T H : Type} (e : Names K T H) (ck : core.marker.Copy K)
    (ct : core.marker.Copy T) (ch : core.marker.Copy H) (limit : Usize)
    (initial : rotation.State K T H) (s : State) (calls : List (Call K T H))
    (_ : s.head = e.hash initial.head)
    (_ : (records e 0 initial.keys.val).Perm s.keys)
    (_ : ∀ c ∈ calls, ∀ a ∈ c.actions.val, slot a < initial.keys.val.length)
    (_ : Safe .retained limit.val s),
    ∃ decisions final after,
      runKernel ck ct ch limit initial calls = .ok (decisions, final) ∧
      history .retained limit.val s (calls.map (batch e)) = (decisions, after) ∧
      after.head = e.hash final.head ∧ (records e 0 final.keys.val).Perm after.keys ∧
      Safe .retained limit.val after ∧ Reserved s.keys after.keys

run_cmd do
  Audit.checkDefinition `Prism.Refinement.Rotation.runKernel `Prism.Refinement.History
  let reviewed ← Audit.Rotation.primitives
  Audit.requireDependencies `Prism.Refinement.Rotation.runKernel #[`rotation.rotation.update] reviewed
  Audit.requireDependencies `Prism.Refinement.Rotation.history_refines
    #[`Prism.Refinement.Rotation.update_refines, `Prism.Rotation.history_preserves] reviewed
  Audit.checkTheorem `Prism.Refinement.Rotation.history_refines ``lifted
    #[``propext, ``Classical.choice, ``Quot.sound] reviewed

end Audit.History
