import Audit
import Prism.Refinement.Eligibility

namespace Audit.Eligibility
open Prism Prism.Refinement eligibility

def refines : Prop := ∀ (u : key_usage.KeyUsage) (k : kernel.OperationClass),
  kernel.is_eligible u k = .ok (eligible (decodeUsage u) (decodeClass k))

run_cmd do
  Audit.checkDefinition `eligibility.kernel.is_eligible `Eligibility
  Audit.checkTheorem `Prism.Refinement.eligible_refines ``refines #[``propext, ``Quot.sound]

end Audit.Eligibility
