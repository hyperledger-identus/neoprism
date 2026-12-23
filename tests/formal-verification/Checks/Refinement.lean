import NeoPrism.Lock
import NeoPrism.Generated.Fixture

namespace NeoPrism.Refinement

def stateOf : fixture.State → Lock.State
  | .Locked => .locked
  | .Unlocked => .unlocked

def actionOf : fixture.Action → Lock.Action
  | .Lock => .lock
  | .Unlock => .unlock

def actorOf : Option fixture.Actor → Lock.Actor
  | none => .missing
  | some ⟨false⟩ => .denied
  | some ⟨true⟩ => .authorized

def encode : Lock.Outcome → Aeneas.Std.core.result.Result fixture.State fixture.Error
  | .unauthorized => .Err .Unauthorized
  | .invalidTransition => .Err .InvalidTransition
  | .changed .locked => .Ok .Locked
  | .changed .unlocked => .Ok .Unlocked

/-- Even application errors are successful computations with an exact Rust result. -/
theorem transition_refines (state : fixture.State) (action : fixture.Action) (actor : Option fixture.Actor) :
    fixture.transition state action actor =
      .ok (encode (Lock.transition (stateOf state) (actionOf action) (actorOf actor))) := by
  rcases actor with _ | ⟨_ | _⟩ <;> cases state <;> cases action <;>
    simp [fixture.transition, fixture.eligible, Lock.transition, Lock.target, stateOf, actionOf, actorOf, encode]

end NeoPrism.Refinement
