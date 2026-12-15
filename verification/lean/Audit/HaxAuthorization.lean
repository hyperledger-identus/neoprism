import Audit
import Prism.Refinement.HaxAuthorization

namespace Audit.Authorization
open Prism Prism.Refinement authorization core_models.ops.function rust_primitives.hax

def refines : Prop :=
  ∀ {K M S F : Type} (call : @FnOnce F (Tuple3 K M S) ⟨Bool⟩)
    (f : F) (verify : K → M → S → Bool)
    (_ : ∀ k m s, @FnOnce.call_once F (Tuple3 K M S) ⟨Bool⟩ call f ⟨k, m, s⟩ = pure (verify k m s))
    (signer : core_models.option.Option (authorization.Signer K))
    (operation : core_models.option.Option (Tuple2 authorization.Kind M)) (signature : S),
    ∃ result, @authorization.authorize K M S F ⟨Bool⟩ call signer operation signature f = .ok result ∧
      accepted result = authorized verify (decodeSigner signer) (decodeOperation operation) signature

run_cmd do
  Audit.checkDefinition `authorization.authorization.authorize `authorization
  Audit.checkTheorem `Prism.Refinement.authorize_refines ``refines #[``propext, ``Quot.sound]

end Audit.Authorization
