"""공통 4점 6문항(COM-09, 10, 11, 13, 14, 15)의 SymPy 기호 모형 및 TeX 분수 조건 파서."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

import sympy as sp


# TeX에서 중괄호 없는 인자는 1자리 토큰, 중괄호 안은 부호 포함 다자리 정수.
_ARG = r"(?:\{[ \t]*([+-]?[0-9]+)[ \t]*\}|([0-9]))"
_FRACTION = re.compile(r"[ \t]*([+-]?)[ \t]*\\frac[ \t]*" + _ARG + r"[ \t]*" + _ARG + r"[ \t]*")
_COSINE_FIELD = re.compile(r"\$[ \t]*\\cos[ \t]+C[ \t]*=")
_SLOPE_FIELD = re.compile(r"기울기가[ \t]+\$")


@dataclass(frozen=True)
class ParsedFraction:
    literal: str
    leading_sign: int
    numerator: int
    denominator: int

    @property
    def value(self) -> sp.Rational:
        return sp.Rational(self.leading_sign * self.numerator, self.denominator)

    def evidence(self) -> dict[str, Any]:
        return {
            "literal": self.literal,
            "leading_sign": self.leading_sign,
            "numerator": self.numerator,
            "denominator": self.denominator,
            "value": str(self.value),
        }


class FractionOutsideModel(ValueError):
    def __init__(self, message: str, fraction: ParsedFraction) -> None:
        super().__init__(f"{message} (입력값 {fraction.value})")
        self.fraction = fraction


def _captures(pattern: str, text: str) -> tuple[sp.Integer, ...]:
    found = re.search(pattern, text)
    if found is None:
        raise ValueError("현재 조건 스니펫의 수식을 이 모형으로 읽을 수 없습니다.")
    return tuple(sp.Integer(value) for value in found.groups())


def condition_fraction(snippet: str, field: re.Pattern[str]) -> ParsedFraction:
    matches = list(field.finditer(snippet))
    if len(matches) != 1 or snippet.count("$") % 2:
        raise ValueError("해당 조건은 한 곳에 있어야 하며 수식의 시작과 끝이 짝을 이루어야 합니다.")
    start = matches[0].end()
    opening = snippet.rfind("$", 0, start)
    if snippet.count("$", 0, opening) % 2:
        raise ValueError("분수 조건이 본문에 있어 수식으로 읽을 수 없습니다.")
    stop = snippet.find("$", start)
    if stop == -1:
        raise ValueError("분수 조건의 닫는 수식 기호를 찾을 수 없습니다.")
    literal = snippet[start:stop]
    match = _FRACTION.fullmatch(literal)
    if match is None:
        raise ValueError(f"분수 전체를 읽을 수 없습니다: {literal!r}")
    sign, top_group, top_token, bottom_group, bottom_token = match.groups()
    numerator, denominator = int(top_group or top_token), int(bottom_group or bottom_token)
    if denominator == 0:
        raise ValueError("분모가 0인 분수는 정의되지 않습니다.")
    return ParsedFraction(literal, -1 if sign == "-" else 1, numerator, denominator)


def _claim(name: str, condition: Any, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": bool(condition), "detail": detail}


def right_sign(poly: sp.Poly, point: Any) -> sp.Integer:
    """우측 근방에서의 부호(중근 포함)를 판정한다."""
    for order in range(poly.degree() + 1):
        term = poly.diff((0, order)).eval(point) if order else poly.eval(point)
        if term.is_positive:
            return sp.Integer(1)
        if term.is_negative:
            return sp.Integer(-1)
        if term.is_zero is not True:
            raise ValueError("다항식의 근에서 한쪽 부호를 정확히 판정할 수 없습니다.")
    raise ValueError("영다항식의 부호 몫은 정의되지 않습니다.")


def abs_integral(poly: sp.Poly, lo: Any, hi: Any) -> tuple[Any, list[Any], list[tuple[Any, Any, Any, Any]]]:
    """모든 실근에서 구간을 분할하여 절댓값 적분을 정확히 계산한다."""
    if hi <= lo or poly.is_zero:
        raise ValueError("양의 길이 구간과 영다항식이 아닌 입력이 필요합니다.")
    roots = sorted(set(poly.real_roots()))
    edges = [lo, *(r for r in roots if lo < r < hi), hi]
    primitive = poly.integrate()
    segments = []
    for lft, rgt in zip(edges, edges[1:]):
        sign = right_sign(poly, lft)
        delta = sp.simplify(primitive.eval(rgt) - primitive.eval(lft))
        segments.append((lft, rgt, sign, delta))
    return sp.simplify(sum(sign * delta for _, _, sign, delta in segments)), roots, segments


def motion(p: dict[str, Any]) -> dict[str, Any]:
    a, b, c = map(sp.Integer, p["v_coeffs"])
    lo, hi = sp.Integer(p["t_lo"]), sp.Integer(p["t_hi"])
    if lo < 0:
        raise ValueError("원문의 시각 범위 밖입니다.")
    t = sp.Symbol("t", real=True)
    poly = sp.Poly(a * t**2 + b * t + c, t)
    distance, roots, segments = abs_integral(poly, lo, hi)
    displacement = sum(seg[3] for seg in segments)
    return {
        "answer": distance,
        "checks": [
            _claim(
                "절댓값 적분의 분할",
                segments[0][0] == lo
                and segments[-1][1] == hi
                and all(not any(x < r < y for r in roots) for x, y, _, _ in segments),
                "다항식의 전체 실근 목록으로 닫힌 시간 구간을 나눴다.",
            ),
            _claim(
                "구간마다 구한 거리",
                all(sign * delta >= 0 for _, _, sign, delta in segments) and distance >= abs(displacement),
                "각 구간의 변위에 속도의 부호를 곱해 양의 길이를 더했다.",
            ),
        ],
        "evidence": {
            "real_roots": [str(r) for r in roots],
            "segments": [[str(v) for v in seg] for seg in segments],
            "displacement": str(displacement),
            "distance": str(distance),
        },
    }


def _triangle_compute(u: sp.Integer, v: sp.Integer, area_pi: sp.Integer, fraction: ParsedFraction) -> dict[str, Any]:
    cosine = fraction.value
    if not 0 <= cosine < 1:
        raise FractionOutsideModel("이 모형에서 다루는 코사인 값은 0 이상 1 미만입니다.", fraction)
    if min(u, v, area_pi) <= 0:
        raise ValueError("이 모형에서는 양의 비와 반지름 및 0≤cos C<1을 사용합니다.")
    scale_sq = u**2 + v**2 - 2 * u * v * cosine
    c_sq = 4 * area_pi * (1 - cosine**2)
    k_sq = c_sq / scale_sq
    length = sp.simplify(u * sp.sqrt(k_sq))
    a, b, c = length, v * sp.sqrt(k_sq), sp.sqrt(c_sq)
    return {
        "answer": length,
        "checks": [
            _claim(
                "유일한 양의 길이",
                k_sq > 0 and length > 0 and sp.simplify(length**2 - u**2 * k_sq) == 0,
                "양수인 비례상수에 대해 제곱근의 양의 값만 남긴다.",
            ),
            _claim(
                "삼각형의 존재",
                (u - v) ** 2 < scale_sq < (u + v) ** 2,
                "세 번째 변은 나머지 두 변의 길이 차보다 길고 합보다 짧다.",
            ),
            _claim(
                "원래 두 조건 역대입",
                sp.simplify((a * a + b * b - c * c) / (2 * a * b) - cosine) == 0
                and sp.simplify(c * c / (4 * (1 - cosine**2)) - area_pi) == 0,
                "재구성한 세 변에서 끼인각의 코사인과 외접원 반지름의 제곱을 각각 복원했다.",
            ),
        ],
        "evidence": {
            "fraction": fraction.evidence(),
            "scale_sq": str(scale_sq),
            "circumradius_sq": str(area_pi),
            "k_sq": str(k_sq),
            "BC_sq": str(sp.simplify(length**2)),
        },
    }


def triangle(snippet: str) -> dict[str, Any]:
    """TeX 분수 조건 스니펫으로부터 COM-10 모형을 계산한다."""
    u, v = _captures(r"\\sin A:\\sin B=(\d+):(\d+)", snippet)
    fraction = condition_fraction(snippet, _COSINE_FIELD)
    (area_pi,) = _captures(r"외접원의 넓이가 \$(\d+)\\pi\$", snippet)
    return _triangle_compute(u, v, area_pi, fraction)


def tangent(p: dict[str, Any]) -> dict[str, Any]:
    power = sp.Integer(p["power"])
    m, b = sp.Integer(p["line_slope"]), sp.Integer(p["line_intercept"])
    at = sp.Integer(p["point_x"])
    f_at = sp.Integer(p.get("f_at", at))
    asked = sp.Integer(p.get("asked_x", at))
    if not (at == f_at == asked == 1 and power > 0):
        raise ValueError("접점과 구하는 도함수의 입력이 1인 문제를 다룹니다.")
    x = sp.Symbol("x", real=True)
    f = sp.Function("f")
    value, slope = sp.symbols("value slope", real=True)
    derivative = sp.diff(x**power * f(x), x)
    slope_eq = derivative.subs(x, at).subs(
        {sp.Subs(sp.Derivative(f(x), x), x, at): slope, f(at): value},
        simultaneous=True,
    )
    for sub in slope_eq.atoms(sp.Subs):
        if isinstance(sub.expr, sp.Derivative) and sub.point == (at,):
            slope_eq = slope_eq.xreplace({sub: slope})
    f1 = m * at + b
    polynomial = sp.Poly(slope_eq.subs(value, f1) - m, slope)
    if polynomial.degree() != 1:
        raise ValueError("접점 조건과 곱의 미분에서 유일한 일차식을 얻지 못했습니다.")
    result = -polynomial.nth(0) / polynomial.nth(1)
    example = f1 + result * (x - at)
    residual = sp.Poly(x**power * example - (m * x + b), x)
    return {
        "answer": result,
        "checks": [
            _claim(
                "임의 함수의 곱의 미분",
                sp.simplify(slope_eq - (power * value + slope)) == 0,
                "기호함수 f에 곱의 미분을 적용한 뒤 접점에서의 함숫값과 미분계수만 남겼다.",
            ),
            _claim(
                "가정을 만족하는 다항식 존재",
                residual.rem(sp.Poly((x - at) ** 2, x)).is_zero,
                "구성한 일차다항식에서 곡선과 접선의 차가 (x−1)²으로 나누어진다.",
            ),
        ],
        "evidence": {
            "contact_value": str(f1),
            "product_slope": str(slope_eq),
            "slope_coefficient": str(polynomial.nth(1)),
            "witness": str(example),
        },
    }


def abs_statements(p: dict[str, Any]) -> dict[str, Any]:
    x = sp.Symbol("x", real=True)
    a, mid, b = sp.Integer(p["lo"]), sp.Integer(p["mid"]), sp.Integer(p["hi"])
    a1, test_a, stated = sp.Integer(p["a1"]), sp.Integer(p["test_a"]), sp.Integer(p["stated_a"])
    coeff_b, test_b = sp.Integer(p["coeff_b"]), sp.Integer(p["test_b"])
    coeff_c = sp.Integer(p["coeff_c"])
    conclusion_x = sp.Integer(p.get("conclusion_x", mid))
    if not (a < mid < b and 2 * mid == a + b and mid == conclusion_x):
        raise ValueError("길이가 같은 두 구간의 중점을 쓰는 명제에 한합니다.")
    fa, fb, fc = -x + a1, x * x - coeff_b * x, x * x * (x - coeff_c)
    g_a = abs_integral(sp.Poly(fa - test_a, x), a, b)[0]
    g_b = abs_integral(sp.Poly(fb - test_b, x), a, b)[0]

    def signed(f_expr: Any) -> Any:
        primitive = sp.Poly(f_expr, x).integrate()
        return 2 * primitive.eval(mid) - primitive.eval(a) - primitive.eval(b)

    middle_value = fc.subs(x, mid)
    g_c = abs_integral(sp.Poly(fc - middle_value, x), a, b)[0]
    derivative = sp.Poly(sp.diff(fc, x), x)
    critical = derivative.real_roots()
    if any(a < z < b for z in critical) or derivative.eval((a + b) / 2) >= 0:
        raise ValueError("ㄷ의 해당 삼차함수는 이번 단조성 모형 밖에 있습니다.")
    truth = [g_a == stated, g_b == signed(fb), bool(middle_value < fc.subs(x, conclusion_x))]
    return {
        "answer": ", ".join(label for label, holds in zip("ㄱㄴㄷ", truth) if holds),
        "checks": [
            _claim(
                "실근에 따른 절댓값 분할",
                g_a >= 0 and g_b >= 0 and g_c >= 0,
                "각 다항식에서 높이를 빼고 모든 실근으로 적분 구간을 나눴다.",
            ),
            _claim(
                "ㄷ의 실제 등호 반례",
                g_c == signed(fc) and middle_value == fc.subs(x, conclusion_x),
                "도함수의 실근과 부호로 감소성을 확인하고 중점 높이의 절댓값 적분을 직접 계산했다.",
            ),
        ],
        "evidence": {
            "a_integral": str(g_a),
            "b_integral": str(g_b),
            "b_signed": str(signed(fb)),
            "c_minimum": str(g_c),
            "only_height": str(middle_value),
            "critical_points": [str(v) for v in critical],
            "truth": truth,
        },
    }


def _logarithms_compute(
    sf: sp.Integer,
    bf: sp.Integer,
    sg: sp.Integer,
    bg: sp.Integer,
    px: sp.Integer,
    py: sp.Integer,
    slope: ParsedFraction,
    r_slope: sp.Integer,
    intercept: sp.Integer,
    slope_g: sp.Integer,
    power: sp.Integer,
    a_gt_1: bool,
) -> dict[str, Any]:
    if not a_gt_1:
        raise ValueError("단조 증가와 교점 유일성을 보장하는 밑 조건(a>1)이 없습니다.")
    if r_slope >= 0 or slope_g == r_slope:
        raise ValueError("직선의 방향 및 무게중심 조건을 다시 모델링해야 합니다.")
    qx, qy = px + sf - sg, py + bg - bf
    if px + sf != 1 or py != bf or qx == px or py != r_slope * px + intercept:
        raise ValueError("평행이동한 점 또는 P를 지나는 직선이 주어진 조건과 달라졌습니다.")
    if (qy - py) / (qx - px) != slope.value:
        raise FractionOutsideModel("평행이동으로 얻은 두 점을 잇는 직선의 기울기가 조건과 다릅니다.", slope)
    rx = (py + qy + intercept - slope_g * (px + qx)) / (slope_g - r_slope)
    ry = r_slope * rx + intercept
    argument, exponent = rx + sg, ry - bg
    if argument <= 0 or exponent == 0:
        raise ValueError("로그 정의역 또는 밑의 유일성이 확보되지 않습니다.")
    base = argument ** (1 / exponent)
    if base <= 1:
        raise ValueError("교점에서 복원한 밑이 a>1을 만족하지 않습니다.")
    twice_area = (qx - px) * (ry - py) - (qy - py) * (rx - px)
    return {
        "answer": sp.simplify(base**power),
        "checks": [
            _claim(
                "교점과 정의역",
                qx + sg == 1 and qy == bg and argument > 0 and sp.simplify(base**exponent - argument) == 0,
                "첫 교점의 로그 진수는 1이고 두 번째 교점은 구한 양의 밑의 거듭제곱식에 들어맞는다.",
            ),
            _claim(
                "실제 삼각형과 무게중심",
                twice_area != 0 and py + qy + ry == slope_g * (px + qx + rx),
                "세 점이 일직선에 놓이지 않고 좌표 평균이 주어진 직선 위에 있다.",
            ),
        ],
        "evidence": {
            "fraction": slope.evidence(),
            "Q": [str(qx), str(qy)],
            "R": [str(rx), str(ry)],
            "log_argument": str(argument),
            "log_exponent": str(exponent),
            "base": str(base),
            "twice_oriented_area": str(twice_area),
        },
    }


def logarithms(snippet: str) -> dict[str, Any]:
    """TeX 분수 조건 스니펫으로부터 COM-14 모형을 계산한다."""
    if "$(a>1)$" not in snippet:
        raise ValueError("단조 증가와 교점 유일성을 보장하는 밑 조건이 없습니다.")
    sf, bf, sg, bg = _captures(
        r"f\(x\)=\\log_a\(x([+-]\d+)\)([+-]\d+)\$, \$g\(x\)=\\log_a\(x([+-]\d+)\)([+-]\d+)",
        snippet,
    )
    px, py = _captures(r"위의 점 P\$\(([+-]?\d+),([+-]?\d+)\)", snippet)
    slope = condition_fraction(snippet, _SLOPE_FIELD)
    r_slope, intercept = _captures(r"직선 \$y=([+-]?\d+)x([+-]\d+)\$", snippet)
    (slope_g,) = _captures(r"무게중심이 직선 \$y=([+-]?\d+)x", snippet)
    (power,) = _captures(r"\$a\^(\d+)\$의 값", snippet)
    return _logarithms_compute(sf, bf, sg, bg, px, py, slope, r_slope, intercept, slope_g, power, True)


def jumps(p: dict[str, Any]) -> dict[str, Any]:
    a, b = sp.Integer(p["f_a"]), sp.Integer(p["f_b"])
    k, d = sp.Integer(p["g_slope"]), sp.Integer(p["g_bias"])
    index = int(p["target_index"])
    if not p.get("right_limit", True) or not p.get("square_composite", True) or index < 1:
        raise ValueError("우극한과 제곱 합성 및 최종 대입 대상을 다시 확인해야 합니다.")
    x = sp.Symbol("x", real=True)
    f = sp.Poly(x**3 + a * x**2 + b * x, x)
    roots = f.real_roots(multiple=False)
    jump_points = []
    boundaries = {}
    for r, mult in roots:
        if r <= 0:
            continue
        right = right_sign(f, r)
        left = (-1) ** mult * right
        vals = (sp.simplify((k * r + d) * left), sp.simplify((k * r + d) * right))
        boundaries[str(r)] = [str(s) for s in vals]
        if vals[0] != vals[1]:
            jump_points.extend([-sp.sqrt(r), sp.sqrt(r)])
    jump_points.sort()
    if len(jump_points) < index:
        raise ValueError("이 입력에서는 요구된 순번의 불연속점이 없습니다.")
    u = jump_points[index - 1]
    g_value = sp.simplify((k * u + d) * right_sign(f, u))
    return {
        "answer": sp.simplify(len(jump_points) + g_value),
        "checks": [
            _claim(
                "우극한으로 정한 경계값",
                all(f.eval(r) == 0 for r, _ in roots),
                "각 실근에서 처음으로 0이 아닌 도함수의 부호가 바로 오른쪽의 부호를 준다.",
            ),
            _claim(
                "제곱 합성의 경계와 순번",
                0 not in jump_points
                and len(jump_points) == len(set(jump_points))
                and all(-r in jump_points for r in jump_points),
                "양의 근 양옆의 극한 차이와 두 제곱근을 조사했다. 0에서는 양쪽 모두 원함수의 우극한을 본다.",
            ),
        ],
        "evidence": {
            "boundary_values": boundaries,
            "g_at_zero": str(d * right_sign(f, sp.Integer(0))),
            "jump_points": [str(z) for z in jump_points],
            "ordered_input": str(u),
            "g_at_requested_input": str(g_value),
        },
    }


def evaluate(key: str, params: dict[str, Any]) -> dict[str, Any]:
    if key == "COM-10":
        return triangle(params["condition_snippet"])
    if key == "COM-14":
        return logarithms(params["condition_snippet"])
    functions = {
        "COM-09": motion,
        "COM-11": tangent,
        "COM-13": abs_statements,
        "COM-15": jumps,
    }
    if key not in functions:
        raise ValueError(f"지원하지 않는 common_a 문항: {key}")
    return functions[key](params)
