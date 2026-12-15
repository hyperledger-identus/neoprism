import Prism.Spec.Rotation
import Rotation

namespace Prism.Refinement.Rotation
open Prism.Rotation Aeneas.Std rotation

/-- One injective naming of slots throughout this batch. The payload includes
    the full key (hence the non-master usage); times and heads are abstract names. -/
structure Names (K T H : Type) where
  id : Nat → Nat
  unique : Function.Injective id
  key : K → Nat
  other : K → Usage
  nonMaster : ∀ k, other k ≠ .master
  time : T → Nat
  hash : H → Nat

variable {K T H : Type} (e : Names K T H)
abbrev Slot (K T : Type) := Option (rotation.Record K T)

def usage (k : K) (master : Bool) : Usage := if master then .master else e.other k

def entry (i : Nat) (r : rotation.Record K T) : Record :=
  ⟨e.id i, e.key r.key, usage e r.key r.master, e.time r.added, r.revoked.map e.time⟩

def records : Nat → List (Slot K T) → List Record
  | _, [] => []
  | i, none :: xs => records (i+1) xs
  | i, some r :: xs => entry e i r :: records (i+1) xs

def slot : rotation.Action K → Nat
  | .Add i _ _ | .Remove i => i.val

def action : rotation.Action K → Action
  | .Add i k m => .add (e.id i.val) (e.key k) (usage e k m)
  | .Remove i => .remove (e.id i.val)

/-- Earlier slots cannot alias later records, even if the latter are revoked. -/
private theorem earlier (xs : List (Slot K T)) {i j : Nat} (h : i < j) :
    ∀ r ∈ records e j xs, r.id ≠ e.id i := by
  induction xs generalizing j with
  | nil => simp [records]
  | cons x xs ih =>
    have tail := ih (j := j+1) (Nat.lt_succ_of_lt h)
    cases x with
    | none => exact tail
    | some r =>
      simp only [records, List.mem_cons]
      rintro r' (rfl | mem)
      · exact fun eq => (Nat.ne_of_gt h) (e.unique eq)
      · exact tail _ mem

theorem uniqueIds (xs : List (Slot K T)) (i : Nat) :
    ((records e i xs).map Record.id).Nodup := by
  induction xs generalizing i with
  | nil => simp [records]
  | cons x xs ih =>
    cases x with
    | none => exact ih _
    | some r =>
      simp only [records, List.map_cons, List.nodup_cons, List.mem_map]
      exact ⟨fun ⟨r', mem, eq⟩ => earlier e xs (Nat.lt_succ_self i) r' mem eq, ih _⟩

/-- Focus one in-range slot. The same disjoint remainder works before
    and after any write, regardless of the association-list enumeration. -/
private theorem focus (xs : List (Slot K T)) (i base : Nat) (h : i < xs.length) :
    ∃ rest : List Record,
      (∀ r ∈ rest, r.id ≠ e.id (base+i)) ∧
      (records e base xs).Perm ((xs[i].map (entry e (base+i))).toList ++ rest) ∧
      ∀ r, (records e base (xs.set i (some r))).Perm (entry e (base+i) r :: rest) := by
  induction xs generalizing i base with
  | nil => simp at h
  | cons x xs ih =>
    cases i with
    | zero =>
      refine ⟨records e (base+1) xs, earlier e xs (Nat.lt_succ_self base), ?_, ?_⟩
      · cases x <;> simp [records]
      · intro r; simp [records]
    | succ i =>
      obtain ⟨rest, fresh, old, put⟩ := ih i (base+1) (by simpa using h)
      rw [show base + (i+1) = base+1+i by omega]
      cases x with
      | none => exact ⟨rest, fresh, old, put⟩
      | some r =>
        refine ⟨entry e base r :: rest, ?_, ?_, ?_⟩
        · simp only [List.mem_cons]
          rintro r' (rfl | mem)
          · exact fun eq => (show base ≠ base + 1 + i by omega) (e.unique eq)
          · exact fresh _ mem
        · exact (old.cons _).trans List.perm_middle.symm
        · exact fun r' => ((put r').cons _).trans (.swap ..)

private theorem inc (i : Usize) (h : i.val < Usize.max) :
    ∃ j : Usize, i + 1#usize = Result.ok j ∧ j.val = i.val + 1 := by
  change ∃ j : Usize, UScalar.add i 1#usize = Result.ok j ∧ _
  have hb : i.val + 1 < 2 ^ System.Platform.numBits := by scalar_tac
  simp [UScalar.add, UScalar.tryMk, UScalar.tryMkOpt, hb]

private theorem write {α : Type} (v : List α) (i : Nat) (x : α) :
    v.set_opt i (some x) = v.set i x := by
  induction v generalizing i with
  | nil => simp [List.set_opt]
  | cons a xs ih => cases i <;> simp [List.set_opt, ih]

variable (ck : core.marker.Copy K) (ct : core.marker.Copy T)

private theorem apply_refines (s : Slice (Slot K T)) (a : rotation.Action K)
    (now : T) (ks : List Record) (hp : (records e 0 s.val).Perm ks)
    (h : slot a < s.val.length) :
    ∃ result s', rotation.apply ck ct s a now = .ok (result, s') ∧
      match result with
      | .Err _ => applyAction (e.time now) ks (action e a) = none
      | .Ok _ => ∃ ks', applyAction (e.time now) ks (action e a) = some ks' ∧
          (records e 0 s'.val).Perm ks' ∧
          s'.val.length = s.val.length ∧
          ∀ j, slot a ≠ j → s'.val[j]? = s.val[j]? := by
  obtain ⟨rest, fresh, old, put⟩ := focus e s.val (slot a) 0 h
  simp only [Nat.zero_add] at fresh old put
  have perm := hp.symm.trans old
  have absent : rest.any (·.id == e.id (slot a)) = false := by
    simpa [List.any_eq_false] using fresh
  have notLive : rest.any (fun k => k.id == e.id (slot a) && k.revoked.isNone) = false := by
    simp only [List.any_eq_false, Bool.and_eq_true, beq_iff_eq]
    exact fun k hk pair => fresh _ hk pair.1
  have unchanged : (rest.map fun k =>
      if k.id == e.id (slot a) then { k with revoked := some (e.time now) } else k) = rest := by
    conv => rhs; rw [← List.map_id rest]
    exact List.map_congr_left fun r hr => by simp [fresh r hr]
  have get := List.getElem?_eq_getElem h
  generalize s.val[slot a] = x at perm get
  cases a <;> simp only [slot] at *
  all_goals
    simp only [rotation.apply, core.slice.Slice.get_mut,
      core.slice.index.Usize.get_mut, Slice.getElem?_Usize_eq, get, bind_ok, action, applyAction]
  · rename_i i k m
    cases x with
    | none =>
      refine ⟨_, _, rfl, entry e i.val ⟨k, m, now, none⟩ :: ks, ?_, ?_, ?_, ?_⟩
      · rw [perm.any_eq]; simp [absent, entry]
      · simp only [Slice.set_opt_val_eq, write]
        exact (put _).trans (perm.symm.cons _)
      · simp [write]
      · intro j hj; simp [write, List.getElem?_set_ne hj]
    | some r =>
      refine ⟨_, _, rfl, ?_⟩
      rw [perm.any_eq]; simp [entry]
  · rename_i i
    cases x with
    | none =>
      refine ⟨_, _, rfl, ?_⟩
      rw [perm.any_eq]; simp [notLive]
    | some r =>
      rcases r with ⟨k, master, added, _ | rev⟩
      · refine ⟨_, _, rfl, ks.map (fun k => if k.id == e.id i.val then
            { k with revoked := some (e.time now) } else k), ?_, ?_, ?_, ?_⟩
        · rw [perm.any_eq]; simp [entry]
        · simp only [Slice.set_opt_val_eq, write]
          apply (put _).trans
          have hm := perm.map (fun k =>
            if k.id == e.id i.val then
              { k with revoked := some (e.time now) } else k)
          simp only [Option.map_some, Option.toList_some, List.singleton_append,
            List.map_cons] at hm
          erw [unchanged] at hm
          simpa [entry] using hm.symm
        · simp [write]
        · intro j hj; simp [write, List.getElem?_set_ne hj]
      · refine ⟨_, _, rfl, ?_⟩
        rw [perm.any_eq]; simp [entry, notLive]

private theorem read_cons {α : Type} (s : Slice α) (i : Usize) (x : α) (xs : List α)
    (h : s.val.drop i.val = x :: xs) :
    i < s.len ∧ i.val < Usize.max ∧ s.index_usize i = .ok x ∧
    s.val.drop (i.val + 1) = xs := by
  have get : s.val[i.val]? = some x := by rw [← List.head?_drop, h]; rfl
  have hi := (List.getElem?_eq_some_iff.mp get).choose
  refine ⟨(UScalar.lt_equiv ..).mpr (by simpa using hi),
    lt_of_lt_of_le hi s.length_ineq, ?_, ?_⟩
  · simp [Slice.index_usize, get]
  · rw [← List.drop_drop, h]; rfl

private theorem at_end {α : Type} (s : Slice α) (i : Usize) (h : s.val.drop i.val = []) :
    ¬ i < s.len := by
  have hl := congrArg List.length h
  simp only [List.length_drop, List.length_nil] at hl
  simp only [UScalar.lt_equiv, Slice.len_val, Slice.length]; omega

private theorem continue_loop {α β : Type} (body : α → Result (ControlFlow α β))
    {x y : α} (h : body x = .ok (.cont y)) : loop body x = loop body y := by
  rw [loop.eq_1, h, bind_ok]

private theorem finish_loop {α β : Type} (body : α → Result (ControlFlow α β))
    {x : α} {y : β} (h : body x = .ok (.done y)) : loop body x = .ok y := by
  rw [loop.eq_1, h, bind_ok]

private def live (ks : List Record) : Bool :=
  (ks.filter (·.revoked.isNone)).any (·.usage == .master)

private theorem validate_loop_refines (s : Slice (Slot K T)) (xs : List (Slot K T))
    (j count : Usize) (found : Bool) (h : s.val.drop j.val = xs)
    (hc : count.val ≤ j.val) :
    ∃ n, rotation.validate_loop s count found j =
      .ok (n, found || live (records e j.val xs)) ∧
      n.val = count.val + (records e j.val xs).length := by
  induction xs generalizing count found j with
  | nil =>
    have hend := at_end s j h
    refine ⟨count, ?_, by simp [records]⟩
    rw [rotation.validate_loop, loop.eq_1]
    simp [rotation.validate_loop.body, hend, records, live]
  | cons x xs ih =>
    obtain ⟨lt, bound, get, tail⟩ := read_cons s j x xs h
    obtain ⟨j', add, hj⟩ := inc j bound
    rw [← hj] at tail
    cases x with
    | none =>
      obtain ⟨n, ok, size⟩ := ih j' count found tail (by omega)
      refine ⟨n, ?_, by simpa [records, hj] using size⟩
      simp only [records, ← hj]
      refine Eq.trans ?_ ok
      apply continue_loop
      simp only [rotation.validate_loop.body, lt, ↓reduceIte, get, bind_ok, add]
      rfl
    | some r =>
      obtain ⟨c, incr, he⟩ := inc count (by omega)
      obtain ⟨n, ok, size⟩ := ih j' c (found || (r.master && r.revoked.isNone)) tail (by omega)
      refine ⟨n, ?_, ?_⟩
      · have advance : rotation.validate_loop s count found j =
            rotation.validate_loop s c (found || (r.master && r.revoked.isNone)) j' := by
          apply continue_loop
          rcases r with ⟨k, _ | _, added, _ | rev⟩ <;>
            simp only [rotation.validate_loop.body, lt, ↓reduceIte, get, bind_ok, incr, add,
              core.option.Option.is_none, Option.isNone, Bool.false_and, Bool.true_and,
              Bool.or_false, Bool.or_true, Bool.false_eq_true] <;> rfl
        rw [advance, ok]
        have non : ∀ k, (e.other k == .master) = false := by simp [e.nonMaster]
        rcases r with ⟨k, _ | _, added, _ | rev⟩ <;>
          simp [records, live, entry, usage, non, hj]
      · simp only [records, List.length_cons, ← hj]; omega

private theorem validate_refines (s : Slice (Slot K T)) (ks : List Record)
    (hp : (records e 0 s.val).Perm ks) (limit : Usize) :
    ∃ result, rotation.validate ck ct s limit = .ok result ∧
      valid .retained limit.val ks = (match result with | .Ok _ => true | .Err _ => false) := by
  obtain ⟨n, done, size⟩ := validate_loop_refines e s s.val 0#usize 0#usize false
    (by simp) le_rfl
  have perm : live (records e 0 s.val) = live ks :=
    (hp.filter _).any_eq
  simp only [show (0#usize).val = 0 by rfl, Bool.false_or, Nat.zero_add, perm, hp.length_eq] at done size
  have validEq : valid .retained limit.val ks = (live ks && decide (ks.length ≤ limit.val)) := rfl
  simp only [rotation.validate, done, bind_ok, validEq]
  cases live ks
  · exact ⟨_, rfl, rfl⟩
  · by_cases h : limit < n
    · have hl := (UScalar.lt_equiv ..).mp h
      simp [GT.gt, hl, show ¬ks.length ≤ limit.val by omega]
    · have hl := mt (UScalar.lt_equiv ..).mpr h
      simp [GT.gt, hl, show ks.length ≤ limit.val by omega]

/-- The suffix has a changing candidate but rejection always restores the
    original abstract state, not the candidate at the beginning of the suffix. -/
private def suffix (before : State) (ks : List Record) (xs : List (rotation.Action K))
    (now : T) (next : H) (limit : Usize) : Bool × State :=
  match (xs.map (action e)).foldlM (applyAction (e.time now)) ks with
  | some keys => if valid .retained limit.val keys then (true, ⟨e.hash next, keys⟩) else (false, before)
  | none => (false, before)

private theorem update_loop_refines (before : State)
    (actions : Slice (rotation.Action K)) (xs : List (rotation.Action K))
    (now : T) (next : H) (limit : Usize) (i : Usize)
    (v : alloc.vec.Vec (Slot K T)) (ks : List Record)
    (hp : (records e 0 v.val).Perm ks)
    (h : actions.val.drop i.val = xs) (bounds : ∀ a ∈ xs, slot a < v.val.length) :
    ∃ result, rotation.update_loop ck ct next v actions now limit i = .ok result ∧
      match result with
      | .Err _ => suffix e before ks xs now next limit = (false, before)
      | .Ok after => ∃ keys,
          suffix e before ks xs now next limit = (true, ⟨e.hash next, keys⟩) ∧
          after.head = next ∧ (records e 0 after.keys.val).Perm keys ∧
          after.keys.val.length = v.val.length ∧
          ∀ j, (∀ a ∈ xs, slot a ≠ j) → after.keys.val[j]? = v.val[j]? := by
  induction xs generalizing i v ks with
  | nil =>
    have hend := at_end actions i h
    obtain ⟨result, ok, valid⟩ := validate_refines e ck ct v.deref ks (by
      simpa [alloc.vec.Vec.deref] using hp) limit
    cases result with
    | Ok u =>
      refine ⟨.Ok ⟨next, v⟩, ?_, ks, ?_, rfl, hp, rfl, fun _ _ => rfl⟩
      · apply finish_loop
        simp only [rotation.update_loop.body, hend, ↓reduceIte, ok, bind_ok,
          core.result.Result.Insts.CoreOpsTry.branch]
      · simp [suffix, valid]
    | Err err =>
      refine ⟨.Err err, ?_, ?_⟩
      · apply finish_loop
        simp only [rotation.update_loop.body, hend, ↓reduceIte, ok, bind_ok,
          core.result.Result.Insts.CoreOpsTry.branch,
          core.result.Result.Insts.CoreOpsTry_traitFromResidualResult.from_residual,
          core.convert.FromSame.from]
        simp
      · simp [suffix, valid]
  | cons a xs ih =>
    obtain ⟨lt, bound, get, tail⟩ := read_cons actions i a xs h
    obtain ⟨j, add, hj⟩ := inc i bound
    rw [← hj] at tail
    obtain ⟨r, s', ok, effect⟩ := apply_refines e ck ct v.slice a now ks hp (bounds a (by simp))
    cases r with
    | Err err =>
      refine ⟨.Err err, ?_, ?_⟩
      · apply finish_loop
        simp only [rotation.update_loop.body, lt, ↓reduceIte, lift, alloc.vec.Vec.deref_mut,
          bind_ok, get]
        simp [ok, core.result.Result.Insts.CoreOpsTry.branch,
          core.result.Result.Insts.CoreOpsTry_traitFromResidualResult.from_residual,
          core.convert.FromSame.from]
      · simp [suffix, List.foldlM_cons, effect]
    | Ok u =>
      obtain ⟨ks', update, perm, len, frame⟩ := effect
      obtain ⟨result, done, post⟩ := ih j ⟨s'⟩ ks' perm tail (by
        intro x hx
        change slot x < s'.val.length
        rw [len]
        exact bounds _ (.tail _ hx))
      have advance : rotation.update_loop ck ct next v actions now limit i =
          rotation.update_loop ck ct next ⟨s'⟩ actions now limit j := by
        apply continue_loop
        simp only [rotation.update_loop.body, lt, ↓reduceIte, lift, alloc.vec.Vec.deref_mut,
          bind_ok, get]
        simp [ok, core.result.Result.Insts.CoreOpsTry.branch, add]
      refine ⟨result, advance.trans done, ?_⟩
      have eq : suffix e before ks (a :: xs) now next limit =
          suffix e before ks' xs now next limit := by simp [suffix, List.foldlM_cons, update]
      cases result with
      | Err err => exact eq.trans post
      | Ok after =>
        obtain ⟨keys, out, head, matchKeys, size, preserves⟩ := post
        refine ⟨keys, eq.trans out, head, matchKeys, size.trans len, ?_⟩
        intro j untouched
        exact (preserves j fun x hx => untouched x (.tail a hx)).trans
          (frame j (untouched a (by simp)))

/-- One complete extracted key-only kernel call, not the processor or its
    adapters. An inner Err yields no state to install. Every association-list
    enumeration of the starting map is admitted. -/
theorem update_refines (ch : core.marker.Copy H) (candidate : rotation.State K T H)
    (before : State) (actions : Slice (rotation.Action K)) (now : T) (next : H) (limit : Usize)
    (_ : before.head = e.hash candidate.head)
    (hp : (records e 0 candidate.keys.val).Perm before.keys)
    (bounds : ∀ a ∈ actions.val, slot a < candidate.keys.val.length) :
    ∃ result, rotation.update ck ct ch candidate actions now next limit = .ok result ∧
      core.result.Result.casesOn (motive := fun _ => Prop) result
        (fun after => ∃ keys,
          step .retained before (actions.val.map (action e)) (e.time now) (e.hash next)
            limit.val = (true, ⟨e.hash next, keys⟩) ∧
          after.head = next ∧ (records e 0 after.keys.val).Perm keys ∧
          after.keys.val.length = candidate.keys.val.length ∧
          ∀ j, (∀ a ∈ actions.val, slot a ≠ j) → after.keys.val[j]? = candidate.keys.val[j]?)
        (fun _ => step .retained before (actions.val.map (action e)) (e.time now) (e.hash next)
          limit.val = (false, before)) := by
  obtain ⟨result, done, post⟩ := update_loop_refines e ck ct before actions actions.val now next limit
    0#usize candidate.keys before.keys hp (by simp) bounds
  refine ⟨result, done, ?_⟩
  cases result <;> exact post

#print axioms update_refines
#print axioms uniqueIds

end Prism.Refinement.Rotation
