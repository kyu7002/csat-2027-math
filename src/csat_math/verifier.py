"""통합 검증 파사드: 학년도 정본 데이터 무결성 + 4점 Lean/SymPy/분수 검증."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

from csat_math.config import (
    load_standards,
    load_year_config,
    load_year_data,
    repo_root,
    resolve_items,
    item_short_id,
    validate_year_data,
)


def verify_year(
    year: int,
    item_ids: list[str] | None = None,
    run_lean: bool = False,
    changed_only: bool = False,
    output_path: Path | None = None,
    lean_installation: str = "/opt/csat2027-lean",
    root: Path | None = None,
) -> dict[str, Any]:
    """지정 학년도의 정본 데이터 및 (활성화된 경우) 4점 형식/기호 검증을 실행한다."""
    base = repo_root(root)
    cfg = load_year_config(year, base)
    data = load_year_data(year, base)
    standards = load_standards(cfg, base)

    resolved_short_ids = [item_short_id(r) for r in resolve_items(data, item_ids)] if item_ids else None
    data_report = validate_year_data(cfg, data, standards, item_ids=resolved_short_ids, root=base)
    checked_items = (
        resolved_short_ids if resolved_short_ids is not None else [item_short_id(r) for r in data["items"]]
    )

    result: dict[str, Any] = {
        "exam_year": year,
        "status": "passed",
        "checked_items": checked_items,
        "data_validation": data_report,
        "verification": None,
    }

    ver_cfg = cfg.get("verification") or {}
    if ver_cfg.get("enabled"):
        sympy_dir = base / "verification" / "sympy"
        if str(sympy_dir) not in sys.path:
            sys.path.insert(0, str(sympy_dir))
        import runner  # noqa: E402

        four_pt_targets = None
        if resolved_short_ids is not None:
            four_pt_targets = [sid for sid in resolved_short_ids if sid in runner.EXPECTED_FOUR_POINT_IDS]
        if four_pt_targets is None or four_pt_targets:
            manifest = runner.run_verification(
                year_data=data,
                params_dir=base / ver_cfg["params_dir"],
                lean_dir=base / "verification" / "lean",
                manifest_path=base / ver_cfg["manifest"],
                lean_receipt_path=base / ver_cfg["lean_receipt"],
                item_ids=four_pt_targets,
                run_lean=run_lean,
                changed_only=changed_only,
                lean_installation=lean_installation,
            )
            result["status"] = manifest["status"]
            result["verification"] = manifest["summary"]
        else:
            result["verification"] = {
                "skipped": "선택된 문항 중 4점 검증 대상이 없습니다.",
                "checked_items": [],
                "rerun_items": [],
                "skipped_unchanged_items": [],
            }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return result
