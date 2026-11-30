import Mathlib

/-!
2027 CSAT mathematical verification.
Adapted from the attached, previously uncompiled draft; compiled and corrected
in this edition. See README.md for exact scope, trust boundary and invocation.
-/

set_option maxHeartbeats 0

namespace CSATAudit.Geometry

/-! ## 28번 -/

def admissible28 (x y : ℝ) : Prop :=
  0 ≤ y ∧ y ≤ 4 ∧ y - 2 ≤ x ∧ x ≤ y ∧ 10 ≤ x + 2 * y

def objective28 (x y : ℝ) : ℝ := x ^ 2 + y ^ 2 - 2 * x

/-- OP=s OA, OQ=t OB로 놓았을 때 R=(4s-2t,4s). -/
theorem parameter_region28 (x y : ℝ) :
    admissible28 x y ↔
      ∃ s t : ℝ, 0 ≤ s ∧ s ≤ 1 ∧ 0 ≤ t ∧ t ≤ 1 ∧
        x = 4 * s - 2 * t ∧ y = 4 * s ∧ 10 ≤ x + 2 * y := by
  constructor
  · rintro ⟨hy0, hy4, hxlow, hxy, hcut⟩
    refine ⟨y / 4, (y - x) / 2, ?_, ?_, ?_, ?_, ?_, ?_, hcut⟩ <;>
      linarith
  · rintro ⟨s, t, hs0, hs1, ht0, ht1, hx, hy, hcut⟩
    exact ⟨by linarith, by linarith, by linarith, by linarith, hcut⟩

theorem inner_product_condition28 (x y : ℝ) :
    16 ≤ 2 * (2 * (x - 2) + 2 * y) - 2 * (x - 2) ↔
      10 ≤ x + 2 * y := by
  constructor <;> intro h <;> linarith

theorem objective_identity28 (x y : ℝ) :
    x * (x - 2) + y * y = objective28 x y := by
  unfold objective28
  ring

theorem minimum_bound28 {x y : ℝ} (h : admissible28 x y) :
    76 / 5 ≤ objective28 x y := by
  rcases h with ⟨hy0, hy4, hxlow, hxy, hcut⟩
  have hprod : 0 ≤ (x + 2 * y - 10) * (x + 2 * y + 8) :=
    mul_nonneg (by linarith) (by linarith)
  have hsq := sq_nonneg (2 * x - y - 2)
  unfold objective28
  nlinarith

theorem maximum_bound28 {x y : ℝ} (h : admissible28 x y) :
    objective28 x y ≤ 24 := by
  rcases h with ⟨hy0, hy4, hxlow, hxy, hcut⟩
  have hx2 : 2 ≤ x := by linarith
  have hx4 : x ≤ 4 := by linarith
  have hprod1 : 0 ≤ (4 - x) * (x + 2) :=
    mul_nonneg (by linarith) (by linarith)
  have hprod2 : 0 ≤ (4 - y) * (4 + y) :=
    mul_nonneg (by linarith) (by linarith)
  unfold objective28
  nlinarith

theorem minimum_attained28 :
    admissible28 (14 / 5) (18 / 5) ∧
      objective28 (14 / 5) (18 / 5) = 76 / 5 := by
  norm_num [admissible28, objective28]

theorem maximum_attained28 :
    admissible28 4 4 ∧ objective28 4 4 = 24 := by
  norm_num [admissible28, objective28]

def valueSet28 : Set ℝ :=
  {z | ∃ x y : ℝ, admissible28 x y ∧ objective28 x y = z}

theorem global_minimum28 : IsLeast valueSet28 (76 / 5) := by
  constructor
  · exact ⟨14 / 5, 18 / 5, minimum_attained28.1, minimum_attained28.2⟩
  · intro z hz
    rcases hz with ⟨x, y, hxy, heq⟩
    rw [← heq]
    exact minimum_bound28 hxy

theorem global_maximum28 : IsGreatest valueSet28 24 := by
  constructor
  · exact ⟨4, 4, maximum_attained28.1, maximum_attained28.2⟩
  · intro z hz
    rcases hz with ⟨x, y, hxy, heq⟩
    rw [← heq]
    exact maximum_bound28 hxy

theorem answer28 : (24 : ℝ) + 76 / 5 = 196 / 5 := by
  norm_num

/-! ## 29번 -/

/-- s=AB=AF, t=BF이고 BC=(s-|s-t|)/2일 때 8BC=t가 주는 결론.
AF<2p 조건을 사용하지 않고도 거리의 대소가 결정된다. -/
theorem focal_ratio29 {s t : ℝ} (ht : 0 < t)
    (hvertex : 4 * (s - |s - t|) = t) :
    s < t ∧ 8 * s = 5 * t := by
  have hst : s < t := by
    by_contra hnot
    have hnonneg : 0 ≤ s - t := by linarith
    rw [abs_of_nonneg hnonneg] at hvertex
    linarith
  have hnonpos : s - t ≤ 0 := by linarith
  rw [abs_of_nonpos hnonpos] at hvertex
  exact ⟨hst, by linarith⟩

/-- A=(p*tau²,2p*tau), u=sqrt(1+tau²)이면 AF=p*u², BF=2p*u.
이 두 거리 공식의 유도는 이 정리의 전제 밖이다. -/
theorem parameter29 {p u : ℝ} (hp : 0 < p) (hu : 1 < u)
    (hratio : 8 * (p * u ^ 2) = 5 * (2 * p * u)) : u = 5 / 4 := by
  have hfactor : (p * u) * (8 * u - 10) = 0 := by
    nlinarith
  have hnonzero : p * u ≠ 0 := ne_of_gt (mul_pos hp (by linarith))
  have hlinear : 8 * u - 10 = 0 :=
    (mul_eq_zero.mp hfactor).resolve_left hnonzero
  linarith

theorem extra_condition_is_redundant29 {p u : ℝ}
    (hp : 0 < p) (hu : 1 < u)
    (hratio : 8 * (p * u ^ 2) = 5 * (2 * p * u)) :
    p * u ^ 2 < 2 * p := by
  have heq := parameter29 hp hu hratio
  rw [heq]
  nlinarith

/-- 양의 기울기 점근선까지의 거리 공식 d=15p/8로 환원한 뒤의 결론. -/
theorem scale_and_perimeter29 {p : ℝ}
    (hdistance : 15 * p / 8 = 15) :
    p = 8 ∧ 25 * p / 16 + 25 * p / 16 + 5 * p / 2 = 45 := by
  constructor <;> linarith

theorem numerical_witness29 :
    (8 : ℝ) > 0 ∧
    (12 : ℝ) ^ 2 = 4 * 8 * (9 / 2) ∧
    ((9 / 2 : ℝ) - 8) ^ 2 + 12 ^ 2 = (25 / 2) ^ 2 ∧
    ((-8 : ℝ) - 8) ^ 2 + 12 ^ 2 = 20 ^ 2 ∧
    (25 / 4 : ℝ) - 15 / 4 = 20 / 8 ∧
    (25 / 2 : ℝ) < 2 * 8 ∧
    (15 : ℝ) * 8 / 8 = 15 ∧
    (25 / 2 : ℝ) + 25 / 2 + 20 = 45 := by
  norm_num

/-! ## 30번 -/

/-- C=(x,y,h), A=(-5,0,h), B=(5,0,h), h²=20의 좌표 제약. -/
theorem point_coordinates30 {x y : ℝ}
    (honCircle : x ^ 2 + y ^ 2 = 25)
    (hBC : (x - 5) ^ 2 + y ^ 2 = 40) :
    x = 1 ∧ y ^ 2 = 24 := by
  constructor
  · nlinarith
  · have hx : x = 1 := by nlinarith
    nlinarith

/-- D=(x,y,-h)는 원래 구 위에 있고, 평면 OAB의 방정식은 y=0이다.
따라서 D를 중심으로 그 평면에 접하는 구의 반지름 제곱은 y²=24. -/
theorem center_and_radius30 {x y h : ℝ}
    (honCircle : x ^ 2 + y ^ 2 = 25)
    (hBC : (x - 5) ^ 2 + y ^ 2 = 40)
    (hheight : h ^ 2 = 20) :
    x ^ 2 + y ^ 2 + (-h) ^ 2 = 45 ∧ y ^ 2 = 24 := by
  have hcoords := point_coordinates30 honCircle hBC
  constructor <;> nlinarith [hcoords.2]

/-- 두 구의 식을 빼서 얻는 교선원의 평면: X·D=33. -/
theorem intersection_plane30 {x y h u v w : ℝ}
    (hD : x ^ 2 + y ^ 2 + h ^ 2 = 45)
    (hS1 : u ^ 2 + v ^ 2 + w ^ 2 = 45)
    (hS2 : (u - x) ^ 2 + (v - y) ^ 2 + (w + h) ^ 2 = 24) :
    u * x + v * y - w * h = 33 := by
  nlinarith

/-- 원의 반지름 공식 r²=R²-d²를 적용한 뒤의 정확한 유리수 계산. -/
theorem circle_radius_squared30 :
    (45 : ℝ) - 33 ^ 2 / 45 = 104 / 5 := by
  norm_num

theorem circle_is_nondegenerate30 : (0 : ℝ) < 104 / 5 := by
  norm_num

/-- 법선과 투영면 법선 사이 코사인 절댓값이 2/3이라는
기하 계산 이후의 정사영 면적 계수. 면적 공식 자체의 증명은 제외한다. -/
theorem projected_area_coefficient30 :
    ((45 : ℝ) - 33 ^ 2 / 45) * (2 / 3) = 208 / 15 := by
  norm_num

theorem reduced_fraction30 : Nat.Coprime 15 208 ∧ 15 + 208 = 223 := by
  decide

end CSATAudit.Geometry

#print axioms CSATAudit.Geometry.global_minimum28
#print axioms CSATAudit.Geometry.global_maximum28
#print axioms CSATAudit.Geometry.extra_condition_is_redundant29
#print axioms CSATAudit.Geometry.projected_area_coefficient30
