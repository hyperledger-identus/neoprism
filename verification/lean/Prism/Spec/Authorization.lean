import Prism.Spec.Eligibility

namespace Prism

/-- The four method operations plus the VDR profile. -/
inductive Kind where
  | createDid | updateDid | deactivateDid | versionUpdate
  | createStorage | updateStorage | deactivateStorage

def classify : Kind → OperationClass
  | .createDid | .updateDid | .deactivateDid | .versionUpdate => .nonStorage
  | .createStorage | .updateStorage | .deactivateStorage => .storage

/-- Lookup result for signed_with in candidate (initial publication) or pre-state keys. -/
structure Signer (K : Type) where
  key : K
  usage : Usage
  revoked : Bool

/-- AUTH.SIGNED. The message domain and the verifier are parameters;
    neither a codec nor a cryptographic algorithm is specified here. -/
def authorized {K M S : Type} (verify : K → M → S → Bool)
    (signer : Option (Signer K)) (operation : Option (Kind × M)) (signature : S) : Bool :=
  match signer, operation with
  | some k, some (kind, message) =>
    !k.revoked && eligible k.usage (classify kind) && verify k.key message signature
  | _, _ => false

end Prism
