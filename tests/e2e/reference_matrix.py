"""Opaque-Box reference oracle for 2027 & 2026 CSAT Mathematics E2E tests.

Contains only structural IDs, point allocations, official answer choices,
mathematical answers, verification classifications, theorem/diagram mappings,
and non-sensitive mathematical normalization helpers. Contains zero problem stems,
zero cropped problem images, zero local paths, and zero internal audit phrases.
"""
from __future__ import annotations

import re

ITEM_ORDER_2027: list[str] = (
    [f"COM-{i:02d}" for i in range(1, 23)]
    + [f"PROB-{i:02d}" for i in range(23, 31)]
    + [f"CALC-{i:02d}" for i in range(23, 31)]
    + [f"GEO-{i:02d}" for i in range(23, 31)]
)

SECTIONS_2027: dict[str, dict[str, int | str]] = {
    "COM": {"name": "공통", "start": 1, "end": 22, "points": 74},
    "PROB": {"name": "확률과 통계", "start": 23, "end": 30, "points": 26},
    "CALC": {"name": "미적분", "start": 23, "end": 30, "points": 26},
    "GEO": {"name": "기하", "start": 23, "end": 30, "points": 26},
}

ITEMS_2027: dict[str, dict[str, object]] = {
    "COM-01": {"points": 2, "section": "COM", "answer_value": "$2$", "odd": 2, "even": 2, "odd_page": 1, "even_page": 21, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-02": {"points": 2, "section": "COM", "answer_value": "$10$", "odd": 5, "even": 5, "odd_page": 1, "even_page": 21, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-03": {"points": 3, "section": "COM", "answer_value": "$27$", "odd": 3, "even": 3, "odd_page": 1, "even_page": 21, "has_choices": True, "alts_count": 1, "has_diag": False, "has_dd": False},
    "COM-04": {"points": 3, "section": "COM", "answer_value": "$4$", "odd": 4, "even": 4, "odd_page": 1, "even_page": 21, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-05": {"points": 3, "section": "COM", "answer_value": "$6$", "odd": 1, "even": 1, "odd_page": 2, "even_page": 22, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-06": {"points": 3, "section": "COM", "answer_value": "$11$", "odd": 1, "even": 1, "odd_page": 2, "even_page": 22, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-07": {"points": 3, "section": "COM", "answer_value": "$28$", "odd": 2, "even": 4, "odd_page": 2, "even_page": 22, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-08": {"points": 3, "section": "COM", "answer_value": "$8$", "odd": 3, "even": 3, "odd_page": 3, "even_page": 23, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-09": {"points": 4, "section": "COM", "answer_value": "$12$", "odd": 4, "even": 2, "odd_page": 3, "even_page": 23, "has_choices": True, "alts_count": 0, "has_diag": True, "has_dd": False},
    "COM-10": {"points": 4, "section": "COM", "answer_value": "$4\\sqrt2$", "odd": 2, "even": 2, "odd_page": 3, "even_page": 23, "has_choices": True, "alts_count": 0, "has_diag": True, "has_dd": False},
    "COM-11": {"points": 4, "section": "COM", "answer_value": "$15$", "odd": 5, "even": 5, "odd_page": 4, "even_page": 24, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-12": {"points": 4, "section": "COM", "answer_value": "$72$", "odd": 3, "even": 3, "odd_page": 4, "even_page": 24, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-13": {"points": 4, "section": "COM", "answer_value": "ㄱ, ㄴ", "odd": 2, "even": 2, "odd_page": 5, "even_page": 25, "has_choices": True, "alts_count": 1, "has_diag": True, "has_dd": False},
    "COM-14": {"points": 4, "section": "COM", "answer_value": "$\\frac72$", "odd": 4, "even": 4, "odd_page": 5, "even_page": 25, "has_choices": True, "alts_count": 1, "has_diag": True, "has_dd": False},
    "COM-15": {"points": 4, "section": "COM", "answer_value": "$8$", "odd": 3, "even": 3, "odd_page": 6, "even_page": 26, "has_choices": True, "alts_count": 1, "has_diag": True, "has_dd": False},
    "COM-16": {"points": 3, "section": "COM", "answer_value": "2", "odd": 2, "even": 2, "odd_page": 6, "even_page": 26, "has_choices": False, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-17": {"points": 3, "section": "COM", "answer_value": "20", "odd": 20, "even": 20, "odd_page": 6, "even_page": 26, "has_choices": False, "alts_count": 1, "has_diag": False, "has_dd": False},
    "COM-18": {"points": 3, "section": "COM", "answer_value": "5", "odd": 5, "even": 5, "odd_page": 7, "even_page": 27, "has_choices": False, "alts_count": 0, "has_diag": False, "has_dd": False},
    "COM-19": {"points": 3, "section": "COM", "answer_value": "31", "odd": 31, "even": 31, "odd_page": 7, "even_page": 27, "has_choices": False, "alts_count": 0, "has_diag": True, "has_dd": False},
    "COM-20": {"points": 4, "section": "COM", "answer_value": "169", "odd": 169, "even": 169, "odd_page": 7, "even_page": 27, "has_choices": False, "alts_count": 1, "has_diag": True, "has_dd": True},
    "COM-21": {"points": 4, "section": "COM", "answer_value": "135", "odd": 135, "even": 135, "odd_page": 8, "even_page": 28, "has_choices": False, "alts_count": 1, "has_diag": True, "has_dd": True},
    "COM-22": {"points": 4, "section": "COM", "answer_value": "98", "odd": 98, "even": 98, "odd_page": 8, "even_page": 28, "has_choices": False, "alts_count": 1, "has_diag": True, "has_dd": True},
    "PROB-23": {"points": 2, "section": "PROB", "answer_value": "128", "odd": 3, "even": 3, "odd_page": 9, "even_page": 29, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "PROB-24": {"points": 3, "section": "PROB", "answer_value": "$\\frac16$", "odd": 2, "even": 2, "odd_page": 9, "even_page": 29, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "PROB-25": {"points": 3, "section": "PROB", "answer_value": "120", "odd": 5, "even": 5, "odd_page": 10, "even_page": 30, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "PROB-26": {"points": 3, "section": "PROB", "answer_value": "$\\frac{25}{36}$", "odd": 5, "even": 5, "odd_page": 10, "even_page": 30, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "PROB-27": {"points": 3, "section": "PROB", "answer_value": "292", "odd": 1, "even": 1, "odd_page": 11, "even_page": 31, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "PROB-28": {"points": 4, "section": "PROB", "answer_value": "800", "odd": 3, "even": 3, "odd_page": 11, "even_page": 31, "has_choices": True, "alts_count": 1, "has_diag": True, "has_dd": False},
    "PROB-29": {"points": 4, "section": "PROB", "answer_value": "41", "odd": 41, "even": 41, "odd_page": 12, "even_page": 32, "has_choices": False, "alts_count": 1, "has_diag": False, "has_dd": False},
    "PROB-30": {"points": 4, "section": "PROB", "answer_value": "15", "odd": 15, "even": 15, "odd_page": 12, "even_page": 32, "has_choices": False, "alts_count": 1, "has_diag": False, "has_dd": True},
    "CALC-23": {"points": 2, "section": "CALC", "answer_value": "$-3$", "odd": 1, "even": 1, "odd_page": 13, "even_page": 33, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "CALC-24": {"points": 3, "section": "CALC", "answer_value": "$-\\frac\\pi4$", "odd": 4, "even": 4, "odd_page": 13, "even_page": 33, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "CALC-25": {"points": 3, "section": "CALC", "answer_value": "$12$", "odd": 1, "even": 1, "odd_page": 14, "even_page": 34, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "CALC-26": {"points": 3, "section": "CALC", "answer_value": "$\\frac{\\sqrt3(3e^2+1)}4$", "odd": 5, "even": 5, "odd_page": 14, "even_page": 34, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "CALC-27": {"points": 3, "section": "CALC", "answer_value": "$\\frac{25}6$", "odd": 3, "even": 3, "odd_page": 15, "even_page": 35, "has_choices": True, "alts_count": 1, "has_diag": False, "has_dd": False},
    "CALC-28": {"points": 4, "section": "CALC", "answer_value": "$\\frac{(e+1)(e-2)}{2(e-1)}$", "odd": 4, "even": 4, "odd_page": 15, "even_page": 35, "has_choices": True, "alts_count": 1, "has_diag": True, "has_dd": False},
    "CALC-29": {"points": 4, "section": "CALC", "answer_value": "$12$", "odd": 12, "even": 12, "odd_page": 16, "even_page": 36, "has_choices": False, "alts_count": 1, "has_diag": False, "has_dd": False},
    "CALC-30": {"points": 4, "section": "CALC", "answer_value": "$75$", "odd": 75, "even": 75, "odd_page": 16, "even_page": 36, "has_choices": False, "alts_count": 1, "has_diag": True, "has_dd": True},
    "GEO-23": {"points": 2, "section": "GEO", "answer_value": "$3$", "odd": 3, "even": 3, "odd_page": 17, "even_page": 37, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "GEO-24": {"points": 3, "section": "GEO", "answer_value": "$4$", "odd": 4, "even": 4, "odd_page": 17, "even_page": 37, "has_choices": True, "alts_count": 1, "has_diag": False, "has_dd": False},
    "GEO-25": {"points": 3, "section": "GEO", "answer_value": "$8$", "odd": 3, "even": 3, "odd_page": 18, "even_page": 38, "has_choices": True, "alts_count": 0, "has_diag": False, "has_dd": False},
    "GEO-26": {"points": 3, "section": "GEO", "answer_value": "$40$", "odd": 5, "even": 5, "odd_page": 18, "even_page": 38, "has_choices": True, "alts_count": 1, "has_diag": False, "has_dd": False},
    "GEO-27": {"points": 3, "section": "GEO", "answer_value": "$14\\sqrt3$", "odd": 1, "even": 1, "odd_page": 19, "even_page": 39, "has_choices": True, "alts_count": 1, "has_diag": True, "has_dd": False},
    "GEO-28": {"points": 4, "section": "GEO", "answer_value": "$\\frac{196}5$", "odd": 4, "even": 4, "odd_page": 19, "even_page": 39, "has_choices": True, "alts_count": 1, "has_diag": True, "has_dd": False},
    "GEO-29": {"points": 4, "section": "GEO", "answer_value": "$45$", "odd": 45, "even": 45, "odd_page": 20, "even_page": 40, "has_choices": False, "alts_count": 2, "has_diag": True, "has_dd": False},
    "GEO-30": {"points": 4, "section": "GEO", "answer_value": "$223$", "odd": 223, "even": 223, "odd_page": 20, "even_page": 40, "has_choices": False, "alts_count": 1, "has_diag": True, "has_dd": True},
}

ODD_EVEN_DIFF_2027: dict[str, tuple[int, int]] = {
    "COM-07": (2, 4),
    "COM-09": (4, 2),
}

FOUR_POINT_ITEMS_2027: list[str] = [
    k for k in ITEM_ORDER_2027 if ITEMS_2027[k]["points"] == 4
]

MODEL_TO_ANSWER_ITEMS_2027: set[str] = {
    "COM-09", "COM-11", "COM-12", "COM-13", "COM-20",
    "COM-22", "PROB-28", "PROB-29", "PROB-30", "CALC-29",
}

PARTIAL_ITEMS_2027: set[str] = {
    "COM-10", "COM-14", "COM-15", "COM-21",
    "CALC-28", "CALC-30", "GEO-28", "GEO-29", "GEO-30",
}

DEEP_DIVE_ITEMS_2027: list[str] = [
    "COM-20", "COM-21", "COM-22", "PROB-30", "CALC-30", "GEO-30",
]

ALT_IDS_4PT_2027: list[str] = [
    "alt-COM-13-1",
    "alt-COM-14-1",
    "alt-COM-15-1",
    "alt-COM-20-1",
    "alt-COM-21-1",
    "alt-COM-22-1",
    "alt-PROB-28-1",
    "alt-PROB-29-1",
    "alt-PROB-30-1",
    "alt-CALC-28-1",
    "alt-CALC-29-1",
    "alt-CALC-30-1",
    "alt-GEO-28-1",
    "alt-GEO-29-1",
    "alt-GEO-29-2",
    "alt-GEO-30-1",
]

KEY_ALT_THEOREM_LINKS_2027: dict[str, str] = {
    "alt-GEO-30-1": "q30_plane_distance_squared",
    "alt-GEO-29-2": "focal_asymptote_perimeter",
}

DIAGRAM_ASSETS_2027: set[str] = {
    "assets/diagrams/com09.svg",
    "assets/diagrams/com10.svg",
    "assets/diagrams/com13.svg",
    "assets/diagrams/com14.svg",
    "assets/diagrams/com15.svg",
    "assets/diagrams/com19.svg",
    "assets/diagrams/com20.svg",
    "assets/diagrams/com20-intersections.svg",
    "assets/diagrams/com21.svg",
    "assets/diagrams/com22.svg",
    "assets/diagrams/prob28.svg",
    "assets/diagrams/calc28.svg",
    "assets/diagrams/calc30.svg",
    "assets/diagrams/geo27.svg",
    "assets/diagrams/geo28.svg",
    "assets/diagrams/geo29.svg",
    "assets/diagrams/geo30.svg",
}

LEAN_MODULES_2027: list[str] = [
    "Common",
    "Calculus",
    "Geometry",
    "Probability",
    "TwoAlternatives",
    "CommonA",
    "Advanced",
    "GeometrySequence",
    "CardCompleteness",
]

EXCLUDED_ELEMENTARY_LEAN = "Elementary" + ".lean"
LEAN_VERSION = "4.19.0"
MATHLIB_COMMIT = "c44e0c8ee63ca166450922a373c7409c5d26b00b"
STANDARD_LEAN_AXIOMS: set[str] = {"propext", "Classical.choice", "Quot.sound"}
ALLOWED_NATIVE_DECIDE_COUNTS: dict[str, int] = {
    "PROB-28": 4,
    "PROB-30": 5,
}

SAMPLE_2026_ITEMS: dict[str, dict[str, object]] = {
    "COM-04": {"points": 3, "section": "COM", "answer_value": "$3$", "odd": 3, "even": 3, "has_choices": True},
    "COM-07": {"points": 3, "section": "COM", "answer_value": "$\\frac{16}5$", "odd": 5, "even": 1, "has_choices": True},
    "COM-08": {"points": 3, "section": "COM", "answer_value": "$\\frac{3\\sqrt{10}}{10}$", "odd": 1, "even": 5, "has_choices": True},
    "PROB-29": {"points": 4, "section": "PROB", "answer_value": "977", "odd": 977, "even": 977, "has_choices": False},
    "GEO-28": {"points": 4, "section": "GEO", "answer_value": "$\\frac\\pi4$", "odd": 4, "even": 4, "has_choices": True},
}

ODD_EVEN_DIFF_2026: dict[str, tuple[int, int]] = {
    "COM-07": (5, 1),
    "COM-08": (1, 5),
}

CIRCLE_NUMERALS: dict[int, str] = {1: "①", 2: "②", 3: "③", 4: "④", 5: "⑤"}

VALID_REVIEW_STATUSES: set[str] = {"passed", "failed", "not_run", "unknown", "stale"}

COMMON_A_ITEMS: set[str] = {"COM-09", "COM-10", "COM-11", "COM-13", "COM-14", "COM-15"}


def normalize_math_answer(raw: object) -> str:
    """Normalize mathematical answer strings across LaTeX / plain representations."""
    text = str(raw).strip()
    if text.startswith("$") and text.endswith("$") and len(text) >= 2:
        text = text[1:-1].strip()
    text = text.replace("\\left", "").replace("\\right", "")
    # Canonicalize \fracXY -> \frac{X}{Y} and \frac{X}Y -> \frac{X}{Y}
    text = re.sub(r"\\frac\s*([0-9a-zA-Z])\s*([0-9a-zA-Z])", r"\\frac{\1}{\2}", text)
    text = re.sub(r"\\frac\s*\{([^}]+)\}\s*([0-9a-zA-Z])", r"\\frac{\1}{\2}", text)
    text = re.sub(r"\\frac\s*([0-9a-zA-Z])\s*\{([^}]+)\}", r"\\frac{\1}{\2}", text)
    text = re.sub(r"\\sqrt\s*([0-9a-zA-Z])", r"\\sqrt{\1}", text)
    text = re.sub(r"\s+", "", text)
    # Convert simple \frac{a}{b} of integers to a/b for cross-check with plain rational strings
    m = re.fullmatch(r"\\frac\{(-?\d+)\}\{(\d+)\}", text)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    return text


def forbidden_abs_path_patterns() -> list[str]:
    """Runtime-constructed absolute path / workspace fragments for clean-repo checks."""
    return [
        "D:" + "\\",
        "C:" + "\\Users\\",
        "/" + "Users/",
        "Drop" + "box",
    ]


def forbidden_internal_phrases() -> list[str]:
    """Runtime-constructed internal review / model identifiers prohibited in public outputs."""
    return [
        "a" + "gy",
        "car" + "bon",
        "chat" + "gpt",
        "지적" + "에 따라",
        "조언" + "에 따라",
    ]


def forbidden_secret_prefixes() -> list[str]:
    """Runtime-constructed secret token prefixes prohibited in public repo."""
    return [
        "gh" + "p_",
        "gh" + "o_",
        "AI" + "za",
        "sk-" + "proj-",
    ]


def forbidden_extra_allowlist_tokens() -> list[str]:
    """Additional runtime-constructed allowlist tokens matching tests/test_allowlist.py."""
    return [
        "원문" + "발췌",
        "연구진 " + "검토용",
        "고난도 문항 " + "참고 자료",
        "27dae-suneung/" + "index.html",
    ]
