import Audit
import Prism.Theorems.Eligibility

namespace Audit.Eligibility
open Prism

def positive : Prop :=
  eligible .master .nonStorage = true ∧ eligible .vdr .storage = true

def negative : Prop := ∀ usage : Usage,
  (usage ≠ .master → eligible usage .nonStorage = false) ∧
  (usage ≠ .vdr → eligible usage .storage = false)

run_cmd do
  Audit.checkDefinition `Prism.eligible `Prism.Spec.Eligibility
  Audit.checkTheorem `Prism.eligible_positive ``positive
  Audit.checkTheorem `Prism.eligible_negative ``negative

end Audit.Eligibility
