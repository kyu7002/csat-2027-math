"""독립 분수 입력 회귀 테스트 (`verification/sympy/fraction_checks.py`)."""

from __future__ import annotations

import json
import sys

from csat_math.config import repo_root

ROOT = repo_root()
SYMPY_DIR = ROOT / "verification" / "sympy"
if str(SYMPY_DIR) not in sys.path:
    sys.path.insert(0, str(SYMPY_DIR))

from fraction_checks import check_item  # noqa: E402
from runner import _upper_snippet_model  # noqa: E402


def test_fraction_checks_com10_and_com14_regression_suite() -> None:
    for item_id in ("COM-10", "COM-14"):
        params = json.loads((ROOT / "verification" / "params" / "2027" / f"{item_id}.json").read_text(encoding="utf-8"))
        old_s, new_s = params["mutation"]["snippet_replace"]
        res = check_item(
            item_id,
            params["model_inputs"]["condition_snippet"],
            {"old": old_s, "new": new_s},
            _upper_snippet_model,
        )
        assert res["status"] == "passed"
        assert res["case_count"] >= 20
        assert all(c["match"] == "passed" for c in res["cases"])
