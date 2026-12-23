import Prism.Spec.Eligibility

namespace Prism

theorem eligible_positive :
    eligible .master .nonStorage = true ∧ eligible .vdr .storage = true := by
  constructor <;> rfl

theorem eligible_negative (usage : Usage) :
    (usage ≠ .master → eligible usage .nonStorage = false) ∧
    (usage ≠ .vdr → eligible usage .storage = false) := by
  constructor <;> intro h <;> exact decide_eq_false h

#print axioms eligible_positive
#print axioms eligible_negative

end Prism
