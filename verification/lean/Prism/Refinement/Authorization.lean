import Prism.Spec.Authorization
import Authorization

namespace Prism.Refinement
open Aeneas.Std authorization

def decodePurpose : key_usage.KeyUsage → Usage
  | .MasterKey => .master
  | .IssuingKey => .issuing
  | .KeyAgreementKey => .keyAgreement
  | .AuthenticationKey => .authentication
  | .RevocationKey => .revocation
  | .CapabilityInvocationKey => .capabilityInvocation
  | .CapabilityDelegationKey => .capabilityDelegation
  | .VdrKey => .vdr

def decodeKind : authorization.Kind → Kind
  | .CreateDid => .createDid
  | .UpdateDid => .updateDid
  | .DeactivateDid => .deactivateDid
  | .ProtocolVersionUpdate => .versionUpdate
  | .CreateStorage => .createStorage
  | .UpdateStorage => .updateStorage
  | .DeactivateStorage => .deactivateStorage

def decodeSigner {K : Type} (k : authorization.Signer K) : Signer K :=
  ⟨k.key, decodePurpose k.usage, k.revoked⟩

def accepted : core.result.Result Unit authorization.Denial → Bool
  | .Ok _ => true
  | .Err _ => false

/-- The callback is total and implements the given predicate on every triple.
    Only the inner Rust Result is projected; modeled failure and divergence
    are not rejections. -/
theorem authorize_refines {K M S F : Type}
    (call : core.ops.function.FnOnce F (K × M × S) Bool)
    (f : F) (verify : K → M → S → Bool)
    (h : ∀ k m s, call.call_once f (k, m, s) = .ok (verify k m s))
    (signer : Option (authorization.Signer K))
    (operation : Option (authorization.Kind × M)) (signature : S) :
    ∃ result, authorization.authorize call signer operation signature f = .ok result ∧
      accepted result = authorized verify (signer.map decodeSigner)
        (operation.map fun p => (decodeKind p.1, p.2)) signature := by
  rcases signer with _ | ⟨u, r, k⟩
  · simp [authorization.authorize, authorized, accepted]
  rcases operation with _ | ⟨kind, m⟩
  · cases r <;> simp [authorization.authorize, authorized, accepted]
  cases r <;> cases u <;> cases kind
  all_goals
    cases hv : verify k m signature <;>
      simp [authorization.authorize, kernel.is_eligible, h, hv, authorized, decodeSigner,
            decodePurpose, decodeKind, classify, eligible, accepted]

#print axioms authorize_refines

end Prism.Refinement
