import Prism.Refinement.Rotation
import Prism.Theorems.History

namespace Prism.Refinement.Rotation
open Prism.Rotation Aeneas.Std rotation

structure Call (K T H : Type) where
  actions : Slice (rotation.Action K)
  now : T
  next : H

variable {K T H : Type}

def batch (e : Names K T H) (c : Call K T H) : Batch :=
  ⟨c.actions.val.map (action e), e.time c.now, e.hash c.next⟩

/-- Harness for repeated generated calls. Only the installation convention
    and sequencing are supplied here; neither is extracted from the resolver. -/
def runKernel (ck : core.marker.Copy K) (ct : core.marker.Copy T) (ch : core.marker.Copy H)
    (limit : Usize) (s : rotation.State K T H) :
    List (Call K T H) → Result (List Bool × rotation.State K T H)
  | [] => .ok ([], s)
  | c :: cs => do
    let result ← rotation.update ck ct ch s c.actions c.now c.next limit
    let installed : Bool × rotation.State K T H := match result with
      | .Ok after => (true, after)
      | .Err _ => (false, s)
    let (trace, final) ← runKernel ck ct ch limit installed.2 cs
    .ok (installed.1 :: trace, final)

/-- One fixed, injectively named slot universe per history, not a fixed
    cutoff. Include vacancies for future IDs and unsuccessful attempts. -/
theorem history_refines (e : Names K T H) (ck : core.marker.Copy K)
    (ct : core.marker.Copy T) (ch : core.marker.Copy H) (limit : Usize)
    (initial : rotation.State K T H) (s : State) (calls : List (Call K T H))
    (head : s.head = e.hash initial.head)
    (keys : (records e 0 initial.keys.val).Perm s.keys)
    (bounds : ∀ c ∈ calls, ∀ a ∈ c.actions.val, slot a < initial.keys.val.length)
    (safe : Safe .retained limit.val s) :
    ∃ decisions final after,
      runKernel ck ct ch limit initial calls = .ok (decisions, final) ∧
      history .retained limit.val s (calls.map (batch e)) = (decisions, after) ∧
      after.head = e.hash final.head ∧ (records e 0 final.keys.val).Perm after.keys ∧
      Safe .retained limit.val after ∧ Reserved s.keys after.keys := by
  induction calls generalizing initial s with
  | nil => exact ⟨[], initial, s, rfl, rfl, head, keys, safe, fun _ h => .inl h⟩
  | cons c cs ih =>
    obtain ⟨result, done, effect⟩ := update_refines e ck ct ch initial s c.actions
      c.now c.next limit head keys (bounds _ (by simp))
    have tail := fun x hx => bounds x (List.mem_cons_of_mem c hx)
    have preserved := history_preserves .retained limit.val s ((c :: cs).map (batch e)) safe
    simp only [List.map_cons, history, batch] at preserved ⊢
    cases result with
    | Err err =>
      obtain ⟨trace, final, after, run, model, h, perm, _⟩ := ih initial s head keys tail safe
      refine ⟨false :: trace, final, after, ?_, ?_, h, perm, ?_⟩
      · simp [runKernel, done, run]
      · simp [effect, model]
      · simp only [effect, model] at preserved
        exact preserved.2
    | Ok next =>
      obtain ⟨ks, accepted, installed, perm, size, _⟩ := effect
      have valid := (step_preserves .retained limit.val s (batch e c) safe).1
      simp only [batch, accepted] at valid
      obtain ⟨trace, final, after, run, model, h, matchKeys, _⟩ :=
        ih next ⟨e.hash c.next, ks⟩ (by simp [installed]) perm (by rw [size]; exact tail) valid
      refine ⟨true :: trace, final, after, ?_, ?_, h, matchKeys, ?_⟩
      · simp [runKernel, done, run]
      · simp [accepted, model]
      · simp only [accepted, model] at preserved
        exact preserved.2

#print axioms history_refines

end Prism.Refinement.Rotation
