"""COM-10 및 COM-14의 TeX 분수 조건 파서 독립 회귀 테스트 (원문 지문 전사 없이 조건 스니펫 기반)."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import sympy as sp

from common_a import FractionOutsideModel, logarithms, triangle


def require(condition: bool, message: Any) -> None:
    if not condition:
        raise AssertionError(message)


def as_sympy(number: Fraction) -> sp.Rational:
    return sp.Rational(number.numerator, number.denominator)


def triangle_square(cosine: Fraction, radius_sq: int) -> Fraction:
    # 독립 참조식: 사인법칙·코사인법칙에서 AC, AB를 소거한 BC²
    return 36 * radius_sq * (1 - cosine**2) / (25 - 24 * cosine)


def check_item(item: str, snippet: str, mutation: dict[str, Any], upper_model: Any) -> dict[str, Any]:
    is_triangle = item == "COM-10"
    if not is_triangle and item != "COM-14":
        raise ValueError(item)
    fn = triangle if is_triangle else logarithms
    token = r"\frac13" if is_triangle else r"-\frac16"
    require(snippet.count(token) == 1 and snippet.count(mutation["old"]) == 1, item + " 조건 스니펫")
    changed = snippet.replace(mutation["old"], mutation["new"])
    cases = []

    def check(
        label: str,
        text: str,
        parts: tuple[int, int, int] | None = None,
        *,
        direct: str = "calculated",
        gate: str = "unknown",
        reason: str | None = None,
        radius_sq: int = 17,
        expected_root: Any = None,
    ) -> None:
        where = f"{item} {label}"
        expected: dict[str, Any] = {"direct": direct, "upper": gate}
        if parts is not None:
            sign, numerator, denominator = parts
            rational = Fraction(sign * numerator, denominator)
            expected.update(
                leading_sign=sign,
                numerator=numerator,
                denominator=denominator,
                value=str(rational),
            )
        if reason:
            expected["reason_contains"] = reason
        try:
            result = fn(text)
        except FractionOutsideModel as exc:
            seen: dict[str, Any] = {"status": "outside_model", "fraction": exc.fraction.evidence(), "reason": str(exc)}
        except ValueError as exc:
            seen = {"status": "rejected", "reason": str(exc)}
        else:
            require(all(c["ok"] for c in result["checks"]), where + " 내부 계산")
            seen = {
                "status": "calculated",
                "fraction": result["evidence"]["fraction"],
                "answer": str(result["answer"]),
            }
        require(seen["status"] == direct, (where, expected, seen))
        if reason:
            require(reason in seen["reason"], (where, reason, seen))
        if parts is not None:
            parsed = seen["fraction"]
            for key in ("leading_sign", "numerator", "denominator", "value"):
                require(parsed[key] == expected[key], (where, key, expected, parsed))
        if direct == "calculated":
            if is_triangle:
                square = triangle_square(rational, radius_sq)
                answer = result["answer"]
                seen["BC_squared"] = result["evidence"]["BC_sq"]
                expected["BC_squared"] = str(square)
                require(
                    answer > 0 and answer**2 == as_sympy(square) and seen["BC_squared"] == str(square),
                    (where, square, seen),
                )
            else:
                expected_root = sp.Rational(7, 2)
            if expected_root is not None:
                expected["answer"] = str(expected_root)
                require(sp.simplify(result["answer"] - expected_root) == 0, (where, expected, seen))
        upper = upper_model(item, text, snippet, changed)
        require(upper["status"] == gate, (where, "상위 경로", upper))
        if gate == "passed":
            require(upper["answer"] == seen["answer"], (where, upper, seen))
        else:
            require("answer" not in upper, (where, upper))
        if text == snippet:
            admission = "reviewed_original"
        elif text == changed:
            admission = "registered_change"
            if gate == "unknown":
                require(reason in upper["error"], (where, "등록한 조건의 모형 범위", upper))
        else:
            admission = "unregistered"
            require(gate == "unknown" and "조건 변경 범위를 벗어남" in upper["error"], (where, "미등록 입력의 거부", upper))
        upper_record = {k: upper[k] for k in ("status", "answer", "error") if k in upper}
        upper_record["admission"] = admission
        seen["answer_check"] = "passed" if direct == "calculated" else "not_run"
        cases.append({
            "case": label,
            "input_snippet": text,
            "expected": expected,
            "direct": seen,
            "upper": upper_record,
            "match": "passed",
        })

    if is_triangle:
        check("원본 조건", snippet, (1, 1, 3), gate="passed", expected_root=4 * sp.sqrt(2))
        check("등록한 외접원 넓이 변경", changed, (1, 1, 3), gate="passed", radius_sq=34, expected_root=sp.Integer(8))
        variant = snippet.replace(token, r"\frac{1}{30}")
        require(triangle_square(Fraction(1, 30), 17) == Fraction(15283, 605), "독립 계산식과 제곱값 대조")
        check("분모 30 회귀 테스트", variant, (1, 1, 30), expected_root=sp.sqrt(76415) / 55)
        supported = [
            (r"\frac{1}{3}", (1, 1, 3)),
            (r"\frac{12}{35}", (1, 12, 35)),
            (r"\frac1{30}", (1, 1, 30)),
            (r"\frac{2}7", (1, 2, 7)),
            (r" + \frac { +10 } { 30 } ", (1, 10, 30)),
            ("\\frac\t1\t3", (1, 1, 3)),
            (r"-\frac{-1}{30}", (-1, -1, 30)),
            (r"\frac{-2}{-6}", (1, -2, -6)),
            (r"\frac03", (1, 0, 3)),
        ]
        for literal, parts in supported:
            check(literal, snippet.replace(token, literal), parts)
        for literal, parts in [
            (r"-\frac13", (-1, 1, 3)),
            (r"\frac{1}{-3}", (1, 1, -3)),
            (r"\frac33", (1, 3, 3)),
            (r"\frac43", (1, 4, 3)),
        ]:
            check(literal, snippet.replace(token, literal), parts, direct="outside_model", reason="코사인")
    else:
        check("원본 조건", snippet, (-1, 1, 6), gate="passed")
        check("등록한 로그의 밑 변경", changed, direct="rejected", reason="밑 조건")
        for literal, parts in [
            (r"\frac{-1}{6}", (1, -1, 6)),
            (r"+\frac{1}{-6}", (1, 1, -6)),
            (r" - \frac {10} {60} ", (-1, 10, 60)),
        ]:
            check(literal, snippet.replace(token, literal), parts)
        for literal, parts in [(r"-\frac{1}{60}", (-1, 1, 60)), (r"+\frac16", (1, 1, 6))]:
            check(literal, snippet.replace(token, literal), parts, direct="outside_model", reason="기울기")

    for literal in (
        r"\frac130",
        r"\frac{1}{3}0",
        r"\frac{1}{30}+0",
        r"\frac{1}{3",
        r"\frac1{3 0}",
        r"\frac{}{30}",
        r"\frac{- 1}{30}",
        r"\frac1-3",
        r"\frac{1.0}{3}",
        r"\frac{１}{３}",
        r"1/30",
        r"\dfrac13",
    ):
        check(literal, snippet.replace(token, literal), direct="rejected", reason="전체를 읽을 수 없습니다")
    check("분모 0", snippet.replace(token, r"\frac{1}{0}"), direct="rejected", reason="분모가 0")
    check("닫는 수식 기호 누락", snippet.replace(token + "$", token), direct="rejected", reason="짝")
    check(
        "조건 중복",
        snippet + " " + (r"$\cos C=\frac13$" if is_triangle else r"기울기가 $-\frac16$"),
        direct="rejected",
        reason="한 곳",
    )
    return {"item": item, "status": "passed", "case_count": len(cases), "cases": cases}
