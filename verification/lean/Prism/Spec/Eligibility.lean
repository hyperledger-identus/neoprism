namespace Prism

/-- Parsed key purposes in the method plus the VDR profile. -/
inductive Usage where
  | master | issuing | keyAgreement | authentication | revocation
  | capabilityInvocation | capabilityDelegation | vdr
  deriving DecidableEq

/-- The four method operations and the three storage operations, after classification. -/
inductive OperationClass where
  | nonStorage | storage

/-- AUTH.ROLE: a necessary condition, not a signature check. -/
def eligible (usage : Usage) (kind : OperationClass) : Bool :=
  decide (usage = match kind with
    | .nonStorage => .master
    | .storage => .vdr)

end Prism
