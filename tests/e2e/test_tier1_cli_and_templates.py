"""Tier 1 Feature Coverage tests for F3 (CLI & year configs), F4 (2026 reuse), & F8 (SKILL & MCP).

Test IDs:
- T1-F3-01..06 (6 tests)
- T1-F4-01..05 (5 tests)
- T1-F8-01..05 (5 tests)
Total: 16 tests.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import conftest as ctx
import reference_matrix as ref


# ---------------------------------------------------------------------------
# F3: 학년도 설정 분리 & 공용 CLI (6건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f3
def test_t1_f3_01_cli_entrypoint_and_help_subcommands(repo_root: Path) -> None:
    """T1-F3-01: csat-math --help 실행 및 verify/preview/build/mcp 서브커맨드 노출."""
    ctx.ensure_cli_available(repo_root)
    proc = ctx.run_cli(["--help"], cwd=repo_root)
    assert proc.returncode == 0
    out = proc.stdout + proc.stderr
    for sub in ("verify", "preview", "build", "mcp"):
        assert sub in out, f"CLI help missing subcommand: {sub}"
    for sub_cmd in ("verify", "preview", "build"):
        sub_proc = ctx.run_cli([sub_cmd, "--help"], cwd=repo_root)
        assert sub_proc.returncode == 0
        sub_out = sub_proc.stdout + sub_proc.stderr
        assert "--year" in sub_out
        if sub_cmd in ("verify", "preview"):
            assert "--item" in sub_out
        if sub_cmd in ("preview", "build"):
            assert "--format" in sub_out


@pytest.mark.tier1
@pytest.mark.f3
def test_t1_f3_02_year_configs_2027_and_2026_schema_complete(repo_root: Path) -> None:
    """T1-F3-02: configs/years/2027.json 및 2026.json 필수 스키마 키 완비."""
    required_keys = {
        "exam_year",
        "exam_name",
        "short_title",
        "canonical_form",
        "curriculum",
        "sections",
        "source_document",
        "verification",
        "print_layout",
    }
    for yr in (2027, 2026):
        cfg_path = ctx.require_repo_artifact(f"configs/years/{yr}.json", repo_root)
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        missing = required_keys - set(cfg.keys())
        assert not missing, f"{yr}.json missing keys: {missing}"
        assert cfg["exam_year"] == yr
        assert cfg["canonical_form"] == "odd"
        assert isinstance(cfg["sections"], list) and len(cfg["sections"]) == 4
        assert isinstance(cfg["source_document"]["allowed_external_prefixes"], list)


@pytest.mark.tier1
@pytest.mark.f3
def test_t1_f3_03_cli_verify_2027_full_pass(repo_root: Path, tmp_path: Path) -> None:
    """T1-F3-03: csat-math verify --year 2027 --output 실행 및 46문항/4점 19문항 통과."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f3_03")
    out_json = tmp_path / "verify_2027.json"
    proc = ctx.run_cli(
        ["verify", "--year", "2027", "--output", str(out_json)],
        cwd=iso,
    )
    assert proc.returncode == 0, f"verify failed: {proc.stderr}\n{proc.stdout}"
    assert out_json.is_file(), "verify did not write --output JSON"
    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["exam_year"] == 2027
    assert report["status"] == "passed"
    assert report["checked_items"] == ref.ITEM_ORDER_2027
    assert report["data_validation"]["item_count"] == 46
    assert report["verification"]["total_four_point_items"] == 19


@pytest.mark.tier1
@pytest.mark.f3
def test_t1_f3_04_cli_preview_com09_web(repo_root: Path, tmp_path: Path) -> None:
    """T1-F3-04: csat-math preview --year 2027 --item COM-09 --format web 미리보기 생성."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f3_04")
    out_dir = tmp_path / "prev_com09"
    proc = ctx.run_cli(
        ["preview", "--year", "2027", "--item", "COM-09", "--format", "web", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0, f"preview failed: {proc.stderr}\n{proc.stdout}"
    html_files = list(out_dir.rglob("*.html"))
    assert html_files, f"No HTML files generated in {out_dir}"
    combined = "\n".join(p.read_text(encoding="utf-8") for p in html_files)
    assert "COM-09" in combined or "9번" in combined
    assert "12" in combined


@pytest.mark.tier1
@pytest.mark.f3
def test_t1_f3_05_cli_build_2027_all_formats(repo_root: Path, tmp_path: Path) -> None:
    """T1-F3-05: csat-math build --year 2027 --format all 일괄 빌드 및 3종 산출물 생성."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f3_05")
    out_dir = tmp_path / "dist27"
    proc = ctx.run_cli(
        [
            "build",
            "--year",
            "2027",
            "--format",
            "all",
            "--commit-sha",
            "testsha01",
            "--out",
            str(out_dir),
        ],
        cwd=iso,
        timeout=300,
    )
    assert proc.returncode == 0, f"build all failed: {proc.stderr}\n{proc.stdout}"
    assert (out_dir / "site" / "index.html").is_file()
    pdfs = list(out_dir.rglob("*.pdf"))
    assert any("print" in p.name for p in pdfs), f"Print PDF missing in {pdfs}"
    assert any("mobile" in p.name for p in pdfs), f"Mobile PDF missing in {pdfs}"


@pytest.mark.tier1
@pytest.mark.f3
def test_t1_f3_06_uv_lock_integrity_check(repo_root: Path) -> None:
    """T1-F3-06: pyproject.toml과 uv.lock 잠금 무결성 확인."""
    ctx.require_repo_artifact("pyproject.toml", repo_root)
    ctx.require_repo_artifact("uv.lock", repo_root)
    uv_exe = ctx.find_uv_executable()
    proc = subprocess.run(
        [uv_exe, "lock", "--check"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, f"uv.lock drift detected: {proc.stderr}\n{proc.stdout}"


# ---------------------------------------------------------------------------
# F4: 2026학년도 문항 템플릿 재사용 검증 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f4
def test_t1_f4_01_2026_config_separation_and_external_link_mode(repo_root: Path) -> None:
    """T1-F4-01: 2026 설정에서 학년도·출처·pdf_viewer_mode 분리 로드 확인."""
    cfg_path = ctx.require_repo_artifact("configs/years/2026.json", repo_root)
    ctx.require_repo_artifact("data/years/2026.json", repo_root)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["exam_year"] == 2026
    assert cfg.get("comparison_year") is None
    src_doc = cfg["source_document"]
    assert src_doc["pdf_viewer_mode"] == "ebsi_pdfjs_cors"
    assert src_doc.get("pdf_page_field") == "form_page"
    assert set(src_doc.get("form_pdf_urls") or {}) == {"odd", "even"}
    assert src_doc.get("question_pdf_url") is None
    assert src_doc.get("question_pdf") == "26DaeSuneung_2a.pdf"
    assert src_doc.get("key_pdf") == "26DaeSuneung_2.pdf"
    prefixes = src_doc["allowed_external_prefixes"]
    assert any("ebsi.co.kr" in p or "suneung.re.kr" in p for p in prefixes)


@pytest.mark.tier1
@pytest.mark.f4
@pytest.mark.requires_typst
def test_t1_f4_02_2026_geo28_print_pdf_preview(repo_root: Path, tmp_path: Path) -> None:
    """T1-F4-02: 2026 GEO-28 인쇄 PDF 미리보기 및 '2026학년도' 표기·#official-ref 링크 확인."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f4_02")
    out_dir = tmp_path / "p26_geo28"
    proc = ctx.run_cli(
        ["preview", "--year", "2026", "--item", "GEO-28", "--format", "print", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0, f"2026 GEO-28 preview failed: {proc.stderr}\n{proc.stdout}"
    pdfs = list(out_dir.rglob("*.pdf"))
    assert len(pdfs) >= 1
    text = ctx.extract_pdf_all_text(pdfs[0])
    assert "2026학년도" in text
    assert "2027" not in text
    fitz = ctx.require_module("fitz")
    doc = fitz.open(str(pdfs[0]))
    try:
        uris = [lk.get("uri", "") for page in doc for lk in page.get_links() if lk.get("uri")]
    finally:
        doc.close()
    assert any("ebsi.co.kr" in u or "suneung.re.kr" in u for u in uris), f"Missing official ref URI: {uris}"


@pytest.mark.tier1
@pytest.mark.f4
def test_t1_f4_03_2026_prob29_short_answer_web_preview(repo_root: Path, tmp_path: Path) -> None:
    """T1-F4-03: 2026 PROB-29 단답형(정답 977) 웹 미리보기 생성."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f4_03")
    out_dir = tmp_path / "w26_prob29"
    proc = ctx.run_cli(
        ["preview", "--year", "2026", "--item", "PROB-29", "--format", "web", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0, f"2026 PROB-29 web preview failed: {proc.stderr}\n{proc.stdout}"
    html_files = list(out_dir.rglob("*.html"))
    assert html_files
    html_text = "\n".join(p.read_text(encoding="utf-8") for p in html_files)
    assert "977" in html_text
    assert "단답형" in html_text


@pytest.mark.tier1
@pytest.mark.f4
@pytest.mark.requires_typst
def test_t1_f4_04_2026_com04_mobile_pdf_preview(repo_root: Path, tmp_path: Path) -> None:
    """T1-F4-04: 2026 COM-04 모바일 PDF 미리보기(폭 100mm, 정답 ③) 확인."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f4_04")
    out_dir = tmp_path / "m26_com04"
    proc = ctx.run_cli(
        ["preview", "--year", "2026", "--item", "COM-04", "--format", "mobile", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0, f"2026 COM-04 mobile preview failed: {proc.stderr}\n{proc.stdout}"
    pdfs = list(out_dir.rglob("*.pdf"))
    assert pdfs
    fitz = ctx.require_module("fitz")
    doc = fitz.open(str(pdfs[0]))
    try:
        for page in doc:
            width_mm = page.rect.width * 25.4 / 72.0
            assert abs(width_mm - 100.0) <= 0.1, f"Mobile width {width_mm} != 100mm"
        full_text = "\n".join(p.get_text("text") for p in doc)
    finally:
        doc.close()
    assert "③" in full_text or "3" in full_text


@pytest.mark.tier1
@pytest.mark.f4
@pytest.mark.requires_typst
def test_t1_f4_05_2026_full_46_build_all_formats(repo_root: Path, tmp_path: Path) -> None:
    """T1-F4-05: 2026 전체 46문항 웹+PDF 빌드 및 홀/짝 차이('공통 7번과 8번') 동적 안내."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f4_05")
    out_dir = tmp_path / "dist26"
    proc = ctx.run_cli(
        ["build", "--year", "2026", "--format", "all", "--out", str(out_dir)],
        cwd=iso,
        timeout=300,
    )
    assert proc.returncode == 0, f"2026 build all failed: {proc.stderr}\n{proc.stdout}"
    assert (out_dir / "site").is_dir()
    site_html = "\n".join(p.read_text(encoding="utf-8") for p in (out_dir / "site").rglob("*.html"))
    assert "2026" in site_html
    assert "7" in site_html and "8" in site_html

    pdfs = list(out_dir.rglob("*.pdf"))
    print_pdfs = [p for p in pdfs if "print" in p.name]
    assert print_pdfs, f"2026 print PDF missing: {pdfs}"
    pdf_text = ctx.extract_pdf_all_text(print_pdfs[0])
    assert "2026학년도" in pdf_text
    assert ("7번과 8번" in pdf_text) or ("공통 7" in pdf_text and "8" in pdf_text)


# ---------------------------------------------------------------------------
# F8: 로컬 SKILL.md & 최소 읽기 전용 MCP (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f8
def test_t1_f8_01_root_skill_md_structure_and_constraints(repo_root: Path) -> None:
    """T1-F8-01: 루트 SKILL.md 1개 존재, frontmatter, CLI/MCP 안내, 유료 AI/플러그인 의존 없음."""
    skill_path = ctx.require_repo_artifact("SKILL.md", repo_root)
    skill_files = [
        p for p in repo_root.rglob("SKILL.md")
        if ".venv" not in p.parts and "dist" not in p.parts
    ]
    assert skill_files == [skill_path], f"Expected single root SKILL.md, got {skill_files}"

    content = skill_path.read_text(encoding="utf-8")
    assert content.startswith("---"), "SKILL.md missing YAML frontmatter"
    parts = content.split("---", 2)
    assert len(parts) >= 3
    fm = parts[1]
    assert "name:" in fm and "description:" in fm
    for cmd in ("verify", "preview", "build", "mcp"):
        assert cmd in content
    for banned in ("openai_api_key", "anthropic_api_key", "codex.xlsx"):
        assert banned not in content.lower()


@pytest.mark.tier1
@pytest.mark.f8
def test_t1_f8_02_mcp_stdio_handshake_and_readonly_tools(repo_root: Path) -> None:
    """T1-F8-02: csat-math mcp stdio initialize + tools/list로 읽기 전용 4도구만 노출 확인."""
    with ctx.open_mcp_client(repo_root) as mcp:
        resp = mcp.request("tools/list", {})
        assert "error" not in resp, f"tools/list failed: {resp}"
        tools = resp["result"]["tools"]
        names = {t["name"] for t in tools}
        expected = {"list_years", "list_items", "get_item", "get_verification_scope"}
        assert expected <= names, f"Missing expected MCP tools: {expected - names}"
        assert names == expected, f"Unexpected extra MCP tools: {names - expected}"


@pytest.mark.tier1
@pytest.mark.f8
def test_t1_f8_03_mcp_list_years_and_list_items_2027(repo_root: Path) -> None:
    """T1-F8-03: MCP list_years 및 list_items(2027) 호출 및 원문 stem 미포함 확인."""
    with ctx.open_mcp_client(repo_root) as mcp:
        years_payload = ctx.extract_tool_payload(mcp.call_tool("list_years", {}))
        years_list = ctx.unwrap_list_payload(years_payload)
        years_nums = {y["exam_year"] for y in years_list}
        assert {2026, 2027} <= years_nums

        items_payload = ctx.extract_tool_payload(mcp.call_tool("list_items", {"year": 2027}))
        items_list = ctx.unwrap_list_payload(items_payload)
        assert len(items_list) == 46
        ctx.assert_no_forbidden_keys_recursive(items_payload)


@pytest.mark.tier1
@pytest.mark.f8
def test_t1_f8_04_mcp_get_item_com09_no_stem_or_crop(repo_root: Path) -> None:
    """T1-F8-04: MCP get_item(2027, COM-09) 단건 조회(배점 4, 홀 ④/짝 ②, 재귀 stem/crop 미노출)."""
    with ctx.open_mcp_client(repo_root) as mcp:
        resp = ctx.extract_tool_payload(
            mcp.call_tool("get_item", {"year": 2027, "item_id": "COM-09"})
        )
        assert isinstance(resp, dict)
        ctx.assert_no_forbidden_keys_recursive(resp)
        assert resp.get("exam_year") == 2027
        assert resp.get("item_id") == "COM-09"
        item = resp["item"]
        assert isinstance(item, dict)
        assert item.get("points") == 4
        assert item["forms"]["odd"]["official_answer"] == 4
        assert item["forms"]["even"]["official_answer"] == 2
        assert item.get("solution")


@pytest.mark.tier1
@pytest.mark.f8
def test_t1_f8_05_mcp_get_verification_scope_geo30(repo_root: Path) -> None:
    """T1-F8-05: MCP get_verification_scope(2027, GEO-30) 범위·가정·별해 정보 반환."""
    with ctx.open_mcp_client(repo_root) as mcp:
        scope = ctx.extract_tool_payload(
            mcp.call_tool("get_verification_scope", {"year": 2027, "item_id": "GEO-30"})
        )
        assert isinstance(scope, dict)
        assert scope.get("formal_class") == "partial"
        blob = json.dumps(scope, ensure_ascii=False)
        assert "alt-GEO-30-1" in blob
        assert "q30_plane_distance_squared" in blob or "Geometry" in blob
        assert scope.get("assumptions") or scope.get("formal_gap")
