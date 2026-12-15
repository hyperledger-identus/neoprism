import Prism.Spec.Authorization

namespace Prism

/-- Success is equivalent to finding both inputs, a live key of the
    required purpose, and a valid signature on this exact triple. -/
theorem authorized_iff {K M S : Type} (verify : K → M → S → Bool)
    (signer : Option (Signer K)) (operation : Option (Kind × M)) (signature : S) :
    authorized verify signer operation signature = true ↔
      ∃ key kind message, signer = some key ∧ operation = some (kind, message) ∧
        key.revoked = false ∧ eligible key.usage (classify kind) = true ∧
        verify key.key message signature = true := by
  rcases operation with _ | ⟨kind, message⟩ <;> cases signer <;> simp [authorized, and_assoc]

#print axioms authorized_iff

end Prism
