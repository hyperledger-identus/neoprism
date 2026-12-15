import Prism.Spec.Rotation
import rotation

namespace Prism.HaxValidation
open rotation.rotation rust_primitives.hax

variable {K T : Type}

abbrev Slot (K T : Type) := core_models.option.Option (Record K T)

/-- For final validation only, the only distinction among usages is master vs other. -/
def decode (key : K → Nat × Nat) (time : T → Nat) : Slot K T → Option Rotation.Record
  | .None => none
  | .Some r =>
    let revoked := match r.revoked with
      | .None => none
      | .Some t => some (time t)
    some ⟨(key r.key).1, (key r.key).2, if r.master then .master else .issuing, time r.added, revoked⟩

def accepted : core_models.result.Result Tuple0 Conflict → Bool
  | .Ok _ => true
  | .Err _ => false

private theorem readSlot {α : Type} (x : RustSlice α) (i : usize) (h : i.toNat < x.val.size) :
    x[i]_? = pure x.val[i.toNat] := by
  simp [getElemResult, h]
  rfl

private theorem inc (i : usize) (h : i.toNat + 1 < USize64.size) :
    (i +? (1 : usize)) = pure (USize64.ofNat (i.toNat+1)) := by
  simp +instances [rust_primitives.ops.arith.Add.add, BitVec.uaddOverflow]
  change i.toNat + 1 < 18446744073709551616 at h
  omega

private theorem scan {α : Type} (n : Nat) (summary : Nat → α)
    (cond : α → Bool) (body : α → RustM α)
    (test : ∀ i, i ≤ n → cond (summary i) = decide (i < n))
    (step : ∀ i, i < n → body (summary i) = pure (summary (i+1)))
    (i : Nat) (hi : i ≤ n) :
    Lean.Loop.MonoLoopCombinator.while_loop .mk cond (summary i) body = pure (summary n) := by
  unfold Lean.Loop.MonoLoopCombinator.while_loop Lean.Loop.MonoLoopCombinator.forIn
  rw [Lean.Loop.MonoLoopCombinator.forIn.loop.eq_1]
  unfold Lean.Loop.loopCombinator
  by_cases h : i < n
  · simp [test i hi, h, step i h]
    exact scan n summary cond body test step (i+1) h
  · have : i = n := by omega
    simp [this, test n (Nat.le_refl n)]
termination_by n - i

variable [core_models.marker.Copy.AssociatedTypes K] [core_models.marker.Copy K]
  [core_models.marker.Copy.AssociatedTypes T] [core_models.marker.Copy T]

theorem validate_refines (key : K → Nat × Nat) (time : T → Nat) (keys : RustSlice (Slot K T)) (limit : usize) :
    ∃ result, validate K T keys limit = .ok result ∧
      accepted result = Rotation.valid .retained limit.toNat (keys.val.toList.filterMap (decode key time)) := by
  unfold validate rust_primitives.hax.while_loop
  dsimp
  let records (i : Nat) := (keys.val.toList.take i).filterMap (decode key time)
  let live (rs : List Rotation.Record) := (rs.filter (·.revoked.isNone)).any (·.usage == .master)
  let summary (i : Nat) : Tuple3 usize Bool usize :=
    ⟨.ofNat i, live (records i), .ofNat (records i).length⟩
  have count (i : Nat) : (records i).length ≤ i :=
    Nat.le_trans (List.length_filterMap_le _ _) (by simp; omega)
  have bound := keys.size_lt_usizeSize
  have start : (⟨0, false, 0⟩ : Tuple3 usize Bool usize) = summary 0 := by simp [summary, records, live]
  rw [start, scan keys.val.size summary (fun b => decide (b._0.toNat < keys.val.size)) _ ?test ?step 0 (Nat.zero_le _)]
  case test =>
    intro i hi
    simp only [summary, USize64.toNat_ofNat_of_lt' (Nat.lt_of_le_of_lt hi bound)]
  case step =>
    intro i hi
    have hj : (.ofNat i : usize).toNat = i := USize64.toNat_ofNat_of_lt' (by omega)
    have hr : (.ofNat (records i).length : usize).toNat = (records i).length :=
      USize64.toNat_ofNat_of_lt' (by have := count i; omega)
    have hget := readSlot keys (.ofNat i) (by omega)
    dsimp only [summary]
    have more : records (i+1) = records i ++ [keys.val[i]].filterMap (decode key time) := by
      unfold records
      rw [List.take_succ_eq_append_getElem (by simpa), List.filterMap_append]
      simp
      rfl
    have next := inc (.ofNat i) (by omega)
    have bump := inc (.ofNat (records i).length) (by have := count i; omega)
    simp only [hget, hj, hr, next, bump, pure_bind, more]
    cases keys.val[i] with
    | None => simp [decode]
    | Some r =>
      rcases r with ⟨k, m, a, r⟩
      have yes : core_models.option.Impl.is_none T .None = pure true := rfl
      have no (x : T) : core_models.option.Impl.is_none T (.Some x) = pure false := rfl
      have other : (Usage.issuing == Usage.master) = false := rfl
      cases m <;> cases r <;> simp [decode, live, yes, no, other]
  have fit := USize64.toNat_ofNat_of_lt' (Nat.lt_of_le_of_lt (count keys.val.size) bound)
  simp only [summary, pure_bind, rust_primitives.cmp.gt, gt_iff_lt, USize64.lt_iff_toNat_lt, fit]
  have allKeys : records keys.val.size = keys.val.toList.filterMap (decode key time) := by
    unfold records
    rw [List.take_of_length_le (by simp)]
  rw [← allKeys]
  simp only [Rotation.valid]
  generalize records keys.val.size = rs
  unfold live
  cases (rs.filter (·.revoked.isNone)).any (·.usage == .master) <;>
    by_cases h : limit.toNat < rs.length
  all_goals
    simp [h, ← Nat.not_lt]
    exact ⟨_, rfl, rfl⟩

#print axioms validate_refines

end Prism.HaxValidation
