"""COM-20, COM-22, GEO-29, GEO-30 파라미터 기반 정확 기호 검증 모형."""

from __future__ import annotations

import re
from typing import Any

import sympy as sp


def _check(name: str, assertion: Any, detail: Any) -> dict[str, Any]:
    return {"name": name, "ok": bool(assertion), "detail": str(detail)}


def _zero(expr: Any) -> bool:
    return sp.simplify(expr) == 0


def _pack(value: Any, checks: list[dict[str, Any]], **evidence: Any) -> dict[str, Any]:
    return {
        "answer": sp.simplify(value),
        "checks": checks,
        "evidence": {k: str(v) for k, v in evidence.items()},
    }


def centered_secant(p: dict[str, Any]) -> dict[str, Any]:
    coeff, shift = sp.Integer(p["coeff"]), sp.Integer(p["shift"])
    if coeff != 2 or shift <= 0:
        raise ValueError("상수 음의 기울기를 갖는 대칭 할선 모형만 지원합니다.")
    num, den = sp.Integer(p["slope_sum_num"]), sp.Integer(p["slope_sum_den"])
    copy_num, copy_den = sp.Integer(p.get("copy_num", num)), sp.Integer(p.get("copy_den", den))
    if den <= 0 or copy_den <= 0 or num <= 0:
        raise ValueError("기울기 합은 양수여야 합니다.")
    slope_sum = num / den
    qa, qb, qc = sp.Integer(p["qa"]), sp.Integer(p["qb"]), sp.Integer(p["qc"])
    factor, target = sp.Integer(p["factor"]), sp.Integer(p["target"])
    if target <= 1:
        raise ValueError("b > 1 조건이 필요합니다.")
    slope = -2 * shift
    d = sp.sqrt(slope_sum / (slope_sum - 2 * slope))
    q = 1 - d
    a_over_b = sp.simplify((-slope * d) / sp.sin(sp.pi * q))
    b = sp.Symbol("b", positive=True)
    x1, x2 = b * q, b * (1 + d)
    y1, y2 = -slope * b * d, slope * b * d
    c = sp.expand(y1 - x1**2 + coeff * (b + shift) * x1)

    def parabola(xv: Any) -> Any:
        return xv * xv - coeff * (b + shift) * xv + c

    checks = [
        _check(
            "domain_and_slope",
            0 < d < 1 and a_over_b > 0 and _zero(y1 / x1 + y2 / x2 - slope_sum),
            f"0 < d={d} < 1, a/b={a_over_b}",
        ),
        _check(
            "duplicated_fill_in_conditions",
            copy_num / copy_den == slope_sum
            and _zero(qa * q * q - qb * q + qc)
            and _zero(qa * (1 + d) ** 2 - qb * (1 + d) + qc),
            f"q={q}, other root={1 + d}; select q<1",
        ),
        _check(
            "original_curve_and_collinearity_witness",
            all(_zero(parabola(xv) - yv) and _zero(a_over_b * b * sp.sin(sp.pi * xv / b) - yv) for xv, yv in [(x1, y1), (x2, y2)])
            and _zero(y2 * (x1 - b) - y1 * (x2 - b)),
            f"A=({x1},{y1}), B=({x2},{y2}), c={c}",
        ),
    ]
    return _pack(
        factor * (slope + q + target * a_over_b),
        checks,
        normalized_d=d,
        secant_slope=slope,
        first_abscissa_ratio=q,
        amplitude_ratio=a_over_b,
        parabola_constant=c,
        slope_sum=slope_sum,
        h_input=target,
    )


def _counts(n: int) -> tuple[int, int, int]:
    return tuple((n + 2 - i) // 3 for i in range(3))  # type: ignore[return-value]


def periodic_sum(p: dict[str, Any]) -> dict[str, Any]:
    near, far = int(p["near"]), int(p["far"])
    if far - near != 3 or near % 3 != 0:
        raise ValueError("두 이동 주기가 3항 주기 모형으로 환원되지 않습니다.")
    terms = [(int(c), int(idx)) for c, idx in p["terms"]]
    rhs1 = int(p["rhs1"])
    nsum, rhs2 = int(p["nsum"]), int(p["rhs2"])
    nlog, base, log_target = int(p["nlog"]), int(p["base"]), int(p["log_target"])
    nend = int(p["nend"])

    coeffs = [0, 0, 0]
    for coeff, idx in terms:
        if idx < 1:
            raise ValueError("수열의 첨자는 1 이상이어야 합니다.")
        coeffs[(idx - 1) % 3] += coeff
    nx, ny, nz = _counts(nsum)
    lx, ly, lz = _counts(nlog)
    if not (coeffs[0] == coeffs[1] and nx == ny and lx == ly and lx > 0 and base > 1):
        raise ValueError("합 조건이 대칭 쌍 모형으로 축약되지 않습니다.")
    mat = sp.Matrix([[coeffs[0], coeffs[2]], [nx, nz]])
    if mat.det() == 0:
        raise ValueError("두 선형 합 조건으로 변수가 결정되지 않습니다.")
    pair_sum, z = mat.inv() * sp.Matrix([rhs1, rhs2])
    if z <= 0 or nend < 1:
        raise ValueError("양수 항과 양의 합 길이가 필요합니다.")
    product = sp.simplify((sp.Integer(base) ** log_target / z**lz) ** sp.Rational(1, lx))
    disc = sp.simplify(pair_sum**2 - 4 * product)
    if disc < 0:
        raise ValueError("실수 초기 쌍이 존재하지 않습니다.")
    x, y = (sp.simplify((pair_sum + sign * sp.sqrt(disc)) / 2) for sign in (1, -1))
    if min(x, y) <= 0:
        raise ValueError("모든 항이 양수인 수열이 존재하지 않습니다.")
    pairs = [(x, y, z), (y, x, z)]

    def direct_answer(seq_terms: tuple[Any, Any, Any], length: int) -> Any:
        return sp.simplify(sum(1 / (seq_terms[i % 3] * seq_terms[(i + 1) % 3]) for i in range(length)))

    values = [direct_answer(t, nend) for t in pairs]
    if not _zero(values[0] - values[1]):
        raise ValueError("허용되는 두 초기 순서가 서로 다른 답을 줍니다.")

    def meets(seq_terms: tuple[Any, Any, Any]) -> bool:
        linear = sum(c_ * seq_terms[(idx - 1) % 3] for c_, idx in terms)
        return (
            _zero(linear - rhs1)
            and _zero(sum(seq_terms[k % 3] for k in range(nsum)) - rhs2)
            and _zero((seq_terms[0] * seq_terms[1]) ** lx * seq_terms[2] ** lz - sp.Integer(base) ** log_target)
        )

    bcounts = _counts(nend)
    boundary = [direct_answer(t, 3 * (nend // 3) + 2) for t in pairs]
    checks = [
        _check(
            "existence_both_orders",
            all(meets(t) for t in pairs),
            f"x,y={x},{y}; z={z}; periods {near},{far} are multiples of 3",
        ),
        _check(
            "positive_log_and_root_choice",
            _zero(x * y - product) and min(x, y, z) > 0,
            f"log counts={(lx, ly, lz)}, xy={product}",
        ),
        _check(
            "last_terms_and_symmetry",
            _zero(values[0] - values[1]) and sum(bcounts) == nend,
            f"counts of xy,yz,zx at {nend}: {bcounts}",
        ),
        _check(
            "order_sensitive_boundary",
            disc == 0 or not _zero(boundary[0] - boundary[1]),
            f"at 3m+2 the two admissible values are {boundary[0]}, {boundary[1]}",
        ),
    ]
    return _pack(
        values[0],
        checks,
        xy=product,
        pair_sum=pair_sum,
        z=z,
        initial_orders=pairs,
        sum_counts=(nx, ny, nz),
        log_counts=(lx, ly, lz),
        reciprocal_counts=bcounts,
        boundary_order_values=boundary,
    )


def conic_distance(p: dict[str, Any]) -> dict[str, Any]:
    factor = sp.Integer(p["factor"])
    distance = sp.Integer(p["distance"])
    upper = sp.Integer(p["upper"])
    if factor <= 2 or distance <= 0 or upper <= 0:
        raise ValueError("지원하지 않는 쌍곡선 가지 또는 양수가 아닌 거리")
    t = 2 * factor / (factor + 2)
    fx = t * t / 2
    fy = -sp.sqrt(t * t - fx * fx)
    semi_c = sp.Rational(1, 2)
    semi_a = (t - 1) / 2
    semi_b = sp.sqrt(semi_c**2 - semi_a**2)
    positive_slope = sp.simplify(semi_b / semi_a)
    unit_distance = sp.simplify(abs(semi_b * (fx - semi_c) - semi_a * fy) / semi_c)
    s = sp.simplify(distance / unit_distance)
    param_p = sp.simplify(t * t * s / 4)
    ax = s - param_p
    ay = sp.sqrt(4 * param_p * ax)
    checks = [
        _check(
            "focal_ratio_and_vertex",
            1 < t < 2 and semi_a > 0 and _zero(factor * (semi_c - semi_a) - t),
            f"BF/AF={t}, BC/AF={semi_c - semi_a}",
        ),
        _check(
            "original_parabola_and_focus_witness",
            ax > 0 and ay > 0 and s < upper * param_p and _zero((ax - param_p) ** 2 + ay**2 - s**2)
            and _zero(4 * param_p**2 + ay**2 - (s * t) ** 2),
            f"p={param_p}; A=({ax},{ay}), B=({-param_p},{ay}), F=({param_p},0)",
        ),
        _check(
            "positive_asymptote_distance",
            positive_slope > 0 and fy < 0 and _zero((fx - 1) ** 2 + fy**2 - 1) and _zero(s * unit_distance - distance),
            f"slope={positive_slope}, distance/AF={unit_distance}",
        ),
    ]
    perpendicular = _zero(fx + positive_slope * fy)
    if factor == 8:
        checks.append(
            _check(
                "perpendicular_shortcut",
                perpendicular and _zero(3 * unit_distance - 2 - t),
                f"BF slope={fy / fx}, positive asymptote slope={positive_slope}",
            )
        )
    return _pack(
        s * (2 + t),
        checks,
        slope_asymptote=positive_slope,
        bf_over_af=t,
        distance_over_af=unit_distance,
        actual_af=s,
        focal_parameter=param_p,
        bf_perpendicular_to_asymptote=perpendicular,
    )


def _radical(value: str) -> Any:
    match = re.fullmatch(r"(\d+)(?:\\sqrt(?:\{(\d+)\}|(\d)))?", value)
    if not match:
        raise ValueError(f"지원하지 않는 근호 길이 표현: {value}")
    coeff, braced, plain = match.groups()
    return sp.Integer(coeff) * sp.sqrt(sp.Integer(braced or plain or 1))


def sphere_projection(p: dict[str, Any]) -> dict[str, Any]:
    R = _radical(p["R"])
    h = _radical(p["OH"])
    ab = _radical(p["AB"])
    bc = _radical(p["BC"])
    if not 0 < h < R:
        raise ValueError("절단면이 비퇴화 원을 이루어야 합니다.")
    cut = sp.sqrt(R * R - h * h)
    if ab != 2 * cut or not 0 < bc < ab:
        raise ValueError("지름과 서로 다른 세 점 조건을 만족해야 합니다.")
    x = sp.simplify(cut - bc**2 / (2 * cut))
    r2 = sp.simplify(cut**2 - x**2)
    r = sp.sqrt(r2)
    if not (0 < r < 2 * R):
        raise ValueError("축 단면에서 두 구가 서로 다른 두 점에서 만나야 합니다.")
    rho2 = sp.simplify(r2 * (1 - r2 / (4 * R**2)))
    t = sp.simplify(R - r2 / (2 * R))
    ratio = sp.simplify(h / R)
    area = sp.simplify(rho2 * ratio)
    if area.is_Rational is not True or area <= 0:
        raise ValueError("정사영 넓이 계수가 유리수가 아닙니다.")
    numerator, denominator = sp.fraction(area)
    ds = sp.Matrix([x, r, -h])
    axis_point = t * ds / R
    E = sp.Matrix([r, -x, 0]) / cut
    X = axis_point + sp.sqrt(rho2) * E
    checks = [
        _check(
            "two_reflected_configurations",
            all(_zero(x * x + yy * yy + h * h - R * R) and _zero((x - cut) ** 2 + yy * yy - bc * bc) for yy in (r, -r))
            and r > 0
            and h > 0,
            f"C=({x},±{r},{h}), D=({x},±{r},-{h}); tangent radius={r}",
        ),
        _check(
            "nondegenerate_circle_and_witness",
            rho2 > 0
            and _zero(ds.dot(E))
            and _zero(E.dot(E) - 1)
            and _zero(X.dot(X) - R * R)
            and _zero((X - ds).dot(X - ds) - r2),
            f"center-axis coordinate t={t}, rho²={rho2}; explicit point X=K+rho E",
        ),
        _check("independent_axial_radius", _zero(R**2 - t**2 - rho2), f"R²-t²={R**2 - t**2}"),
        _check(
            "projection_and_reduced_fraction",
            _zero(abs(ds[2]) / R - ratio) and sp.gcd(numerator, denominator) == 1,
            f"|cos(theta)|={ratio}, A/pi={area}, gcd={sp.gcd(numerator, denominator)}",
        ),
    ]
    return _pack(
        numerator + denominator,
        checks,
        radius_sq=rho2,
        tangent_radius_sq=r2,
        projected_area_over_pi=area,
        cosine=ratio,
        axis_coordinate=t,
        center_D=tuple(ds),
        positive_point_on_both_spheres=tuple(map(sp.simplify, X)),
    )


MODELS = {
    "COM-20": centered_secant,
    "COM-22": periodic_sum,
    "GEO-29": conic_distance,
    "GEO-30": sphere_projection,
}


def evaluate(key: str, params: dict[str, Any]) -> dict[str, Any]:
    if key not in MODELS:
        raise ValueError(f"지원하지 않는 geometry_sequence 문항: {key}")
    return MODELS[key](params)
