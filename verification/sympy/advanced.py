"""COM-21, CALC-28, CALC-29, CALC-30 파라미터 기반 정확 기호 검증 모형."""

from __future__ import annotations

import itertools
from typing import Any

import sympy as sp


def _check(name: str, predicate: Any, detail: Any) -> dict[str, Any]:
    return {"name": name, "ok": bool(predicate), "detail": str(detail)}


def _com21(p: dict[str, Any]) -> dict[str, Any]:
    lo, hi, jump = sp.Integer(p["lo"]), sp.Integer(p["hi"]), sp.Integer(p["jump"])
    at = sp.Integer(p["at"])
    gap = hi - lo
    if gap <= 0 or jump <= 0:
        raise ValueError("양의 도함수 차 모형은 정렬된 극값 경계가 필요합니다.")
    d, x = sp.symbols("d x", real=True)
    equation = 9 * gap**2 * d**2 * (gap - 3 * d) - jump
    roots = sorted(set(sp.Poly(equation, d).real_roots()))
    cases = []
    checks = []
    for root in roots:
        if not 0 < root < gap / 3:
            continue
        for negative_max in (True, False):
            if negative_max:
                critical, zero = lo, hi
                switch = lo + 3 * root
                level = gap**2 * (3 * root - gap)
                alpha, beta = lo, lo + 2 * root
            else:
                critical, zero = hi, lo
                switch = hi - 3 * root
                level = gap**2 * (gap - 3 * root)
                alpha, beta = hi - 2 * root, hi
            poly = (x - critical) ** 2 * (x - switch) + level
            diff = sp.diff(poly, x)
            minval, maxval = [poly.subs(x, z) for z in (beta, alpha)]
            actual_jump = (-level if negative_max else level) * diff.subs(x, switch)
            ordered = maxval < 0 and switch < zero if negative_max else minval > 0 and zero < switch
            checks.extend([
                _check(
                    "stationary_set_and_outer_zero",
                    sp.simplify(poly.subs(x, zero)) == 0
                    and ordered
                    and sp.expand(diff - 3 * (x - alpha) * (x - beta)) == 0,
                    f"critical points {alpha}, {beta}; root {zero}; switch {switch}",
                ),
                _check(
                    "jump_at_switch",
                    sp.simplify(actual_jump - jump) == 0,
                    f"left derivative minus right derivative = {actual_jump}",
                ),
            ])
            cases.append({
                "half_gap": root,
                "switch": switch,
                "function": sp.expand(poly),
                "at_target": poly.subs(x, at),
                "admissible": bool(switch > 0),
            })
    allowed = [c for c in cases if c["admissible"]]
    if len(allowed) != 1:
        raise ValueError(f"양수 전환점 a>0 조건을 만족하는 삼차함수가 유일하지 않습니다: {len(allowed)}")
    chosen = allowed[0]
    return {
        "answer": sp.simplify(chosen["at_target"]),
        "checks": checks,
        "evidence": {
            "half_gap": str(chosen["half_gap"]),
            "equation": str(sp.factor(equation)),
            "all_candidates": [{k: str(v) for k, v in c.items()} for c in cases],
        },
    }


def _calc28(p: dict[str, Any]) -> dict[str, Any]:
    h, shift = sp.Integer(p["height"]), sp.Integer(p["shift"])
    if not (
        h > 0
        and h == sp.Integer(p["kheight"])
        and sp.Integer(p["count"]) == 1
        and shift > 0
        and shift == sp.Integer(p["target"])
    ):
        raise ValueError("유일한 양수 높이와 도함수 평가점이 모형 가정과 일치해야 합니다.")
    bound = sp.Integer(p["bound"])
    u, t = sp.symbols("u t", real=True)
    profile = u * sp.exp(-u)
    scaled_deriv = sp.simplify(sp.diff(profile, u) * sp.exp(u))
    contacts = sp.polys.polytools.ground_roots(scaled_deriv, u)
    if len(contacts) != 1:
        raise ValueError("단일 접점을 인증할 수 없습니다.")
    contact = next(iter(contacts))
    a = sp.simplify(h / profile.subs(u, contact))
    if not 0 < a < sp.exp(bound) or not a < sp.exp(2):
        raise ValueError("유일 접점 매개변수가 상한 또는 전역 단조성 조건을 벗어납니다.")
    bk = contact + h
    b = sp.simplify(a * bk * sp.exp(-bk) / shift)
    k = sp.simplify(bk / b)
    f = t * (1 + a * sp.exp(-b * t))
    local_slope = sp.simplify(sp.diff(f, t).subs(t, k))
    factor = (1 - u) * sp.exp(-u)
    sign_of_factor_deriv = sp.simplify(sp.diff(factor, u) * sp.exp(u))
    global_min = sp.simplify(1 + a * factor.subs(u, 2))
    checks = [
        _check(
            "single_peak_and_open_ends",
            scaled_deriv == 1 - u and sp.limit(profile, u, 0, dir="+") == 0 and sp.limit(profile, u, sp.oo) == 0,
            f"u={contact}, maximum={profile.subs(u, contact)}",
        ),
        _check(
            "global_derivative_bound",
            sign_of_factor_deriv == u - 2 and global_min > 0,
            f"global minimum of f' is {global_min}",
        ),
        _check(
            "input_output_and_derivative",
            sp.simplify(f.subs(t, contact / b) - k) == 0
            and sp.simplify(f.subs(t, k) - k - shift) == 0
            and local_slope > 0,
            f"f(contact/b)={k}; f(k)=k+{shift}; f'(k)={local_slope}",
        ),
    ]
    return {
        "answer": sp.factor(h / b + 1 - 1 / local_slope),
        "checks": checks,
        "evidence": {"contact_u": str(contact), "a": str(a), "b": str(b), "k": str(k), "fprime_at_k": str(local_slope)},
    }


def _calc29(p: dict[str, Any]) -> dict[str, Any]:
    nums = {k: sp.Integer(v) for k, v in p.items()}
    if any(v <= 0 for v in nums.values()):
        raise ValueError("양의 정수 수열 모형은 모든 계수가 양수여야 합니다.")
    lower, upper = -nums["lower"], nums["upper"]
    cutoff = max(1, int(sp.ceiling((upper + nums["intercept"]) / nums["slope"])))
    if cutoff > 10000:
        raise ValueError("계수 변경이 지원되는 정확 분류 범위를 초과합니다.")
    rows, hits = [], []
    for k in range(1, cutoff):
        base = k * k + nums["offset"]
        ratio = nums["base"] * k / base
        horizontal = nums["slope"] * k - nums["intercept"]
        if ratio > 1:
            lim, side, eventual = sp.oo, "diverges to +infinity", 0
        else:
            lim = horizontal + (nums["factor"] if ratio == 1 else 0)
            direction = -1 if ratio == 1 else 1
            side = "below" if direction < 0 else "above"
            left = sp.sign(lim - upper) if lim != upper else direction
            right = sp.sign(lim - lower) if lim != lower else direction
            eventual = int(bool(left * right < 0))
        rows.append([k, str(ratio), str(lim), side, eventual])
        if eventual:
            hits.append(k)
    checks = [
        _check(
            "infinite_tail_in_k",
            nums["slope"] * cutoff - nums["intercept"] >= upper and nums["factor"] > 0,
            f"k >= {cutoff}: a_n > {upper} for all n",
        ),
        _check(
            "partition_of_all_natural_k",
            [row[0] for row in rows] == list(range(1, cutoff)),
            f"classified 1..{cutoff - 1} and all larger k analytically",
        ),
    ]

    def pair(k: int, n: int) -> Any:
        base = k * k + nums["offset"]
        return nums["factor"] * (nums["base"] * k) ** n / (base**n + nums["extra"]) + nums["slope"] * k - nums["intercept"]

    sample = [[k, int(bool((pair(k, 100) - upper) * (pair(k, 101) - lower) < 0))] for k in range(1, cutoff + 1)]
    return {
        "answer": sp.Integer(sum(hits)),
        "checks": checks,
        "evidence": {
            "divergent_k": ",".join(map(str, hits)),
            "classification": rows,
            "all_larger_from": cutoff,
            "sample_only_n100": sample,
        },
    }


def _calc30(p: dict[str, Any]) -> dict[str, Any]:
    c = sp.Integer(p["coefficient"])
    multiplier = sp.Integer(p["multiplier"])
    if c <= 0:
        raise ValueError("양의 계수가 필요합니다.")
    area = 1 if p["area_sign"] == ">" else -1
    moment = 1 if p["moment_sign"] == ">" else -1
    patterns = [
        ss
        for ss in itertools.product((-1, 1), repeat=4)
        if ss[2] == -ss[1] and area * sum(ss) > 0 and moment * (-ss[1]) > 0
    ]
    if len(patterns) != 1:
        raise ValueError("부호 조건이 단일 구간 부호 패턴을 선택하지 못합니다.")
    u = sp.symbols("u", real=True)
    t = sp.symbols("t", positive=True)
    density = sp.sin(t) * (sp.sqrt(1 + c * sp.cos(t) ** 2) - 1)
    first_order = sp.limit(density / t, t, 0, dir="+")
    second_order = sp.limit(density.subs(t, sp.pi / 2 - t) / t**2, t, 0, dir="+")
    antiderivative = (1 + c * u**2) ** sp.Rational(3, 2) / (3 * c) - u**2 / 2
    quarter = sp.simplify(antiderivative.subs(u, 1) - antiderivative.subs(u, 0))
    ss = patterns[0]
    weights = (1, -2, -1, 1)
    total = sum(a * b for a, b in zip(ss, weights))
    checks = [
        _check(
            "orders_at_the_join_points",
            first_order > 0 and second_order == c / 2,
            f"linear coefficient {first_order}, quadratic coefficient {second_order}",
        ),
        _check(
            "weighted_reflection",
            sp.trigsimp(density.subs(t, 2 * sp.pi - t) + density) == 0,
            "|sin| has equal magnitudes at t and 2π−t; their weights differ by 2(t−π)<0",
        ),
        _check(
            "quarter_antiderivative",
            sp.simplify(sp.diff(antiderivative, u) - u * (sp.sqrt(1 + c * u**2) - 1)) == 0 and quarter > 0,
            f"exact quarter moment {quarter}",
        ),
    ]
    return {
        "answer": sp.simplify(multiplier * total * quarter),
        "checks": checks,
        "evidence": {
            "quarter_moment": str(quarter),
            "arc_signs": list(ss),
            "target_multiplier_of_quarter": total,
        },
    }


def evaluate(key: str, params: dict[str, Any]) -> dict[str, Any]:
    dispatch = {"COM-21": _com21, "CALC-28": _calc28, "CALC-29": _calc29, "CALC-30": _calc30}
    if key not in dispatch:
        raise ValueError(f"지원하지 않는 advanced 문항: {key}")
    return dispatch[key](params)
