namespace NeoPrism.Lock

inductive State where
  | locked
  | unlocked
  deriving DecidableEq

inductive Action where
  | lock
  | unlock

inductive Actor where
  | missing
  | denied
  | authorized

inductive Outcome where
  | unauthorized
  | invalidTransition
  | changed (state : State)

def target : Action → State
  | .lock => .locked
  | .unlock => .unlocked

/-- Only an authorized actor may request a change, and it must be a real change. -/
def transition (state : State) (action : Action) : Actor → Outcome
  | .missing | .denied => .unauthorized
  | .authorized =>
    if state = target action then .invalidTransition else .changed (target action)

end NeoPrism.Lock
