import Mathlib

namespace CSAT2027.StageTwoGeometry

/-- A common secant through the zero between the two half-waves determines
the reflected pair, even if one endpoint is allowed in the domain. -/
theorem centered_sine_pair
    (a b x₁ x₂ y₁ y₂ : ℝ) (ha : 0 < a) (hb : 0 < b)
    (hx₀ : 0 ≤ x₁) (hx₁ : x₁ < b) (hx₂ : b < x₂) (hx₃ : x₂ ≤ 2*b)
    (hA : y₁ = a * Real.sin (Real.pi*x₁/b))
    (hB : y₂ = a * Real.sin (Real.pi*x₂/b))
    (hline : y₂ * (x₁-b) = y₁ * (x₂-b)) :
    x₁ + x₂ = 2*b ∧ y₁ + y₂ = 0 := by
  let u : ℝ := (b-x₁)*Real.pi/b
  let v : ℝ := (x₂-b)*Real.pi/b
  have hu : u ∈ Set.Ioc 0 Real.pi := by
    constructor
    · exact div_pos (mul_pos (sub_pos.mpr hx₁) Real.pi_pos) hb
    · change (b-x₁)*Real.pi/b ≤ Real.pi
      rw [div_le_iff₀ hb]
      nlinarith [mul_nonneg hx₀ Real.pi_pos.le]
  have hv : v ∈ Set.Ioc 0 Real.pi := by
    constructor
    · exact div_pos (mul_pos (sub_pos.mpr hx₂) Real.pi_pos) hb
    · change (x₂-b)*Real.pi/b ≤ Real.pi
      rw [div_le_iff₀ hb]
      nlinarith [mul_nonneg (sub_nonneg.mpr hx₃) Real.pi_pos.le]
  have hargA : Real.pi*x₁/b = Real.pi-u := by
    dsimp [u]
    field_simp [hb.ne'] <;> ring
  have hargB : Real.pi*x₂/b = v+Real.pi := by
    dsimp [v]
    field_simp [hb.ne'] <;> ring
  have hA' : y₁ = a * Real.sin u := by
    simpa only [hargA, Real.sin_pi_sub] using hA
  have hB' : y₂ = -(a * Real.sin v) := by
    rw [hB,hargB,Real.sin_add,Real.cos_pi,Real.sin_pi]
    ring
  rw [hA',hB'] at hline
  have aux : Real.sin u * (x₂-b) = Real.sin v * (b-x₁) := by
    apply mul_left_cancel₀ ha.ne' (a := a)
    linear_combination -hline
  have ratio : Real.sin u / u = Real.sin v / v := by
    apply (div_eq_div_iff hu.1.ne' hv.1.ne').2
    calc
      Real.sin u * v = (Real.sin u * (x₂-b))*(Real.pi/b) := by dsimp [v]; ring
      _ = (Real.sin v * (b-x₁))*(Real.pi/b) := by rw [aux]
      _ = Real.sin v * u := by dsimp [u]; ring
  have hdecr : StrictAntiOn (fun t : ℝ => Real.sin t/t) (Set.Ioc 0 Real.pi) := by
    intro x hx y hy hxy
    simpa only [Real.sin_zero, sub_zero] using
      strictConcaveOn_sin_Icc.secant_strict_mono
        (show (0 : ℝ) ∈ Set.Icc 0 Real.pi from ⟨le_rfl,Real.pi_pos.le⟩)
        ⟨hx.1.le,hx.2⟩ ⟨hy.1.le,hy.2⟩ (ne_of_gt hx.1) (ne_of_gt hy.1) hxy
  have huv : u=v := hdecr.injOn hu hv ratio
  have hprod : (b-x₁)*Real.pi = (x₂-b)*Real.pi := by
    have e : (b-x₁)*Real.pi/b = (x₂-b)*Real.pi/b := huv
    exact (div_left_inj' hb.ne').mp e
  have hxsum := mul_right_cancel₀ Real.pi_pos.ne' hprod
  constructor
  · linarith
  · rw [hA',hB',huv]; ring

/-- OA is a line of defined slope. The two curve equations and the stated
slope sum imply all three intermediate blanks, with no midpoint hypothesis. -/
theorem sine_parabola_from_intersections
    (a b c x₁ x₂ y₁ y₂ : ℝ) (ha : 0 < a) (hb : 1 < b)
    (hx₀ : 0 ≤ x₁) (hnz : x₁ ≠ 0) (hx₁ : x₁ < b) (hx₂ : b < x₂) (hx₃ : x₂ ≤ 2*b)
    (hA : y₁ = a * Real.sin (Real.pi*x₁/b))
    (hB : y₂ = a * Real.sin (Real.pi*x₂/b))
    (hPA : y₁ = x₁^2-2*(b+1)*x₁+c) (hPB : y₂ = x₂^2-2*(b+1)*x₂+c)
    (hline : y₂*(x₁-b) = y₁*(x₂-b))
    (hsum : y₁/x₁+y₂/x₂ = 100/11) :
    (y₂-y₁)/(x₂-x₁) = -2 ∧ x₁ = b/6 ∧ a = 10*b/3 := by
  have hp : 0<b := by linarith
  obtain ⟨hs,hy⟩ := centered_sine_pair a b x₁ x₂ y₁ y₂ ha hp hx₀ hx₁ hx₂ hx₃ hA hB hline
  have hx : x₂=2*b-x₁ := by linarith
  have hsec : y₂-y₁ = -2*(x₂-x₁) := by
    rw [hPB,hPA,hx]
    ring
  have hy1 : y₁=2*(b-x₁) := by linarith
  have hy2 : y₂= -(2*(b-x₁)) := by linarith
  have hden : 2*b-x₁ ≠ 0 := by linarith
  have hdiff : x₂-x₁ ≠ 0 := by linarith
  rw [hy1,hy2,hx] at hsum
  field_simp [hnz,hden] at hsum
  have hfactor : (6*x₁-b)*(6*x₁-11*b)=0 := by nlinarith [hsum]
  have hleft : x₁=b/6 := by
    rcases mul_eq_zero.mp hfactor with h | h <;> linarith
  have harg : Real.pi*x₁/b = Real.pi/6 := by
    rw [hleft]
    field_simp [hp.ne'] <;> ring
  rw [harg,Real.sin_pi_div_six] at hA
  refine ⟨(div_eq_iff hdiff).2 hsec,hleft,?_⟩
  linarith

/-- On the focal triangle, the two distance equations give its direction.
The positive asymptote is perpendicular to BF. Its signed distance at F
is positive, so the absolute value has the asserted sign. -/
theorem focal_asymptote_perimeter
    (s x y : ℝ) (hs : 0<s) (hy : y<0)
    (hB : x^2+y^2=(8*s/5)^2) (hA : (x-s)^2+y^2=s^2) :
    x=32*s/25 ∧ y= -(24*s/25) ∧ 3*x+4*y=0 ∧
    2*s+8*s/5 = 3*(|4*x-3*y-2*s|/5) := by
  have hx : x=32*s/25 := by
    have e : s*(25*x-32*s)=0 := by nlinarith [hB,hA]
    have r := (mul_eq_zero.mp e).resolve_left hs.ne'
    linarith
  have hyy : y= -(24*s/25) := by
    rw [hx] at hB
    have e : (25*y-24*s)*(25*y+24*s)=0 := by nlinarith [hB]
    rcases mul_eq_zero.mp e with h | h <;> linarith
  refine ⟨hx,hyy,?_,?_⟩
  · linarith
  · rw [abs_of_pos (by linarith : 0<4*x-3*y-2*s)]
    linarith

/-- Since OD equals the first radius, the common circle obtained by cutting
the first sphere at its derived plane has this squared radius. -/
theorem common_circle_shortcut (R r t : ℝ) (hR : 0<R) (hr : 0<r) (hlt : r<2*R)
    (hsub : 2*R*t=2*R^2-r^2) :
    R^2-t^2 = r^2*(1-r^2/(4*R^2)) ∧ 0<R^2-t^2 := by
  have ht : t = R-r^2/(2*R) := by
    field_simp [hR.ne']
    nlinarith [hsub]
  have he : R^2-t^2 = r^2*(1-r^2/(4*R^2)) := by
    rw [ht]
    field_simp [hR.ne'] <;> ring
  refine ⟨he,?_⟩
  rw [he]
  apply mul_pos (sq_pos_of_pos hr)
  apply sub_pos.mpr
  apply (div_lt_iff₀ (by positivity : 0<4*R^2)).2
  nlinarith [mul_pos (sub_pos.mpr hlt) (show 0<2*R+r by linarith)]

end CSAT2027.StageTwoGeometry

