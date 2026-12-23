import Prism.Spec.Rotation

namespace Prism.Rotation

structure Batch where
  actions : List Action
  now : Nat
  next : Nat

/-- Decisions in caller order and the last installed state. Rejected batches
    are not terminal: step supplies the unchanged state to the suffix. -/
def history (p : Profile) (limit : Nat) (s : State) : List Batch → List Bool × State
  | [] => ([], s)
  | b :: bs =>
    let (accepted, after) := step p s b.actions b.now b.next limit
    let (trace, final) := history p limit after bs
    (accepted :: trace, final)

/-- Required at the start, not during the actions of a batch. -/
def Safe (p : Profile) (limit : Nat) (s : State) : Prop :=
  (s.keys.map Record.id).Nodup ∧
  (∃ r ∈ s.keys, r.revoked = none ∧ r.usage = .master) ∧
  (match p with
   | .method => (s.keys.filter (·.revoked.isNone)).length
   | .retained => s.keys.length) ≤ limit

/-- Every old ID remains reserved by the same key, with unchanged usage and
    creation time. Only a live record may change, and only to become revoked. -/
def Reserved (before after : List Record) : Prop :=
  ∀ r ∈ before, r ∈ after ∨
    (r.revoked = none ∧ ∃ t, { r with revoked := some t } ∈ after)

end Prism.Rotation
