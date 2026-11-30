"""Tier 1 Feature Coverage tests for F1 (46-item M1 audit packets) & F2 (public canonical data).

Test IDs:
- T1-F1-01..05 (5 tests)
- T1-F2-01..05 (5 tests)
Total: 10 tests.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest

import conftest as ctx
import reference_matrix as ref


# ---------------------------------------------------------------------------
# F1: 46문항 1:1 독립 에이전트 검수 결과 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t1_f1_01_46_review_files_complete(audit_root: Path) -> None:
    """T1-F1-01: 문항목록.json 46개 키와 감사 결과 JSON 파일 집합이 1:1 일치."""
    index_data = json.loads((audit_root / "문항목록.json").read_text(encoding="utf-8"))
    expected_ids = set(ref.ITEM_ORDER_2027)
    assert len(index_data) == 46
    assert set(index_data.keys()) == expected_ids

    results_dir = audit_root / ("검수" + "결과")
    if not results_dir.is_dir():
        ctx.fail_closed(f"감사 결과 디렉터리 미존재: {results_dir}")
    result_stems = {p.stem for p in results_dir.glob("*.json")}
    assert result_stems == expected_ids, (
        f"46문항 1:1 불일치: missing={sorted(expected_ids - result_stems)}, "
        f"extra={sorted(result_stems - expected_ids)}"
    )


@pytest.mark.tier1
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t1_f1_02_46_packet_sha256_match(audit_root: Path) -> None:
    """T1-F1-02: 46문항 모두 감사 결과 packet_sha256 == 문항목록 == sha256(입력/문항.json)."""
    index_data = json.loads((audit_root / "문항목록.json").read_text(encoding="utf-8"))
    results_dir = audit_root / ("검수" + "결과")
    inputs_dir = audit_root / ("검수" + "입력")
    for item_id in ref.ITEM_ORDER_2027:
        res_path = results_dir / f"{item_id}.json"
        if not res_path.is_file():
            ctx.fail_closed(f"감사 결과 파일 누락: {res_path.name}")
        res = json.loads(res_path.read_text(encoding="utf-8"))
        assert res.get("item_id") == item_id
        expected_sha = index_data[item_id]["packet_sha256"]
        assert re.fullmatch(r"[0-9a-fA-F]{64}", str(expected_sha))
        assert res.get("packet_sha256") == expected_sha, f"{item_id} packet_sha256 mismatch"

        pkt_path = inputs_dir / item_id / "문항.json"
        if not pkt_path.is_file():
            ctx.fail_closed(f"감사 입력 패킷 누락: {item_id}/문항.json")
        assert ctx.sha256_file(pkt_path) == expected_sha, f"{item_id} input hash mismatch"


@pytest.mark.tier1
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t1_f1_03_46_unique_agent_evidence(audit_root: Path) -> None:
    """T1-F1-03: 46문항 agent_evidence 존재, conversation_id 46개 전부 고유(UUID), log_uri 존재."""
    uuid_re = re.compile(
        r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
    )
    iso_utc_re = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
    conv_ids: dict[str, str] = {}
    results_dir = audit_root / ("검수" + "결과")

    for item_id in ref.ITEM_ORDER_2027:
        res_path = results_dir / f"{item_id}.json"
        if not res_path.is_file():
            ctx.fail_closed(f"감사 결과 파일 누락: {res_path.name}")
        res = json.loads(res_path.read_text(encoding="utf-8"))
        ev = res.get("agent_evidence")
        assert isinstance(ev, dict), f"{item_id}: agent_evidence must be dict"
        cid = ev.get("conversation_id") or ev.get("reviewer_conversation_id")
        assert isinstance(cid, str) and uuid_re.match(cid), f"{item_id}: invalid UUID {cid!r}"
        assert cid not in conv_ids, f"Duplicate conversation_id {cid} ({item_id} vs {conv_ids[cid]})"
        conv_ids[cid] = item_id

        log_uri = ev.get("log_uri") or ev.get("log_absolute_uri")
        assert isinstance(log_uri, str) and len(log_uri) > 0, f"{item_id}: missing log_uri"

        for ts_key in ("completed_at_utc", "executed_at_utc", "reviewed_at_utc"):
            if ev.get(ts_key):
                assert iso_utc_re.match(str(ev[ts_key])), f"{item_id}: invalid timestamp {ev[ts_key]}"

    assert len(conv_ids) == 46


@pytest.mark.tier1
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t1_f1_04_checks_schema_and_status_values(
    audit_root: Path, repo_root: Path, tmp_path: Path
) -> None:
    """T1-F1-04: 46개 감사 결과 무결성(문항.json 실존·유효 status·모순 없음) 및 공개저장소 verify 통과."""
    audit_errors = ctx.validate_audit_directory(audit_root)
    assert not audit_errors, f"Audit directory validation failed: {audit_errors[:10]}"

    required_keys = {"evidence_location", "actual_result", "scope", "status"}
    results_dir = audit_root / ("검수" + "결과")
    for item_id in ref.ITEM_ORDER_2027:
        res_path = results_dir / f"{item_id}.json"
        if not res_path.is_file():
            ctx.fail_closed(f"감사 결과 파일 누락: {res_path.name}")
        res = json.loads(res_path.read_text(encoding="utf-8"))
        checks = res.get("checks")
        assert isinstance(checks, list) and len(checks) > 0, f"{item_id}: checks empty"
        statuses = []
        for idx, chk in enumerate(checks):
            assert isinstance(chk, dict), f"{item_id} check[{idx}] not dict"
            missing = required_keys - set(chk.keys())
            assert not missing, f"{item_id} check[{idx}] missing keys: {missing}"
            st = chk["status"]
            assert st in ref.VALID_REVIEW_STATUSES, f"{item_id} check[{idx}] invalid status {st!r}"
            statuses.append(st)
            if st == "passed":
                assert str(chk["actual_result"]).strip(), f"{item_id} check[{idx}] empty actual_result"
                assert str(chk["evidence_location"]).strip(), f"{item_id} check[{idx}] empty evidence_location"
        if any(s in ("failed", "unknown") for s in statuses):
            assert res.get("verdict") not in ("APPROVE", "passed", "ALL_PASSED"), (
                f"{item_id}: verdict {res.get('verdict')!r} contradicts failed/unknown checks"
            )
        assert isinstance(res.get("findings"), list), f"{item_id}: findings must be list"

    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f1_04")
    proc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso)
    assert proc.returncode == 0, f"Public repo verify failed: {proc.stderr}\n{proc.stdout}"


@pytest.mark.tier1
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t1_f1_05_4pt_and_odd_even_required_checks_present(audit_root: Path) -> None:
    """T1-F1-05: 4점 19문항 checks 내 PNG/PDF/Lean/SymPy status=='passed' 및 COM-07/COM-09 홀짝 PNG 검증."""
    results_dir = audit_root / ("검수" + "결과")
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        res_path = results_dir / f"{item_id}.json"
        if not res_path.is_file():
            ctx.fail_closed(f"4점 감사 결과 누락: {res_path.name}")
        res = json.loads(res_path.read_text(encoding="utf-8"))
        passed_checks = [
            json.dumps(chk, ensure_ascii=False).lower()
            for chk in res.get("checks", [])
            if isinstance(chk, dict) and chk.get("status") == "passed"
        ]
        assert any("lean" in c for c in passed_checks), f"{item_id}: missing passed Lean check"
        assert any("sympy" in c for c in passed_checks), f"{item_id}: missing passed SymPy check"
        assert any("인쇄판" in c or "print" in c for c in passed_checks), (
            f"{item_id}: missing passed print PDF check"
        )
        assert any("모바일판" in c or "mobile" in c for c in passed_checks), (
            f"{item_id}: missing passed mobile PDF check"
        )
        assert any("png" in c for c in passed_checks), f"{item_id}: missing passed PNG check"

    for oe_id in ("COM-07", "COM-09"):
        res = json.loads((results_dir / f"{oe_id}.json").read_text(encoding="utf-8"))
        passed_checks = [
            json.dumps(chk, ensure_ascii=False)
            for chk in res.get("checks", [])
            if isinstance(chk, dict) and chk.get("status") == "passed"
        ]
        assert any(
            "문제_홀수형.png" in c and "문제_짝수형.png" in c for c in passed_checks
        ), f"{oe_id}: missing passed odd/even PNG inspection check"


# ---------------------------------------------------------------------------
# F2: 검수 취합 및 정본 데이터 정합성 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f2
def test_t1_f2_01_2027_canonical_order_ids_and_section_points(repo_root: Path) -> None:
    """T1-F2-01: 2027 정본 46문항 순서, ID 형식, 섹션 배점 합(COM=74, 선택=26) 검증."""
    data_path = ctx.require_repo_artifact("data/years/2027.json", repo_root)
    cfg_path = ctx.require_repo_artifact("configs/years/2027.json", repo_root)
    data = json.loads(data_path.read_text(encoding="utf-8"))
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    items = data.get("items", [])
    assert len(items) == 46
    id_prefix = cfg.get("id_prefix", "CSAT-2027-MATH-")
    actual_keys = [it["id"].removeprefix(id_prefix) for it in items]
    assert actual_keys == ref.ITEM_ORDER_2027
    for it, key in zip(items, ref.ITEM_ORDER_2027):
        assert it["id"] == f"CSAT-2027-MATH-{key}"
        assert it["points"] == ref.ITEMS_2027[key]["points"]

    sec_sums: dict[str, int] = {}
    for it in items:
        sec = it["section"]
        sec_sums[sec] = sec_sums.get(sec, 0) + int(it["points"])
    assert sec_sums == {"COM": 74, "PROB": 26, "CALC": 26, "GEO": 26}


@pytest.mark.tier1
@pytest.mark.f2
def test_t1_f2_02_public_data_excludes_stem_crop_research(repo_root: Path) -> None:
    """T1-F2-02: 2027/2026 공개 정본에서 stem, crop, research, source_urls 등 원문/내부 키 제거 확인."""
    forbidden_item_keys = {"stem", "crop", "research", "source_urls", "agent_evidence", "findings"}
    allowed_form_keys = {"name", "source_page", "form_page", "bbox_pt", "choice_order_in_odd", "official_answer"}

    for yr in ("2027", "2026"):
        data_path = ctx.require_repo_artifact(f"data/years/{yr}.json", repo_root)
        data = json.loads(data_path.read_text(encoding="utf-8"))
        for it in data.get("items", []):
            overlap = forbidden_item_keys & set(it.keys())
            assert not overlap, f"{yr} {it['id']} contains forbidden keys: {overlap}"
            forms = it.get("forms", {})
            for form_name in ("odd", "even"):
                form_obj = forms.get(form_name, {})
                assert "crop" not in form_obj, f"{yr} {it['id']} {form_name} still has crop"
                assert set(form_obj.keys()) <= allowed_form_keys, (
                    f"{yr} {it['id']} {form_name} unexpected keys: "
                    f"{set(form_obj.keys()) - allowed_form_keys}"
                )
            viewer = it.get("official_viewer")
            assert isinstance(viewer, dict), f"{yr} {it['id']} missing official_viewer"
            for form_name in ("odd", "even"):
                if form_name in viewer.get("forms", {}):
                    assert "crop" not in viewer["forms"][form_name]


@pytest.mark.tier1
@pytest.mark.f2
def test_t1_f2_03_standards_2015_catalog_and_item_mapping(repo_root: Path) -> None:
    """T1-F2-03: 2015 개정 성취기준 213건 및 고시 대조 표기, 전 문항 standards/standard_steps 정합성."""
    csv_path = ctx.require_repo_artifact("data/curriculum/standards_2015.csv", repo_root)
    data_path = ctx.require_repo_artifact("data/years/2027.json", repo_root)

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 213, f"Expected 213 standards, got {len(rows)}"

    catalog_codes = {r["성취기준 코드"].strip() for r in rows}
    verified_notes = [r for r in rows if (r.get("교육부 고시 대조 표기") or "").strip()]
    assert len(verified_notes) >= 6, f"Expected >=6 ministry cross-checked notes, got {len(verified_notes)}"

    data = json.loads(data_path.read_text(encoding="utf-8"))
    for it in data["items"]:
        stds = it.get("standards", [])
        step_codes = {s["code"] for s in it.get("standard_steps", [])}
        assert len(stds) > 0, f"{it['id']} has empty standards"
        assert set(stds) == step_codes, f"{it['id']} standards != standard_steps codes"
        for code in stds:
            assert code in catalog_codes, f"{it['id']} unknown standard code {code}"


@pytest.mark.tier1
@pytest.mark.f2
def test_t1_f2_04_odd_even_choice_permutation_and_answers(repo_root: Path) -> None:
    """T1-F2-04: 객관식 홀/짝 선지 순열 및 정답 일치, COM-07(②/④)·COM-09(④/②) 반영 확인."""
    data_path = ctx.require_repo_artifact("data/years/2027.json", repo_root)
    data = json.loads(data_path.read_text(encoding="utf-8"))

    by_key = {it["id"].removeprefix("CSAT-2027-MATH-"): it for it in data["items"]}
    diff_found: dict[str, tuple[int, int]] = {}

    for key, it in by_key.items():
        odd = it["forms"]["odd"]
        even = it["forms"]["even"]
        if it.get("response_type") == "multiple_choice" or it.get("choices"):
            assert len(it["choices"]) == 5, f"{key} choices count != 5"
            order = even["choice_order_in_odd"]
            assert sorted(order) == [1, 2, 3, 4, 5], f"{key} invalid choice_order_in_odd {order}"
            assert order[int(even["official_answer"]) - 1] == int(odd["official_answer"]), (
                f"{key} odd/even answer mismatch under choice_order_in_odd"
            )
        if odd["official_answer"] != even["official_answer"]:
            diff_found[key] = (int(odd["official_answer"]), int(even["official_answer"]))

    assert diff_found == ref.ODD_EVEN_DIFF_2027


@pytest.mark.tier1
@pytest.mark.f2
def test_t1_f2_05_diagrams_deep_dive_and_4pt_alternatives_valid(repo_root: Path) -> None:
    """T1-F2-05: 자체 도해 SVG 17개 실존, deep_dive 6문항 및 4점 별해 16개 구조 유효성."""
    data_path = ctx.require_repo_artifact("data/years/2027.json", repo_root)
    data = json.loads(data_path.read_text(encoding="utf-8"))
    by_key = {it["id"].removeprefix("CSAT-2027-MATH-"): it for it in data["items"]}

    seen_assets: set[str] = set()
    actual_dd: list[str] = []
    actual_4pt_alts: list[str] = []

    for key in ref.ITEM_ORDER_2027:
        it = by_key[key]
        sol_steps = it.get("solution", [])
        diag = it.get("solution_diagram")
        if diag:
            asset = diag["asset"]
            seen_assets.add(asset)
            assert (repo_root / asset).is_file(), f"{key} missing diagram {asset}"
            assert 1 <= int(diag["after_step"]) <= len(sol_steps), f"{key} after_step out of range"

        dd = it.get("deep_dive")
        if dd:
            actual_dd.append(key)
            assert dd.get("title") and dd.get("sections"), f"{key} empty deep_dive"
            dd_diag = dd.get("diagram")
            if dd_diag:
                seen_assets.add(dd_diag["asset"])
                assert (repo_root / dd_diag["asset"]).is_file()
                assert 1 <= int(dd_diag["after_section"]) <= len(dd["sections"])

        for alt in it.get("alternatives") or []:
            assert alt.get("id") and alt.get("title") and alt.get("steps"), (
                f"{key} malformed alternative"
            )
            if it["points"] == 4:
                actual_4pt_alts.append(alt["id"])

    assert seen_assets == ref.DIAGRAM_ASSETS_2027
    assert actual_dd == ref.DEEP_DIVE_ITEMS_2027
    assert actual_4pt_alts == ref.ALT_IDS_4PT_2027
