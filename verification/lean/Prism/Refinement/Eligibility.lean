import Prism.Spec.Eligibility
import Eligibility

namespace Prism.Refinement
open eligibility

def decodeUsage : key_usage.KeyUsage → Usage
  | .MasterKey => .master
  | .IssuingKey => .issuing
  | .KeyAgreementKey => .keyAgreement
  | .AuthenticationKey => .authentication
  | .RevocationKey => .revocation
  | .CapabilityInvocationKey => .capabilityInvocation
  | .CapabilityDelegationKey => .capabilityDelegation
  | .VdrKey => .vdr

def decodeClass : kernel.OperationClass → OperationClass
  | .Storage => .storage
  | .NonStorage => .nonStorage

/-- AUTH.ROLE: returning ok rules out both failure and divergence in the Aeneas model. -/
theorem eligible_refines (u : key_usage.KeyUsage) (k : kernel.OperationClass) :
    kernel.is_eligible u k = .ok (eligible (decodeUsage u) (decodeClass k)) := by
  cases u <;> cases k <;> rfl

#print axioms eligible_refines

end Prism.Refinement
