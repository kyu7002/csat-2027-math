import Probability

namespace RoundTwo.Cards

open CSATAudit.Probability

/-- Every word is visited by choosing its own successive first labels. -/
theorem generated_from_own_counts (w : List Card28) :
    w ∈ arrange28 w.length (w.count 0) (w.count 1) (w.count 2) (w.count 3) := by
  induction w with
  | nil => decide
  | cons x xs ih =>
    fin_cases x <;>
      simpa [arrange28, List.count_cons, ih] using ih

theorem complete_for_original_counts (w : List Card28) (h : originalCounts28 w = true) :
    w ∈ words28 := by
  have h' : w.length = 9 ∧ w.count 0 = 2 ∧ w.count 1 = 3 ∧
      w.count 2 = 3 ∧ w.count 3 = 1 := of_decide_eq_true h
  rcases h' with ⟨hl, h0, h1, h2, h3⟩
  simpa only [words28, hl, h0, h1, h2, h3] using generated_from_own_counts w

theorem accepted_exactly_the_question (w : List Card28) :
    w ∈ accepted28 ↔ originalCounts28 w = true ∧ obeysAdjacency28 w = true := by
  rw [accepted28, List.mem_filter]
  constructor
  · intro h
    exact ⟨(List.all_eq_true.mp generated_words_have_original_counts28) w h.1, h.2⟩
  · intro h
    exact ⟨complete_for_original_counts w h.1, h.2⟩

end RoundTwo.Cards

