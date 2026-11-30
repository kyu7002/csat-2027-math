import Mathlib

/-!
2027 CSAT mathematical verification.
Adapted from the attached, previously uncompiled draft; compiled and corrected
in this edition. See README.md for exact scope, trust boundary and invocation.
-/

set_option maxRecDepth 4096
set_option maxHeartbeats 800000

namespace CSAT2027.Common

noncomputable section

/-! ## 9번: 속도의 부호와 원시함수 끝점 계산. 이동거리 적분 연결은 별도. -/

def q09Velocity (t : ℝ) : ℝ := 3 * t ^ 2 - 18 * t + 15
def q09Primitive (t : ℝ) : ℝ := t ^ 3 - 9 * t ^ 2 + 15 * t

theorem q09_factor (t : ℝ) : q09Velocity t = 3 * (t - 1) * (t - 5) := by
  unfold q09Velocity
  ring

theorem q09_nonneg (t : ℝ) (h0 : 0 ≤ t) (h1 : t ≤ 1) :
    0 ≤ q09Velocity t := by
  have hp : 0 ≤ (t - 1) * (t - 5) :=
    mul_nonneg_of_nonpos_of_nonpos (by linarith) (by linarith)
  rw [q09_factor]
  nlinarith

theorem q09_nonpos (t : ℝ) (h1 : 1 ≤ t) (h2 : t ≤ 2) :
    q09Velocity t ≤ 0 := by
  have hp : (t - 1) * (t - 5) ≤ 0 :=
    mul_nonpos_of_nonneg_of_nonpos (by linarith) (by linarith)
  rw [q09_factor]
  nlinarith

theorem q09_endpoint_calculation :
    (q09Primitive 1 - q09Primitive 0) -
      (q09Primitive 2 - q09Primitive 1) = 12 := by
  norm_num [q09Primitive]

/-! ## 10번: 사인법칙ㆍ코사인법칙에서 얻는 두 제곱식 이후의 대수.
`hcos`와 `hsine`이 원래 삼각형에서 성립한다는 기하학적 연결은 이 정리에 포함하지 않는다.
-/

theorem q10_side_squared (a b c k : ℝ)
    (ha : a = 3 * k) (hb : b = 4 * k)
    (hcos : c ^ 2 = a ^ 2 + b ^ 2 - 2 * a * b * (1 / 3 : ℝ))
    (hsine : c ^ 2 = 4 * 17 * (1 - (1 / 3 : ℝ) ^ 2)) :
    a ^ 2 = 32 := by
  subst a
  subst b
  nlinarith

theorem q10_positive_length (a : ℝ) (ha : 0 < a) (ha2 : a ^ 2 = 32) :
    a = 4 * Real.sqrt 2 := by
  have hs : (Real.sqrt (2 : ℝ)) ^ 2 = 2 := Real.sq_sqrt (by norm_num)
  have hfactor : (a - 4 * Real.sqrt 2) * (a + 4 * Real.sqrt 2) = 0 := by
    nlinarith
  rcases mul_eq_zero.mp hfactor with hm | hp
  · linarith
  · have hpositive : 0 < a + 4 * Real.sqrt 2 := by positivity
    linarith

/-! ## 11번: 접점 조건과 곱의 미분으로 얻는 등식 이후의 계산.
접선과 미분 자체의 모델링은 포함하지 않는다.
-/

theorem q11_tangent_algebra (f1 fp1 : ℝ)
    (hpoint : f1 = 7 - 11) (hslope : 2 * f1 + fp1 = 7) : fp1 = 15 := by
  linarith

/-! ## 12번: 0부터 시작하는 등차수열과 실제 유한합.
`q12Term A d 0`가 원문 첫째항, `q12Term A d 2`가 원문 셋째항이다.
-/

def q12Term (A d : ℝ) (k : ℕ) : ℝ := A + (k : ℝ) * d
def q12Sum (A d : ℝ) (n : ℕ) : ℝ := ∑ k ∈ Finset.range n, q12Term A d k

theorem q12_sum_three (A d : ℝ) : q12Sum A d 3 = 3 * A + 3 * d := by
  norm_num [q12Sum, q12Term, Finset.sum_range_succ] <;> ring

theorem q12_sum_four (A d : ℝ) : q12Sum A d 4 = 4 * A + 6 * d := by
  norm_num [q12Sum, q12Term, Finset.sum_range_succ] <;> ring

theorem q12_sum_eight (A d : ℝ) : q12Sum A d 8 = 8 * A + 28 * d := by
  norm_num [q12Sum, q12Term, Finset.sum_range_succ] <;> ring

theorem q12_parameters (A d : ℝ)
    (habs : A + 2 * d = |A + 7 * d|)
    (hsum : 3 * A + 3 * d = 8 * A + 28 * d + 15) :
    A = 27 ∧ d = -6 := by
  by_cases hs : 0 ≤ A + 7 * d
  · rw [abs_of_nonneg hs] at habs
    exfalso
    linarith
  · have hs' : A + 7 * d ≤ 0 := by linarith
    rw [abs_of_nonpos hs'] at habs
    constructor <;> linarith

theorem q12_original_model (A d : ℝ)
    (habs : q12Term A d 2 = |q12Term A d 7|)
    (hsum : q12Sum A d 3 = q12Sum A d 8 + 15) :
    q12Sum A d 4 = 72 := by
  norm_num [q12Term] at habs
  rw [q12_sum_three, q12_sum_eight] at hsum
  obtain ⟨hA, hd⟩ := q12_parameters A d habs hsum
  rw [q12_sum_four, hA, hd]
  norm_num

theorem q12_solution_exists :
    q12Term 27 (-6) 2 = |q12Term 27 (-6) 7| ∧
      q12Sum 27 (-6) 3 = q12Sum 27 (-6) 8 + 15 := by
  norm_num [q12Term, q12_sum_three, q12_sum_eight]

/-! ## 13번: ㄷ의 등호 반례에 쓰이는 다항식 부호와 끝점 계산.
원시함수의 미분, 절댓값 적분의 분할 및 미적분의 기본정리는 별도로 연결해야 한다.
-/

def q13C (x : ℝ) : ℝ := x ^ 3 - 4 * x ^ 2
def q13CPrimitive (x : ℝ) : ℝ := x ^ 4 / 4 - 4 * x ^ 3 / 3

theorem q13_c_factor (x : ℝ) :
    q13C x + 3 = (x - 1) * (x ^ 2 - 3 * x - 3) := by
  unfold q13C
  ring

theorem q13_c_left_sign (x : ℝ) (h0 : 0 ≤ x) (h1 : x ≤ 1) :
    0 ≤ q13C x + 3 := by
  have hq : x ^ 2 - 3 * x - 3 ≤ 0 := by
    nlinarith [mul_nonneg h0 (show 0 ≤ 1 - x by linarith)]
  rw [q13_c_factor]
  exact mul_nonneg_of_nonpos_of_nonpos (by linarith) hq

theorem q13_c_right_sign (x : ℝ) (h1 : 1 ≤ x) (h2 : x ≤ 2) :
    q13C x + 3 ≤ 0 := by
  have h0 : 0 ≤ x := by linarith
  have hq : x ^ 2 - 3 * x - 3 ≤ 0 := by
    nlinarith [mul_nonneg h0 (show 0 ≤ 2 - x by linarith)]
  rw [q13_c_factor]
  exact mul_nonpos_of_nonneg_of_nonpos (by linarith) hq

theorem q13_c_endpoint_counterexample_data :
    q13C 1 = -3 ∧
      2 * q13CPrimitive 1 - q13CPrimitive 2 - q13CPrimitive 0 = 9 / 2 ∧
      ¬((-3 : ℝ) < q13C 1) := by
  norm_num [q13C, q13CPrimitive]

/-! ## 14번: Q=(-1,2)의 유일성 및 로그와 거듭제곱의 동치는 별도.
아래는 그 좌표와 원문의 무게중심 조건을 사용한 대수 계산이다.
-/

theorem q14_centroid_algebra (q r yq yr : ℝ)
    (hq : q = -1) (hyq : yq = 2)
    (hrline : yr = -2 * r + 11)
    (hcentroid : (1 + yq + yr) / 3 = 2 * ((5 + q + r) / 3)) :
    r = 3 / 2 ∧ yr = 8 := by
  constructor <;> linarith

theorem q14_power_algebra (a r : ℝ) (hr : r = 3 / 2)
    (hconvertedLog : a ^ 6 = r + 2) : a ^ 6 = 7 / 2 := by
  linarith

/-! ## 15번: 우극한을 계산해 얻는 구간별 식의 대수 부분.
원문의 우극한과 이 식의 일치, 불연속점의 완전한 분류는 별도 증명이 필요하다.
-/

def q15F (x : ℝ) : ℝ := x ^ 3 - 5 * x ^ 2 + 4 * x
def q15G (x : ℝ) : ℝ := by
  classical
  exact if x < 0 then 6 - 2 * x else
    if x < 1 then 2 * x - 6 else
    if x < 4 then 6 - 2 * x else 2 * x - 6
def q15Composite (x : ℝ) : ℝ := by
  classical
  exact if x ^ 2 < 1 then 2 * x ^ 2 - 6 else
    if x ^ 2 < 4 then 6 - 2 * x ^ 2 else 2 * x ^ 2 - 6

theorem q15_factor (x : ℝ) : q15F x = x * (x - 1) * (x - 4) := by
  unfold q15F
  ring

theorem q15_composite_formula (x : ℝ) : q15G (x ^ 2) = q15Composite x := by
  have hn : ¬x ^ 2 < 0 := not_lt.mpr (sq_nonneg x)
  simp [q15G, q15Composite, hn]

theorem q15_values : q15G 0 = -6 ∧ q15G 1 = 4 ∧ q15G 4 = 2 ∧
    4 + q15G 1 = 8 := by
  norm_num [q15G]

/-! ## 20번: 사인곡선에서 중점 대칭을 도출하는 유일성 증명이 별도로 필요하다.
`hsym`은 원조건에서 얻는 중간 명제이며, 원문에 직접 제시된 조건이 아니다.
-/

def q20Parabola (b c x : ℝ) : ℝ := x ^ 2 - 2 * (b + 1) * x + c

theorem q20_excludes_both_axis_endpoints (b c : ℝ) (hb : 0 < b)
    (hleft : q20Parabola b c 0 = 0)
    (hright : q20Parabola b c (2 * b) = 0) : False := by
  unfold q20Parabola at hleft hright
  nlinarith

theorem q20_secant_algebra (b c x1 x2 : ℝ)
    (hne : x1 ≠ x2) (hsym : x1 + x2 = 2 * b) :
    (q20Parabola b c x2 - q20Parabola b c x1) / (x2 - x1) = -2 := by
  have hden : x2 - x1 ≠ 0 := sub_ne_zero.mpr hne.symm
  apply (div_eq_iff hden).2
  unfold q20Parabola
  have hx2 : x2 = 2 * b - x1 := by linarith
  rw [hx2]
  ring

theorem q20_quadratic_branch (b x : ℝ) (hb : 0 < b) (hx : x < b)
    (hpoly : 36 * x ^ 2 - 72 * b * x + 11 * b ^ 2 = 0) :
    x = b / 6 := by
  have hf : (6 * x - b) * (6 * x - 11 * b) = 0 := by nlinarith
  rcases mul_eq_zero.mp hf with hleft | hright
  · linarith
  · exfalso
    linarith

theorem q20_final_arithmetic :
    (6 : ℝ) * (-2 + 1 / 6 + (10 * 9 / 3)) = 169 := by norm_num

/- b=2,a=20/3,c=47/9에서의 정확한 끝점 부호.
sin(pi)=0, sin(3*pi/2)=-1 및 중간값 정리를 붙이면 추가 교점의 존재를 얻는다.
따라서 A,B의 존재를 전체 교점 수가 2라는 가정으로 바꿀 수 없다. -/
theorem q20_additional_intersection_sign_data :
    (0 : ℝ) - q20Parabola 2 (47 / 9) 2 = 25 / 9 ∧
      (-20 / 3 : ℝ) - q20Parabola 2 (47 / 9) 3 = -26 / 9 ∧
      0 < (25 / 9 : ℝ) ∧ (-26 / 9 : ℝ) < 0 := by
  norm_num [q20Parabola]

/-! ## 21번: 최대ㆍ최소 및 일방미분 분석에서 얻는 두 가지의 대수적 배제.
`centeredCubic`에 도함수의 두 근을 대입한 표준형을 사용한다.
어떤 삼차함수든 이 두 가지 중 하나가 되어야 한다는 해석학 연결은 이 파일 밖에 있다.
-/

def centeredCubic (m d h x : ℝ) : ℝ := (x - m) ^ 3 - 3 * d ^ 2 * (x - m) + h

theorem q21_positive_parameter_root (d : ℝ) (hd : 0 < d)
    (heq : 27 * d ^ 2 * (1 - d) = 4) : d = 2 / 3 := by
  have hf : (3 * d - 2) ^ 2 * (3 * d + 1) = 0 := by nlinarith
  have hn : 3 * d + 1 ≠ 0 := ne_of_gt (by linarith)
  have hs : (3 * d - 2) ^ 2 = 0 := (mul_eq_zero.mp hf).resolve_right hn
  have hm : (3 * d - 2) * (3 * d - 2) = 0 := by nlinarith
  rcases mul_eq_zero.mp hm with hz | hz <;> linarith

theorem q21_excludes_positive_minimum (m d h : ℝ) (hd : 0 < d)
    (hminloc : m + d = 2)
    (hroot : centeredCubic m d h (-1) = 0)
    (hjump : 9 * d ^ 2 * (h - 2 * d ^ 3) = 36)
    (hpositiveLocation : 0 < m - 2 * d) : False := by
  have hm : m = 2 - d := by linarith
  have hL : h - 2 * d ^ 3 = 27 * (1 - d) := by
    rw [hm] at hroot
    unfold centeredCubic at hroot
    nlinarith
  rw [hL] at hjump
  have heq : 27 * d ^ 2 * (1 - d) = 4 := by nlinarith
  have hdval := q21_positive_parameter_root d hd heq
  rw [hm, hdval] at hpositiveLocation
  norm_num at hpositiveLocation

theorem q21_negative_maximum_parameters (m d h : ℝ) (hd : 0 < d)
    (hmaxloc : m - d = -1)
    (hroot : centeredCubic m d h 2 = 0)
    (hjump : -9 * d ^ 2 * (h + 2 * d ^ 3) = 36) :
    m = -1 / 3 ∧ d = 2 / 3 ∧ h = -259 / 27 := by
  have hm : m = d - 1 := by linarith
  have hH : h + 2 * d ^ 3 = 27 * (d - 1) := by
    rw [hm] at hroot
    unfold centeredCubic at hroot
    nlinarith
  rw [hH] at hjump
  have heq : 27 * d ^ 2 * (1 - d) = 4 := by nlinarith
  have hdval := q21_positive_parameter_root d hd heq
  constructor
  · linarith
  constructor
  · exact hdval
  · rw [hdval] at hH
    norm_num at hH
    linarith

theorem q21_remaining_branch_value (m d h : ℝ) (hd : 0 < d)
    (hmaxloc : m - d = -1)
    (hroot : centeredCubic m d h 2 = 0)
    (hjump : -9 * d ^ 2 * (h + 2 * d ^ 3) = 36) :
    centeredCubic m d h 5 = 135 := by
  obtain ⟨hm, hdval, hh⟩ := q21_negative_maximum_parameters m d h hd hmaxloc hroot hjump
  rw [hm, hdval, hh]
  norm_num [centeredCubic]

theorem q21_polynomial_identity (x : ℝ) :
    centeredCubic (-1 / 3) (2 / 3) (-259 / 27) x = x ^ 3 + x ^ 2 - x - 10 := by
  unfold centeredCubic
  ring

/-! ## 22번: 원문의 양수 수열, 주기, 유한합, 로그합을 모델링한다.
`logTwo`는 양수에 대하여 통상적인 밑이 2인 실수 로그와 일치한다.
-/

def logTwo (x : ℝ) : ℝ := Real.log x / Real.log 2

def triplet (x y z : ℝ) (k : ℕ) : ℝ :=
  if k % 3 = 0 then x else if k % 3 = 1 then y else z

theorem q22_period_three (a : ℕ → ℝ)
    (h6 : ∀ n, 1 ≤ n → a n = a (n + 6))
    (h9 : ∀ n, 1 ≤ n → a n = a (n + 9)) :
    ∀ n, 1 ≤ n → a n = a (n + 3) := by
  intro n hn
  calc
    a n = a (n + 9) := h9 n hn
    _ = a ((n + 3) + 6) := by congr 1 <;> omega
    _ = a (n + 3) := (h6 (n + 3) (by omega)).symm

theorem q22_mod_formula (s : ℕ → ℝ) (hp : ∀ n, s (n + 3) = s n) :
    ∀ n, s n = s (n % 3) := by
  intro n
  induction n using Nat.strong_induction_on with
  | h n ih =>
    by_cases hn : n < 3
    · rw [Nat.mod_eq_of_lt hn]
    · have hsmall : n - 3 < n := by omega
      have hrestore : (n - 3) + 3 = n := by omega
      calc
        s n = s ((n - 3) + 3) := by rw [hrestore]
        _ = s (n - 3) := hp (n - 3)
        _ = s ((n - 3) % 3) := ih (n - 3) hsmall
        _ = s (n % 3) := by congr 1 <;> omega

theorem q22_triplet_formula (s : ℕ → ℝ) (hp : ∀ n, s (n + 3) = s n)
    (n : ℕ) : s n = triplet (s 0) (s 1) (s 2) n := by
  rw [q22_mod_formula s hp n]
  have hbound : n % 3 < 3 := Nat.mod_lt _ (by decide)
  have hc : n % 3 = 0 ∨ n % 3 = 1 ∨ n % 3 = 2 := by omega
  rcases hc with h0 | h1 | h2
  · simp [triplet, h0]
  · simp [triplet, h1]
  · simp [triplet, h2]

theorem q22_sum_twenty (x y z : ℝ) :
    (∑ k ∈ Finset.range 20, triplet x y z k) = 7 * x + 7 * y + 6 * z := by
  norm_num [triplet, Finset.sum_range_succ] <;> ring

theorem q22_log_sum_thirty_five (x y z : ℝ) :
    (∑ k ∈ Finset.range 35, logTwo (triplet x y z k)) =
      12 * logTwo x + 12 * logTwo y + 11 * logTwo z := by
  norm_num [triplet, Finset.sum_range_succ] <;> ring

theorem q22_recip_sum_forty (x y z : ℝ) :
    (∑ k ∈ Finset.range 40, 1 / (triplet x y z k * triplet x y z (k + 1))) =
      14 / (x * y) + 13 / (y * z) + 13 / (z * x) := by
  norm_num [triplet, Finset.sum_range_succ] <;> ring

theorem q22_log_quarter : logTwo ((1 : ℝ) / 4) = -2 := by
  have hn : Real.log (2 : ℝ) ≠ 0 := ne_of_gt (Real.log_pos (by norm_num))
  have hfour : Real.log (4 : ℝ) = 2 * Real.log 2 := by
    calc
      Real.log (4 : ℝ) = Real.log ((2 : ℝ) ^ 2) := by norm_num
      _ = 2 * Real.log 2 := by rw [Real.log_pow]; norm_num
  unfold logTwo
  rw [Real.log_div (by norm_num : (1 : ℝ) ≠ 0) (by norm_num : (4 : ℝ) ≠ 0)]
  rw [Real.log_one, hfour]
  field_simp [hn] <;> ring

theorem q22_log_product (x y : ℝ) (hx : 0 < x) (hy : 0 < y)
    (hlogs : 12 * logTwo x + 12 * logTwo y + 11 * logTwo ((1 : ℝ) / 4) = -10) :
    x * y = 2 := by
  rw [q22_log_quarter] at hlogs
  have hbase : logTwo x + logTwo y = 1 := by linarith
  have hn : Real.log (2 : ℝ) ≠ 0 := ne_of_gt (Real.log_pos (by norm_num))
  unfold logTwo at hbase
  rw [← add_div] at hbase
  have hsumlogs := (div_eq_iff hn).mp hbase
  have heq : Real.log (x * y) = Real.log (2 : ℝ) := by
    rw [Real.log_mul (ne_of_gt hx) (ne_of_gt hy)]
    linarith
  have hexp := congrArg Real.exp heq
  simpa only [Real.exp_log (mul_pos hx hy), Real.exp_log (by norm_num : (0 : ℝ) < 2)]
    using hexp

theorem q22_reciprocal_algebra (x y z : ℝ) (hx : 0 < x) (hy : 0 < y)
    (hz : z = 1 / 4) (hs : x + y = 7 / 2) (hp : x * y = 2) :
    14 / (x * y) + 13 / (y * z) + 13 / (z * x) = 98 := by
  have hx0 : x ≠ 0 := ne_of_gt hx
  have hy0 : y ≠ 0 := ne_of_gt hy
  have hz0 : z ≠ 0 := by rw [hz]; norm_num
  have hmerge : 13 / (y * z) + 13 / (z * x) = 13 * (x + y) / (x * y * z) := by
    field_simp [hx0, hy0, hz0] <;> ring
  rw [add_assoc, hmerge, hp, hs, hz]
  norm_num

theorem q22_original_model (a : ℕ → ℝ)
    (hpos : ∀ n, 1 ≤ n → 0 < a n)
    (h6 : ∀ n, 1 ≤ n → a n = a (n + 6))
    (h9 : ∀ n, 1 ≤ n → a n = a (n + 9))
    (hlinear : 3 * a 5 + 2 * a 6 + 3 * a 10 = 11)
    (hsum : (∑ k ∈ Finset.range 20, a (k + 1)) = 26)
    (hlogs : (∑ k ∈ Finset.range 35, logTwo (a (k + 1))) = -10) :
    (∑ k ∈ Finset.range 40, 1 / (a (k + 1) * a (k + 2))) = 98 := by
  let s : ℕ → ℝ := fun k => a (k + 1)
  have h3 := q22_period_three a h6 h9
  have hp : ∀ k, s (k + 3) = s k := by
    intro k
    dsimp [s]
    have hh := (h3 (k + 1) (by omega)).symm
    simpa [Nat.add_assoc] using hh
  have hform : ∀ k, a (k + 1) = triplet (a 1) (a 2) (a 3) k := by
    intro k
    simpa [s] using q22_triplet_formula s hp k
  have hnext : ∀ k, a (k + 2) = triplet (a 1) (a 2) (a 3) (k + 1) := by
    intro k
    simpa [Nat.add_assoc] using hform (k + 1)
  have h5 := hform 4
  have h6value := hform 5
  have h10 := hform 9
  norm_num [triplet] at h5 h6value h10
  rw [h5, h6value, h10] at hlinear
  have hsumConverted : (∑ k ∈ Finset.range 20, a (k + 1)) =
      ∑ k ∈ Finset.range 20, triplet (a 1) (a 2) (a 3) k := by
    apply Finset.sum_congr rfl
    intro k hk
    exact hform k
  rw [hsumConverted, q22_sum_twenty] at hsum
  have hs : a 1 + a 2 = 7 / 2 := by linarith
  have hz : a 3 = 1 / 4 := by linarith
  have hlogConverted : (∑ k ∈ Finset.range 35, logTwo (a (k + 1))) =
      ∑ k ∈ Finset.range 35, logTwo (triplet (a 1) (a 2) (a 3) k) := by
    apply Finset.sum_congr rfl
    intro k hk
    rw [hform k]
  rw [hlogConverted, q22_log_sum_thirty_five, hz] at hlogs
  have hprod : a 1 * a 2 = 2 :=
    q22_log_product (a 1) (a 2) (hpos 1 (by norm_num)) (hpos 2 (by norm_num)) hlogs
  have hrecipConverted :
      (∑ k ∈ Finset.range 40, 1 / (a (k + 1) * a (k + 2))) =
        ∑ k ∈ Finset.range 40,
          1 / (triplet (a 1) (a 2) (a 3) k * triplet (a 1) (a 2) (a 3) (k + 1)) := by
    apply Finset.sum_congr rfl
    intro k hk
    rw [hform k, hnext k]
  rw [hrecipConverted, q22_recip_sum_forty]
  exact q22_reciprocal_algebra (a 1) (a 2) (a 3)
    (hpos 1 (by norm_num)) (hpos 2 (by norm_num)) hz hs hprod

theorem q22_positive_initial_values_exist :
    ∃ x y : ℝ, 0 < x ∧ 0 < y ∧ x + y = 7 / 2 ∧ x * y = 2 := by
  have hs0 : 0 ≤ Real.sqrt (17 : ℝ) := Real.sqrt_nonneg _
  have hs2 : (Real.sqrt (17 : ℝ)) ^ 2 = 17 := Real.sq_sqrt (by norm_num)
  have hs7 : Real.sqrt (17 : ℝ) < 7 := by
    nlinarith [sq_nonneg (Real.sqrt (17 : ℝ) - 7)]
  refine ⟨(7 + Real.sqrt 17) / 4, (7 - Real.sqrt 17) / 4, ?_, ?_, ?_, ?_⟩
  · positivity
  · linarith
  · ring
  · nlinarith

end

end CSAT2027.Common

#print axioms CSAT2027.Common.q12_original_model
#print axioms CSAT2027.Common.q21_remaining_branch_value
#print axioms CSAT2027.Common.q22_original_model

namespace CSAT2027.Common

/-- Calculus-based Mathlib strict concavity of sine supplies the strict secant inequality. -/
theorem q20_sine_ratio_strictAnti :
    StrictAntiOn (fun t : ℝ => Real.sin t / t) (Set.Ioc 0 Real.pi) := by
  intro x hx y hy hxy
  simpa only [Real.sin_zero, sub_zero] using
    strictConcaveOn_sin_Icc.secant_strict_mono
      (show (0 : ℝ) ∈ Set.Icc 0 Real.pi from ⟨le_rfl, Real.pi_pos.le⟩)
      ⟨hx.1.le, hx.2⟩ ⟨hy.1.le, hy.2⟩ (ne_of_gt hx.1) (ne_of_gt hy.1) hxy

/-- Equality of the two sine ratios forces the inputs to coincide, including the pi endpoint. -/
theorem q20_sine_ratio_injective (u v : ℝ)
    (hu : 0 < u ∧ u ≤ Real.pi) (hv : 0 < v ∧ v ≤ Real.pi)
    (heq : Real.sin u / u = Real.sin v / v) : u = v := by
  exact q20_sine_ratio_strictAnti.injOn hu hv heq

/-- Reflection of the valid cubic produces the excluded candidate. -/
theorem q21_reflected_candidate (x : ℝ) :
    -((1-x)^3+(1-x)^2-(1-x)-10) = x^3-4*x^2+4*x+9 := by ring

theorem q21_reflected_candidate_data :
    (5:ℝ)^3-4*5^2+4*5+9=54 ∧ (1:ℝ)-1=0 := by norm_num

theorem q21_candidate_factorizations (x : ℝ) :
    x^3+x^2-x-10=(x-2)*(x^2+3*x+5) ∧
    x^3-4*x^2+4*x+9=(x+1)*(x^2-5*x+9) := by constructor <;> ring

end CSAT2027.Common

