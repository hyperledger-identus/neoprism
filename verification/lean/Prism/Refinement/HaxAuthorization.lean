import Prism.Spec.Authorization
import authorization

namespace Prism.Refinement
open authorization core_models.ops.function rust_primitives.hax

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

def decodeSigner {K : Type} : core_models.option.Option (authorization.Signer K) → Option (Signer K)
  | .None => none
  | .Some s => some ⟨s.key, decodePurpose s.usage, s.revoked⟩

def decodeOperation {M : Type} :
    core_models.option.Option (Tuple2 authorization.Kind M) → Option (Kind × M)
  | .None => none
  | .Some ⟨kind, m⟩ => some (decodeKind kind, m)

def accepted : core_models.result.Result Tuple0 authorization.Denial → Bool
  | .Ok _ => true
  | .Err _ => false

private theorem pure_eq_ok {α : Type} (x y : α) : (pure x : RustM α) = .ok y ↔ x = y := by
  change some (Except.ok (ε := Error) x) = some (.ok y) ↔ x = y
  simp

/-- Instantiate hax's associated output type with Bool. The callback must
    implement the selected predicate on every triple. RustM.ok excludes
    panic and divergence; rejection is an inner Result.Err. -/
theorem authorize_refines {K M S F : Type}
    (call : @FnOnce F (Tuple3 K M S) ⟨Bool⟩)
    (f : F) (verify : K → M → S → Bool)
    (h : ∀ k m s, @FnOnce.call_once F (Tuple3 K M S) ⟨Bool⟩ call f ⟨k, m, s⟩ = pure (verify k m s))
    (signer : core_models.option.Option (authorization.Signer K))
    (operation : core_models.option.Option (Tuple2 authorization.Kind M)) (signature : S) :
    ∃ result, @authorization.authorize K M S F ⟨Bool⟩ call signer operation signature f = .ok result ∧
      accepted result = authorized verify (decodeSigner signer) (decodeOperation operation) signature := by
  rcases signer with ⟨u, r, k⟩ | _
  · rcases operation with ⟨kind, m⟩ | _
    · cases r <;> cases u <;> cases kind
      all_goals
        cases hv : verify k m signature <;>
          simp [authorization.authorize, kernel.is_eligible, h, hv, pure_eq_ok, authorized,
                decodeSigner, decodeOperation, decodePurpose, decodeKind, classify, eligible, accepted]
    · cases r <;> simp [authorization.authorize, pure_eq_ok, authorized, decodeOperation, decodeSigner, accepted]
  · simp [authorization.authorize, pure_eq_ok, authorized, decodeSigner, accepted]

#print axioms authorize_refines

end Prism.Refinement
