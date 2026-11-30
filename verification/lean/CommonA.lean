import Mathlib

open Set MeasureTheory
open scoped Interval

namespace CSAT2027.RoundTwo.CommonA

noncomputable section

theorem q09_distance_integral :
    (∫ x in (0:ℝ)..2, |3*x^2-18*x+15|) = 12 := by
  let v : ℝ → ℝ := fun x => 3*x^2-18*x+15
  let p : ℝ → ℝ := fun x => x^3-9*x^2+15*x
  have hv : Continuous v := by dsimp [v]; fun_prop
  have hd (x : ℝ) : HasDerivAt p (v x) x := by
    dsimp [p,v]
    convert ((hasDerivAt_pow 3 x).sub
      ((hasDerivAt_pow 2 x).const_mul 9)).add
      ((hasDerivAt_id x).const_mul 15) using 1 <;> ring
  have hp (a b : ℝ) : (∫ x in a..b, v x) = p b - p a :=
    intervalIntegral.integral_eq_sub_of_hasDerivAt (fun x _ => hd x)
      (hv.intervalIntegrable a b)
  have hfactor (x : ℝ) : v x = 3*(x-1)*(x-5) := by dsimp [v]; ring
  have hleft : (∫ x in (0:ℝ)..1, |v x|) = ∫ x in (0:ℝ)..1, v x := by
    apply intervalIntegral.integral_congr
    intro x hx
    rw [uIcc_of_le (by norm_num : (0:ℝ) ≤ 1)] at hx
    change |v x| = v x
    apply abs_of_nonneg
    rw [hfactor]
    have hx1 := hx.2
    nlinarith [mul_nonneg_of_nonpos_of_nonpos (show x-1 ≤ 0 by linarith)
      (show x-5 ≤ 0 by linarith)]
  have hright : (∫ x in (1:ℝ)..2, |v x|) = ∫ x in (1:ℝ)..2, -v x := by
    apply intervalIntegral.integral_congr
    intro x hx
    rw [uIcc_of_le (by norm_num : (1:ℝ) ≤ 2)] at hx
    change |v x| = -v x
    apply abs_of_nonpos
    rw [hfactor]
    have hx1 := hx.1
    have hx2 := hx.2
    nlinarith [mul_nonpos_of_nonneg_of_nonpos (show 0 ≤ x-1 by linarith)
      (show x-5 ≤ 0 by linarith)]
  change (∫ x in (0:ℝ)..2, |v x|) = 12
  rw [← intervalIntegral.integral_add_adjacent_intervals
    (hv.abs.intervalIntegrable 0 1) (hv.abs.intervalIntegrable 1 2),
    hleft, hright, intervalIntegral.integral_neg, hp, hp]
  norm_num [p]

theorem q11_tangent_polynomial (p : Polynomial ℝ)
    (htangent : ∀ x : ℝ, p.eval 1 + deriv (fun t : ℝ => t^2 * p.eval t) 1 * (x-1)
      = 7*x-11) : deriv (fun t : ℝ => p.eval t) 1 = 15 := by
  have h1 := htangent 1
  have h2 := htangent 2
  have hprod := ((hasDerivAt_pow 2 (1:ℝ)).mul (p.hasDerivAt 1)).deriv
  have hp := (p.hasDerivAt (1:ℝ)).deriv
  norm_num at h1 h2 hprod
  rw [hp]
  linarith

private theorem equal_half_signed (f : ℝ → ℝ) (hf : Continuous f) (t : ℝ) :
    (∫ x in (0:ℝ)..1, f x-t) + (∫ x in (1:ℝ)..2, t-f x) =
      (∫ x in (0:ℝ)..1, f x) - (∫ x in (1:ℝ)..2, f x) := by
  rw [intervalIntegral.integral_sub (hf.intervalIntegrable 0 1)
    (continuous_const.intervalIntegrable 0 1),
    intervalIntegral.integral_sub (continuous_const.intervalIntegrable 1 2)
      (hf.intervalIntegrable 1 2)]
  simp [intervalIntegral.integral_const] <;> ring

theorem q13_midpoint_equality_iff (f : ℝ → ℝ) (hf : Continuous f) (t : ℝ)
    (hl : ∀ x ∈ Icc (0:ℝ) 1, f 1 ≤ f x)
    (hr : ∀ x ∈ Icc (1:ℝ) 2, f x ≤ f 1) :
    (∫ x in (0:ℝ)..2, |f x-t|) =
      (∫ x in (0:ℝ)..1, f x) - (∫ x in (1:ℝ)..2, f x) ↔ t = f 1 := by
  have hL : Continuous (fun x => f x-t) := hf.sub continuous_const
  have hR : Continuous (fun x => t-f x) := continuous_const.sub hf
  have hA := hL.abs
  have right (x : ℝ) : t - f x ≤ |f x-t| := by
    simpa only [neg_sub] using neg_le_abs (f x-t)
  rw [← intervalIntegral.integral_add_adjacent_intervals
    (hA.intervalIntegrable 0 1) (hA.intervalIntegrable 1 2), ← equal_half_signed f hf t]
  constructor
  · intro heq
    have leftLe := intervalIntegral.integral_mono_on (μ := volume) (by norm_num : (0:ℝ) ≤ 1)
      (hL.intervalIntegrable 0 1) (hA.intervalIntegrable 0 1) (fun x _ => le_abs_self (f x-t))
    have rightLe := intervalIntegral.integral_mono_on (μ := volume) (by norm_num : (1:ℝ) ≤ 2)
      (hR.intervalIntegrable 1 2) (hA.intervalIntegrable 1 2) (fun x _ => right x)
    rcases lt_trichotomy t (f 1) with h | h | h
    · have strict := intervalIntegral.integral_lt_integral_of_continuousOn_of_le_of_exists_lt
          (by norm_num : (1:ℝ) < 2) hR.continuousOn hA.continuousOn
          (fun x _ => right x) ⟨1, by norm_num, by
              change t - f 1 < |f 1-t|
              rw [abs_of_pos (sub_pos.mpr h)]; linarith⟩
      linarith
    · exact h
    · have strict := intervalIntegral.integral_lt_integral_of_continuousOn_of_le_of_exists_lt
          (by norm_num : (0:ℝ) < 1) hL.continuousOn hA.continuousOn
          (fun x _ => le_abs_self (f x-t)) ⟨1, by norm_num, by
              change f 1-t < |f 1-t|
              rw [abs_of_neg (sub_neg.mpr h)]; linarith⟩
      linarith
  · rintro rfl
    congr 1
    · apply intervalIntegral.integral_congr
      intro x hx
      rw [uIcc_of_le (by norm_num : (0:ℝ) ≤ 1)] at hx
      exact abs_of_nonneg (sub_nonneg.mpr (hl x hx))
    · apply intervalIntegral.integral_congr
      intro x hx
      rw [uIcc_of_le (by norm_num : (1:ℝ) ≤ 2)] at hx
      change |f x - f 1| = f 1 - f x
      rw [abs_of_nonpos (sub_nonpos.mpr (hr x hx)),neg_sub]

theorem q13_a_value : (∫ x in (0:ℝ)..2, |(-x+1)-0|) = 1 := by
  let f : ℝ → ℝ := fun x => -x+1
  have hf : Continuous f := by dsimp [f]; fun_prop
  have hl (x : ℝ) (hx : x ∈ Icc (0:ℝ) 1) : f 1 ≤ f x := by
    dsimp [f]; linarith [hx.2]
  have hr (x : ℝ) (hx : x ∈ Icc (1:ℝ) 2) : f x ≤ f 1 := by
    dsimp [f]; linarith [hx.1]
  have hm := (q13_midpoint_equality_iff f hf 0 hl hr).2 (by norm_num [f])
  have hd (x : ℝ) : HasDerivAt (fun y : ℝ => y - y^2/2) (f x) x := by
    dsimp [f]
    convert (hasDerivAt_id x).sub ((hasDerivAt_pow 2 x).div_const 2) using 1 <;> ring
  have hint (a b : ℝ) : (∫ x in a..b, f x) = (b-b^2/2)-(a-a^2/2) :=
    intervalIntegral.integral_eq_sub_of_hasDerivAt (fun x _ => hd x) (hf.intervalIntegrable a b)
  change (∫ x in (0:ℝ)..2, |f x-0|) = 1
  rw [hm,hint,hint]
  norm_num

theorem q13_b_value : (∫ x in (0:ℝ)..2, |(x^2-4*x)-(-3)|) =
      (∫ x in (0:ℝ)..1, x^2-4*x) - (∫ x in (1:ℝ)..2, x^2-4*x) := by
  let f : ℝ → ℝ := fun x => x^2-4*x
  have hf : Continuous f := by dsimp [f]; fun_prop
  have factor (x : ℝ) : f x - f 1 = (x-1)*(x-3) := by dsimp [f]; ring
  apply (q13_midpoint_equality_iff f hf (-3) _ _).2 (by norm_num [f])
  · intro x hx
    apply sub_nonneg.mp
    rw [factor]
    exact mul_nonneg_of_nonpos_of_nonpos (sub_nonpos.mpr hx.2) (by linarith [hx.2])
  · intro x hx
    apply sub_nonpos.mp
    rw [factor]
    exact mul_nonpos_of_nonneg_of_nonpos (sub_nonneg.mpr hx.1) (by linarith [hx.2])

theorem q13_c_all_heights (t : ℝ) :
    (∫ x in (0:ℝ)..2, |x^2*(x-4)-t|) =
      (∫ x in (0:ℝ)..1, x^2*(x-4)) - (∫ x in (1:ℝ)..2, x^2*(x-4)) ↔ t = -3 := by
  let f : ℝ → ℝ := fun x => x^2*(x-4)
  have hf : Continuous f := by dsimp [f]; fun_prop
  have factor (x : ℝ) : f x - f 1 = (x-1)*(x^2-3*x-3) := by dsimp [f]; ring
  have hquad (x : ℝ) (ha : 0 ≤ x) (hb : x ≤ 2) : x^2-3*x-3 ≤ 0 := by
    nlinarith [mul_nonneg ha (show 0 ≤ 2-x by linarith)]
  have hl (x : ℝ) (hx : x ∈ Icc (0:ℝ) 1) : f 1 ≤ f x := by
    apply sub_nonneg.mp
    rw [factor]
    exact mul_nonneg_of_nonpos_of_nonpos (sub_nonpos.mpr hx.2)
      (hquad x hx.1 (le_trans hx.2 (by norm_num)))
  have hr (x : ℝ) (hx : x ∈ Icc (1:ℝ) 2) : f x ≤ f 1 := by
    apply sub_nonpos.mp
    rw [factor]
    exact mul_nonpos_of_nonneg_of_nonpos (sub_nonneg.mpr hx.1)
      (hquad x (le_trans (by norm_num) hx.1) hx.2)
  convert q13_midpoint_equality_iff f hf t hl hr using 2
  norm_num [f]

theorem q13_c_false :
    ¬(∀ t : ℝ, ((∫ x in (0:ℝ)..2, |x^2*(x-4)-t|) =
      (∫ x in (0:ℝ)..1, x^2*(x-4)) - ∫ x in (1:ℝ)..2, x^2*(x-4)) →
      t < (1:ℝ)^2*(1-4)) := by
  intro h
  have hlt := h (-3) ((q13_c_all_heights (-3)).2 rfl)
  norm_num at hlt

end
end CSAT2027.RoundTwo.CommonA
