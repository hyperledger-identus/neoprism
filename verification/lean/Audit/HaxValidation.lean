import Audit
import Prism.Refinement.HaxValidation

namespace Audit.HaxValidation
open Prism Prism.HaxValidation rotation.rotation

def refines : Prop :=
  ∀ {K T : Type} [core_models.marker.Copy.AssociatedTypes K] [core_models.marker.Copy K]
    [core_models.marker.Copy.AssociatedTypes T] [core_models.marker.Copy T]
    (key : K → Nat × Nat) (time : T → Nat) (keys : RustSlice (Slot K T)) (limit : usize),
    ∃ result, validate K T keys limit = .ok result ∧
      accepted result = Rotation.valid .retained limit.toNat (keys.val.toList.filterMap (decode key time))

run_cmd do
  Audit.checkDefinition `rotation.rotation.validate `rotation
  unless (← Lean.findModuleOf? `Prism.Rotation.valid) == some `Prism.Spec.Rotation do
    throwError "expected independent Prism.Rotation.valid"
  -- Same reviewed Lean runtime primitive as the Aeneas rotation audit.
  -- Omega's indexed access pulls in panic-message formatting.
  Audit.checkTheorem `Prism.HaxValidation.validate_refines ``refines
    #[``propext, ``Classical.choice, ``Quot.sound] #[(`String.Internal.append, `Init.Data.String.Bootstrap)]

end Audit.HaxValidation
