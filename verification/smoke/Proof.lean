import Smoke

/-- Toggling computes exclusive or; repeating the same toggle restores the input. -/
theorem toggle_spec (value enabled : Bool) :
    ∃ next : Bool, smoke.toggle value enabled = .ok next ∧
      next = (value != enabled) ∧ smoke.toggle next enabled = .ok value := by
  refine ⟨value != enabled, ?_, rfl, ?_⟩ <;> cases value <;> cases enabled <;> rfl

#print axioms toggle_spec
