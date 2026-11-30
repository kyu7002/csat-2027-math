"""4점 19문항 SymPy/Lean/별해/선택번호 대조 및 증분 stale 재판정 테스트."""

from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from csat_math.config import load_year_data, repo_root

ROOT = repo_root()
SYMPY_DIR = ROOT / "verification" / "sympy"
if str(SYMPY_DIR) not in sys.path:
    sys.path.insert(0, str(SYMPY_DIR))

import runner  # noqa: E402


def test_four_point_manifest_and_scope_distinction(tmp_path: Path) -> None:
    d27 = load_year_data(2027, ROOT)
    manifest_out = tmp_path / "manifest_2027.json"
    lean_receipt = ROOT / "verification" / "results" / "lean_receipt_2027.json"

    manifest = runner.run_verification(
        year_data=d27,
        params_dir=ROOT / "verification" / "params" / "2027",
        lean_dir=ROOT / "verification" / "lean",
        manifest_path=manifest_out,
        lean_receipt_path=lean_receipt,
        run_lean=False,
    )
    assert manifest["status"] == "passed"
    assert manifest["summary"]["total_four_point_items"] == 19
    assert manifest["summary"]["model_to_answer_count"] == 10
    assert manifest["summary"]["partial_count"] == 9
    assert manifest["summary"]["alternatives_verified"] == 16

    # 별해 정리 연결 확인 (특히 alt-GEO-30-1 <-> q30_plane_distance_squared)
    alts = {a["id"]: a for a in manifest["alternatives_claims"]}
    assert "q30_plane_distance_squared" in alts["alt-GEO-30-1"]["lean_theorems"]
    assert alts["alt-PROB-29-1"]["status"] == "passed"
    assert "CSAT2027.StageTwoGeometry.focal_asymptote_perimeter" in alts["alt-GEO-29-2"]["lean_theorems"]

    # COM-09 선택 번호(홀 4, 짝 2) vs 수학적 답(12) 분리 비교 검증
    com09 = manifest["items"]["COM-09"]
    assert com09["exact_math_answer"] == "12"
    assert com09["official_choice_comparison"]["odd"]["official_answer"] == 4
    assert com09["official_choice_comparison"]["even"]["official_answer"] == 2

    # 홀수형 정답 변조 시 실패 검출 확인
    bad_row = deepcopy(next(r for r in d27["items"] if r["id"] == "CSAT-2027-MATH-COM-09"))
    bad_row["forms"]["odd"]["official_answer"] = 1
    bad_cmp = runner.compare_official_choices(bad_row, 12)
    assert bad_cmp["odd"]["status"] == "failed"
    assert bad_cmp["even"]["status"] == "passed"


def test_incremental_stale_detection_only_marks_changed_item(tmp_path: Path) -> None:
    d27 = load_year_data(2027, ROOT)
    params_copy = tmp_path / "params"
    shutil.copytree(ROOT / "verification" / "params" / "2027", params_copy)
    manifest_path = tmp_path / "manifest_2027.json"
    lean_receipt_path = ROOT / "verification" / "results" / "lean_receipt_2027.json"

    manifest = runner.run_verification(
        year_data=d27,
        params_dir=params_copy,
        lean_dir=ROOT / "verification" / "lean",
        manifest_path=manifest_path,
        lean_receipt_path=lean_receipt_path,
        run_lean=False,
    )
    lean_receipt = json.loads(lean_receipt_path.read_text(encoding="utf-8")) if lean_receipt_path.is_file() else None

    # 초기 상태: 19문항 전부 fresh
    freshness_before = runner.check_freshness(manifest, d27, params_copy, ROOT / "verification" / "lean", lean_receipt)
    assert all(v == "fresh" for v in freshness_before.values())

    # COM-11 파라미터의 설명 문구 1글자만 변경 -> COM-11만 stale, 나머지 18개는 fresh 유지
    p11_path = params_copy / "COM-11.json"
    p11 = json.loads(p11_path.read_text(encoding="utf-8"))
    p11["model_limits"] += " (수정 테스트)"
    p11_path.write_text(json.dumps(p11, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    freshness_after = runner.check_freshness(manifest, d27, params_copy, ROOT / "verification" / "lean", lean_receipt)
    stale_items = [k for k, v in freshness_after.items() if v == "stale"]
    assert stale_items == ["COM-11"]

    # changed_only 재실행 후 다시 전부 fresh
    updated = runner.run_verification(
        year_data=d27,
        params_dir=params_copy,
        lean_dir=ROOT / "verification" / "lean",
        manifest_path=manifest_path,
        lean_receipt_path=lean_receipt_path,
        changed_only=True,
        run_lean=False,
    )
    assert updated["summary"]["rerun_items"] == ["COM-11"]
    assert len(updated["summary"]["skipped_unchanged_items"]) == 18
    freshness_final = runner.check_freshness(updated, d27, params_copy, ROOT / "verification" / "lean", lean_receipt)
    assert all(v == "fresh" for v in freshness_final.values())

    # 조작된 formal_class / alternatives_claims가 기존 manifest에 있을 때 stale 감지 및 복구 검증
    tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
    tampered["items"]["COM-09"]["formal_class"] = "partial"
    tampered["items"]["GEO-30"]["alternatives_claims"] = []
    manifest_path.write_text(json.dumps(tampered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    tampered_freshness = runner.check_freshness(tampered, d27, params_copy, ROOT / "verification" / "lean", lean_receipt)
    assert tampered_freshness["COM-09"] == "stale"
    assert tampered_freshness["GEO-30"] == "stale"

    repaired = runner.run_verification(
        year_data=d27,
        params_dir=params_copy,
        lean_dir=ROOT / "verification" / "lean",
        manifest_path=manifest_path,
        lean_receipt_path=lean_receipt_path,
        item_ids=["COM-10"],
        run_lean=False,
    )
    assert repaired["items"]["COM-09"]["formal_class"] == "model_to_answer"
    assert len(repaired["items"]["GEO-30"]["alternatives_claims"]) == 1


def test_tampered_exact_math_answer_or_choices_with_recomputed_hash_detected_as_stale(
    tmp_path: Path,
) -> None:
    d27 = load_year_data(2027, ROOT)
    params_dir = ROOT / "verification" / "params" / "2027"
    lean_dir = ROOT / "verification" / "lean"
    lean_receipt_path = ROOT / "verification" / "results" / "lean_receipt_2027.json"
    lean_receipt = json.loads(lean_receipt_path.read_text(encoding="utf-8")) if lean_receipt_path.is_file() else None
    manifest_path = tmp_path / "manifest_2027.json"

    runner.run_verification(
        year_data=d27,
        params_dir=params_dir,
        lean_dir=lean_dir,
        manifest_path=manifest_path,
        lean_receipt_path=lean_receipt_path,
        run_lean=False,
    )

    # 1) exact_math_answer 변조 후 integrity_sha256 재계산해도 stale 탐지·재실행 복구
    tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
    rec = tampered["items"]["COM-09"]
    rec["exact_math_answer"] = "9999"
    rec["integrity_sha256"] = runner._digest({k: v for k, v in rec.items() if k != "integrity_sha256"})
    manifest_path.write_text(json.dumps(tampered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    freshness = runner.check_freshness(tampered, d27, params_dir, lean_dir, lean_receipt)
    assert freshness["COM-09"] == "stale"

    repaired = runner.run_verification(
        year_data=d27,
        params_dir=params_dir,
        lean_dir=lean_dir,
        manifest_path=manifest_path,
        lean_receipt_path=lean_receipt_path,
        changed_only=True,
        run_lean=False,
    )
    assert "COM-09" in repaired["summary"]["rerun_items"]
    assert repaired["items"]["COM-09"]["exact_math_answer"] == "12"

    # 2) official_choice_comparison 변조 후 integrity_sha256 재계산해도 stale 탐지·복구
    tampered2 = json.loads(manifest_path.read_text(encoding="utf-8"))
    rec2 = tampered2["items"]["COM-09"]
    rec2["official_choice_comparison"]["odd"]["official_answer"] = 1
    rec2["official_choice_comparison"]["odd"]["computed_choice_or_value"] = [1]
    rec2["integrity_sha256"] = runner._digest({k: v for k, v in rec2.items() if k != "integrity_sha256"})
    manifest_path.write_text(json.dumps(tampered2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    assert runner.check_freshness(tampered2, d27, params_dir, lean_dir, lean_receipt)["COM-09"] == "stale"
    repaired2 = runner.run_verification(
        year_data=d27,
        params_dir=params_dir,
        lean_dir=lean_dir,
        manifest_path=manifest_path,
        lean_receipt_path=lean_receipt_path,
        changed_only=True,
        run_lean=False,
    )
    assert "COM-09" in repaired2["summary"]["rerun_items"]
    assert repaired2["items"]["COM-09"]["official_choice_comparison"]["odd"]["official_answer"] == 4

    # 3) 비정형 alternatives_claims(비-list, 비-dict 요소 혼입, id 누락 dict) 방어 -> 예외 대신 stale 반환
    for malformed_alts in (
        "not-a-list",
        ["garbage", *tampered2["items"]["GEO-30"]["alternatives_claims"]],
        [*tampered2["items"]["GEO-30"]["alternatives_claims"], "trailing-garbage"],
        [{"scope": "only-scope-no-id"}],
    ):
        tampered3 = json.loads(manifest_path.read_text(encoding="utf-8"))
        rec3 = tampered3["items"]["GEO-30"]
        rec3["alternatives_claims"] = malformed_alts
        rec3["integrity_sha256"] = runner._digest({k: v for k, v in rec3.items() if k != "integrity_sha256"})
        assert runner.check_freshness(tampered3, d27, params_dir, lean_dir, lean_receipt)["GEO-30"] == "stale"


def test_lean_receipt_axiom_audit_if_present() -> None:
    receipt_path = ROOT / "verification" / "results" / "lean_receipt_2027.json"
    assert receipt_path.is_file(), "lean_receipt_2027.json이 존재해야 합니다."
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["status"] == "passed"
    assert receipt["version"] == "4.19.0"
    assert receipt["mathlib"] == "c44e0c8ee63ca166450922a373c7409c5d26b00b"
    mods = [m["module"] for m in receipt["modules"]]
    assert mods == [
        "Common", "Calculus", "Geometry", "Probability", "TwoAlternatives",
        "CommonA", "Advanced", "GeometrySequence", "CardCompleteness",
    ]
    allowed = {"propext", "Classical.choice", "Quot.sound", "Lean.ofReduceBool"}
    for mod in receipt["modules"]:
        assert mod["status"] == "passed"
        for th in mod["theorems"]:
            assert not (set(th["axioms"]) - allowed), (mod["module"], th["name"], th["axioms"])


def test_math_equal_supports_pi_expressions() -> None:
    """D5 회귀: runner.math_equal 수치 파서가 pi 및 -pi 표현식을 허용하고 비허용 식별자는 거부한다."""
    assert runner.math_equal("pi/4", r"$\frac{\pi}{4}$", b_tex=True)
    assert runner.math_equal("-pi/4", r"$-\frac{\pi}{4}$", b_tex=True)
    assert runner.math_equal("2*pi", r"$2\pi$", b_tex=True)
    with pytest.raises(ValueError, match="지원하지 않는 수치식"):
        runner.math_equal("pie/4", r"$\frac{\pi}{4}$", b_tex=True)


def test_single_item_verify_without_manifest_blocks_partial_save(tmp_path: Path) -> None:
    """D5 회귀: manifest_2027.json 부재 시 단일 --item 실행이 partial 매니페스트를 저장하거나 passed로 오인되지 않아야 한다."""
    d27 = load_year_data(2027, ROOT)
    missing_manifest = tmp_path / "missing_manifest_2027.json"
    lean_receipt = ROOT / "verification" / "results" / "lean_receipt_2027.json"

    res = runner.run_verification(
        year_data=d27,
        params_dir=ROOT / "verification" / "params" / "2027",
        lean_dir=ROOT / "verification" / "lean",
        manifest_path=missing_manifest,
        lean_receipt_path=lean_receipt,
        item_ids=["COM-10"],
        run_lean=False,
    )
    assert res["status"] == "partial"
    assert res["summary"]["manifest_saved"] is False
    assert not missing_manifest.exists()

    iso = tmp_path / "iso_no_manifest"
    iso.mkdir()
    shutil.copy2(ROOT / "pyproject.toml", iso / "pyproject.toml")
    ignore_cache = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
    for rel_dir in ("src", "configs", "data", "assets", "verification"):
        shutil.copytree(ROOT / rel_dir, iso / rel_dir, ignore=ignore_cache)
    iso_manifest = iso / "verification" / "results" / "manifest_2027.json"
    iso_manifest.unlink()

    out_json = tmp_path / "cli_partial.json"
    proc = subprocess.run(
        [sys.executable, "-m", "csat_math.cli", "verify", "--year", "2027", "--item", "COM-10", "--output", str(out_json)],
        cwd=iso,
        env={"PYTHONPATH": str(iso / "src"), **os.environ},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode != 0
    assert not iso_manifest.exists()
    assert out_json.is_file()
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["status"] == "partial"
    assert payload["verification"]["manifest_saved"] is False
