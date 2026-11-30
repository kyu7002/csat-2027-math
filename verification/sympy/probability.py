"""COM-12, PROB-28, PROB-29, PROB-30, GEO-28 파라미터 기반 정확 계산 모형."""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, product
from math import comb, factorial, prod
from typing import Any

import sympy as sp


def _test(name: str, condition: Any, detail: Any) -> dict[str, Any]:
    return {"name": name, "ok": bool(condition), "detail": str(detail)}


def arithmetic(p: dict[str, Any]) -> dict[str, Any]:
    l, r, u, v, h, n = (p[k] for k in ("left", "right", "early", "late", "gap", "target"))
    if not (0 < l < r and 0 < u < v and n > 0 and h > 0):
        raise ValueError("양의 부분합 차와 증가하는 첨자를 가정한 모형")
    a, d = sp.symbols("a d", real=True)
    term = lambda i: a + (i - 1) * d
    total = lambda k: k * (2 * a + (k - 1) * d) / 2
    roots = set()
    for sign in (1, -1):
        solutions = sp.linsolve([total(v) - total(u) + h, term(l) - sign * term(r)], (a, d))
        for pair in solutions:
            if any(x.free_symbols for x in pair):
                raise ValueError("해가 유일하게 정해지지 않는 가지")
            if term(l).subs({a: pair[0], d: pair[1]}) == abs(term(r).subs({a: pair[0], d: pair[1]})):
                roots.add(pair)
    if len(roots) != 1:
        raise ValueError("해가 없거나 둘 이상")
    first, diff = roots.pop()
    mid = Fraction(u + 1 + v, 2)
    center = -Fraction(h, v - u)
    if mid.denominator != 1 or not l < mid < r:
        raise ValueError("가운데 항의 부호를 비교할 수 없는 첨자")
    mirror = l + r - mid
    if mirror == mid or mirror < 1:
        raise ValueError("대칭인 두 항으로 공차를 정할 수 없음")
    shortcut_diff = 2 * center / (mid - mirror)
    shortcut_first = center - (mid - 1) * shortcut_diff
    answer = total(n).subs({a: first, d: diff})
    branch_eq = shortcut_diff == diff and shortcut_first == first
    ev = {
        "answer": answer,
        "center": str(center),
        "diff": str(diff),
        "first": str(first),
        "mirror_value": str(-center),
        "last": str(term(n).subs({a: first, d: diff})),
        "unique_pair": [str(first), str(diff)],
        "mirror_index": str(mirror),
        "mid_index": str(mid),
        "branch_equivalence": branch_eq,
        "parameters": p,
    }
    return {
        "answer": answer,
        "checks": [_test("branch_equivalence", branch_eq, "두 풀이 경로의 첫째항과 공차가 일치한다.")],
        "evidence": ev,
    }


def arrangements(p: dict[str, Any]) -> dict[str, Any]:
    def parse_card(tok: str) -> Fraction:
        return Fraction(tok)

    cards = tuple(parse_card(str(c)) for c in p["cards"])
    values = sorted(set(cards))
    if values != [Fraction(1, 2), 1, 2, 4] or len(cards) > 11:
        raise ValueError("지원하지 않는 값 또는 카드 수")
    if not p.get("indistinguishable", True) or not p.get("adjacent_rule", True):
        raise ValueError("인접한 모든 두 수와 같은 값 비구별을 전제로 함")
    counts = tuple(cards.count(x) for x in values)
    allowed = [[(x * y).denominator == 1 or x == y for y in values] for x in values]

    @lru_cache(None)
    def traverse(left: tuple[int, ...], previous: int) -> tuple[int, int]:
        if sum(left) == 0:
            return 1, 1
        total = valid = 0
        for i, n in enumerate(left):
            if n == 0:
                continue
            rest = tuple(x - (j == i) for j, x in enumerate(left))
            subtotal, subvalid = traverse(rest, i)
            total += subtotal
            if previous < 0 or allowed[previous][i]:
                valid += subvalid
        return total, valid

    total, valid = traverse(counts, -1)
    half, ones, twos, fours = counts
    gaps = twos + fours + 1
    by_gaps = {}
    for k in range(1, min(gaps, half) + 1):
        free = gaps - k
        ways = comb(ones + free - 1, ones) if free else int(ones == 0)
        by_gaps[k] = comb(gaps, k) * comb(half - 1, k - 1) * ways
    neutral = comb(twos + fours, fours)
    facts = {
        "total": total,
        "valid": valid,
        "cases": by_gaps,
        "neutral": neutral,
        "counts": counts,
        "forbidden": [
            (str(values[i]), str(values[j]))
            for i in range(4)
            for j in range(4)
            if not allowed[i][j]
        ],
    }
    return {
        "answer": valid,
        "checks": [
            _test(
                "전체 값 배열과 다항계수",
                total == factorial(len(cards)) // prod(map(factorial, counts)),
                counts,
            ),
            _test(
                "논리합의 두 방향과 동일한 반쪽 카드",
                facts["forbidden"] == [("1/2", "1"), ("1", "1/2")] and allowed[0][0],
                facts["forbidden"],
            ),
            _test("틈별 합과 앞 카드별 전수 계산", neutral * sum(by_gaps.values()) == valid, by_gaps),
        ],
        "evidence": facts,
    }


def variance(p: dict[str, Any]) -> dict[str, Any]:
    high, mid, low = p["outer"], p["middle"], 1
    if not high > mid > low or p["bound"] != 1:
        raise ValueError("분산이 1로 정해지는 대칭분포에 한함")
    a = sp.Symbol("a", real=True)
    b = sp.Rational(1, 2) - a - a * a
    v = 2 * (high**2 * a * a + mid**2 * b + low**2 * a)
    excess = mid**2 + 2 * (high**2 - mid**2) * a * a + 2 * (low**2 - mid**2) * a
    poly = sp.Poly(v, a)
    vertex = -poly.nth(1) / (2 * poly.nth(2))
    weight = b.subs(a, vertex)
    minv = v.subs(a, vertex)
    if minv <= 0 or vertex < 0 or weight < 0:
        raise ValueError("이차식의 꼭짓점이 확률 조건을 벗어남")
    ratio = 1 / minv
    bound_attained = (
        poly.nth(2) > 0
        and sp.expand(v - excess) == 0
        and sp.expand(v - minv - poly.nth(2) * (a - vertex) ** 2) == 0
    )
    answer = ratio.p + ratio.q
    ev = {
        "answer": answer,
        "k_sq": str(ratio),
        "a": str(vertex),
        "b": str(weight),
        "weights_sum": str(2 * (vertex**2 + vertex + weight)),
        "bound_attained": bound_attained,
        "parameters": p,
    }
    return {
        "answer": answer,
        "checks": [_test("bound_attained", bound_attained, "이차식 완전제곱의 꼭짓점에서 최댓값을 달성한다.")],
        "evidence": ev,
    }


def cards(p: dict[str, Any]) -> dict[str, Any]:
    lo, hi, size, pick, mod, cut, repeat, target, marked = (
        p[k] for k in ("low", "high", "size", "pick", "mod", "cut", "repeat", "target", "marked")
    )
    if size != hi - lo + 1 or not (1 <= pick <= size and mod > 0 and lo <= cut <= marked == hi):
        raise ValueError("카드의 범위나 가장 큰 카드의 조건을 다시 검토해야 함")
    if size > 15 or comb(size, pick) ** repeat > 250000 or not 1 <= repeat <= 8:
        raise ValueError("한 실행의 전수조사 한도 초과")
    draws = list(combinations(range(lo, hi + 1), pick))

    def increment(draw: tuple[int, ...]) -> int:
        return int(sum(draw) % mod == 0) + int(max(draw) >= cut)

    den = num = 0
    for history in product(draws, repeat=repeat):
        if sum(increment(draw) for draw in history) == target:
            den += 1
            num += all(marked in draw for draw in history)
    if den == 0:
        raise ValueError("조건 사건의 확률이 0")

    buckets: Counter[int] = Counter()
    marked_buckets: Counter[int] = Counter()
    groups = [[0, 0] for _ in range(3)]
    for m in range(lo + pick - 1, hi + 1):
        pairs = combinations(range(lo, m), pick - 1)
        divisible = sum((sum(pair) + m) % mod == 0 for pair in pairs)
        count = comb(m - lo, pick - 1)
        group = 0 if m < cut else 2 if m == marked else 1
        groups[group][0] += count
        groups[group][1] += divisible
        b = int(m >= cut)
        for extra, ways in [(0, count - divisible), (1, divisible)]:
            buckets[b + extra] += ways
            if m == marked:
                marked_buckets[b + extra] += ways

    def histories(freq: Counter[int]) -> int:
        dist = {0: 1}
        for _ in range(repeat):
            nxt: Counter[int] = Counter()
            for prev, ways in dist.items():
                for inc, cnt in freq.items():
                    nxt[prev + inc] += ways * cnt
            dist = nxt
        return dist.get(target, 0)

    prob = Fraction(num, den)
    set_bijection = len(set(draws)) == len(draws) == comb(size, pick)
    indep_counts = (histories(buckets), histories(marked_buckets)) == (den, num)

    table: Counter[tuple[bool, bool, bool]] = Counter()
    for draw in draws:
        a_ev = sum(draw) % mod == 0
        b_ev = max(draw) >= cut
        table[(a_ev, b_ev, marked in draw)] += 1

    joint_table = [
        {"A": a_ev, "B": b_ev, "contribution": int(a_ev) + int(b_ev), "contains_marked": mark, "count": n}
        for (a_ev, b_ev, mark), n in sorted(table.items())
    ]
    freq_list = [buckets[k] for k in range(3)]
    marked_freq_list = [marked_buckets[k] for k in range(3)]
    checks = [
        _test("set_bijection", set_bijection, "조합 표본공간 전단사"),
        _test("independent_counts", indep_counts, "생성함수 다항식 계수 일치"),
        _test(
            "분자와 분모에 쓰는 교차표",
            sum(table.values()) == len(draws)
            and sum(n for (_, _, mark), n in table.items() if mark) == sum(marked_freq_list),
            str(table),
        ),
    ]
    ev = {
        "answer": prob.numerator + prob.denominator,
        "den": den,
        "num": num,
        "prob": str(prob),
        "groups": groups,
        "freq": freq_list,
        "marked_freq": marked_freq_list,
        "universe": len(draws) ** repeat,
        "single": len(draws),
        "set_bijection": set_bijection,
        "independent_counts": indep_counts,
        "joint_table": joint_table,
        "parameters": p,
    }
    return {"answer": prob.numerator + prob.denominator, "checks": checks, "evidence": ev}


def _clip(poly: list[tuple[Fraction, Fraction]], level: Fraction) -> list[tuple[Fraction, Fraction]]:
    result = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        va, vb = a[0] + 2 * a[1] - level, b[0] + 2 * b[1] - level
        if va >= 0:
            result.append(a)
        if va * vb < 0:
            result.append(tuple(x + va / (va - vb) * (y - x) for x, y in zip(a, b)))  # type: ignore[arg-type]
    return result


def geometry(p: dict[str, Any]) -> dict[str, Any]:
    side = Fraction(p["side"])
    if p["hyp"] != side or p["rad"] != 2 or p["scale"] != 2 or p["weight"] != 2 or side <= 0:
        raise ValueError("직각이등변삼각형과 이 벡터 계수에 한해 검토함")
    c = side / 2
    level = side + Fraction(p["cut"]) / side
    poly = _clip([(Fraction(0), Fraction(0)), (-side, Fraction(0)), (side, 2 * side), (2 * side, 2 * side)], level)
    if not poly:
        raise ValueError("두 벡터 조건을 만족하는 점이 없음")

    def objective(point: tuple[Fraction, Fraction]) -> Fraction:
        x, y = point
        return (x - c) ** 2 + y * y - c * c

    def feasible(x: Fraction, y: Fraction) -> bool:
        return 0 <= y <= 2 * side and y - side <= x <= y and x + 2 * y >= level

    candidates = list(poly)
    if feasible(c, Fraction(0)):
        candidates.append((c, Fraction(0)))
    for a, b in zip(poly, poly[1:] + poly[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if dx or dy:
            k = min(Fraction(1), max(Fraction(0), ((c - a[0]) * dx - a[1] * dy) / (dx * dx + dy * dy)))
            candidates.append((a[0] + k * dx, a[1] + k * dy))
    largest = max(map(objective, poly))
    smallest = min(map(objective, candidates))
    k = (level - c) / 5
    x, y = c + k, 2 * k
    s, t = y / (2 * side), (y - x) / side
    min_attained = level >= c and feasible(x, y) and objective((x, y)) == smallest
    max_attained = level - 4 * side >= c and feasible(2 * side, 2 * side) and objective((2 * side, 2 * side)) == largest
    ans = largest + smallest
    ev = {
        "answer": sp.Rational(ans.numerator, ans.denominator),
        "maximum": str(largest),
        "minimum": str(smallest),
        "level": str(level),
        "foot_x": str(x),
        "foot_y": str(y),
        "s": str(s),
        "t": str(t),
        "distance_sq": str(5 * k * k),
        "vertices": [[str(vx), str(vy)] for vx, vy in poly],
        "min_attained": min_attained,
        "max_attained": max_attained,
        "parameters": p,
    }
    return {
        "answer": sp.Rational(ans.numerator, ans.denominator),
        "checks": [
            _test("min_attained", min_attained, "수선의 발이 가능 영역 내부에서 최솟값을 달성"),
            _test("max_attained", max_attained, "꼭짓점 (2*side, 2*side)에서 최댓값을 달성"),
        ],
        "evidence": ev,
    }


def evaluate(key: str, params: dict[str, Any]) -> dict[str, Any]:
    dispatch = {
        "COM-12": arithmetic,
        "PROB-28": arrangements,
        "PROB-29": variance,
        "PROB-30": cards,
        "GEO-28": geometry,
    }
    if key not in dispatch:
        raise ValueError(f"지원하지 않는 probability 문항: {key}")
    return dispatch[key](params)
