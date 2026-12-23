import Prism.Spec.Authorization

namespace Prism.Rotation

/-- Mathematical names for IDs, key material, times and hashes. No size or wire encoding assumptions. -/
structure Record where
  id : Nat
  key : Nat
  usage : Usage
  added : Nat
  revoked : Option Nat
  deriving DecidableEq

/-- An association list with unique IDs represents the retained finite map.
    Map enumeration order is not observable in the protocol. -/
structure State where
  head : Nat
  keys : List Record
  deriving DecidableEq

inductive Action where
  | add (id key : Nat) (usage : Usage)
  | remove (id : Nat)

/-- ROT.ORDER and ROT.ID. Only removal distinguishes a revoked ID from a live one. -/
def applyAction (now : Nat) (keys : List Record) : Action → Option (List Record)
  | .add id key usage =>
    if keys.any (·.id == id) then none
    else some (⟨id, key, usage, now, none⟩ :: keys)
  | .remove id =>
    if keys.any (fun k => k.id == id && k.revoked.isNone) then
      some (keys.map fun k => if k.id == id then { k with revoked := some now } else k)
    else none

/-- ROT.LIMIT: keep method semantics distinct from V1 compatibility. -/
inductive Profile where
  | method
  | retained

/-- ROT.FINAL and ROT.LIMIT are postconditions, not loop invariants. -/
def valid (profile : Profile) (limit : Nat) (keys : List Record) : Bool :=
  let live := keys.filter (·.revoked.isNone)
  let counted := match profile with
    | .method => live
    | .retained => keys
  live.any (·.usage == .master) && decide (counted.length ≤ limit)

/-- ROT.ATOMIC. Contextual transition after input checks. Even an empty decoded
    list has defined behavior here; see published for the method input rule. -/
def step (profile : Profile) (before : State) (actions : List Action)
    (now next limit : Nat) : Bool × State :=
  match actions.foldlM (applyAction now) before.keys with
  | some keys => if valid profile limit keys then (true, ⟨next, keys⟩) else (false, before)
  | none => (false, before)

structure Update where
  did : Nat
  previous : Nat
  actions : List Action

/-- ROT.INPUT for a well-formed typed inner update. Lookup precedes any candidate
    effects. The caller supplies next (hash of this message), time and verifier.
    This wrapper is not part of the Rust key-only extraction target. -/
def published (profile : Profile) (verify : Nat → Update → Nat → Bool)
    (did : Nat) (before : State) (signer : Nat) (op : Update)
    (signature now next : Nat) : Bool × State :=
  let selected := (before.keys.find? (·.id == signer)).map fun k =>
    Signer.mk k.key k.usage k.revoked.isSome
  if authorized verify selected (some (.updateDid, op)) signature &&
      op.did == did && op.previous == before.head && !op.actions.isEmpty then
    step profile before op.actions now next 50
  else (false, before)

end Prism.Rotation
