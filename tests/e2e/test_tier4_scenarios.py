"""Tier 4 Real-World End-to-End Application Scenarios (T4-01..T4-07).

Total: 7 scenarios spanning full user, agent, and release workflows.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

import conftest as ctx
import reference_matrix as ref


@pytest.mark.tier4
@pytest.mark.f2
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t4_01_mobile_com09_odd_even_lazy_pdfjs_and_math_scroll(
    repo_root: Path, live_network: bool
) -> None:
    """T4-01: 모바일(390x844) COM-09 클릭 없는 자동 크롭 + 홀/짝 전환(선지 순서 동기화) + 수식 스크롤."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url, ctx.mock_kice_cors_server() as mock_kice:
        with ctx.launch_playwright_page((390, 844)) as page:
            ctx.attach_kice_route_if_local(page, mock_kice, live_network)
            page.goto(f"{base_url}/2027/COM-09/index.html", wait_until="networkidle")
            page.wait_for_function(
                """() => {
                    const c = document.querySelector('canvas.viewer-canvas');
                    return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0 && c.height > 0);
                }""",
                timeout=15000,
            )
            odd_data = page.locator("canvas.viewer-canvas").first.evaluate("c => c.toDataURL()")
            odd_sr_choices = page.locator('.choices-list[data-choices-form="odd"]').evaluate(
                "el => (!el.hidden ? el.textContent : '')"
            )
            assert "9" in odd_sr_choices and "13" in odd_sr_choices
            assert odd_sr_choices.index("9") < odd_sr_choices.index("13")

            page.locator('[data-form-btn="even"]').click()
            page.wait_for_function(
                """() => {
                    const c = document.querySelector('canvas.viewer-canvas');
                    return Boolean(c && !c.hidden && c.dataset.renderedForm === 'even' && c.width > 0 && c.height > 0);
                }""",
                timeout=15000,
            )
            even_data = page.locator("canvas.viewer-canvas").first.evaluate("c => c.toDataURL()")
            assert odd_data != even_data
            even_sr_choices = page.locator('.choices-list[data-choices-form="even"]').evaluate(
                "el => (!el.hidden ? el.textContent : '')"
            )
            assert even_sr_choices.index("13") < even_sr_choices.index("9")

            page.locator('[data-form-btn="odd"]').click()
            page.wait_for_function(
                """() => {
                    const c = document.querySelector('canvas.viewer-canvas');
                    return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0 && c.height > 0);
                }""",
                timeout=15000,
            )
            body_txt = page.locator("body").inner_text()
            assert "④" in body_txt and "②" in body_txt

            overflow = page.evaluate(
                "() => document.documentElement.scrollWidth > window.innerWidth"
            )
            assert not overflow, "Mobile 390px horizontal page overflow on COM-09"


@pytest.mark.tier4
@pytest.mark.f5
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t4_02_desktop_calc30_solution_alt_deep_dive_copy_and_commit(
    repo_root: Path,
) -> None:
    """T4-02: 데스크톱(1280x800) CALC-30 기본풀이·접힘 별해·심화증명·평문복사·커밋링크."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url:
        with ctx.launch_playwright_page((1280, 800), grant_clipboard=True) as page:
            page.goto(f"{base_url}/2027/CALC-30/index.html", wait_until="networkidle")

            sol = page.locator('section[aria-label="기본 풀이"]').first
            ver = page.locator('[data-testid="verification-panel"]').first
            sol_box = sol.bounding_box()
            ver_box = ver.bounding_box()
            assert sol.is_visible() and sol_box is not None and ver_box is not None
            assert ver_box["y"] >= sol_box["y"] + sol_box["height"] - 2

            alt = page.locator("details.alt-details").first
            assert alt.get_attribute("open") is None
            alt.locator("summary").click()
            assert alt.get_attribute("open") is not None

            dd = page.locator('section.deep-dive-card[aria-label="심화 증명"]').first
            dd_box = dd.bounding_box()
            assert dd.is_visible() and dd_box is not None and dd_box["y"] > sol_box["y"]

            if ver.get_attribute("open") is None:
                ver.locator(":scope > summary").click()
            assert ver.get_attribute("open") is not None
            ver_txt = ver.inner_text()
            assert "partial" in ver_txt or "부분 정리" in ver_txt

            ver.locator("[data-copy-code]").first.click()
            code_txt = page.evaluate("() => navigator.clipboard.readText()")
            assert code_txt.strip() and "<span" not in code_txt

            ver.locator("[data-copy-command]").first.click()
            cmd_txt = page.evaluate("() => navigator.clipboard.readText()")
            assert "csat-math verify" in cmd_txt and "CALC-30" in cmd_txt

            assert ver.locator("a[href*='github.com/kyu7002/csat-2027-math/blob/']").count() >= 1


@pytest.mark.tier4
@pytest.mark.f3
@pytest.mark.f4
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.requires_typst
@pytest.mark.requires_browser
def test_t4_03_2026_geo28_prob29_com07_preview_build_external_link(
    repo_root: Path, tmp_path: Path
) -> None:
    """T4-03: 2026학년도 GEO-28 미리보기 + 전체 빌드 -> PDF/웹 external_link_only E2E."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t4_03")
    prev_dir = tmp_path / "t4_prev26"
    p1 = ctx.run_cli(
        ["preview", "--year", "2026", "--item", "GEO-28", "--format", "print", "--out", str(prev_dir)],
        cwd=iso,
    )
    assert p1.returncode == 0

    dist26 = tmp_path / "t4_dist26"
    p2 = ctx.run_cli(
        ["build", "--year", "2026", "--format", "all", "--out", str(dist26)],
        cwd=iso,
        timeout=300,
    )
    assert p2.returncode == 0

    for pdf in dist26.rglob("*.pdf"):
        txt = ctx.extract_pdf_all_text(pdf)
        assert "2026학년도" in txt and "2027학년도" not in txt

    with ctx.serve_static_dir(dist26 / "site") as base_url, ctx.mock_kice_cors_server() as mock_kice:
        with ctx.launch_playwright_page() as page:
            ctx.attach_kice_route_if_local(page, mock_kice, live=False)
            for item_id in ("GEO-28", "PROB-29", "COM-07"):
                resp = page.goto(f"{base_url}/2026/{item_id}/index.html", wait_until="networkidle")
                assert resp is not None and resp.status == 200
                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('canvas.viewer-canvas');
                        return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0);
                    }""",
                    timeout=15000,
                )
            com07_txt = page.locator("body").inner_text()
            assert ("⑤" in com07_txt or "5" in com07_txt) and ("①" in com07_txt or "1" in com07_txt)


@pytest.mark.tier4
@pytest.mark.f3
@pytest.mark.f8
def test_t4_04_skill_md_guided_cli_and_readonly_mcp_e2e(
    repo_root: Path, tmp_path: Path
) -> None:
    """T4-04: SKILL.md 지침 기반 csat-math verify/preview + 읽기 전용 MCP 순차 호출 E2E."""
    skill_txt = ctx.require_repo_artifact("SKILL.md", repo_root).read_text(encoding="utf-8")
    assert "verify" in skill_txt and "preview" in skill_txt and "mcp" in skill_txt

    iso_cli = ctx.create_isolated_repo(tmp_path, "iso_t4_cli")
    v_out = tmp_path / "t4_v_com10.json"
    p_ver = ctx.run_cli(
        ["verify", "--year", "2027", "--item", "COM-10", "--output", str(v_out)],
        cwd=iso_cli,
    )
    assert p_ver.returncode == 0

    w_out = tmp_path / "t4_w_com10"
    p_prev = ctx.run_cli(
        ["preview", "--year", "2027", "--item", "COM-10", "--format", "web", "--out", str(w_out)],
        cwd=iso_cli,
    )
    assert p_prev.returncode == 0 and list(w_out.rglob("*.html"))

    iso = ctx.create_isolated_repo(tmp_path, "iso_t4_mcp")
    before = {
        str(p.relative_to(iso))
        for p in iso.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    with ctx.open_mcp_client(iso) as mcp:
        tools = {t["name"] for t in mcp.request("tools/list", {})["result"]["tools"]}
        assert tools == {"list_years", "list_items", "get_item", "get_verification_scope"}
        yrs = ctx.extract_tool_payload(mcp.call_tool("list_years", {}))
        assert "2027" in json.dumps(yrs)
        items = ctx.extract_tool_payload(mcp.call_tool("list_items", {"year": 2027}))
        items_list = ctx.unwrap_list_payload(items)
        assert len(items_list) == 46
        resp = ctx.extract_tool_payload(mcp.call_tool("get_item", {"year": 2027, "item_id": "COM-10"}))
        ctx.assert_no_forbidden_keys_recursive(resp)
        it = resp["item"]
        assert it["points"] == 4
        sc = ctx.extract_tool_payload(
            mcp.call_tool("get_verification_scope", {"year": 2027, "item_id": "COM-10"})
        )
        assert sc["formal_class"] == "partial"
    after = {
        str(p.relative_to(iso))
        for p in iso.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    assert before == after


@pytest.mark.tier4
@pytest.mark.f3
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.f10
@pytest.mark.requires_typst
def test_t4_05_clean_build_allowlist_pdf_qa_and_release_checksums(
    repo_root: Path, tmp_path: Path
) -> None:
    """T4-05: 클린 verify+build(all) -> 허용목록 감사 -> PDF SHA-256 & 릴리스 워크플로 정합."""
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t4_05")
    v_out = tmp_path / "t4_05_verify.json"
    assert ctx.run_cli(["verify", "--year", "2027", "--output", str(v_out)], cwd=iso).returncode == 0

    dist_dir = tmp_path / "t4_05_dist"
    b_proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "all", "--commit-sha", "release01", "--out", str(dist_dir)],
        cwd=iso,
        timeout=300,
    )
    assert b_proc.returncode == 0

    site_dir = dist_dir / "site"
    assert (site_dir / "index.html").is_file()
    pdfs = sorted(dist_dir.rglob("*.pdf"))
    assert len(pdfs) >= 2
    for pdf in pdfs:
        digest = ctx.sha256_file(pdf)
        assert re.fullmatch(r"[0-9a-f]{64}", digest)

    # Verify site has zero AGPL/GPL artifacts & zero forbidden strings
    forbidden = ref.forbidden_abs_path_patterns() + ref.forbidden_internal_phrases()
    for path in site_dir.rglob("*"):
        if not path.is_file():
            continue
        low = str(path.relative_to(site_dir)).lower()
        assert "pymupdf" not in low and "pandoc" not in low
        if path.suffix.lower() in {".html", ".js", ".json"} and "vendor" not in path.parts:
            txt = path.read_text(encoding="utf-8", errors="ignore")
            for pat in forbidden:
                assert pat not in txt

    rel_yml = ctx.require_repo_artifact(".github/workflows/release.yml", repo_root).read_text(
        encoding="utf-8"
    )
    assert "SHA256SUMS" in rel_yml and "csat-math build" in rel_yml


@pytest.mark.tier4
@pytest.mark.f1
@pytest.mark.f2
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.requires_local_audit
@pytest.mark.requires_m1_complete
@pytest.mark.requires_typst
def test_t4_06_46_audit_packets_to_public_web_pdf_leak_free_e2e(
    audit_root: Path, repo_root: Path, tmp_path: Path
) -> None:
    """T4-06: 46문항 검수 패킷(46:46 대조·문항.json 실존) -> 공개 정본·verify·웹·PDF 무유출 E2E."""
    ctx.check_typst_available()
    audit_errors = ctx.validate_audit_directory(audit_root)
    assert not audit_errors, f"Audit errors: {audit_errors[:5]}"

    data = json.loads(
        ctx.require_repo_artifact("data/years/2027.json", repo_root).read_text(encoding="utf-8")
    )
    assert len(data["items"]) == 46
    for it in data["items"]:
        assert "stem" not in it and "crop" not in it["forms"]["odd"] and "research" not in it

    iso = ctx.create_isolated_repo(tmp_path, "iso_t4_06")
    assert ctx.run_cli(["verify", "--year", "2027"], cwd=iso).returncode == 0

    built = ctx.ensure_built_artifacts(2027, "all")
    forbidden_internal = (
        ref.forbidden_internal_phrases()
        + ref.forbidden_abs_path_patterns()
        + ref.forbidden_extra_allowlist_tokens()
    )
    for kind in ("print_pdf", "mobile_pdf"):
        txt = ctx.extract_pdf_all_text(built[kind])
        for pat in forbidden_internal:
            assert pat not in txt, f"Internal/path leak {pat!r} in {kind}"


@pytest.mark.tier4
@pytest.mark.f5
@pytest.mark.f9
def test_t4_07_4pt_incremental_stale_fraction_checks_and_lean_audit(
    repo_root: Path, tmp_path: Path
) -> None:
    """T4-07: COM-14 파라미터 수정 -> --changed-only 단일문항 재검증 + fraction_checks + Lean 감사."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_t4_07")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
    before_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]

    pfile = ctx.require_repo_artifact("verification/params/2027/COM-14.json", iso)
    pdata = json.loads(pfile.read_text(encoding="utf-8"))
    pdata["_t4_check"] = "reverify"
    pfile.write_text(json.dumps(pdata, ensure_ascii=False, indent=2), encoding="utf-8")

    out_json = tmp_path / "t4_07_changed.json"
    proc = ctx.run_cli(
        ["verify", "--year", "2027", "--changed-only", "--output", str(out_json)],
        cwd=iso,
    )
    assert proc.returncode == 0
    report = json.loads(out_json.read_text(encoding="utf-8"))
    ver_summary = report["verification"]
    assert "rerun_items" in ver_summary
    assert set(ver_summary["rerun_items"]) == {"COM-14"}

    after_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]
    assert after_items["COM-14"]["verified_at"] != before_items["COM-14"]["verified_at"]
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        if item_id != "COM-14":
            assert after_items[item_id]["verified_at"] == before_items[item_id]["verified_at"]

    # Re-run standalone fraction_checks
    fc_path = ctx.require_repo_artifact("verification/sympy/fraction_checks.py", repo_root)
    venv_py = ctx.find_venv_python(repo_root)
    if venv_py is None:
        ctx.fail_closed(".venv Python 미존재로 fraction_checks 실행 불가")
        return
    test_frac = repo_root / "tests" / "test_fraction_checks.py"
    fc_cmd = [str(venv_py), "-m", "pytest", str(test_frac), "-q"] if test_frac.is_file() else [str(venv_py), str(fc_path)]
    assert subprocess.run(fc_cmd, cwd=str(repo_root), timeout=60).returncode == 0

    receipt = json.loads(
        ctx.require_repo_artifact("verification/results/lean_receipt_2027.json", repo_root).read_text(
            encoding="utf-8"
        )
    )
    assert receipt.get("status") == "passed"
    assert receipt.get("version") == ref.LEAN_VERSION
    assert receipt.get("mathlib") == ref.MATHLIB_COMMIT
    mods = receipt.get("modules", [])
    assert [m.get("module") for m in mods] == ref.LEAN_MODULES_2027
    allowed = ref.STANDARD_LEAN_AXIOMS | {"Lean.ofReduceBool"}
    for mod_entry in mods:
        assert mod_entry.get("status") == "passed"
        for th in mod_entry.get("theorems", []):
            axioms = set(th.get("axioms", []))
            assert "sorryAx" not in axioms
            assert not (axioms - allowed)
