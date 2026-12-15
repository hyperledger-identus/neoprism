import Prism.Spec.History

namespace Prism.Rotation

private theorem reserved_refl (xs : List Record) : Reserved xs xs :=
  fun _ h => .inl h

private theorem reserved_trans {xs ys zs : List Record}
    (h : Reserved xs ys) (g : Reserved ys zs) : Reserved xs zs := by
  intro r hr
  rcases h _ hr with mem | ⟨live, t, mem⟩
  · exact g _ mem
  · refine .inr ⟨live, t, ?_⟩
    rcases g _ mem with same | ⟨bad, _⟩
    · exact same
    · contradiction

private theorem same_record {xs : List Record} {r k : Record}
    (unique : (xs.map Record.id).Nodup) (hr : r ∈ xs) (hk : k ∈ xs) (eq : r.id = k.id) :
    r = k := by
  induction xs with
  | nil => contradiction
  | cons x xs ih =>
    simp only [List.map_cons, List.nodup_cons] at unique
    simp only [List.mem_cons] at hr hk
    rcases hr with rfl | hr <;> rcases hk with rfl | hk
    · rfl
    · exact False.elim (unique.1 (List.mem_map.mpr ⟨_, hk, eq.symm⟩))
    · exact False.elim (unique.1 (List.mem_map.mpr ⟨_, hr, eq⟩))
    · exact ih unique.2 hr hk

/-- Single actions preserve identity, not necessarily master or limit. -/
private theorem action_preserves (now : Nat) (xs ys : List Record) (a : Action)
    (unique : (xs.map Record.id).Nodup) (done : applyAction now xs a = some ys) :
    (ys.map Record.id).Nodup ∧ Reserved xs ys := by
  cases a with
  | add id key usage =>
    simp only [applyAction] at done
    split at done
    · contradiction
    · rename_i absent
      cases done
      refine ⟨?_, fun _ h => .inl (.tail _ h)⟩
      simpa [unique, List.mem_map, List.any_eq_true] using absent
  | remove id =>
    simp only [applyAction] at done
    split at done
    · cases done
      constructor
      · rw [List.map_map]
        have eq : (Record.id ∘ fun k : Record =>
            if k.id == id then { k with revoked := some now } else k) = Record.id := by
          funext k
          simp only [Function.comp_apply]
          split <;> rfl
        rwa [eq]
      · intro r hr
        by_cases h : r.id = id
        · right
          rename_i live
          obtain ⟨k, mem, same, alive⟩ : ∃ k ∈ xs, k.id = id ∧ k.revoked = none := by
            simpa using live
          have eq := same_record unique hr mem (h.trans same.symm)
          subst k
          exact ⟨alive, now, List.mem_map.mpr ⟨_, hr, by simp [h]⟩⟩
        · exact .inl (List.mem_map.mpr ⟨_, hr, by simp [h]⟩)
    · contradiction

private theorem actions_preserve (now : Nat) (xs ys : List Record) (as : List Action)
    (unique : (xs.map Record.id).Nodup)
    (done : as.foldlM (applyAction now) xs = some ys) :
    (ys.map Record.id).Nodup ∧ Reserved xs ys := by
  induction as generalizing xs with
  | nil =>
    change some xs = some ys at done
    cases done
    exact ⟨unique, reserved_refl _⟩
  | cons a as ih =>
    cases first : applyAction now xs a with
    | none => simp [List.foldlM_cons, first] at done
    | some mid =>
      obtain ⟨nodup, keep⟩ := action_preserves now xs mid a unique first
      obtain ⟨last, rest⟩ := ih mid nodup (by simpa [List.foldlM_cons, first] using done)
      exact ⟨last, reserved_trans keep rest⟩

theorem step_preserves (p : Profile) (limit : Nat) (s : State) (b : Batch)
    (safe : Safe p limit s) :
    let result := step p s b.actions b.now b.next limit
    Safe p limit result.2 ∧ Reserved s.keys result.2.keys ∧
      (if result.1 then result.2.head = b.next else result.2 = s) := by
  unfold step
  cases done : b.actions.foldlM (applyAction b.now) s.keys with
  | none => exact ⟨safe, reserved_refl _, rfl⟩
  | some keys =>
    by_cases accepted : valid p limit keys
    · simp only [accepted, ↓reduceIte]
      obtain ⟨nodup, keep⟩ := actions_preserve b.now s.keys keys b.actions safe.1 done
      refine ⟨⟨nodup, ?_⟩, keep, trivial⟩
      cases p <;> simpa [valid, List.any_eq_true, and_assoc] using accepted
    · simp only [accepted]
      exact ⟨safe, reserved_refl _, rfl⟩

/-- Apply to any prefix, and restart at any prefix boundary to get reservation
    for IDs introduced in the middle, not just at initialization. -/
theorem history_preserves (p : Profile) (limit : Nat) (s : State) (bs : List Batch)
    (safe : Safe p limit s) :
    let result := history p limit s bs
    result.1.length = bs.length ∧ Safe p limit result.2 ∧ Reserved s.keys result.2.keys := by
  induction bs generalizing s with
  | nil => exact ⟨rfl, safe, reserved_refl _⟩
  | cons b bs ih =>
    obtain ⟨next, keep, _⟩ := step_preserves p limit s b safe
    obtain ⟨len, last, rest⟩ := ih _ next
    exact ⟨congrArg Nat.succ len, last, reserved_trans keep rest⟩

/-- Even after arbitrary intervening batches and a tentative action prefix,
    re-adding any previously retained ID rejects the entire new batch. -/
theorem reserved_add_rejected (p : Profile) (limit : Nat) (s : State) (bs : List Batch)
    (safe : Safe p limit s) (r : Record) (mem : r ∈ s.keys)
    (prior rest : List Action) (key now next : Nat) (usage : Usage) :
    let after := (history p limit s bs).2
    step p after (prior ++ .add r.id key usage :: rest) now next limit = (false, after) := by
  let after := (history p limit s bs).2
  change step p after _ _ _ _ = (false, after)
  have inv := history_preserves p limit s bs safe
  unfold step
  rw [List.foldlM_append]
  cases done : prior.foldlM (applyAction now) after.keys with
  | none => rfl
  | some mid =>
    have keep := (actions_preserve now _ _ prior inv.2.1.1 done).2
    have occupied : ∃ x ∈ mid, x.id = r.id := by
      rcases reserved_trans inv.2.2 keep r mem with same | ⟨_, t, revoked⟩
      · exact ⟨_, same, rfl⟩
      · exact ⟨_, revoked, rfl⟩
    simp [List.foldlM_cons, applyAction, occupied]

#print axioms reserved_add_rejected
#print axioms step_preserves
#print axioms history_preserves

end Prism.Rotation
