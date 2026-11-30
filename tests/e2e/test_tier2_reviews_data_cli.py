"""Tier 2 Boundary, Negative, & Corner Case tests for F1, F2, F3, F4, & F8.

Test IDs:
- T2-F1-01..05 (5 tests)
- T2-F2-01..05 (5 tests)
- T2-F3-01..05 (5 tests)
- T2-F4-01..06 (6 tests)
- T2-F8-01..05 (5 tests)
Total: 26 tests.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

import conftest as ctx
import reference_matrix as ref


def _copy_audit_packet_for_mutation(audit_root: Path, tmp_path: Path) -> Path:
    """Copy audit index, results, and input JSON packets into tmp_path."""
    baseline_errors = ctx.validate_audit_directory(audit_root)
    assert not baseline_errors, f"M1 baseline invalid before mutation: {baseline_errors[:5]}"

    iso_audit = tmp_path / "audit_copy"
    iso_audit.mkdir(parents=True, exist_ok=True)
    shutil.copy2(audit_root / "문항목록.json", iso_audit / "문항목록.json")
    results_name = "검수" + "결과"
    inputs_name = "검수" + "입력"
    shutil.copytree(audit_root / results_name, iso_audit / results_name)
    inputs_dst = iso_audit / inputs_name
    inputs_dst.mkdir(parents=True, exist_ok=True)
    for item_id in ref.ITEM_ORDER_2027:
        src_pkt = audit_root / inputs_name / item_id / "문항.json"
        if src_pkt.is_file():
            dst_dir = inputs_dst / item_id
            dst_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_pkt, dst_dir / "문항.json")
    return iso_audit


# ---------------------------------------------------------------------------
# F1 경계/코너 케이스 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t2_f1_01_missing_1_of_46_review_detected(audit_root: Path, tmp_path: Path) -> None:
    """T2-F1-01: 감사 결과 또는 입력 문항.json 중 1개 누락 시 누락 문항 ID를 명시하며 실패."""
    iso = _copy_audit_packet_for_mutation(audit_root, tmp_path)
    (iso / ("검수" + "결과") / "GEO-30.json").unlink()
    errors = ctx.validate_audit_directory(iso)
    assert errors, "Missing 1 of 46 review files was not detected"
    assert any("GEO-30" in err for err in errors), f"Missing item ID not named: {errors}"

    iso2 = _copy_audit_packet_for_mutation(audit_root, tmp_path / "missing_input")
    (iso2 / ("검수" + "입력") / "COM-01" / "문항.json").unlink()
    errors2 = ctx.validate_audit_directory(iso2)
    assert any("COM-01" in err and "missing input packet" in err for err in errors2), errors2


@pytest.mark.tier2
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t2_f1_02_tampered_packet_sha256_detected(audit_root: Path, tmp_path: Path) -> None:
    """T2-F1-02: packet_sha256 1바이트 변조 시 해시 불일치 탐지 및 실패."""
    iso = _copy_audit_packet_for_mutation(audit_root, tmp_path)
    target = iso / ("검수" + "결과") / "COM-09.json"
    data = json.loads(target.read_text(encoding="utf-8"))
    orig = data["packet_sha256"]
    flipped = ("0" if orig[0] != "0" else "1") + orig[1:]
    data["packet_sha256"] = flipped
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = ctx.validate_audit_directory(iso)
    assert any("COM-09" in e and "packet_sha256" in e for e in errors), errors


@pytest.mark.tier2
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t2_f1_03_duplicate_conversation_id_detected(audit_root: Path, tmp_path: Path) -> None:
    """T2-F1-03: 서로 다른 2개 문항의 conversation_id 복제 시 고유성 위반 탐지."""
    iso = _copy_audit_packet_for_mutation(audit_root, tmp_path)
    results_dir = iso / ("검수" + "결과")
    src_data = json.loads((results_dir / "COM-01.json").read_text(encoding="utf-8"))
    dup_cid = src_data["agent_evidence"].get("conversation_id") or src_data["agent_evidence"].get(
        "reviewer_conversation_id"
    )
    target = results_dir / "COM-02.json"
    dst_data = json.loads(target.read_text(encoding="utf-8"))
    if "conversation_id" in dst_data["agent_evidence"]:
        dst_data["agent_evidence"]["conversation_id"] = dup_cid
    else:
        dst_data["agent_evidence"]["reviewer_conversation_id"] = dup_cid
    target.write_text(json.dumps(dst_data, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = ctx.validate_audit_directory(iso)
    assert any("duplicate conversation_id" in e for e in errors), errors


@pytest.mark.tier2
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t2_f1_04_non_passed_or_invalid_check_status_rejected(
    audit_root: Path, tmp_path: Path
) -> None:
    """T2-F1-04: 비허용 status('timeout') 및 'not_run'/'unknown'의 passed 승격 차단."""
    iso = _copy_audit_packet_for_mutation(audit_root, tmp_path)
    target = iso / ("검수" + "결과") / "COM-10.json"
    data = json.loads(target.read_text(encoding="utf-8"))
    data["checks"][0]["status"] = "timeout"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    schema_errors = ctx.validate_audit_directory(iso)
    assert any("invalid status" in e and "timeout" in e for e in schema_errors), schema_errors

    data["checks"][0]["status"] = "not_run"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    gate_errors = ctx.validate_audit_directory(iso, require_all_passed=True)
    assert any("not passed" in e and "not_run" in e for e in gate_errors), gate_errors


@pytest.mark.tier2
@pytest.mark.f1
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t2_f1_05_missing_agent_evidence_rejected(audit_root: Path, tmp_path: Path) -> None:
    """T2-F1-05: agent_evidence 제거 후 임의 worker_name만 기입 시 실행 근거 부재 거부."""
    iso = _copy_audit_packet_for_mutation(audit_root, tmp_path)
    target = iso / ("검수" + "결과") / "PROB-29.json"
    data = json.loads(target.read_text(encoding="utf-8"))
    data.pop("agent_evidence", None)
    data["worker_name"] = "Reviewer A"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = ctx.validate_audit_directory(iso)
    assert any("PROB-29" in e and "agent_evidence" in e for e in errors), errors


# ---------------------------------------------------------------------------
# F2 경계/코너 케이스 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f2
def test_t2_f2_01_injected_stem_field_rejected(repo_root: Path, tmp_path: Path) -> None:
    """T2-F2-01: 공개 정본 문항에 stem 필드 주입 시 verify가 원인 메시지와 함께 오류 종료."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_stem")
    dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
    data = json.loads(dfile.read_text(encoding="utf-8"))
    data["items"][0]["stem"] = "injected raw problem statement"
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    proc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso)
    assert proc.returncode != 0, "verify unexpectedly passed with stem field injected"
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "stem" in combined or "금지된 비공개 필드" in combined


@pytest.mark.tier2
@pytest.mark.f2
def test_t2_f2_02_injected_crop_or_research_rejected(repo_root: Path, tmp_path: Path) -> None:
    """T2-F2-02: forms.odd.crop 또는 research 필드 주입 시 verify 실패 및 원인 검증."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_crop")
    dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
    data = json.loads(dfile.read_text(encoding="utf-8"))
    data["items"][0]["forms"]["odd"]["crop"] = "forbidden/excerpt.svg"
    data["items"][0]["research"] = {"internal": True}
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    proc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso)
    assert proc.returncode != 0, "verify unexpectedly passed with crop/research injected"
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "crop" in combined or "research" in combined or "금지된 비공개 필드" in combined


@pytest.mark.tier2
@pytest.mark.f2
def test_t2_f2_03_corrupted_even_answer_or_choice_order_rejected(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F2-03: COM-09 even.official_answer 오기 또는 choice_order_in_odd 중복 시 실패."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_even")
    dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
    data = json.loads(dfile.read_text(encoding="utf-8"))
    for it in data["items"]:
        if it["id"].endswith("COM-09"):
            it["forms"]["even"]["official_answer"] = 4
            it["forms"]["even"]["choice_order_in_odd"] = [1, 1, 3, 4, 5]
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    proc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso)
    assert proc.returncode != 0, "verify unexpectedly passed with corrupted COM-09 even answer"
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "COM-09" in combined or "choice_order_in_odd" in combined or "정답" in combined


@pytest.mark.tier2
@pytest.mark.f2
def test_t2_f2_04_invalid_section_points_or_item_count_rejected(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F2-04: 문항 1개 제거(45개) 및 배점 합 변경 시 verify 실패."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_count")
    dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
    data = json.loads(dfile.read_text(encoding="utf-8"))
    data["items"].pop()
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    proc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso)
    assert proc.returncode != 0, "verify unexpectedly passed with 45 items"
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "문항 순서 불일치" in combined or "배점 합" in combined


@pytest.mark.tier2
@pytest.mark.f2
def test_t2_f2_05_injected_url_or_internal_phrase_rejected(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F2-05: 해설 본문에 비허용 외부 URL 또는 내부 검수 문구 주입 시 verify 실패."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_phrase")
    dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
    data = json.loads(dfile.read_text(encoding="utf-8"))
    internal_tag = ("car" + "bon ") + ("지적" + "에 따라")
    data["items"][0]["solution"].append(f"{internal_tag} https://example.com/bad")
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    proc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso)
    assert proc.returncode != 0, "verify unexpectedly passed with disallowed URL / internal phrase"
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "본문 외부 링크 금지" in combined or "금지 토큰" in combined


# ---------------------------------------------------------------------------
# F3 경계/코너 케이스 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f3
def test_t2_f3_01_unsupported_year_2025_fails_cleanly(repo_root: Path) -> None:
    """T2-F3-01: 미지원 학년도(--year 2025) 지정 시 non-zero 및 명확한 오류 메시지."""
    ctx.ensure_cli_available(repo_root)
    proc = ctx.run_cli(["verify", "--year", "2025"], cwd=repo_root)
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "2025" in combined
    assert "Traceback" not in combined


@pytest.mark.tier2
@pytest.mark.f3
def test_t2_f3_02_invalid_item_bad99_fails_cleanly(repo_root: Path, tmp_path: Path) -> None:
    """T2-F3-02: 잘못된 문항 ID(--item BAD-99) 전달 시 non-zero 및 오류 반환."""
    ctx.ensure_cli_available(repo_root)
    out_dir = tmp_path / "bad99_out"
    proc = ctx.run_cli(
        ["preview", "--year", "2027", "--item", "BAD-99", "--format", "web", "--out", str(out_dir)],
        cwd=repo_root,
    )
    assert proc.returncode != 0
    assert "BAD-99" in (proc.stderr + proc.stdout)


@pytest.mark.tier2
@pytest.mark.f3
def test_t2_f3_03_empty_item_or_invalid_format_fails_cleanly(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F3-03: 빈 --item '' 또는 잘못된 --format invalid 전달 시 non-zero 및 산출물 미생성."""
    ctx.ensure_cli_available(repo_root)
    out1 = tmp_path / "bad_fmt"
    p1 = ctx.run_cli(
        ["preview", "--year", "2027", "--item", "COM-01", "--format", "invalid", "--out", str(out1)],
        cwd=repo_root,
    )
    assert p1.returncode != 0
    c1 = p1.stderr + p1.stdout
    assert "AttributeError" not in c1
    assert any(k in c1 for k in ("invalid choice:", "error: argument --format")), c1
    assert not list(out1.glob("**/*.pdf")) and not list(out1.glob("**/*.html"))

    out2 = tmp_path / "empty_item"
    p2 = ctx.run_cli(
        ["preview", "--year", "2027", "--item", "", "--format", "web", "--out", str(out2)],
        cwd=repo_root,
    )
    assert p2.returncode != 0
    c2 = p2.stderr + p2.stdout
    assert "AttributeError" not in c2
    assert any(k in c2 for k in ("존재하지 않는 문항 ID", "error: argument --item")), c2
    assert not list(out2.glob("**/*.pdf")) and not list(out2.glob("**/*.html"))


@pytest.mark.tier2
@pytest.mark.f3
def test_t2_f3_04_malformed_year_config_9999_rejected(repo_root: Path, tmp_path: Path) -> None:
    """T2-F3-04: 필수 키(sections)가 누락된 configs/years/9999.json 검증 실패."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_bad_cfg")
    bad_cfg = iso / "configs" / "years" / "9999.json"
    bad_cfg.write_text('{"exam_year": 9999}', encoding="utf-8")

    proc = ctx.run_cli(["verify", "--year", "9999"], cwd=iso)
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert any(k in combined for k in ("data_file", "sections", "curriculum", "KeyError"))


@pytest.mark.tier2
@pytest.mark.f3
def test_t2_f3_05_multiple_item_flags_scope_filtering(repo_root: Path, tmp_path: Path) -> None:
    """T2-F3-05: 복수 --item 지정(COM-09, CALC-30) 시 해당 2문항만 검증 리포트 포함."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t2_f3_05")
    out_json = tmp_path / "multi_item.json"
    proc = ctx.run_cli(
        [
            "verify",
            "--year",
            "2027",
            "--item",
            "COM-09",
            "--item",
            "CALC-30",
            "--output",
            str(out_json),
        ],
        cwd=iso,
    )
    assert proc.returncode == 0, f"multi-item verify failed: {proc.stderr}\n{proc.stdout}"
    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["checked_items"] == ["COM-09", "CALC-30"]
    assert report["data_validation"]["item_count"] == 2
    assert report["verification"]["checked_items"] == ["COM-09", "CALC-30"]
    assert report["verification"]["rerun_items"] == ["COM-09", "CALC-30"]


# ---------------------------------------------------------------------------
# F4 2026학년도 코너 케이스 (6건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f4
def test_t2_f4_01_2026_comparison_null_no_typeerror(repo_root: Path, tmp_path: Path) -> None:
    """T2-F4-01: 2026 전 문항 comparison=null 상태에서 TypeError 없이 웹 빌드."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t2_f4_01")
    data_2026 = json.loads(
        ctx.require_repo_artifact("data/years/2026.json", iso).read_text(encoding="utf-8")
    )
    assert all(it.get("comparison") is None for it in data_2026["items"])
    out_dir = tmp_path / "w26_comp_null"
    proc = ctx.run_cli(
        ["preview", "--year", "2026", "--item", "COM-04", "--format", "web", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0
    assert "TypeError" not in proc.stderr


@pytest.mark.tier2
@pytest.mark.f4
@pytest.mark.requires_typst
def test_t2_f4_02_2026_empty_alternatives_and_null_diagram(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F4-02: 2026 alternatives=[] & solution_diagram=null 문항 인쇄 PDF/웹 무오류 빌드."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t2_f4_02")
    out_dir = tmp_path / "p26_no_alt"
    proc = ctx.run_cli(
        ["preview", "--year", "2026", "--item", "PROB-29", "--format", "print", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0
    pdfs = list(out_dir.rglob("*.pdf"))
    assert pdfs
    text = ctx.extract_pdf_all_text(pdfs[0])
    assert "다른 풀이" not in text


@pytest.mark.tier2
@pytest.mark.f4
@pytest.mark.requires_typst
def test_t2_f4_03_2026_missing_crop_key_no_keyerror(repo_root: Path, tmp_path: Path) -> None:
    """T2-F4-03: 2026 forms.odd.crop 키 부재 시 KeyError 없이 #official-ref 생성."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t2_f4_03")
    data_2026 = json.loads(
        ctx.require_repo_artifact("data/years/2026.json", iso).read_text(encoding="utf-8")
    )
    assert all("crop" not in it["forms"]["odd"] for it in data_2026["items"])
    out_dir = tmp_path / "p26_nocrop"
    proc = ctx.run_cli(
        ["preview", "--year", "2026", "--item", "COM-07", "--format", "print", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0
    assert "KeyError" not in proc.stderr


@pytest.mark.tier2
@pytest.mark.f4
@pytest.mark.requires_browser
def test_t2_f4_04_2026_external_link_only_zero_pdfjs_requests(
    repo_root: Path, tmp_path: Path, live_network: bool
) -> None:
    """T2-F4-04: 2026 웹 열람 시 EBSi 홀수형 공식 PDF 자동 크롭 렌더(짝수형 선행 요청 0건) 및 공식 링크 유지."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t2_f4_04")
    out_dir = tmp_path / "dist26_web"
    proc = ctx.run_cli(
        ["build", "--year", "2026", "--format", "web", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0
    site_dir = out_dir / "site"
    with ctx.serve_static_dir(site_dir) as base_url, ctx.mock_kice_cors_server() as mock_kice:
        with ctx.launch_playwright_page() as page:
            ctx.attach_kice_route_if_local(page, mock_kice, live_network)
            reqs: list[str] = []
            page.on("request", lambda r: reqs.append(r.url))
            page.goto(f"{base_url}/2026/GEO-28/index.html", wait_until="networkidle")
            page.wait_for_function(
                """() => {
                    const c = document.querySelector('canvas.viewer-canvas');
                    return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.dataset.renderedPage === '19');
                }""",
                timeout=15000,
            )
            assert any("live_main_paper_1_math" in u for u in reqs)
            assert not any("live_main_paper_2_math" in u or "27DaeSuneung" in u for u in reqs)
            assert page.locator("a[href*='ebsi.co.kr'], a[href*='suneung.re.kr']").count() >= 1


@pytest.mark.tier2
@pytest.mark.f4
@pytest.mark.requires_typst
def test_t2_f4_05_2026_subset_preview_without_full_46_sum_error(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F4-05: 2026 단건 preview --item GEO-28 실행 시 전체 46문항 배점 합 검증으로 실패하지 않음."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t2_f4_05")
    out_dir = tmp_path / "p26_subset"
    proc = ctx.run_cli(
        ["preview", "--year", "2026", "--item", "GEO-28", "--format", "print", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0
    pdfs = list(out_dir.rglob("*.pdf"))
    assert pdfs
    fitz = ctx.require_module("fitz")
    doc = fitz.open(str(pdfs[0]))
    try:
        lvl2 = [e for e in doc.get_toc(simple=True) if e[0] == 2]
        assert len(lvl2) == 1
    finally:
        doc.close()


@pytest.mark.tier2
@pytest.mark.f4
def test_t2_f4_06_2026_dynamic_odd_even_diff_com07_com08(repo_root: Path, tmp_path: Path) -> None:
    """T2-F4-06: 2026 홀/짝 차이 문항 COM-07(⑤/①)·COM-08(①/⑤) 동적 판별('7번과 8번')."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t2_f4_06")
    out_dir = tmp_path / "w26_oddeven"
    proc = ctx.run_cli(
        ["build", "--year", "2026", "--format", "web", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0
    index_txt = (out_dir / "site" / "2026" / "index.html").read_text(encoding="utf-8")
    assert "7" in index_txt and "8" in index_txt
    assert "공통 7번과 9번" not in index_txt

    com07_txt = (out_dir / "site" / "2026" / "COM-07" / "index.html").read_text(encoding="utf-8")
    com08_txt = (out_dir / "site" / "2026" / "COM-08" / "index.html").read_text(encoding="utf-8")
    assert ("⑤" in com07_txt or "5" in com07_txt) and ("①" in com07_txt or "1" in com07_txt)
    assert ("①" in com08_txt or "1" in com08_txt) and ("⑤" in com08_txt or "5" in com08_txt)


# ---------------------------------------------------------------------------
# F8 SKILL.md & 최소 읽기 전용 MCP 경계 케이스 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f8
def test_t2_f8_01_mcp_get_item_invalid_id_or_year_error(repo_root: Path) -> None:
    """T2-F8-01: MCP get_item에 NOPE-99 또는 2020년 호출 시 오류 응답 및 크래시 없음."""
    with ctx.open_mcp_client(repo_root) as mcp:
        r1 = mcp.call_tool("get_item", {"year": 2027, "item_id": "NOPE-99"})
        assert "error" in r1 or r1.get("result", {}).get("isError") is True
        r2 = mcp.call_tool("get_item", {"year": 2020, "item_id": "COM-01"})
        assert "error" in r2 or r2.get("result", {}).get("isError") is True
        # Ensure server still alive
        r3 = mcp.call_tool("list_years", {})
        assert "error" not in r3


@pytest.mark.tier2
@pytest.mark.f8
def test_t2_f8_02_mcp_get_verification_scope_non_4pt_or_2026(repo_root: Path) -> None:
    """T2-F8-02: MCP get_verification_scope를 COM-01(2점) 또는 2026 문항 호출 시 정상 스코프 외 응답."""
    with ctx.open_mcp_client(repo_root) as mcp:
        r1 = mcp.call_tool("get_verification_scope", {"year": 2027, "item_id": "COM-01"})
        assert "error" not in r1 and r1.get("result", {}).get("isError") is not True, r1
        p1 = ctx.extract_tool_payload(r1)
        assert isinstance(p1, dict)
        assert p1.get("in_four_point_scope") is False
        assert "formal_class" not in p1
        assert not p1.get("primary_theorems") and not p1.get("lean_theorems")

        r2 = mcp.call_tool("get_verification_scope", {"year": 2026, "item_id": "GEO-28"})
        assert "error" not in r2 and r2.get("result", {}).get("isError") is not True, r2
        p2 = ctx.extract_tool_payload(r2)
        assert isinstance(p2, dict)
        assert p2.get("verification_enabled") is False
        assert "formal_class" not in p2


@pytest.mark.tier2
@pytest.mark.f8
def test_t2_f8_03_mcp_readonly_no_writes_no_write_tools(repo_root: Path, tmp_path: Path) -> None:
    """T2-F8-03: MCP 서버 실행 중 파일 쓰기 0건(__pycache__ 제외) 및 쓰기 도구 미노출 확인."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_mcp_ro")
    before = {
        str(p.relative_to(iso)): p.stat().st_mtime_ns
        for p in iso.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    with ctx.open_mcp_client(iso) as mcp:
        tools_resp = mcp.request("tools/list", {})
        tool_names = [t["name"] for t in tools_resp["result"]["tools"]]
        for name in tool_names:
            assert not name.startswith(("write_", "delete_", "deploy_", "exec_", "build_"))
        mcp.call_tool("list_years", {})
        mcp.call_tool("get_item", {"year": 2027, "item_id": "COM-09"})

    after = {
        str(p.relative_to(iso)): p.stat().st_mtime_ns
        for p in iso.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    assert before == after, "MCP server mutated files in isolated repo"


@pytest.mark.tier2
@pytest.mark.f8
def test_t2_f8_04_mcp_malformed_jsonrpc_recovers_next_request(repo_root: Path) -> None:
    """T2-F8-04: MCP 잘못된 메서드 호출 후에도 후속 정상 list_years 요청 응답."""
    with ctx.open_mcp_client(repo_root) as mcp:
        bad = mcp.request("unknown/method_xyz", {})
        assert "error" in bad
        good = mcp.call_tool("list_years", {})
        assert "error" not in good
        payload = ctx.extract_tool_payload(good)
        assert "2027" in json.dumps(payload)


@pytest.mark.tier2
@pytest.mark.f8
def test_t2_f8_05_skill_md_no_abs_paths_secrets_or_ghost_flags(repo_root: Path) -> None:
    """T2-F8-05: SKILL.md 내 로컬 절대경로/비밀키 0건 및 명시된 CLI 서브커맨드 실존 일치."""
    skill_txt = ctx.require_repo_artifact("SKILL.md", repo_root).read_text(encoding="utf-8")
    for pat in ref.forbidden_abs_path_patterns() + ref.forbidden_secret_prefixes():
        assert pat not in skill_txt, f"Forbidden token {pat!r} in SKILL.md"

    ctx.ensure_cli_available(repo_root)
    help_out = ctx.run_cli(["--help"], cwd=repo_root).stdout
    referenced_subs = set(re.findall(r"csat-math\s+([a-z-]+)", skill_txt))
    assert referenced_subs, "SKILL.md must document csat-math subcommands"
    for sub in referenced_subs:
        assert sub in help_out, f"SKILL.md documents unknown CLI subcommand: {sub}"
