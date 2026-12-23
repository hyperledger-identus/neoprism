import Checks.Policy
import Checks.Refinement

open NeoPrism NeoPrism.Refinement

-- Pin the full contract: neither a missing theorem nor a weaker statement suffices.
example : ∀ (state : fixture.State) (action : fixture.Action) (actor : Option fixture.Actor),
    fixture.transition state action actor =
      .ok (encode (Lock.transition (stateOf state) (actionOf action) (actorOf actor))) :=
  transition_refines

-- Inspect the proof and its dependencies, not source text. This also rejects
-- sorryAx (including admit) and any fixture-specific axiom.
run_cmd do
  let claim := ``NeoPrism.Refinement.transition_refines
  let axioms ← Checks.checkAxioms claim
  Lean.logInfo m!"{claim} depends on axioms: {axioms}"
