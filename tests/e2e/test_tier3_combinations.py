"""Tier 3 Cross-Feature Pairwise Combination tests (T3-01..T3-14).

Total: 14 tests covering pairwise interactions across F1..F10.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

import conftest as ctx
import reference_matrix as ref


@pytest.mark.tier3
@pytest.mark.f2
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.requires_typst
def test_t3_01_canonical_consistency_across_web_print_mobile(repo_root: Path) -> None:
    """T3-01 (F2 x F6 x F7): 동일 정본에서 빌드된 웹·인쇄 PDF·모바일 PDF 3매체 내용 일치."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    data = json.loads(
        ctx.require_repo_artifact("data/years/2027.json", repo_root).read_text(encoding="utf-8")
    )
    print_txt = ctx.extract_pdf_all_text(built["print_pdf"])
    mobile_txt = ctx.extract_pdf_all_text(built["mobile_pdf"])

    for it in data["items"]:
        key = it["id"].removeprefix("CSAT-2027-MATH-")
        title = it["title"]
        assert title in print_txt, f"Print PDF missing title {title}"
        assert title in mobile_txt, f"Mobile PDF missing title {title}"
        html_file = built["site"] / "2027" / key / "index.html"
        assert html_file.is_file(), f"Missing web item page {html_file}"
        html_txt = html_file.read_text(encoding="utf-8")
        assert title in html_txt

    for oe_key, (odd_c, even_c) in ref.ODD_EVEN_DIFF_2027.items():
        html_txt = (built["site"] / "2027" / oe_key / "index.html").read_text(encoding="utf-8")
        assert ref.CIRCLE_NUMERALS[odd_c] in html_txt and ref.CIRCLE_NUMERALS[even_c] in html_txt


@pytest.mark.tier3
@pytest.mark.f3
@pytest.mark.f5
@pytest.mark.f9
def test_t3_02_cli_changed_only_updates_manifest_hashes(
    repo_root: Path, tmp_path: Path
) -> None:
    """T3-02 (F3 x F5 x F9): CALC-29 params 수정 -> --changed-only로 CALC-29만 재실행 및 해시 갱신."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_t3_02")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
    before_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]

    pfile = ctx.require_repo_artifact("verification/params/2027/CALC-29.json", iso)
    pdata = json.loads(pfile.read_text(encoding="utf-8"))
    pdata["_t3_marker"] = "updated"
    pfile.write_text(json.dumps(pdata, ensure_ascii=False, indent=2), encoding="utf-8")
    new_sha = ctx.sha256_file(pfile)

    out_json = tmp_path / "t3_02.json"
    proc = ctx.run_cli(
        ["verify", "--year", "2027", "--changed-only", "--output", str(out_json)],
        cwd=iso,
    )
    assert proc.returncode == 0
    report = json.loads(out_json.read_text(encoding="utf-8"))
    ver_summary = report["verification"]
    assert "rerun_items" in ver_summary
    assert set(ver_summary["rerun_items"]) == {"CALC-29"}

    by_id = json.loads(mfile.read_text(encoding="utf-8"))["items"]
    assert by_id["CALC-29"]["dependencies"]["params_sha256"] == new_sha
    assert isinstance(by_id["CALC-29"]["dependency_hash"], str)
    assert by_id["CALC-29"]["status"] == "passed"
    assert by_id["CALC-29"]["verified_at"] != before_items["CALC-29"]["verified_at"]
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        if item_id != "CALC-29":
            assert by_id[item_id]["verified_at"] == before_items[item_id]["verified_at"]


@pytest.mark.tier3
@pytest.mark.f3
@pytest.mark.f10
@pytest.mark.requires_typst
def test_t3_03_cli_build_allowlist_and_workflows_alignment(
    repo_root: Path, tmp_path: Path
) -> None:
    """T3-03 (F3 x F10): CLI build 산출물 경로와 pages.yml/release.yml 워크플로 경로 일치."""
    ctx.check_typst_available()
    pages_txt = ctx.require_repo_artifact(".github/workflows/pages.yml", repo_root).read_text(
        encoding="utf-8"
    )
    release_txt = ctx.require_repo_artifact(".github/workflows/release.yml", repo_root).read_text(
        encoding="utf-8"
    )
    assert "dist/site" in pages_txt
    assert "csat-math build" in pages_txt
    assert "csat-math build" in release_txt
    assert "SHA256SUMS" in release_txt

    iso = ctx.create_isolated_repo(tmp_path, "iso_t3_03")
    out_dir = tmp_path / "dist_t3_03"
    proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "all", "--out", str(out_dir)],
        cwd=iso,
        timeout=300,
    )
    assert proc.returncode == 0
    assert (out_dir / "site" / "index.html").is_file()
    assert list(out_dir.rglob("*.pdf"))


@pytest.mark.tier3
@pytest.mark.f3
@pytest.mark.f4
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.requires_typst
@pytest.mark.requires_browser
def test_t3_04_2026_config_cli_typst_web_integration(
    repo_root: Path, tmp_path: Path, live_network: bool
) -> None:
    """T3-04 (F3 x F4 x F6 x F7): 2026 빌드 -> Typst PDF 공식 링크 유지 & 웹 EBSi 자동 크롭 동작."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t3_04")
    out_dir = tmp_path / "dist_t3_04"
    proc = ctx.run_cli(
        ["build", "--year", "2026", "--format", "all", "--out", str(out_dir)],
        cwd=iso,
        timeout=300,
    )
    assert proc.returncode == 0
    pdfs = list(out_dir.rglob("*.pdf"))
    assert len(pdfs) >= 2
    fitz = ctx.require_module("fitz")
    for p in pdfs:
        doc = fitz.open(str(p))
        try:
            uris = [lk.get("uri", "") for pg in doc for lk in pg.get_links() if lk.get("uri")]
            assert any("ebsi.co.kr" in u or "suneung.re.kr" in u for u in uris)
            assert not any("live_main_paper" in u for u in uris)
        finally:
            doc.close()

    with ctx.serve_static_dir(out_dir / "site") as base_url, ctx.mock_kice_cors_server() as mock_kice:
        with ctx.launch_playwright_page() as page:
            ctx.attach_kice_route_if_local(page, mock_kice, live_network)
            reqs: list[str] = []
            page.on("request", lambda r: reqs.append(r.url))
            page.goto(f"{base_url}/2026/GEO-28/index.html", wait_until="networkidle")
            page.wait_for_function(
                """() => {
                    const c = document.querySelector('canvas.viewer-canvas');
                    return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0);
                }""",
                timeout=15000,
            )
            assert any("pdf.min.mjs" in u for u in reqs)
            assert page.locator("a[href*='ebsi.co.kr']").count() >= 1


@pytest.mark.tier3
@pytest.mark.f5
@pytest.mark.f7
@pytest.mark.f8
@pytest.mark.requires_browser
def test_t3_05_mcp_scope_manifest_and_web_badge_alignment(repo_root: Path) -> None:
    """T3-05 (F5 x F7 x F8): MCP get_verification_scope <-> manifest <-> 웹 범위 배지 일치."""
    built = ctx.ensure_built_artifacts(2027, "web")
    manifest = json.loads(
        ctx.require_repo_artifact("verification/results/manifest_2027.json", repo_root).read_text(
            encoding="utf-8"
        )
    )
    items = manifest.get("items", manifest)
    by_id = {e["item_id"]: e for e in items} if isinstance(items, list) else items

    sample_items = [
        ("COM-09", "모형 → 답"),
        ("PROB-28", "모형 → 답"),
        ("COM-10", "부분 정리"),
        ("GEO-30", "부분 정리"),
    ]
    with ctx.open_mcp_client(repo_root) as mcp:
        with ctx.serve_static_dir(built["site"]) as base_url:
            with ctx.launch_playwright_page() as page:
                for item_id, ko_badge in sample_items:
                    mcp_scope = ctx.extract_tool_payload(
                        mcp.call_tool("get_verification_scope", {"year": 2027, "item_id": item_id})
                    )
                    assert mcp_scope["formal_class"] == by_id[item_id]["formal_class"]
                    page.goto(f"{base_url}/2027/{item_id}/index.html", wait_until="networkidle")
                    panel = page.locator('[data-testid="verification-panel"]').first
                    if panel.get_attribute("open") is None:
                        panel.locator(":scope > summary").click()
                    panel_txt = panel.inner_text()
                    assert ko_badge in panel_txt or mcp_scope["formal_class"] in panel_txt


@pytest.mark.tier3
@pytest.mark.f1
@pytest.mark.f2
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
def test_t3_06_46_review_packets_and_public_2027_data_consistency(
    audit_root: Path, repo_root: Path, tmp_path: Path
) -> None:
    """T3-06 (F1 x F2): 46개 검수 패킷(46:46 해시·문항.json 실존)과 공개 정본 2027.json·verify 일관성."""
    errors = ctx.validate_audit_directory(audit_root)
    assert not errors, f"M1 audit errors: {errors[:5]}"
    data = json.loads(
        ctx.require_repo_artifact("data/years/2027.json", repo_root).read_text(encoding="utf-8")
    )
    public_ids = {it["id"].removeprefix("CSAT-2027-MATH-") for it in data["items"]}
    review_ids = {p.stem for p in (audit_root / ("검수" + "결과")).glob("*.json")}
    assert public_ids == review_ids == set(ref.ITEM_ORDER_2027)
    for it in data["items"]:
        key = it["id"].removeprefix("CSAT-2027-MATH-")
        assert "stem" not in it
        assert int(it["forms"]["odd"]["official_answer"]) == ref.ITEMS_2027[key]["odd"]
        assert int(it["forms"]["even"]["official_answer"]) == ref.ITEMS_2027[key]["even"]
    iso = ctx.create_isolated_repo(tmp_path, "iso_t3_06")
    proc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso)
    assert proc.returncode == 0, f"Public verify failed: {proc.stderr}\n{proc.stdout}"


@pytest.mark.tier3
@pytest.mark.f5
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t3_07_manifest_alt_ids_code_commit_sha_and_web_panel(
    repo_root: Path, tmp_path: Path
) -> None:
    """T3-07 (F5 x F7): --commit-sha 주입 빌드 후 웹에 별해 정리·평문코드·커밋링크 일치."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t3_07")
    out_dir = tmp_path / "dist_sha"
    proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "web", "--commit-sha", "abc1234", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0
    with ctx.serve_static_dir(out_dir / "site") as base_url:
        with ctx.launch_playwright_page((1280, 800), grant_clipboard=True) as page:
            page.goto(f"{base_url}/2027/GEO-30/index.html", wait_until="networkidle")
            panel = page.locator('[data-testid="verification-panel"]').first
            if panel.get_attribute("open") is None:
                panel.locator(":scope > summary").click()
            body = page.locator("body").inner_text()
            assert "q30_plane_distance_squared" in body
            assert page.locator("a[href*='abc1234']").count() >= 1

            page.goto(f"{base_url}/2027/GEO-29/index.html", wait_until="networkidle")
            panel29 = page.locator('[data-testid="verification-panel"]').first
            if panel29.get_attribute("open") is None:
                panel29.locator(":scope > summary").click()
            assert "focal_asymptote_perimeter" in page.locator("body").inner_text()


@pytest.mark.tier3
@pytest.mark.f6
@pytest.mark.f10
@pytest.mark.requires_typst
def test_t3_08_pdf_external_links_config_prefixes_and_notice_match(repo_root: Path) -> None:
    """T3-08 (F6 x F10): PDF 내 모든 LINK_URI가 allowed_external_prefixes 및 NOTICE.md와 일치."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    cfg = json.loads(
        ctx.require_repo_artifact("configs/years/2027.json", repo_root).read_text(encoding="utf-8")
    )
    prefixes = tuple(cfg["source_document"]["allowed_external_prefixes"])
    notice = ctx.require_repo_artifact("NOTICE.md", repo_root).read_text(encoding="utf-8")
    assert "suneung.re.kr" in notice and "cdn2.kice.re.kr" in notice

    fitz = ctx.require_module("fitz")
    for kind in ("print_pdf", "mobile_pdf"):
        doc = fitz.open(str(built[kind]))
        try:
            for page in doc:
                for lk in page.get_links():
                    uri = lk.get("uri")
                    if uri:
                        assert uri.startswith(prefixes), f"{kind}: disallowed URI {uri}"
        finally:
            doc.close()


@pytest.mark.tier3
@pytest.mark.f3
@pytest.mark.f8
def test_t3_09_skill_md_cli_and_mcp_interface_parity(repo_root: Path) -> None:
    """T3-09 (F3 x F8): SKILL.md 문서화된 CLI/MCP 인터페이스가 실제 CLI/MCP와 100% 일치."""
    skill_txt = ctx.require_repo_artifact("SKILL.md", repo_root).read_text(encoding="utf-8")
    help_txt = ctx.run_cli(["--help"], cwd=repo_root).stdout
    for sub in ("verify", "preview", "build", "mcp"):
        assert sub in skill_txt and sub in help_txt

    with ctx.open_mcp_client(repo_root) as mcp:
        tools = {t["name"] for t in mcp.request("tools/list", {})["result"]["tools"]}
        for tname in tools:
            assert tname in skill_txt, f"SKILL.md missing documented MCP tool: {tname}"


@pytest.mark.tier3
@pytest.mark.f4
@pytest.mark.f5
def test_t3_10_2026_vs_2027_cli_verify_branching(repo_root: Path, tmp_path: Path) -> None:
    """T3-10 (F4 x F5): verification.enabled 분기에 따라 2026/2027 verify 모두 정상 동작."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t3_10")
    out26 = tmp_path / "v26.json"
    out27 = tmp_path / "v27.json"
    p26 = ctx.run_cli(["verify", "--year", "2026", "--output", str(out26)], cwd=iso)
    p27 = ctx.run_cli(["verify", "--year", "2027", "--output", str(out27)], cwd=iso)
    assert p26.returncode == 0, p26.stderr
    assert p27.returncode == 0, p27.stderr
    r26 = json.loads(out26.read_text(encoding="utf-8"))
    r27 = json.loads(out27.read_text(encoding="utf-8"))
    assert r26 != r27


@pytest.mark.tier3
@pytest.mark.f2
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.requires_typst
def test_t3_11_diagrams_svg_and_captions_across_3_media(repo_root: Path) -> None:
    """T3-11 (F2 x F6 x F7): 17개 도해 SVG 및 캡션이 웹·인쇄 PDF·모바일 PDF 3매체 일치."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    data = json.loads(
        ctx.require_repo_artifact("data/years/2027.json", repo_root).read_text(encoding="utf-8")
    )
    print_txt = re.sub(r"\s+", "", unicodedata.normalize("NFKC", ctx.extract_pdf_all_text(built["print_pdf"])))
    mobile_txt = re.sub(r"\s+", "", unicodedata.normalize("NFKC", ctx.extract_pdf_all_text(built["mobile_pdf"])))

    diag_items = [
        (it["id"].removeprefix("CSAT-2027-MATH-"), it["solution_diagram"])
        for it in data["items"]
        if it.get("solution_diagram")
    ]
    assert len(diag_items) == 16
    for key, diag in diag_items:
        asset_name = Path(diag["asset"]).name
        html_txt = (built["site"] / "2027" / key / "index.html").read_text(encoding="utf-8")
        assert asset_name in html_txt or "<svg" in html_txt
        norm_html = re.sub(r"\s+", "", unicodedata.normalize("NFKC", html_txt.replace("$", "")))
        ko_parts = [
            re.sub(r"\s+", "", unicodedata.normalize("NFKC", part))
            for part in re.split(r"\$[^$]+\$", diag["caption"])
            if part.strip()
        ]
        assert ko_parts
        for kp in ko_parts:
            assert kp in norm_html, f"{key} web missing caption part {kp!r}"
            assert kp in print_txt, f"{key} print PDF missing caption part {kp!r}"
            assert kp in mobile_txt, f"{key} mobile PDF missing caption part {kp!r}"


@pytest.mark.tier3
@pytest.mark.f5
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t3_12_deep_dive_6_items_placement_pdf_vs_web(repo_root: Path) -> None:
    """T3-12 (F5 x F6): 심화 증명 6문항이 PDF(문제 뒤 독립쪽)와 웹(문제 하단) 모두 일관 배치."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    data = json.loads(
        ctx.require_repo_artifact("data/years/2027.json", repo_root).read_text(encoding="utf-8")
    )
    by_key = {it["id"].removeprefix("CSAT-2027-MATH-"): it for it in data["items"]}
    fitz = ctx.require_module("fitz")

    for kind in ("print_pdf", "mobile_pdf"):
        doc = fitz.open(str(built[kind]))
        try:
            lvl3 = [e for e in doc.get_toc(simple=True) if e[0] == 3]
            assert len(lvl3) == 6
        finally:
            doc.close()

    for key in ref.DEEP_DIVE_ITEMS_2027:
        dd_title = by_key[key]["deep_dive"]["title"]
        html_txt = (built["site"] / "2027" / key / "index.html").read_text(encoding="utf-8")
        assert dd_title in html_txt


@pytest.mark.tier3
@pytest.mark.f7
@pytest.mark.f8
def test_t3_13_mcp_items_vs_static_web_pages_consistency(repo_root: Path) -> None:
    """T3-13 (F7 x F8): MCP get_item 응답의 제목·배점·성취기준·정답이 정적 웹과 일치."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.open_mcp_client(repo_root) as mcp:
        for key in ("COM-07", "COM-09", "PROB-29", "GEO-30"):
            resp = ctx.extract_tool_payload(
                mcp.call_tool("get_item", {"year": 2027, "item_id": key})
            )
            ctx.assert_no_forbidden_keys_recursive(resp)
            item = resp["item"]
            html_txt = (built["site"] / "2027" / key / "index.html").read_text(encoding="utf-8")
            assert item["title"] in html_txt
            assert f"{item['points']}점" in html_txt
            for std in item["standards"]:
                assert std in html_txt


@pytest.mark.tier3
@pytest.mark.f9
@pytest.mark.f10
def test_t3_14_ci_workflow_pytest_cmd_and_e2e_markers_parity(repo_root: Path) -> None:
    """T3-14 (F9 x F10): ci.yml의 pytest 실행 명령과 tests/e2e/ 마커 및 수집 명령 정합성."""
    ci_txt = ctx.require_repo_artifact(".github/workflows/ci.yml", repo_root).read_text(
        encoding="utf-8"
    )
    assert "pytest" in ci_txt
    # If ci.yml filters markers, verify every referenced marker exists in conftest.MARKERS
    marker_names = {m.split(":", 1)[0].strip() for m in ctx.MARKERS}
    for match in re.findall(r'-m\s+"([^"]+)"', ci_txt):
        for tok in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", match):
            if tok not in ("and", "or", "not"):
                assert tok in marker_names, f"ci.yml uses unregistered marker {tok!r}"

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(repo_root / "tests" / "e2e"), "--collect-only", "-q"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0
