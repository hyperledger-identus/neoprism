import Audit
import Prism.Refinement.Authorization

namespace Audit.Authorization
open Aeneas.Std Prism Prism.Refinement authorization

def refines : Prop :=
  ∀ {K M S F : Type} (call : core.ops.function.FnOnce F (K × M × S) Bool)
    (f : F) (verify : K → M → S → Bool)
    (_ : ∀ k m s, call.call_once f (k, m, s) = .ok (verify k m s))
    (signer : Option (authorization.Signer K)) (operation : Option (authorization.Kind × M))
    (signature : S),
    ∃ result, authorization.authorize call signer operation signature f = .ok result ∧
      accepted result = authorized verify (signer.map decodeSigner)
        (operation.map fun p => (decodeKind p.1, p.2)) signature

run_cmd do
  Audit.checkDefinition `authorization.authorization.authorize `Authorization
  -- The generated monadic authorize already uses choice; eligibility does not.
  Audit.checkTheorem `Prism.Refinement.authorize_refines ``refines
    #[``propext, ``Classical.choice, ``Quot.sound]

end Audit.Authorization
