import Audit
import Prism.Refinement.Rotation

namespace Audit.Rotation
open Aeneas.Std rotation Prism.Rotation Prism.Refinement.Rotation

def unique : Prop :=
  ∀ {K T H : Type} (e : Names K T H) (xs : List (Slot K T)) (i : Nat),
    ((records e i xs).map Record.id).Nodup

def refines : Prop :=
  ∀ {K T H : Type} (e : Names K T H) (ck : core.marker.Copy K)
    (ct : core.marker.Copy T) (ch : core.marker.Copy H) (candidate : rotation.State K T H)
    (before : State) (actions : Slice (rotation.Action K)) (now : T) (next : H) (limit : Usize)
    (_ : before.head = e.hash candidate.head)
    (_ : (records e 0 candidate.keys.val).Perm before.keys)
    (_ : ∀ a ∈ actions.val, slot a < candidate.keys.val.length),
    ∃ result, rotation.update ck ct ch candidate actions now next limit = .ok result ∧
      core.result.Result.casesOn (motive := fun _ => Prop) result
        (fun after => ∃ keys,
          step .retained before (actions.val.map (action e)) (e.time now) (e.hash next)
            limit.val = (true, ⟨e.hash next, keys⟩) ∧
          after.head = next ∧ (records e 0 after.keys.val).Perm keys ∧
          after.keys.val.length = candidate.keys.val.length ∧
          ∀ j, (∀ a ∈ actions.val, slot a ≠ j) → after.keys.val[j]? = candidate.keys.val[j]?)
        (fun _ => step .retained before (actions.val.map (action e)) (e.time now) (e.hash next)
          limit.val = (false, before))

/-- Pinned Lean runtime primitives and four scalar wrappers, not any
    protocol declarations. Identify hygienic names by their direct user. -/
private def primitives : Lean.Elab.Command.CommandElabM (Array (Lean.Name × Lean.Name)) := do
  let mut allowed := #[(`String.Internal.append, `Init.Data.String.Bootstrap),
    (`System.Platform.getNumBits, `Init.Prelude), (`Lean.opaqueId, `Init.Core)]
  for scalar in [`Aeneas.Std.Usize.max, `Aeneas.Std.Usize.numBits, `Aeneas.Std.U32.numBits,
      `Aeneas.Std.UScalar.max_def] do
    let info ← Lean.getConstInfo scalar
    for dep in info.getUsedConstantsAsSet do
      if dep.eraseMacroScopes == `Aeneas.Std.wrapped then
        allowed := allowed.push (dep, `Aeneas.Std.Scalar.Core)
  return allowed

run_cmd do
  Audit.checkDefinition `rotation.rotation.update `Rotation
  unless (← Lean.findModuleOf? `Prism.Rotation.step) == some `Prism.Spec.Rotation do
    throwError "expected independent Prism.Rotation.step"
  Audit.checkTheorem `Prism.Refinement.Rotation.uniqueIds ``unique #[``propext, ``Quot.sound]
  Audit.checkTheorem `Prism.Refinement.Rotation.update_refines ``refines
    #[``propext, ``Classical.choice, ``Quot.sound] (← primitives)

end Audit.Rotation
