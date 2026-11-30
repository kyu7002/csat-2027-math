import Mathlib

noncomputable section

def phi (x : ℝ) : ℝ := Real.sin x * (Real.sqrt (1 + 3 * Real.cos x ^ 2) - 1)

def glued (x : ℝ) : ℝ := if x ≤ Real.pi / 2 then phi x else -phi x

theorem q30_phi_join : HasDerivAt phi 0 (Real.pi / 2) := by
  have hs := (((Real.hasDerivAt_cos (Real.pi / 2)).pow 2).const_mul (3 : ℝ)).const_add 1
  have hp : 1 + 3 * Real.cos (Real.pi / 2) ^ 2 ≠ 0 := by
    rw [Real.cos_pi_div_two]
    norm_num
  have h := (Real.hasDerivAt_sin (Real.pi / 2)).mul ((hs.sqrt hp).sub_const 1)
  simpa [phi, Real.cos_pi_div_two] using h

theorem q30_glued_join : HasDerivAt glued 0 (Real.pi / 2) := by
  let c := Real.pi / 2
  have h0 : phi c = 0 := by simp [c, phi, Real.cos_pi_div_two]
  have hl : HasDerivWithinAt glued 0 (Set.Iic c) c :=
    q30_phi_join.hasDerivWithinAt.congr
      (fun x hx => by simp [glued, if_pos (show x ≤ Real.pi / 2 from hx)])
      (by simp [glued, c])
  have neg : HasDerivAt (fun x => -phi x) 0 c := by
    simpa only [neg_zero] using q30_phi_join.neg
  have hr : HasDerivWithinAt glued 0 (Set.Ioi c) c :=
    neg.hasDerivWithinAt.congr
      (fun x hx => by simp [glued, if_neg (not_le_of_gt (show Real.pi / 2 < x from hx))])
      (by simp [glued, c, h0, show phi (Real.pi / 2) = 0 from h0])
  have hset : Set.Iic c ∪ Set.Ioi c = Set.univ := by
    ext x
    simp [le_or_gt x c]
  have hall := hl.union hr
  rw [hset] at hall
  exact hall.hasDerivAt Filter.univ_mem

theorem q30_plane_distance_squared (g h : ℝ) (hg : g^2 = 24) (hh : h^2 = 20) :
    ∃ a b c : ℝ, a + g*b - h*c = 33 ∧ a^2 + b^2 + c^2 = 121/5 ∧
      ∀ x y z : ℝ, x + g*y - h*z = 33 → 121/5 ≤ x^2 + y^2 + z^2 := by
  refine ⟨(11:ℝ)/15, (11/15)*g, -(11/15)*h, ?_, ?_, ?_⟩
  · linear_combination (11/15 : ℝ) * hg + (11/15 : ℝ) * hh
  · linear_combination (121/225 : ℝ) * hg + (121/225 : ℝ) * hh
  · intro x y z hp
    have he : x^2 + y^2 + z^2 - 121/5 =
        (x-11/15)^2 + (y-(11/15)*g)^2 + (z+(11/15)*h)^2 := by
      linear_combination (22/15 : ℝ)*hp - (121/225 : ℝ)*hg - (121/225 : ℝ)*hh
    linarith only [he, sq_nonneg (x-11/15), sq_nonneg (y-(11/15)*g), sq_nonneg (z+(11/15)*h)]

#print axioms q30_phi_join
#print axioms q30_glued_join
#print axioms q30_plane_distance_squared
