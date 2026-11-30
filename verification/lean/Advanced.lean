import Mathlib
import Calculus

namespace RoundTwoAdvanced

private def shape (x : ℝ) : ℝ := x ^ 3 - 3 * x

private theorem shape_odd (x : ℝ) : shape (-x) = -shape x := by
  unfold shape
  ring

private theorem increasing_right {a b : ℝ} (ha : 1 ≤ a) (hab : a ≤ b) :
    shape a ≤ shape b := by
  have hb : 1 ≤ b := ha.trans hab
  have ha0 : 0 ≤ a := by linarith
  have hq : 0 ≤ b ^ 2 + b * a + a ^ 2 - 3 := by
    nlinarith [mul_nonneg (sub_nonneg.mpr ha) (show 0 ≤ a + 1 by linarith),
      mul_nonneg (sub_nonneg.mpr hb) (show 0 ≤ b + 1 by linarith),
      mul_nonneg (sub_nonneg.mpr hb) ha0]
  unfold shape
  nlinarith [mul_nonneg (sub_nonneg.mpr hab) hq]

private theorem increasing_left {a b : ℝ} (hab : a ≤ b) (hb : b ≤ -1) :
    shape a ≤ shape b := by
  have hh := increasing_right (a := -b) (b := -a) (by linarith) (by linarith)
  rw [shape_odd, shape_odd] at hh
  linarith

private theorem cap {x : ℝ} (hx : x ≤ 2) : shape x ≤ 2 := by
  unfold shape
  nlinarith [mul_nonneg (sq_nonneg (x + 1)) (sub_nonneg.mpr hx)]

private noncomputable def top (t : ℝ) : ℝ :=
  if t ≤ -1 then shape t else if t ≤ 2 then 2 else shape t

private theorem top_on_ray (t : ℝ) : IsGreatest (shape '' Set.Iic t) (top t) := by
  by_cases h₁ : t ≤ -1
  · rw [top, if_pos h₁]
    refine ⟨⟨t, (show t ≤ t from le_rfl), rfl⟩, ?_⟩
    rintro _ ⟨x, hx, rfl⟩
    exact increasing_left hx h₁
  · by_cases h₂ : t ≤ 2
    · rw [top, if_neg h₁, if_pos h₂]
      refine ⟨⟨-1, le_of_not_ge h₁, by norm_num [shape]⟩, ?_⟩
      rintro _ ⟨x, hx, rfl⟩
      exact cap (le_trans hx h₂)
    · rw [top, if_neg h₁, if_neg h₂]
      refine ⟨⟨t, (show t ≤ t from le_rfl), rfl⟩, ?_⟩
      rintro _ ⟨x, hx, rfl⟩
      by_cases h : x ≤ 2
      · have hh := increasing_right (a := 2) (b := t) (by norm_num) (by linarith)
        have e : shape 2 = 2 := by norm_num [shape]
        rw [e] at hh
        exact (cap h).trans hh
      · exact increasing_right (by linarith) hx

private theorem bottom_on_ray (t : ℝ) : IsLeast (shape '' Set.Ici t) (-top (-t)) := by
  obtain ⟨⟨w, hw, ew⟩, ht⟩ := top_on_ray (-t)
  change w ≤ -t at hw
  refine ⟨⟨-w, (show t ≤ -w by linarith), by rw [shape_odd, ew]⟩, ?_⟩
  rintro _ ⟨x, hx, rfl⟩
  change t ≤ x at hx
  have hh := ht (show shape (-x) ∈ shape '' Set.Iic (-t) from
    ⟨-x, (show -x ≤ -t by linarith), rfl⟩)
  rw [shape_odd] at hh
  linarith

/-- In the variable z = (x-c)/d the two half-line extrema are attained at the
stated levels.  The positive change of scale preserves the order of all values. -/
theorem q21_normalized_halfline_extrema (t : ℝ) :
    IsGreatest ((fun x : ℝ => x ^ 3 - 3 * x) '' Set.Iic t)
      (if t ≤ -1 then t ^ 3 - 3 * t else if t ≤ 2 then 2 else t ^ 3 - 3 * t) ∧
    IsLeast ((fun x : ℝ => x ^ 3 - 3 * x) '' Set.Ici t)
      (-(if -t ≤ -1 then (-t) ^ 3 - 3 * (-t) else
          if -t ≤ 2 then 2 else (-t) ^ 3 - 3 * (-t))) :=
  ⟨top_on_ray t, bottom_on_ray t⟩

theorem q21_center_coordinates (c d h z : ℝ) :
    (c + d * z - c) ^ 3 - 3 * d ^ 2 * (c + d * z - c) + h =
      h + d ^ 3 * (z ^ 3 - 3 * z) := by ring

/-- The two signs of the critical values give the same polynomial in the
half-distance d.  The other root is negative. -/
theorem q21_shared_half_gap (d : ℝ) (hd : 0 < d) (hj : 243 * d ^ 2 * (1 - d) = 36) :
    d = 2 / 3 := by
  have he : (3 * d - 2) ^ 2 * (3 * d + 1) = 0 := by nlinarith
  have hp : 3 * d + 1 ≠ 0 := by linarith
  rcases mul_eq_zero.mp he with h | h
  · rw [pow_two] at h
    rcases mul_eq_zero.mp h with hh | hh <;> linarith
  · exact False.elim (hp h)

/-- A 0/1 tail from the nineteenth term determines convergence of the
original real series starting at n=1.  In the original model b is q29B k. -/
theorem q29_full_series_from_tail (b : ℕ → ℕ) (k : ℕ)
    (h : ∀ n, 19 ≤ n → b n = if k = 5 ∨ k = 7 then 1 else 0) :
    (¬ Summable (fun n : ℕ => (b (n + 1) : ℝ))) ↔ k = 5 ∨ k = 7 := by
  rw [← summable_nat_add_iff (f := fun n : ℕ => (b (n + 1) : ℝ)) 18]
  have htail (n : ℕ) : b (n + 18 + 1) = if k = 5 ∨ k = 7 then 1 else 0 :=
    h _ (by omega)
  by_cases hk : k = 5 ∨ k = 7
  · simp [htail, hk, summable_const_iff]
  · simp [htail, hk, summable_const_iff]

theorem q29_full_series_original (k : ℕ) (hk : 1 ≤ k) :
    (¬ Summable (fun n : ℕ => (ExamCalculus.q29B (k : ℝ) (n + 1) : ℝ))) ↔
      k = 5 ∨ k = 7 :=
  q29_full_series_from_tail (ExamCalculus.q29B (k : ℝ)) k
    (fun n hn => ExamCalculus.q29_tail_classification k n hk hn)

end RoundTwoAdvanced
