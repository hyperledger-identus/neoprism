import Audit
import Prism.Theorems.Authorization

namespace Audit.Authorization
open Prism

def exactly : Prop :=
  ∀ {K M S : Type} (verify : K → M → S → Bool) (signer : Option (Signer K))
    (operation : Option (Kind × M)) (signature : S),
    authorized verify signer operation signature = true ↔
      ∃ key kind message, signer = some key ∧ operation = some (kind, message) ∧
        key.revoked = false ∧ eligible key.usage (classify kind) = true ∧
        verify key.key message signature = true

run_cmd do
  Audit.checkDefinition `Prism.authorized `Prism.Spec.Authorization
  Audit.checkTheorem `Prism.authorized_iff ``exactly #[``propext, ``Quot.sound]

end Audit.Authorization
