import Aeneas

open Aeneas.Std

-- A panic must propagate without running the continuation.
example (next : Bool → Result Bool) :
    (Result.fail .panic >>= next) = Result.fail .panic := by
  simp
