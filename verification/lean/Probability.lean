import Mathlib

/-!
2027 CSAT mathematical verification.
Adapted from the attached, previously uncompiled draft; compiled and corrected
in this edition. See README.md for exact scope, trust boundary and invocation.
-/

set_option maxRecDepth 100000
set_option maxHeartbeats 0

namespace CSATAudit.Probability

/-! ## 28번: 값이 같은 카드를 구분하지 않는 목록 모델 -/

abbrev Card28 := Fin 4

/-- 라벨 0, 1, 2, 3은 각각 원문의 1/2, 1, 2, 4를 뜻한다.
두 배한 카드 값은 각각 1, 2, 4, 8이다. -/
def doubledValue28 (c : Card28) : Nat := 2 ^ c.val

/-- 카드 값은 모두 양수이다. 따라서 곱이 자연수인 조건은
두 배한 값들의 곱이 4로 나누어떨어지는 조건과 같다. -/
def adjacent28 (a b : Card28) : Bool :=
  decide ((doubledValue28 a * doubledValue28 b) % 4 = 0 ∨ a = b)

theorem adjacency_truth_table28 :
    ∀ a b : Card28,
      adjacent28 a b = true ↔
        ¬ ((a = 0 ∧ b = 1) ∨ (a = 1 ∧ b = 0)) := by
  decide

/-- 남은 카드의 개수별로 서로 다른 첫 라벨을 한 번씩 선택한다.
fuel을 매 단계 1씩 줄이므로 구조적으로 종료한다. -/
def arrange28 : Nat → Nat → Nat → Nat → Nat → List (List Card28)
  | 0, a, b, c, d => if a + b + c + d = 0 then [[]] else []
  | n + 1, a, b, c, d =>
      (if a = 0 then [] else
        (arrange28 n (a - 1) b c d).map (fun w => (0 : Card28) :: w)) ++
      (if b = 0 then [] else
        (arrange28 n a (b - 1) c d).map (fun w => (1 : Card28) :: w)) ++
      (if c = 0 then [] else
        (arrange28 n a b (c - 1) d).map (fun w => (2 : Card28) :: w)) ++
      (if d = 0 then [] else
        (arrange28 n a b c (d - 1)).map (fun w => (3 : Card28) :: w))

def words28 : List (List Card28) := arrange28 9 2 3 3 1

def originalCounts28 (w : List Card28) : Bool :=
  decide (w.length = 9 ∧ w.count 0 = 2 ∧ w.count 1 = 3 ∧
    w.count 2 = 3 ∧ w.count 3 = 1)

def obeysAdjacency28 (w : List Card28) : Bool :=
  (w.zip w.tail).all (fun p => adjacent28 p.1 p.2)

def accepted28 : List (List Card28) := words28.filter obeysAdjacency28

theorem generated_count28 : words28.length = 5040 := by
  native_decide

theorem generated_words_have_original_counts28 :
    words28.all originalCounts28 = true := by
  native_decide

/-- 유한 계산이지만 목록 길이의 제곱에 비례하는 비교를 포함할 수 있다. -/
theorem generated_words_are_distinct28 : words28.Nodup := by
  native_decide

theorem accepted_count28 : accepted28.length = 800 := by
  native_decide

/-- 수작업 풀이의 두 경우에 대응하는 수치 확인. -/
theorem gap_count_arithmetic28 :
    4 * (5 * Nat.choose 6 3 + Nat.choose 5 2 * Nat.choose 5 2) = 800 := by
  decide

/-! ## 29번: 확률표의 전체 대수 제약과 최댓값 -/

def mean29 (k a b : ℝ) : ℝ :=
  (-3 * k) * a ^ 2 + (-2 * k) * b + (-k) * a +
    k * a + (2 * k) * b + (3 * k) * a ^ 2

theorem mean_zero29 (k a b : ℝ) : mean29 k a b = 0 := by
  unfold mean29
  ring

/-- 평균이 0인 위 확률표의 E[X²]. -/
def variance29 (k a b : ℝ) : ℝ :=
  18 * k ^ 2 * a ^ 2 + 8 * k ^ 2 * b + 2 * k ^ 2 * a

theorem second_moment_formula29 (k a b : ℝ) :
    (-3 * k) ^ 2 * a ^ 2 + (-2 * k) ^ 2 * b + (-k) ^ 2 * a +
      k ^ 2 * a + (2 * k) ^ 2 * b + (3 * k) ^ 2 * a ^ 2 =
        variance29 k a b := by
  unfold variance29
  ring

/-- sigma의 비음성과 제곱 관계도 명시하여 표준편차를 모델링한다. -/
def feasible29 (k a b sigma : ℝ) : Prop :=
  0 < k ∧ 0 ≤ a ∧ 0 ≤ b ∧
    2 * a ^ 2 + 2 * b + 2 * a = 1 ∧
    0 ≤ sigma ∧ sigma ^ 2 = variance29 k a b ∧
    1 ≤ variance29 k a b ∧ variance29 k a b ≤ sigma

theorem variance_eq_one29 {k a b sigma : ℝ}
    (h : feasible29 k a b sigma) : variance29 k a b = 1 := by
  rcases h with ⟨hk, ha, hb, hnorm, hsigma, hsquare, hlower, hupper⟩
  have hsigma_ge : 1 ≤ sigma := le_trans hlower hupper
  have hsigma_le : sigma ≤ 1 := by
    by_contra hnot
    have hgt : 1 < sigma := by linarith
    have hproduct : 0 < sigma * (sigma - 1) :=
      mul_pos (by linarith) (by linarith)
    nlinarith
  have heq : sigma = 1 := le_antisymm hsigma_le hsigma_ge
  nlinarith

theorem complete_square29 {k a b : ℝ}
    (hnorm : 2 * a ^ 2 + 2 * b + 2 * a = 1) :
    variance29 k a b =
      k ^ 2 * (10 * (a - 3 / 10) ^ 2 + 31 / 10) := by
  have hb : b = 1 / 2 - a ^ 2 - a := by linarith
  unfold variance29
  rw [hb]
  ring

theorem upper_bound29 {k a b sigma : ℝ}
    (h : feasible29 k a b sigma) : k ^ 2 ≤ 10 / 31 := by
  have hvar : variance29 k a b = 1 := variance_eq_one29 h
  have hnorm : 2 * a ^ 2 + 2 * b + 2 * a = 1 := h.2.2.2.1
  have hid := complete_square29 (k := k) hnorm
  have hproduct : 0 ≤ 10 * k ^ 2 * (a - 3 / 10) ^ 2 :=
    mul_nonneg (mul_nonneg (by norm_num) (sq_nonneg k))
      (sq_nonneg (a - 3 / 10))
  nlinarith

theorem upper_bound_attained29 :
    ∃ k a b sigma : ℝ,
      feasible29 k a b sigma ∧ k ^ 2 = 10 / 31 := by
  have hsq : (Real.sqrt (10 / 31 : ℝ)) ^ 2 = 10 / 31 :=
    Real.sq_sqrt (by norm_num)
  have hpos : 0 < Real.sqrt (10 / 31 : ℝ) :=
    Real.sqrt_pos.2 (by norm_num)
  have hvar : variance29 (Real.sqrt (10 / 31)) (3 / 10) (11 / 100) = 1 := by
    unfold variance29
    rw [hsq]
    norm_num
  refine ⟨Real.sqrt (10 / 31), 3 / 10, 11 / 100, 1, ?_, hsq⟩
  unfold feasible29
  refine ⟨hpos, ?_, ?_, ?_, ?_, ?_, ?_, ?_⟩ <;> (try rw [hvar]) <;> norm_num

theorem reduced_fraction29 : Nat.Coprime 31 10 ∧ 31 + 10 = 41 := by
  decide

/-! ## 30번: 20가지 한 시행과 8000가지 세 시행 -/

abbrev Draw30 := Nat × Nat × Nat
abbrev Outcome30 := Draw30 × Draw30 × Draw30

/-- 한 시행의 세 수는 작은 순서로 기록한다. -/
def draws30 : List Draw30 :=
  (List.range 6).flatMap (fun i =>
    (List.range 6).flatMap (fun j =>
      (List.range 6).filterMap (fun k =>
        if i < j ∧ j < k then some (i + 1, j + 1, k + 1) else none)))

abbrev validDraw30 (d : Draw30) : Prop :=
  1 ≤ d.1 ∧ d.1 < d.2.1 ∧ d.2.1 < d.2.2 ∧ d.2.2 ≤ 6

theorem number_of_draws30 : draws30.length = 20 := by
  decide

theorem draws_are_distinct30 : draws30.Nodup := by
  decide

theorem generated_draws_are_valid30 :
    draws30.all (fun d => decide (validDraw30 d)) = true := by
  decide

/-- 1~6에서 고른 모든 서로 다른 세 수를 작은 순서로 적으면 목록에 존재한다. -/
theorem sorted_draw_completeness30 :
    ∀ i j k : Fin 6, i.val < j.val → j.val < k.val →
      (i.val + 1, j.val + 1, k.val + 1) ∈ draws30 := by
  decide

def eventA30 (d : Draw30) : Bool :=
  decide ((d.1 + d.2.1 + d.2.2) % 3 = 0)

def eventB30 (d : Draw30) : Bool := decide (5 ≤ d.2.2)

def containsSix30 (d : Draw30) : Bool := decide (d.2.2 = 6)

def score30 (d : Draw30) : Nat :=
  (if eventA30 d then 1 else 0) + (if eventB30 d then 1 else 0)

def outcomes30 : List Outcome30 :=
  draws30.flatMap (fun d1 =>
    draws30.flatMap (fun d2 =>
      draws30.map (fun d3 => (d1, d2, d3))))

def condition30 (o : Outcome30) : Bool :=
  decide (score30 o.1 + score30 o.2.1 + score30 o.2.2 = 4)

def allContainSix30 (o : Outcome30) : Bool :=
  containsSix30 o.1 && containsSix30 o.2.1 && containsSix30 o.2.2

def conditioned30 : List Outcome30 := outcomes30.filter condition30

def favorable30 : List Outcome30 := conditioned30.filter allContainSix30

theorem sample_space_count30 : outcomes30.length = 8000 := by
  native_decide

theorem denominator_count30 : conditioned30.length = 2808 := by
  native_decide

theorem numerator_count30 : favorable30.length = 432 := by
  native_decide

def conditionalRatio30 : ℚ :=
  (favorable30.length : ℚ) / (conditioned30.length : ℚ)

theorem conditional_ratio30 : conditionalRatio30 = 2 / 13 := by
  unfold conditionalRatio30
  rw [numerator_count30, denominator_count30]
  norm_num

theorem reduced_fraction30 : Nat.Coprime 13 2 ∧ 13 + 2 = 15 := by
  decide

end CSATAudit.Probability

#print axioms CSATAudit.Probability.accepted_count28
#print axioms CSATAudit.Probability.upper_bound29
#print axioms CSATAudit.Probability.upper_bound_attained29
#print axioms CSATAudit.Probability.conditional_ratio30
