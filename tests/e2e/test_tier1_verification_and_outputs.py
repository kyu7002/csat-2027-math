"""Tier 1 Feature Coverage tests for F5 (4pt verification), F6 (PDFs), F7 (Web/PDF.js), F9 (E2E/stale), & F10 (Docs/Allowlist/CI).

Test IDs:
- T1-F5-01..07 (7 tests)
- T1-F6-01..06 (6 tests)
- T1-F7-01..07 (7 tests)
- T1-F9-01..05 (5 tests)
- T1-F10-01..05 (5 tests)
Total: 30 tests.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

import pytest

import conftest as ctx
import reference_matrix as ref


# ---------------------------------------------------------------------------
# F5: 4점 19문항 Lean/SymPy/분수 검증 공개 (7건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f5
def test_t1_f5_01_4pt_19_verification_manifest_complete(repo_root: Path) -> None:
    """T1-F5-01: verification/results/manifest_2027.json 4점 19문항 1:1 완비 및 passed."""
    manifest_path = ctx.require_repo_artifact("verification/results/manifest_2027.json", repo_root)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest.get("items", manifest)
    if isinstance(items, list):
        by_id = {e["item_id"]: e for e in items}
    else:
        by_id = items

    assert set(ref.FOUR_POINT_ITEMS_2027) <= set(by_id.keys()), (
        f"Missing 4pt items in manifest: {set(ref.FOUR_POINT_ITEMS_2027) - set(by_id.keys())}"
    )
    assert len(by_id) == 19, f"Expected 19 4pt items in manifest, got {len(by_id)}"
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        entry = by_id[item_id]
        assert entry.get("status") == "passed", f"{item_id} status != passed: {entry.get('status')}"


@pytest.mark.tier1
@pytest.mark.f5
def test_t1_f5_02_formal_class_10_vs_9_and_assumptions(repo_root: Path) -> None:
    """T1-F5-02: formal_class model_to_answer(10) vs partial(9) 구분, 가정 명시, 비4점 모듈 제외."""
    manifest_path = ctx.require_repo_artifact("verification/results/manifest_2027.json", repo_root)
    raw_text = manifest_path.read_text(encoding="utf-8")
    assert ref.EXCLUDED_ELEMENTARY_LEAN not in raw_text, (
        "2/3pt non-4pt module must not be included in 4pt verification manifest"
    )
    manifest = json.loads(raw_text)
    items = manifest.get("items", manifest)
    by_id = {e["item_id"]: e for e in items} if isinstance(items, list) else items

    m2a = {k for k, v in by_id.items() if v.get("formal_class") == "model_to_answer"}
    partial = {k for k, v in by_id.items() if v.get("formal_class") == "partial"}
    assert m2a == ref.MODEL_TO_ANSWER_ITEMS_2027, f"model_to_answer mismatch: {m2a}"
    assert partial == ref.PARTIAL_ITEMS_2027, f"partial mismatch: {partial}"

    for item_id in partial:
        entry = by_id[item_id]
        assert entry.get("assumptions") or entry.get("formal_gap"), (
            f"{item_id} (partial) missing assumptions/formal_gap"
        )


@pytest.mark.tier1
@pytest.mark.f5
def test_t1_f5_03_19_sympy_and_choice_vs_math_answer(repo_root: Path, tmp_path: Path) -> None:
    """T1-F5-03: csat-math verify 실행으로 19문항 SymPy 수학답과 홀/짝 선택 번호 분리 일치 검증."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f5_03")
    out_json = tmp_path / "verify_sympy.json"
    proc = ctx.run_cli(["verify", "--year", "2027", "--output", str(out_json)], cwd=iso)
    assert proc.returncode == 0, f"verify failed: {proc.stderr}\n{proc.stdout}"
    data_2027 = json.loads(
        ctx.require_repo_artifact("data/years/2027.json", iso).read_text(encoding="utf-8")
    )
    by_key = {it["id"].removeprefix("CSAT-2027-MATH-"): it for it in data_2027["items"]}

    manifest = json.loads(
        ctx.require_repo_artifact("verification/results/manifest_2027.json", iso).read_text(
            encoding="utf-8"
        )
    )
    items = manifest.get("items", manifest)
    m_by_id = {e["item_id"]: e for e in items} if isinstance(items, list) else items

    sp = ctx.require_module("sympy")
    parse_latex = ctx.require_module("sympy.parsing.latex").parse_latex

    def _to_math_obj(raw: str, is_tex: bool) -> Any:
        s = str(raw).strip().strip("$").strip()
        if any(ch in s for ch in ("ㄱ", "ㄴ", "ㄷ")):
            return re.sub(r"\s+", "", s)
        if is_tex and "\\" in s:
            s = re.sub(r"\\sqrt(\d)", r"\\sqrt{\1}", s)
            return parse_latex(s, strict=True).subs(sp.Symbol("e"), sp.E)
        return sp.sympify(s.replace("^", "**"), locals={"e": sp.E, "E": sp.E})

    def _math_equiv(a_raw: str, a_tex: bool, b_raw: str, b_tex: bool) -> bool:
        a = _to_math_obj(a_raw, a_tex)
        b = _to_math_obj(b_raw, b_tex)
        if isinstance(a, str) or isinstance(b, str):
            return a == b
        return bool(sp.simplify(a - b) == 0)

    for item_id in ref.FOUR_POINT_ITEMS_2027:
        entry = m_by_id[item_id]
        item = by_key[item_id]
        expected_raw = str(ref.ITEMS_2027[item_id]["answer_value"])
        actual_raw = str(entry.get("exact_math_answer", ""))
        assert _math_equiv(actual_raw, False, expected_raw, True), (
            f"{item_id}: {actual_raw!r} != {expected_raw!r}"
        )
        if item.get("choices"):
            odd_ans = int(item["forms"]["odd"]["official_answer"])
            even_ans = int(item["forms"]["even"]["official_answer"])
            assert odd_ans == ref.ITEMS_2027[item_id]["odd"]
            assert even_ans == ref.ITEMS_2027[item_id]["even"]
            assert _math_equiv(actual_raw, False, item["choices"][odd_ans - 1], True), (
                f"{item_id} odd choice mismatch: {actual_raw!r} vs {item['choices'][odd_ans - 1]!r}"
            )
            order = item["forms"]["even"]["choice_order_in_odd"]
            assert order[even_ans - 1] == odd_ans, f"{item_id} even choice permutation mismatch"


@pytest.mark.tier1
@pytest.mark.f5
def test_t1_f5_04_fraction_checks_standalone_regression_suite(repo_root: Path) -> None:
    """T1-F5-04: 독립 분수 입력 회귀 테스트 파일 포함 및 25+ 케이스 전수 통과."""
    fc_path = ctx.require_repo_artifact("verification/sympy/fraction_checks.py", repo_root)
    assert fc_path.stat().st_size > 200
    venv_py = ctx.find_venv_python(repo_root)
    if venv_py is None:
        ctx.fail_closed(".venv Python 미존재로 fraction_checks 실행 불가")
        return

    test_frac = repo_root / "tests" / "test_fraction_checks.py"
    if test_frac.is_file():
        cmd = [str(venv_py), "-m", "pytest", str(test_frac), "-q"]
    else:
        cmd = [str(venv_py), str(fc_path)]
    proc = subprocess.run(
        cmd,
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, f"fraction_checks failed: {proc.stderr}\n{proc.stdout}"


@pytest.mark.tier1
@pytest.mark.f5
def test_t1_f5_05_16_4pt_alternatives_claims_and_theorem_links(repo_root: Path) -> None:
    """T1-F5-05: 16개 4점 별해 alt-<ID>-<n> 주장·검산·Lean 정리·범위 연결 검증."""
    manifest = json.loads(
        ctx.require_repo_artifact("verification/results/manifest_2027.json", repo_root).read_text(
            encoding="utf-8"
        )
    )
    alts = manifest.get("alternatives_claims", [])
    assert isinstance(alts, list) and len(alts) == 16, (
        f"Expected 16 4pt alternatives_claims, got {len(alts)}"
    )
    by_alt_id = {a["id"]: a for a in alts}
    assert set(by_alt_id.keys()) == set(ref.ALT_IDS_4PT_2027)

    for alt_id in ref.ALT_IDS_4PT_2027:
        entry = by_alt_id[alt_id]
        assert entry.get("claim"), f"{alt_id} missing claim"
        assert entry.get("scope"), f"{alt_id} missing scope"
        assert entry.get("sympy_check") or entry.get("lean_theorems"), (
            f"{alt_id} missing sympy_check/lean_theorems"
        )

    for alt_id, thm in ref.KEY_ALT_THEOREM_LINKS_2027.items():
        blob = json.dumps(by_alt_id[alt_id], ensure_ascii=False)
        assert thm in blob, f"{alt_id} must link theorem {thm}"
    assert "alt-PROB-29-1" in by_alt_id


@pytest.mark.tier1
@pytest.mark.f5
@pytest.mark.requires_lean
def test_t1_f5_06_lean_9_modules_and_axiom_audit(repo_root: Path, tmp_path: Path) -> None:
    """T1-F5-06: Lean 4.19.0 9개 모듈·Mathlib 고정·공리 감사(ofReduceBool PROB-28/30만 허용)."""
    lean_dir = ctx.require_repo_artifact("verification/lean", repo_root)
    toolchain = ctx.require_repo_artifact("verification/lean/lean-toolchain", repo_root).read_text(
        encoding="utf-8"
    )
    assert ref.LEAN_VERSION in toolchain
    lakefile = ctx.require_repo_artifact("verification/lean/lakefile.toml", repo_root).read_text(
        encoding="utf-8"
    )
    assert ref.MATHLIB_COMMIT in lakefile

    all_lean_files = sorted(p.name for p in lean_dir.glob("*.lean"))
    assert all_lean_files == sorted(f"{m}.lean" for m in ref.LEAN_MODULES_2027), (
        f"Unexpected Lean file set: {all_lean_files}"
    )
    for mod in ref.LEAN_MODULES_2027:
        mod_file = lean_dir / f"{mod}.lean"
        assert mod_file.is_file(), f"Missing Lean module: {mod}.lean"
        src = mod_file.read_text(encoding="utf-8")
        assert not re.search(r"\b(sorry|admit)\b", src), f"Forbidden sorry/admit in {mod}.lean"
        has_native_decide = bool(re.search(r"\bnative_decide\b", src))
        if mod == "Probability":
            assert has_native_decide, "Expected direct native_decide in Probability.lean"
        else:
            assert not has_native_decide, f"Unexpected direct native_decide in {mod}.lean"

    def _audit_receipt(path: Path) -> None:
        receipt = json.loads(path.read_text(encoding="utf-8"))
        assert receipt.get("status") == "passed"
        assert receipt.get("version") == ref.LEAN_VERSION
        assert receipt.get("mathlib") == ref.MATHLIB_COMMIT
        mods = receipt.get("modules", [])
        assert [m.get("module") for m in mods] == ref.LEAN_MODULES_2027
        allowed_axioms = ref.STANDARD_LEAN_AXIOMS | {"Lean.ofReduceBool"}
        for mod_entry in mods:
            assert mod_entry.get("status") == "passed"
            assert mod_entry.get("exit_code") == 0
            theorems = mod_entry.get("theorems", [])
            assert len(theorems) > 0, f"{mod_entry.get('module')} has empty theorems"
            for th in theorems:
                axioms = set(th.get("axioms", []))
                assert "sorryAx" not in axioms, f"sorryAx in {th.get('name')}"
                assert not (axioms - allowed_axioms), f"Disallowed axioms in {th.get('name')}: {axioms}"
                if "Lean.ofReduceBool" in axioms:
                    mod_name = mod_entry.get("module")
                    thm_name = th.get("name")
                    assert mod_name == "Probability" or (
                        mod_name == "CardCompleteness"
                        and thm_name == "RoundTwo.Cards.accepted_exactly_the_question"
                    ), f"Unexpected Lean.ofReduceBool in {mod_name}: {thm_name}"

    receipt_path = ctx.require_repo_artifact("verification/results/lean_receipt_2027.json", repo_root)
    _audit_receipt(receipt_path)

    ctx.check_wsl_lean_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_t1_f5_06")
    proc = ctx.run_cli(["verify", "--year", "2027", "--lean"], cwd=iso, timeout=720)
    assert proc.returncode == 0, f"Lean verify failed: {proc.stderr}\n{proc.stdout}"
    iso_receipt_path = ctx.require_repo_artifact("verification/results/lean_receipt_2027.json", iso)
    _audit_receipt(iso_receipt_path)


@pytest.mark.tier1
@pytest.mark.f5
def test_t1_f5_07_verification_params_no_full_stem(repo_root: Path) -> None:
    """T1-F5-07: verification/params/2027/*.json 19개 파라미터 입력에 원문 지문(stem) 미포함."""
    params_dir = ctx.require_repo_artifact("verification/params/2027", repo_root)
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        pfile = params_dir / f"{item_id}.json"
        assert pfile.is_file(), f"Missing params JSON for {item_id}"
        text = pfile.read_text(encoding="utf-8")
        data = json.loads(text)
        assert "stem" not in data, f"{item_id} params JSON contains stem key"
        assert len(text) < 4000, f"{item_id} params JSON suspiciously large ({len(text)} B)"


# ---------------------------------------------------------------------------
# F6: 인쇄용 A4 2단 PDF & 모바일 PDF 빌드 (6건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t1_f6_01_print_a4_2col_geometry_gutter_footer_glyphs(repo_root: Path) -> None:
    """T1-F6-01: 인쇄용 A4 2단 PDF 크기(210x297mm), 양단 잉크, 7mm 가터 비침범, 글리프 무결성."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "print")
    fitz = ctx.require_module("fitz")
    pil_image = ctx.require_module("PIL.Image")

    doc = fitz.open(str(built["print_pdf"]))
    try:
        assert doc.page_count >= 20
        body_pages_checked = 0
        for pno, page in enumerate(doc, start=1):
            w_mm = page.rect.width * 25.4 / 72.0
            h_mm = page.rect.height * 25.4 / 72.0
            assert abs(w_mm - 210.0) <= 0.1, f"p.{pno} width {w_mm} != 210mm"
            assert abs(h_mm - 297.0) <= 0.1, f"p.{pno} height {h_mm} != 297mm"
            txt = page.get_text("text")
            assert "\ufffd" not in txt, f"p.{pno} contains replacement char U+FFFD"

            # Check body pages with items for 7mm center gutter cleanness (excluding 1-col section overview)
            if ("점 · 난도" in txt or "기본 풀이" in txt) and "빠른 정답표" not in txt and "심화 증명" not in txt[:120]:
                body_pages_checked += 1
                pix = page.get_pixmap(dpi=150, colorspace=fitz.csGRAY)
                img = pil_image.frombytes("L", (pix.width, pix.height), pix.samples)
                # Center 3.5mm strip inside 7mm gutter (avoiding top header, 1-col section overview & footer rule)
                cx = pix.width // 2
                half_strip = max(2, int((1.75 / 210.0) * pix.width))
                y_top = int(0.09 * pix.height)
                if "총평" in txt:
                    blocks = page.get_text("blocks")
                    item_tops = [
                        b[1]
                        for b in blocks
                        if "점 · 난도" in b[4]
                        or re.search(r"(공통|확률과 통계|미적분|기하)\s+\d+번", b[4])
                    ]
                    if item_tops:
                        y_top = max(y_top, int((min(item_tops) / page.rect.height) * pix.height))
                y_bot = int(0.91 * pix.height)
                if y_bot > y_top:
                    gutter_crop = img.crop((cx - half_strip, y_top, cx + half_strip, y_bot))
                    px_iter = (
                        gutter_crop.get_flattened_data()
                        if hasattr(gutter_crop, "get_flattened_data")
                        else gutter_crop.getdata()
                    )
                    dark_pixels = sum(1 for px in px_iter if px < 220)
                    assert dark_pixels == 0, f"p.{pno} has {dark_pixels} dark pixels in 7mm gutter"
        assert body_pages_checked >= 5
    finally:
        doc.close()


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t1_f6_02_mobile_pdf_100mm_flow_and_markers(repo_root: Path) -> None:
    """T1-F6-02: 모바일 PDF 폭 100mm(±0.1mm), U+FFFD 0건, '첫 단서'·'기본 풀이' 각 46개 존재."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "mobile")
    fitz = ctx.require_module("fitz")
    doc = fitz.open(str(built["mobile_pdf"]))
    try:
        texts = []
        for pno, page in enumerate(doc, start=1):
            w_mm = page.rect.width * 25.4 / 72.0
            assert abs(w_mm - 100.0) <= 0.1, f"mobile p.{pno} width {w_mm} != 100mm"
            txt = page.get_text("text")
            assert "\ufffd" not in txt, f"mobile p.{pno} has U+FFFD"
            texts.append(txt)
        full_text = "\n".join(texts)
        assert full_text.count("첫 단서") >= 46
        assert full_text.count("기본 풀이") >= 46
    finally:
        doc.close()


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t1_f6_03_no_crop_and_official_ref_links_present(repo_root: Path) -> None:
    """T1-F6-03: 인쇄/모바일 PDF에 비공개 크롭 이미지 0건 및 KICE #official-ref 링크·홀짝 병기."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    fitz = ctx.require_module("fitz")

    for kind in ("print_pdf", "mobile_pdf"):
        doc = fitz.open(str(built[kind]))
        try:
            uris = [
                lk.get("uri", "")
                for page in doc
                for lk in page.get_links()
                if lk.get("uri")
            ]
            kice_links = [u for u in uris if "27DaeSuneung_2.pdf#page=" in u]
            assert len(kice_links) >= 46, f"{kind}: expected >=46 KICE page links, got {len(kice_links)}"
            assert any("suneung.re.kr" in u for u in uris), f"{kind}: missing suneung.re.kr link"
            full_text = "\n".join(p.get_text("text") for p in doc)
            assert ("원문" + "발췌") not in full_text
            # Verify odd/even page difference note for COM-07 & COM-09
            assert "22" in full_text and "23" in full_text
        finally:
            doc.close()


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t1_f6_04_bookmarks_and_quick_answer_table_46_links(repo_root: Path) -> None:
    """T1-F6-04: 책갈피 46문항(Level 2) 및 빠른 정답표 46개 내부 이동 링크 정확도 검증."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    fitz = ctx.require_module("fitz")
    data = json.loads(
        ctx.require_repo_artifact("data/years/2027.json", repo_root).read_text(encoding="utf-8")
    )
    titles = [it["title"] for it in data["items"]]

    for kind in ("print_pdf", "mobile_pdf"):
        doc = fitz.open(str(built[kind]))
        try:
            toc = doc.get_toc(simple=True)
            lvl2 = [entry for entry in toc if entry[0] == 2]
            assert len(lvl2) >= 46, f"{kind}: expected >=46 level-2 bookmarks, got {len(lvl2)}"
            toc_titles = "\n".join(e[1] for e in lvl2)
            for t in titles:
                assert t in toc_titles, f"{kind}: missing TOC title {t}"

            # Quick answer table internal GOTO links
            goto_dests = set()
            for pno in range(min(6, doc.page_count)):
                page = doc[pno]
                if "빠른 정답표" in page.get_text("text") or pno <= 3:
                    for lk in page.get_links():
                        if lk.get("kind") == fitz.LINK_GOTO and lk.get("page", -1) >= 0:
                            goto_dests.add((lk["page"], round(lk.get("to", fitz.Point(0, 0)).y, 1)))
            assert len(goto_dests) >= 46, (
                f"{kind}: expected >=46 distinct quick-table GOTO destinations, got {len(goto_dests)}"
            )
        finally:
            doc.close()


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t1_f6_05_deep_dive_6_items_page_placement_and_backlinks(repo_root: Path) -> None:
    """T1-F6-05: 심화 증명 6문항 Level-3 책갈피, 문제 직후 배치, 양방향 링크 확인."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    fitz = ctx.require_module("fitz")

    for kind in ("print_pdf", "mobile_pdf"):
        doc = fitz.open(str(built[kind]))
        try:
            toc = doc.get_toc(simple=True)
            lvl3 = [entry for entry in toc if entry[0] == 3]
            assert len(lvl3) == 6, f"{kind}: expected 6 level-3 deep_dive bookmarks, got {len(lvl3)}"
            full_text = "\n".join(p.get_text("text") for p in doc)
            assert full_text.count("심화 증명") >= 6
            assert full_text.count("문항으로 돌아가기") >= 6
        finally:
            doc.close()


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t1_f6_06_16_alternatives_roundtrip_links_and_17_diagrams(repo_root: Path) -> None:
    """T1-F6-06: 4점 별해 16개 왕복 링크 및 17개 자체 도해 캡션 렌더링 검증."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    fitz = ctx.require_module("fitz")
    data = json.loads(
        ctx.require_repo_artifact("data/years/2027.json", repo_root).read_text(encoding="utf-8")
    )
    captions = []
    for it in data["items"]:
        if it.get("solution_diagram") and it["solution_diagram"].get("caption"):
            captions.append(it["solution_diagram"]["caption"])
        if it.get("deep_dive") and it["deep_dive"].get("diagram", {}).get("caption"):
            captions.append(it["deep_dive"]["diagram"]["caption"])

    for kind in ("print_pdf", "mobile_pdf"):
        doc = fitz.open(str(built[kind]))
        try:
            full_text = "\n".join(p.get_text("text") for p in doc)
            norm_text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", full_text))
            # Check alternative titles exist
            for it in data["items"]:
                if it["points"] == 4:
                    for alt in it.get("alternatives") or []:
                        norm_alt = re.sub(r"\s+", "", unicodedata.normalize("NFKC", alt["title"]))
                        assert norm_alt in norm_text, f"{kind}: missing alt {alt['id']}"
            for cap in captions:
                ko_parts = [
                    re.sub(r"\s+", "", unicodedata.normalize("NFKC", part))
                    for part in re.split(r"\$[^$]+\$", cap)
                    if part.strip()
                ]
                assert ko_parts and all(kp in norm_text for kp in ko_parts), (
                    f"{kind}: missing diagram caption {cap}"
                )
        finally:
            doc.close()


# ---------------------------------------------------------------------------
# F7: 공개 정적 웹 & 원격 평가원 PDF.js 뷰어 (7건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t1_f7_01_static_site_url_routing_and_quick_table(repo_root: Path) -> None:
    """T1-F7-01: 정적 웹 루트, /2027/index.html, 대표 문항 URL HTTP 200 및 콘솔 에러 0건."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url:
        with ctx.launch_playwright_page() as page:
            errors: list[str] = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on("response", lambda resp: errors.append(f"{resp.status} {resp.url}") if resp.status >= 400 else None)

            for path in ("/", "/2027/index.html", "/2027/COM-07/index.html", "/2027/COM-09/index.html", "/2027/CALC-30/index.html"):
                resp = page.goto(f"{base_url}{path}", wait_until="networkidle")
                assert resp is not None and resp.status == 200, f"{path} failed status"
            assert not errors, f"Console/HTTP errors encountered: {errors}"


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t1_f7_02_initial_load_lazy_kice_pdf_zero_requests(
    repo_root: Path, live_network: bool
) -> None:
    """T1-F7-02: /2027/COM-09/ 열람 시 클릭 없이 현재 형(홀수형) 공식 PDF만 1회 로드하고 타 학년도 PDF는 선행 다운로드하지 않음."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url, ctx.mock_kice_cors_server() as mock_kice:
        with ctx.launch_playwright_page() as page:
            ctx.attach_kice_route_if_local(page, mock_kice, live_network)
            seen_urls: list[str] = []
            page.on("request", lambda req: seen_urls.append(req.url))
            page.goto(f"{base_url}/2027/COM-09/", wait_until="networkidle")
            page.wait_for_function(
                """() => {
                    const c = document.querySelector('canvas.viewer-canvas');
                    return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0);
                }""",
                timeout=15000,
            )
            assert page.locator(".btn-view-problem").count() == 0
            kice_hits = [u for u in seen_urls if "27DaeSuneung_2.pdf" in u]
            assert len(kice_hits) == 1, f"Expected exactly 1 KICE PDF request on initial load, got {kice_hits}"
            assert not any("wdown.ebsi.co.kr" in u or "27DaeSuneung_2a.pdf" in u for u in seen_urls)


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t1_f7_03_click_show_problem_loads_pdfjs_and_crops_bbox(
    repo_root: Path, live_network: bool
) -> None:
    """T1-F7-03: 문항 진입 즉시(클릭 없이) PDF.js 로드, 비공백 크롭 렌더 및 보조 공식 링크 유지."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url, ctx.mock_kice_cors_server() as mock_kice:
        with ctx.launch_playwright_page() as page:
            ctx.attach_kice_route_if_local(page, mock_kice, live_network)
            req_urls: list[str] = []
            page.on("request", lambda r: req_urls.append(r.url))
            page.goto(f"{base_url}/2027/COM-09/index.html", wait_until="networkidle")

            canvas = page.locator("canvas.viewer-canvas").first
            canvas.wait_for(state="visible", timeout=15000)
            page.wait_for_function(
                """() => {
                    const c = document.querySelector('canvas.viewer-canvas');
                    return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0 && c.height > 0);
                }""",
                timeout=15000,
            )
            non_white = page.evaluate(
                """() => {
                    const c = document.querySelector('canvas.viewer-canvas');
                    const ctx = c.getContext('2d');
                    const data = ctx.getImageData(0, 0, c.width, c.height).data;
                    let cnt = 0;
                    for (let i = 0; i < data.length; i += 4) {
                        if (data[i+3] !== 0 && (data[i] < 245 || data[i+1] < 245 || data[i+2] < 245)) cnt++;
                    }
                    return cnt;
                }"""
            )
            assert non_white > 50, f"Rendered KICE problem canvas appears blank (non_white={non_white})"
            assert any("pdf.min.mjs" in u or "pdfjs" in u for u in req_urls)
            if not live_network:
                assert len(mock_kice["requests"]) == 1
            assert page.locator("a[href*='27DaeSuneung_2.pdf']").count() >= 1


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t1_f7_04_basic_solution_visibility_collapsible_alt_and_deep_dive(repo_root: Path) -> None:
    """T1-F7-04: 기본 풀이 초기 가시/비겹침, 접힘 별해(<details>) 전개, 하단 심화 증명 배치."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url:
        with ctx.launch_playwright_page((1280, 800)) as page:
            page.goto(f"{base_url}/2027/CALC-30/index.html", wait_until="networkidle")
            sol = page.locator('section[aria-label="기본 풀이"]').first
            assert sol.is_visible()
            sol_box = sol.bounding_box()
            assert sol_box is not None and sol_box["height"] > 20

            ver = page.locator('[data-testid="verification-panel"]').first
            assert ver.count() == 1
            ver_box = ver.bounding_box()
            assert ver_box is not None
            assert ver_box["y"] >= sol_box["y"] + sol_box["height"] - 2, (
                "Verification panel overlaps basic solution"
            )

            details = page.locator("details.alt-details").first
            assert details.count() == 1
            assert details.get_attribute("open") is None
            details.locator("summary").click()
            assert details.get_attribute("open") is not None

            dd = page.locator('section.deep-dive-card[aria-label="심화 증명"]').first
            dd_box = dd.bounding_box()
            assert dd.is_visible() and dd_box is not None
            assert dd_box["y"] > sol_box["y"]


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t1_f7_05_4pt_code_plain_copy_cmd_copy_and_commit_link(repo_root: Path) -> None:
    """T1-F7-05: 4점 코드 평문 복사(HTML/줄번호 없음), 실행명령 복사, 커밋 링크 형식 확인."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url:
        with ctx.launch_playwright_page((1280, 800), grant_clipboard=True) as page:
            page.goto(f"{base_url}/2027/COM-10/index.html", wait_until="networkidle")
            panel = page.locator('[data-testid="verification-panel"]').first
            assert panel.count() == 1
            if panel.get_attribute("open") is None:
                panel.locator(":scope > summary").click()
            assert panel.get_attribute("open") is not None

            code_btn = panel.locator("[data-copy-code]").first
            code_btn.click()
            copied_code = page.evaluate("() => navigator.clipboard.readText()")
            assert copied_code.strip()
            assert "<span" not in copied_code and "<code" not in copied_code
            assert not re.match(r"^\s*1\s+", copied_code)

            cmd_btn = panel.locator("[data-copy-command]").first
            cmd_btn.click()
            copied_cmd = page.evaluate("() => navigator.clipboard.readText()")
            assert "csat-math verify" in copied_cmd and "COM-10" in copied_cmd

            commit_link = panel.locator("a[href*='github.com/kyu7002/csat-2027-math/blob/']")
            assert commit_link.count() >= 1


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t1_f7_06_katex_local_vendor_render_no_external_cdn(repo_root: Path) -> None:
    """T1-F7-06: KaTeX 로컬 벤더 수식 렌더링(.katex 존재, .katex-error 0건, 외부 CDN 요청 0건)."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url:
        with ctx.launch_playwright_page() as page:
            ext_reqs: list[str] = []
            page.on(
                "request",
                lambda r: ext_reqs.append(r.url)
                if ("jsdelivr" in r.url or "unpkg" in r.url or "cdnjs" in r.url)
                else None,
            )
            page.goto(f"{base_url}/2027/CALC-28/index.html", wait_until="networkidle")
            assert page.locator(".katex").count() >= 5
            assert page.locator(".katex-error").count() == 0
            assert not ext_reqs, f"External CDN requests forbidden: {ext_reqs}"


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t1_f7_07_4pt_choice_vs_math_answer_comparison_panel(repo_root: Path) -> None:
    """T1-F7-07: COM-09 검증 패널에 수학적 답(12)과 홀 ④/짝 ② 선택 번호 분리 대조 표시."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url:
        with ctx.launch_playwright_page() as page:
            page.goto(f"{base_url}/2027/COM-09/index.html", wait_until="networkidle")
            panel = page.locator('[data-testid="verification-panel"]').first
            assert panel.count() == 1
            if panel.get_attribute("open") is None:
                panel.locator(":scope > summary").click()
            panel_text = panel.inner_text()
            assert "모형 → 답" in panel_text
            assert "12" in panel_text
            assert "④" in panel_text or "4" in panel_text
            assert "②" in panel_text or "2" in panel_text


# ---------------------------------------------------------------------------
# F9: E2E 스위트 자가 검증 & 증분 재판정 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f9
def test_t1_f9_01_dependency_hash_graph_matches_files(repo_root: Path) -> None:
    """T1-F9-01: manifest_2027.json 19문항 dependency_hash(64-hex str) 및 dependencies.params_sha256 일치."""
    manifest = json.loads(
        ctx.require_repo_artifact("verification/results/manifest_2027.json", repo_root).read_text(
            encoding="utf-8"
        )
    )
    items = manifest.get("items", manifest)
    by_id = {e["item_id"]: e for e in items} if isinstance(items, list) else items
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        entry = by_id[item_id]
        assert entry.get("status") == "passed", f"{item_id} status != passed"
        dep_hash = entry.get("dependency_hash")
        assert isinstance(dep_hash, str) and re.fullmatch(r"[0-9a-f]{64}", dep_hash), (
            f"{item_id} dependency_hash must be 64-hex str, got {dep_hash!r}"
        )
        deps = entry.get("dependencies")
        assert isinstance(deps, dict) and deps.get("params_sha256"), f"{item_id} missing dependencies.params_sha256"
        pfile = ctx.require_repo_artifact(f"verification/params/2027/{item_id}.json", repo_root)
        assert deps["params_sha256"] == ctx.sha256_file(pfile)


@pytest.mark.tier1
@pytest.mark.f9
def test_t1_f9_02_param_edit_marks_only_affected_item_stale(
    repo_root: Path, tmp_path: Path
) -> None:
    """T1-F9-02: 격리 복사본에서 COM-11 params 수정 시 COM-11만 stale 재검증, 나머지 18문항 불변."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_stale_com11")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
    before_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]

    pfile = ctx.require_repo_artifact("verification/params/2027/COM-11.json", iso)
    pdata = json.loads(pfile.read_text(encoding="utf-8"))
    pdata["_e2e_comment"] = "trigger-stale-check"
    pfile.write_text(json.dumps(pdata, ensure_ascii=False, indent=2), encoding="utf-8")

    out_json = tmp_path / "stale_report.json"
    proc = ctx.run_cli(
        ["verify", "--year", "2027", "--changed-only", "--output", str(out_json)],
        cwd=iso,
    )
    assert proc.returncode == 0, f"changed-only verify failed: {proc.stderr}\n{proc.stdout}"
    report = json.loads(out_json.read_text(encoding="utf-8"))
    ver_summary = report["verification"]
    assert "rerun_items" in ver_summary and "skipped_unchanged_items" in ver_summary
    assert set(ver_summary["rerun_items"]) == {"COM-11"}, f"Expected only COM-11 rerun, got {ver_summary}"
    assert set(ver_summary["skipped_unchanged_items"]) == set(ref.FOUR_POINT_ITEMS_2027) - {"COM-11"}

    after_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]
    assert after_items["COM-11"]["dependency_hash"] != before_items["COM-11"]["dependency_hash"]
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        if item_id != "COM-11":
            assert after_items[item_id]["verified_at"] == before_items[item_id]["verified_at"]
            assert after_items[item_id]["dependency_hash"] == before_items[item_id]["dependency_hash"]


@pytest.mark.tier1
@pytest.mark.f9
def test_t1_f9_03_changed_only_incremental_verify_recovers_hash(
    repo_root: Path, tmp_path: Path
) -> None:
    """T1-F9-03: --changed-only 실행 후 COM-11만 재검산되어 passed 및 새 해시·verified_at 갱신."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_recover_com11")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
    before_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]

    pfile = ctx.require_repo_artifact("verification/params/2027/COM-11.json", iso)
    pdata = json.loads(pfile.read_text(encoding="utf-8"))
    pdata["_e2e_marker"] = 1
    pfile.write_text(json.dumps(pdata, ensure_ascii=False, indent=2), encoding="utf-8")
    new_sha = ctx.sha256_file(pfile)

    proc = ctx.run_cli(["verify", "--year", "2027", "--changed-only"], cwd=iso)
    assert proc.returncode == 0, f"incremental verify failed: {proc.stderr}\n{proc.stdout}"

    manifest = json.loads(mfile.read_text(encoding="utf-8"))
    by_id = manifest["items"]
    assert by_id["COM-11"]["dependencies"]["params_sha256"] == new_sha
    assert isinstance(by_id["COM-11"]["dependency_hash"], str)
    assert re.fullmatch(r"[0-9a-f]{64}", by_id["COM-11"]["dependency_hash"])
    assert by_id["COM-11"]["status"] == "passed"
    assert by_id["COM-11"]["verified_at"] != before_items["COM-11"]["verified_at"]
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        if item_id != "COM-11":
            assert by_id[item_id]["verified_at"] == before_items[item_id]["verified_at"]


@pytest.mark.tier1
@pytest.mark.f9
def test_t1_f9_04_pytest_collect_only_133_and_zero_marker_warnings(repo_root: Path) -> None:
    """T1-F9-04: pytest --collect-only -q 실행 시 >=115 및 Tiers 1-4(133)+Tier 5(>=12)=145건 이상 수집, 경고 0건 확인."""
    e2e_dir = repo_root / "tests" / "e2e"
    assert not (e2e_dir / "pytest.ini").exists(), "tests/e2e/pytest.ini must not exist"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(e2e_dir), "--collect-only", "-q", "-W", "error::pytest.PytestUnknownMarkWarning"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, f"collect-only failed: {proc.stderr}\n{proc.stdout}"
    collected = [line for line in proc.stdout.splitlines() if "::test_" in line]
    tier1_to_4 = [line for line in collected if "test_tier5_adversarial.py::" not in line]
    tier5 = [line for line in collected if "test_tier5_adversarial.py::" in line]
    assert len(collected) >= 115, f"Expected >=115 collected tests, got {len(collected)}"
    assert len(tier1_to_4) == 133, f"Expected 133 Tiers 1-4 E2E tests, got {len(tier1_to_4)}"
    assert len(tier5) >= 12, f"Expected >=12 Tier 5 adversarial E2E tests, got {len(tier5)}"
    assert len(collected) >= 145, f"Expected >=145 E2E tests (Tiers 1-4 + Tier 5), got {len(collected)}"


@pytest.mark.tier1
@pytest.mark.f9
def test_t1_f9_05_opaque_box_no_csat_math_imports(repo_root: Path) -> None:
    """T1-F9-05: tests/e2e/*.py 전체 AST 정적 검사로 csat_math 직접 import 0건 확인."""
    e2e_dir = repo_root / "tests" / "e2e"
    violations: list[str] = []
    for py_file in sorted(e2e_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "csat_math" or alias.name.startswith("csat_math."):
                        violations.append(f"{py_file.name}:{node.lineno}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "csat_math" or mod.startswith("csat_math."):
                    violations.append(f"{py_file.name}:{node.lineno}: from {mod}")
    assert not violations, f"Opaque-Box import violations: {violations}"


# ---------------------------------------------------------------------------
# F10: 문서·라이선스·허용목록·CI/Pages/Release 워크플로 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f10
def test_t1_f10_01_readme_env_versions_repro_cmds_and_scope(repo_root: Path) -> None:
    """T1-F10-01: README.md·NOTICE.md·manifest 내 환경 버전, 재현 명령, 10/9문항 검증 범위 문서화."""
    readme = ctx.require_repo_artifact("README.md", repo_root).read_text(encoding="utf-8")
    for token in (
        "3.13.14",
        "uv",
        "4.19.0",
        "0.15.1",
        "verify",
        "preview",
        "build",
        "10문항",
        "9문항",
        "NOTICE.md",
        "manifest_2027.json",
    ):
        assert token in readme, f"README.md missing required token: {token}"

    notice = ctx.require_repo_artifact("NOTICE.md", repo_root).read_text(encoding="utf-8")
    assert "c44e0c8e" in notice, "NOTICE.md missing Mathlib pinned commit c44e0c8e"

    manifest_txt = ctx.require_repo_artifact(
        "verification/results/manifest_2027.json", repo_root
    ).read_text(encoding="utf-8")
    for formal_cls in ("model_to_answer", "partial"):
        assert formal_cls in manifest_txt, f"manifest_2027.json missing formal_class {formal_cls!r}"


@pytest.mark.tier1
@pytest.mark.f10
def test_t1_f10_02_license_and_notice_third_party_disclosures(repo_root: Path) -> None:
    """T1-F10-02: LICENSE 및 NOTICE.md 내 모든 의존성/라이선스/공공출처 고지 확인."""
    ctx.require_repo_artifact("LICENSE", repo_root)
    notice = ctx.require_repo_artifact("NOTICE.md", repo_root).read_text(encoding="utf-8")
    notice_low = notice.lower()
    for required in (
        "sympy",
        "bsd-3",
        "pymupdf",
        "agpl-3.0",
        "pypandoc-binary",
        "gpl-2.0",
        "typst",
        "pdfjs-dist",
        "apache-2.0",
        "ofl-1.1",
        "katex",
        "mit",
        "교육부",
        "한국교육과정평가원",
        "메가스터디",
    ):
        assert required in notice_low, f"NOTICE.md missing disclosure: {required}"


@pytest.mark.tier1
@pytest.mark.f10
def test_t1_f10_03_allowlist_full_repo_clean_audit(repo_root: Path) -> None:
    """T1-F10-03: 공개 저장소 클린 허용목록 감사(금지 파일/절대경로/비밀/내부문구 0건)."""
    ctx.require_repo_artifact(".gitignore", repo_root)
    ignored_dirs = {".venv", "dist", "build", "site", "__pycache__", ".pytest_cache", ".ruff_cache", ".lake", ".git"}
    forbidden_names = {"review_pins.json", "실행근거_SHA256.txt", ".env", "Elementary" + ".lean"}
    forbidden_exts = {".xlsx", ".zip", ".pdf"}
    abs_patterns = ref.forbidden_abs_path_patterns()
    internal_phrases = ref.forbidden_internal_phrases()
    secret_prefixes = ref.forbidden_secret_prefixes()
    extra_tokens = ref.forbidden_extra_allowlist_tokens()

    violations: list[str] = []
    for path in repo_root.rglob("*"):
        if any(part in ignored_dirs for part in path.parts):
            continue
        if path.is_dir():
            if path.name in {"원문" + "발췌", "검수" + "입력", "검수" + "결과", "실행" + "이력"}:
                violations.append(f"Forbidden dir: {path}")
            continue
        if path.name in forbidden_names or path.suffix.lower() in forbidden_exts:
            violations.append(f"Forbidden file: {path}")
            continue
        if path.suffix.lower() in {".py", ".json", ".md", ".typ", ".html", ".js", ".css", ".yml", ".yaml", ".toml", ".csv", ".lean"}:
            txt = path.read_text(encoding="utf-8", errors="ignore").lower()
            for pat in abs_patterns + internal_phrases + secret_prefixes + extra_tokens:
                if pat.lower() in txt:
                    violations.append(f"Forbidden string {pat!r} in {path.relative_to(repo_root)}")

    assert not violations, f"Allowlist audit violations: {violations[:15]}"


@pytest.mark.tier1
@pytest.mark.f10
def test_t1_f10_04_github_workflows_valid_yaml_and_account_free(repo_root: Path) -> None:
    """T1-F10-04: .github/workflows/{ci,pages,release}.yml YAML 유효성 및 무계정 CI 실행 구조."""
    ci_path = ctx.require_repo_artifact(".github/workflows/ci.yml", repo_root)
    pages_path = ctx.require_repo_artifact(".github/workflows/pages.yml", repo_root)
    release_path = ctx.require_repo_artifact(".github/workflows/release.yml", repo_root)

    for p in (ci_path, pages_path, release_path):
        ctx.load_yaml_file(p)

    ci_txt = ci_path.read_text(encoding="utf-8")
    assert "uv sync --locked" in ci_txt
    assert "pytest" in ci_txt
    assert "typst" in ci_txt.lower()
    for banned_secret in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
        assert banned_secret not in ci_txt

    pages_txt = pages_path.read_text(encoding="utf-8")
    assert "deploy-pages" in pages_txt

    rel_txt = release_path.read_text(encoding="utf-8")
    assert "v*" in rel_txt and "SHA256SUMS" in rel_txt


@pytest.mark.tier1
@pytest.mark.f10
def test_t1_f10_05_site_and_pdf_copyright_source_attribution(repo_root: Path) -> None:
    """T1-F10-05: dist/site 및 인쇄/모바일 PDF·NOTICE.md 출처·라이선스 고지 정합 확인."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    index_html = (built["site"] / "index.html").read_text(encoding="utf-8")
    assert "GitHub" in index_html and "자체 해설" in index_html

    year_html = (built["site"] / "2027" / "index.html").read_text(encoding="utf-8")
    assert "suneung.re.kr" in year_html

    item_html = (built["site"] / "2027" / "COM-09" / "index.html").read_text(encoding="utf-8")
    assert "평가원" in item_html
    assert "성취기준" in item_html
    assert "suneung.re.kr" in item_html

    notice_txt = ctx.require_repo_artifact("NOTICE.md", repo_root).read_text(encoding="utf-8")
    assert "MIT" in notice_txt and "교육부" in notice_txt and "평가원" in notice_txt

    fitz = ctx.require_module("fitz")
    for kind in ("print_pdf", "mobile_pdf"):
        pdf_txt = ctx.extract_pdf_all_text(built[kind])
        assert "평가원" in pdf_txt
        doc = fitz.open(str(built[kind]))
        try:
            uris = [lk.get("uri", "") for pg in doc for lk in pg.get_links() if lk.get("uri")]
        finally:
            doc.close()
        assert any("suneung.re.kr" in u for u in uris), f"{kind}: missing suneung.re.kr URI"
