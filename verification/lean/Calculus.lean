import Mathlib

/-!
2027 CSAT mathematical verification.
Adapted from the attached, previously uncompiled draft; compiled and corrected
in this edition. See README.md for exact scope, trust boundary and invocation.
-/

namespace ExamCalculus

noncomputable section

/-! ## 28번: 접점 조건에서 도출되는 매개변수 -/

theorem q28_rational_value (E : ℝ) (hE : 1 < E) :
    1 / (2 / E) + (1 - 1 / (1 - E / (E * E))) =
      (E + 1) * (E - 2) / (2 * (E - 1)) := by
  have hE0 : E ≠ 0 := by linarith
  have hm0 : E - 1 ≠ 0 := by linarith
  have hquot : E / (E * E) = (1 : ℝ) / E := by
    field_simp [hE0]
  have hsub : (1 : ℝ) - 1 / E = (E - 1) / E := by
    field_simp [hE0]
  rw [hquot, hsub]
  field_simp [hE0, hm0] <;> ring

/--
E는 exp 1에 대응한다.
contact는 t = 1/b일 때 a*t*exp(-b*t) = 1/b,
hk는 k = t + 1/b, height는 f(k) - k = 1을 정리한 대수식이다.
원문의 해석학적 조건에서 이 식들을 유도하는 과정은 형식화하지 않았다.
-/
theorem q28_parameters_from_contact
    (E a b k : ℝ) (hE : 1 < E) (hb : 0 < b)
    (contact : a * (1 / b) / E = 1 / b)
    (hk : k = 1 / b + 1 / b)
    (height : a * k / (E * E) = 1) :
    a = E ∧ b = 2 / E ∧ k = E ∧
      1 / b + (1 - 1 / (1 - a / (E * E))) =
        (E + 1) * (E - 2) / (2 * (E - 1)) := by
  have hE0 : E ≠ 0 := by linarith
  have hb0 : b ≠ 0 := ne_of_gt hb
  have ha : a = E := by
    field_simp [hE0, hb0] at contact <;> nlinarith
  have hscaled : E * k = E * E := by
    have hh := (div_eq_iff (mul_ne_zero hE0 hE0)).mp height
    simpa [ha] using hh
  have hkE : k = E := mul_left_cancel₀ hE0 hscaled
  have hkb : k * b = 2 := by
    rw [hk]
    field_simp [hb0] <;> ring
  have hbE : b = 2 / E := by
    apply (eq_div_iff hE0).mpr
    simpa [hkE, mul_comm] using hkb
  refine ⟨ha, hbE, hkE, ?_⟩
  simpa [ha, hbE] using q28_rational_value E hE

/-! ## 29번: 원래 수열의 꼬리항을 직접 검증 -/

def q29A (k : ℝ) (n : ℕ) : ℝ :=
  6 * (8 * k) ^ n / ((k ^ 2 + 15) ^ n + 10) + 2 * k - 15

def q29B (k : ℝ) (n : ℕ) : ℕ :=
  if (q29A k n - 1) * (q29A k (n + 1) + 1) < 0 then 1 else 0

private theorem powers_mono
    (u v : ℝ) (hu : 0 ≤ u) (huv : u ≤ v) (n : ℕ) :
    u ^ n ≤ v ^ n := by
  induction n with
  | zero => simp
  | succ n ih =>
      rw [pow_succ, pow_succ]
      exact mul_le_mul ih huv hu (pow_nonneg (le_trans hu huv) n)

private theorem correction_lt_six
    (u v : ℝ) (hu : 0 ≤ u) (huv : u ≤ v) (n : ℕ) :
    6 * u ^ n / (v ^ n + 10) < 6 := by
  have hv : 0 ≤ v := le_trans hu huv
  have hden : 0 < v ^ n + 10 := by
    nlinarith [pow_nonneg hv n]
  apply (div_lt_iff₀ hden).mpr
  nlinarith [powers_mono u v hu huv n]

theorem q29_k1_below (n : ℕ) : q29A 1 n < -1 := by
  have h := correction_lt_six 8 16 (by norm_num) (by norm_num) n
  have ha : q29A 1 n = 6 * (8 : ℝ) ^ n / ((16 : ℝ) ^ n + 10) - 13 := by
    norm_num [q29A] <;> ring
  rw [ha]
  linarith

theorem q29_k2_below (n : ℕ) : q29A 2 n < -1 := by
  have h := correction_lt_six 16 19 (by norm_num) (by norm_num) n
  have ha : q29A 2 n = 6 * (16 : ℝ) ^ n / ((19 : ℝ) ^ n + 10) - 11 := by
    norm_num [q29A] <;> ring
  rw [ha]
  linarith

theorem q29_k3_below (n : ℕ) : q29A 3 n < -1 := by
  have h := correction_lt_six 24 24 (by norm_num) (by norm_num) n
  have ha : q29A 3 n = 6 * (24 : ℝ) ^ n / ((24 : ℝ) ^ n + 10) - 9 := by
    norm_num [q29A] <;> ring
  rw [ha]
  linarith

private theorem q29_k4_power_bound (m : ℕ) :
    4 * (31 : ℝ) ^ (m + 10) + 40 < 3 * (32 : ℝ) ^ (m + 10) := by
  induction m with
  | zero => norm_num
  | succ m ih =>
      have hp : 0 < (31 : ℝ) ^ (m + 10) := pow_pos (by norm_num) _
      have heq : Nat.succ m + 10 = (m + 10) + 1 := by omega
      have h31 : (31 : ℝ) ^ (Nat.succ m + 10) = (31 : ℝ) ^ (m + 10) * 31 := by
        rw [heq, pow_succ]
      have h32 : (32 : ℝ) ^ (Nat.succ m + 10) = (32 : ℝ) ^ (m + 10) * 32 := by
        rw [heq, pow_succ]
      rw [h31, h32]
      nlinarith

theorem q29_k4_above (n : ℕ) (hn : 10 ≤ n) : 1 < q29A 4 n := by
  have hp : 4 * (31 : ℝ) ^ n + 40 < 3 * (32 : ℝ) ^ n := by
    simpa [Nat.sub_add_cancel hn] using q29_k4_power_bound (n - 10)
  have hden : 0 < (31 : ℝ) ^ n + 10 := by
    nlinarith [pow_pos (show (0 : ℝ) < 31 by norm_num) n]
  have hfrac : 8 < 6 * (32 : ℝ) ^ n / ((31 : ℝ) ^ n + 10) := by
    apply (lt_div_iff₀ hden).mpr
    nlinarith
  have ha : q29A 4 n = 6 * (32 : ℝ) ^ n / ((31 : ℝ) ^ n + 10) - 7 := by
    norm_num [q29A] <;> ring
  rw [ha]
  linarith

private theorem forty_power_ge_one (n : ℕ) : (1 : ℝ) ≤ 40 ^ n := by
  induction n with
  | zero => norm_num
  | succ n ih =>
      rw [pow_succ]
      nlinarith

theorem q29_k5_window (n : ℕ) (hn : 1 ≤ n) :
    -1 < q29A 5 n ∧ q29A 5 n < 1 := by
  have hz : (40 : ℝ) ≤ 40 ^ n := by
    cases n with
    | zero => omega
    | succ m =>
        rw [pow_succ]
        nlinarith [forty_power_ge_one m]
  have hden : 0 < (40 : ℝ) ^ n + 10 := by linarith
  have hlo : 4 < 6 * (40 : ℝ) ^ n / ((40 : ℝ) ^ n + 10) := by
    apply (lt_div_iff₀ hden).mpr
    nlinarith
  have hhi : 6 * (40 : ℝ) ^ n / ((40 : ℝ) ^ n + 10) < 6 := by
    apply (div_lt_iff₀ hden).mpr
    nlinarith
  have ha : q29A 5 n = 6 * (40 : ℝ) ^ n / ((40 : ℝ) ^ n + 10) - 5 := by
    norm_num [q29A] <;> ring
  rw [ha]
  constructor <;> linarith

private theorem q29_k6_power_bound (m : ℕ) :
    3 * (48 : ℝ) ^ (m + 19) < (51 : ℝ) ^ (m + 19) := by
  induction m with
  | zero => norm_num
  | succ m ih =>
      have hp : 0 < (51 : ℝ) ^ (m + 19) := pow_pos (by norm_num) _
      have heq : Nat.succ m + 19 = (m + 19) + 1 := by omega
      have h48 : (48 : ℝ) ^ (Nat.succ m + 19) = (48 : ℝ) ^ (m + 19) * 48 := by
        rw [heq, pow_succ]
      have h51 : (51 : ℝ) ^ (Nat.succ m + 19) = (51 : ℝ) ^ (m + 19) * 51 := by
        rw [heq, pow_succ]
      rw [h48, h51]
      nlinarith

theorem q29_k6_below (n : ℕ) (hn : 19 ≤ n) : q29A 6 n < -1 := by
  have hp : 3 * (48 : ℝ) ^ n < (51 : ℝ) ^ n := by
    simpa [Nat.sub_add_cancel hn] using q29_k6_power_bound (n - 19)
  have hden : 0 < (51 : ℝ) ^ n + 10 := by
    nlinarith [pow_pos (show (0 : ℝ) < 51 by norm_num) n]
  have hfrac : 6 * (48 : ℝ) ^ n / ((51 : ℝ) ^ n + 10) < 2 := by
    apply (div_lt_iff₀ hden).mpr
    nlinarith
  have ha : q29A 6 n = 6 * (48 : ℝ) ^ n / ((51 : ℝ) ^ n + 10) - 3 := by
    norm_num [q29A] <;> ring
  rw [ha]
  linarith

private theorem q29_k7_power_bound (m : ℕ) :
    3 * (56 : ℝ) ^ (m + 9) < (64 : ℝ) ^ (m + 9) := by
  induction m with
  | zero => norm_num
  | succ m ih =>
      have hp : 0 < (64 : ℝ) ^ (m + 9) := pow_pos (by norm_num) _
      have heq : Nat.succ m + 9 = (m + 9) + 1 := by omega
      have h56 : (56 : ℝ) ^ (Nat.succ m + 9) = (56 : ℝ) ^ (m + 9) * 56 := by
        rw [heq, pow_succ]
      have h64 : (64 : ℝ) ^ (Nat.succ m + 9) = (64 : ℝ) ^ (m + 9) * 64 := by
        rw [heq, pow_succ]
      rw [h56, h64]
      nlinarith

theorem q29_k7_window (n : ℕ) (hn : 9 ≤ n) :
    -1 < q29A 7 n ∧ q29A 7 n < 1 := by
  have hp : 3 * (56 : ℝ) ^ n < (64 : ℝ) ^ n := by
    simpa [Nat.sub_add_cancel hn] using q29_k7_power_bound (n - 9)
  have h56 : 0 < (56 : ℝ) ^ n := pow_pos (by norm_num) _
  have hden : 0 < (64 : ℝ) ^ n + 10 := by
    nlinarith [pow_pos (show (0 : ℝ) < 64 by norm_num) n]
  have hlo : 0 < 6 * (56 : ℝ) ^ n / ((64 : ℝ) ^ n + 10) := by
    exact div_pos (mul_pos (by norm_num) h56) hden
  have hhi : 6 * (56 : ℝ) ^ n / ((64 : ℝ) ^ n + 10) < 2 := by
    apply (div_lt_iff₀ hden).mpr
    nlinarith
  have ha : q29A 7 n = 6 * (56 : ℝ) ^ n / ((64 : ℝ) ^ n + 10) - 1 := by
    norm_num [q29A] <;> ring
  rw [ha]
  constructor <;> linarith

/-- k = 8의 극한 1도 위에서 접근하므로 정답 후보가 되지 않는다. -/
theorem q29_ge8_above (k n : ℕ) (hk : 8 ≤ k) : 1 < q29A (k : ℝ) n := by
  have hkR : (8 : ℝ) ≤ (k : ℝ) := by exact_mod_cast hk
  have hb1 : 0 < 8 * (k : ℝ) := by linarith
  have hb2 : 0 < (k : ℝ) ^ 2 + 15 := by nlinarith [sq_nonneg (k : ℝ)]
  have hden : 0 < ((k : ℝ) ^ 2 + 15) ^ n + 10 := by
    nlinarith [pow_pos hb2 n]
  have hfrac : 0 < 6 * (8 * (k : ℝ)) ^ n /
      (((k : ℝ) ^ 2 + 15) ^ n + 10) :=
    div_pos (mul_pos (by norm_num) (pow_pos hb1 n)) hden
  unfold q29A
  linarith

theorem q29_indicator_one
    (k : ℝ) (n : ℕ) (hleft : q29A k n < 1)
    (hright : -1 < q29A k (n + 1)) : q29B k n = 1 := by
  have hprod : (q29A k n - 1) * (q29A k (n + 1) + 1) < 0 :=
    mul_neg_of_neg_of_pos (by linarith) (by linarith)
  simp [q29B, hprod]

theorem q29_indicator_zero_below
    (k : ℝ) (n : ℕ) (hleft : q29A k n < -1)
    (hright : q29A k (n + 1) < -1) : q29B k n = 0 := by
  have hprod : 0 < (q29A k n - 1) * (q29A k (n + 1) + 1) :=
    mul_pos_of_neg_of_neg (by linarith) (by linarith)
  simp [q29B, not_lt_of_ge (le_of_lt hprod)]

theorem q29_indicator_zero_above
    (k : ℝ) (n : ℕ) (hleft : 1 < q29A k n)
    (hright : 1 < q29A k (n + 1)) : q29B k n = 0 := by
  have hprod : 0 < (q29A k n - 1) * (q29A k (n + 1) + 1) :=
    mul_pos (by linarith) (by linarith)
  simp [q29B, not_lt_of_ge (le_of_lt hprod)]

/-- 원문 수열에 대한 전 자연수 k의 고정 꼬리항 분류. -/
theorem q29_tail_classification (k n : ℕ) (hk : 1 ≤ k) (hn : 19 ≤ n) :
    q29B (k : ℝ) n = if k = 5 ∨ k = 7 then 1 else 0 := by
  by_cases hk8 : 8 ≤ k
  · have hb : q29B (k : ℝ) n = 0 :=
      q29_indicator_zero_above (k : ℝ) n
        (q29_ge8_above k n hk8) (q29_ge8_above k (n + 1) hk8)
    have hnot : ¬ (k = 5 ∨ k = 7) := by omega
    simp [hb, hnot]
  · have hcases : k = 1 ∨ k = 2 ∨ k = 3 ∨ k = 4 ∨ k = 5 ∨ k = 6 ∨ k = 7 := by
      omega
    rcases hcases with rfl | rfl | rfl | rfl | rfl | rfl | rfl
    · simpa using q29_indicator_zero_below 1 n (q29_k1_below n) (q29_k1_below (n + 1))
    · simpa using q29_indicator_zero_below 2 n (q29_k2_below n) (q29_k2_below (n + 1))
    · simpa using q29_indicator_zero_below 3 n (q29_k3_below n) (q29_k3_below (n + 1))
    · simpa using q29_indicator_zero_above 4 n
        (q29_k4_above n (by omega)) (q29_k4_above (n + 1) (by omega))
    · simpa using q29_indicator_one 5 n
        (q29_k5_window n (by omega)).2 (q29_k5_window (n + 1) (by omega)).1
    · simpa using q29_indicator_zero_below 6 n
        (q29_k6_below n hn) (q29_k6_below (n + 1) (by omega))
    · simpa using q29_indicator_one 7 n
        (q29_k7_window n (by omega)).2 (q29_k7_window (n + 1) (by omega)).1

def q29TailSum (k N : ℕ) : ℕ :=
  Finset.sum (Finset.range N) (fun i => q29B (k : ℝ) (i + 19))

theorem q29_tail_sum (k N : ℕ) (hk : 1 ≤ k) :
    q29TailSum k N = if k = 5 ∨ k = 7 then N else 0 := by
  induction N with
  | zero => simp [q29TailSum]
  | succ N ih =>
      unfold q29TailSum at *
      rw [Finset.sum_range_succ, ih]
      rw [q29_tail_classification k (N + 19) hk (by omega)]
      by_cases hc : k = 5 ∨ k = 7 <;> simp [hc]

/-- 음이 아닌 항의 급수에서 발산을 판정하는 꼬리 부분합의 비유계성. -/
theorem q29_unbounded_tail_iff (k : ℕ) (hk : 1 ≤ k) :
    (∀ M : ℕ, ∃ N : ℕ, M < q29TailSum k N) ↔ k = 5 ∨ k = 7 := by
  constructor
  · intro h
    by_contra hc
    obtain ⟨N, hN⟩ := h 0
    rw [q29_tail_sum k N hk, if_neg hc] at hN
    omega
  · intro hc M
    refine ⟨M + 1, ?_⟩
    rw [q29_tail_sum k (M + 1) hk, if_pos hc]
    omega

theorem q29_answer_sum : (5 : ℕ) + 7 = 12 := by norm_num

/-! ## 30번: 미분가능성으로 얻은 부호 제약과 적분 환산 -/

/--
A는 각 사분 구간의 ∫H, L과 R은 중앙 두 구간의 ∫xH이다.
원문의 H에서는 A > 0, L < R이고, π에서 미분가능하려면 s3 = -s2이다.
이 사실과 원문 적분의 모멘트 환산은 별도의 해석학적 증명이다.
-/
theorem q30_sign_selection
    (A L R s1 s2 s3 s4 : ℝ)
    (hA : 0 < A) (hLR : L < R)
    (hs1 : s1 = -1 ∨ s1 = 1)
    (hs2 : s2 = -1 ∨ s2 = 1)
    (hs4 : s4 = -1 ∨ s4 = 1)
    (hjoin : s3 = -s2)
    (harea : 0 < A * (s1 + s2 + s3 + s4))
    (hmoment : 0 < s2 * L + s3 * R) :
    s1 = 1 ∧ s2 = -1 ∧ s3 = 1 ∧ s4 = 1 := by
  subst s3
  rcases hs1 with rfl | rfl <;>
    rcases hs2 with rfl | rfl <;>
    rcases hs4 with rfl | rfl <;>
    norm_num at * <;>
    nlinarith

/-- u = cos²x로 치환한 뒤 원시함수의 끝점 값을 대입한 식. -/
def q30Moment : ℝ :=
  (1 / 2) * ((2 / 9) * ((2 : ℝ) ^ 3 - 1) - 1)

theorem q30_moment_arithmetic : q30Moment = (5 : ℝ) / 18 := by
  norm_num [q30Moment]

theorem q30_value_after_moment_reduction
    (A L R s1 s2 s3 s4 : ℝ)
    (hA : 0 < A) (hLR : L < R)
    (hs1 : s1 = -1 ∨ s1 = 1)
    (hs2 : s2 = -1 ∨ s2 = 1)
    (hs4 : s4 = -1 ∨ s4 = 1)
    (hjoin : s3 = -s2)
    (harea : 0 < A * (s1 + s2 + s3 + s4))
    (hmoment : 0 < s2 * L + s3 * R) :
    90 * ((s1 - 2 * s2 - s3 + s4) * q30Moment) = 75 := by
  obtain ⟨rfl, rfl, rfl, rfl⟩ :=
    q30_sign_selection A L R s1 s2 s3 s4 hA hLR hs1 hs2 hs4 hjoin harea hmoment
  norm_num [q30Moment]

end

end ExamCalculus

#print axioms ExamCalculus.q28_parameters_from_contact
#print axioms ExamCalculus.q29_tail_classification
#print axioms ExamCalculus.q29_unbounded_tail_iff
#print axioms ExamCalculus.q30_value_after_moment_reduction
