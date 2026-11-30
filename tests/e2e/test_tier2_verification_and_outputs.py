"""Tier 2 Boundary, Negative, & Corner Case tests for F5, F6, F7, F9, & F10.

Test IDs:
- T2-F5-01..07 (7 tests)
- T2-F6-01..06 (6 tests)
- T2-F7-01..06 (6 tests)
- T2-F9-01..05 (5 tests)
- T2-F10-01..06 (6 tests)
Total: 30 tests.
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


def _run_fraction_probe(repo_root: Path, probe_code: str) -> Any:
    """Execute verification/sympy/fraction_checks.py & common_a.py in .venv subprocess."""
    sympy_dir = ctx.require_repo_artifact("verification/sympy", repo_root)
    ctx.require_repo_artifact("verification/sympy/fraction_checks.py", repo_root)
    ctx.require_repo_artifact("verification/sympy/common_a.py", repo_root)
    venv_py = ctx.find_venv_python(repo_root)
    if venv_py is None:
        ctx.fail_closed(".venv Python 미존재로 fraction_checks 실행 불가")
        return {}
    driver = (
        "import json, sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0, r'{sympy_dir}')\n"
        "import common_a\n"
        "import fraction_checks as mod\n"
        "def upper_model(item_id, snippet, approved, changed):\n"
        "    if snippet not in (approved, changed):\n"
        "        return {'status': 'unknown', 'error': '대조한 조건과 지원하는 조건 변경 범위를 벗어남'}\n"
        "    try:\n"
        "        res = common_a.evaluate(item_id, {'condition_snippet': snippet})\n"
        "    except ValueError as exc:\n"
        "        return {'status': 'unknown', 'error': str(exc)}\n"
        "    return {'answer': str(res['answer']), 'checks': res['checks'], 'evidence': res['evidence'], 'status': 'passed' if all(c['ok'] for c in res['checks']) else 'failed'}\n"
        + probe_code
    )
    proc = subprocess.run(
        [str(venv_py), "-c", driver],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, f"fraction_checks probe error: {proc.stderr}\n{proc.stdout}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------------------
# F5 4점 검증·분수·범위 경계 케이스 (7건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f5
def test_t2_f5_01_com10_denominator_30_variants_accepted(repo_root: Path) -> None:
    """T2-F5-01: COM-10 분모 30 변형(\\frac{1}{30}, \\frac1{30}) 정확 계산 확인."""
    probe = """
p10 = json.loads((Path("verification/params/2027/COM-10.json")).read_text(encoding="utf-8"))
snippet = p10["model_inputs"]["condition_snippet"]
old_s, new_s = p10["mutation"]["snippet_replace"]
report = mod.check_item("COM-10", snippet, {"old": old_s, "new": new_s}, upper_model)
by_case = {c["case"]: c for c in report["cases"]}
c1 = by_case["분모 30 회귀 테스트"]
c2 = by_case[r"\\frac1{30}"]
d1 = common_a.triangle(snippet.replace(r"\\frac13", r"\\frac{1}{30}"))
d2 = common_a.triangle(snippet.replace(r"\\frac13", r"\\frac1{30}"))
print(json.dumps({"c1": c1, "c2": c2, "d1_bc": d1["evidence"]["BC_sq"], "d2_bc": d2["evidence"]["BC_sq"]}, ensure_ascii=False, default=str))
"""
    res = _run_fraction_probe(repo_root, probe)
    assert res["c1"]["direct"]["status"] == "calculated"
    assert res["c1"]["direct"]["BC_squared"] == "15283/605"
    assert res["c2"]["direct"]["status"] == "calculated"
    assert res["c2"]["direct"]["BC_squared"] == "15283/605"
    assert res["d1_bc"] == "15283/605" and res["d2_bc"] == "15283/605"


@pytest.mark.tier2
@pytest.mark.f5
def test_t2_f5_02_broken_fraction_12_variants_rejected(repo_root: Path) -> None:
    """T2-F5-02: 깨진 분수 12종(\\frac130 등) 모두 rejected 처리 확인."""
    probe = """
p10 = json.loads((Path("verification/params/2027/COM-10.json")).read_text(encoding="utf-8"))
snippet = p10["model_inputs"]["condition_snippet"]
old_s, new_s = p10["mutation"]["snippet_replace"]
report = mod.check_item("COM-10", snippet, {"old": old_s, "new": new_s}, upper_model)
by_case = {c["case"]: c for c in report["cases"]}
bad_inputs = [
    r"\\frac130", r"\\frac{1}{3}0", r"\\frac{1}{30}+0", r"\\frac{1}{3",
    r"\\frac1{3 0}", r"\\frac{}{30}", r"\\frac{- 1}{30}", r"\\frac1-3",
    r"\\frac{1.0}{3}", r"\\frac{１}{３}", r"1/30", r"\\dfrac13",
]
direct_errors = []
for lit in bad_inputs:
    try:
        common_a.triangle(snippet.replace(r"\\frac13", lit))
        direct_errors.append({"lit": lit, "rejected": False})
    except ValueError as exc:
        direct_errors.append({"lit": lit, "rejected": True, "err": str(exc)})
print(json.dumps({"cases": [by_case[x] for x in bad_inputs], "direct": direct_errors}, ensure_ascii=False, default=str))
"""
    res = _run_fraction_probe(repo_root, probe)
    assert len(res["cases"]) == 12 and len(res["direct"]) == 12
    for c in res["cases"]:
        assert c["direct"]["status"] == "rejected"
        assert c["upper"]["status"] == "unknown"
    for d in res["direct"]:
        assert d["rejected"] is True, d


@pytest.mark.tier2
@pytest.mark.f5
def test_t2_f5_03_zero_denom_unclosed_dollar_duplicate_cond_rejected(repo_root: Path) -> None:
    """T2-F5-03: 분모 0, 닫는 $ 누락, 조건 중복 입력 모두 rejected 확인."""
    probe = """
p10 = json.loads((Path("verification/params/2027/COM-10.json")).read_text(encoding="utf-8"))
snippet = p10["model_inputs"]["condition_snippet"]
old_s, new_s = p10["mutation"]["snippet_replace"]
report = mod.check_item("COM-10", snippet, {"old": old_s, "new": new_s}, upper_model)
by_case = {c["case"]: c for c in report["cases"]}
bad_texts = [
    snippet.replace(r"\\frac13", r"\\frac{1}{0}"),
    snippet.replace(r"\\frac13$", r"\\frac13"),
    snippet + " " + r"$\\cos C=\\frac13$",
]
direct_errors = []
for txt in bad_texts:
    try:
        common_a.triangle(txt)
        direct_errors.append({"rejected": False})
    except ValueError as exc:
        direct_errors.append({"rejected": True, "err": str(exc)})
print(json.dumps({
    "cases": [by_case["분모 0"], by_case["닫는 수식 기호 누락"], by_case["조건 중복"]],
    "direct": direct_errors,
}, ensure_ascii=False, default=str))
"""
    res = _run_fraction_probe(repo_root, probe)
    for c in res["cases"]:
        assert c["direct"]["status"] == "rejected"
    for d in res["direct"]:
        assert d["rejected"] is True


@pytest.mark.tier2
@pytest.mark.f5
def test_t2_f5_04_outside_model_boundary_returns_unknown_gate(repo_root: Path) -> None:
    """T2-F5-04: COM-10/COM-14 모형 범위 이탈 시 outside_model/unknown 게이트 반환."""
    probe = """
p10 = json.loads((Path("verification/params/2027/COM-10.json")).read_text(encoding="utf-8"))
s10 = p10["model_inputs"]["condition_snippet"]
o10, n10 = p10["mutation"]["snippet_replace"]
rep10 = mod.check_item("COM-10", s10, {"old": o10, "new": n10}, upper_model)
b10 = {c["case"]: c for c in rep10["cases"]}

p14 = json.loads((Path("verification/params/2027/COM-14.json")).read_text(encoding="utf-8"))
s14 = p14["model_inputs"]["condition_snippet"]
o14, n14 = p14["mutation"]["snippet_replace"]
rep14 = mod.check_item("COM-14", s14, {"old": o14, "new": n14}, upper_model)
b14 = {c["case"]: c for c in rep14["cases"]}

caught_direct = {}
for label, fn, txt in [
    ("c10_neg", common_a.triangle, s10.replace(r"\\frac13", r"-\\frac13")),
    ("c10_gt1", common_a.triangle, s10.replace(r"\\frac13", r"\\frac43")),
    ("c14_neg", common_a.logarithms, s14.replace(r"-\\frac16", r"-\\frac{1}{60}")),
    ("c14_pos", common_a.logarithms, s14.replace(r"-\\frac16", r"+\\frac16")),
]:
    try:
        fn(txt)
        caught_direct[label] = False
    except common_a.FractionOutsideModel:
        caught_direct[label] = True
print(json.dumps({
    "c10": [b10[k] for k in (r"-\\frac13", r"\\frac{1}{-3}", r"\\frac33", r"\\frac43")],
    "c14": [b14[k] for k in (r"-\\frac{1}{60}", r"+\\frac16")],
    "caught_direct": caught_direct,
}, ensure_ascii=False, default=str))
"""
    res = _run_fraction_probe(repo_root, probe)
    for entry in res["c10"] + res["c14"]:
        assert entry["direct"]["status"] == "outside_model"
        assert entry["upper"]["status"] == "unknown"
    assert all(res["caught_direct"].values())


@pytest.mark.tier2
@pytest.mark.f5
def test_t2_f5_05_formal_class_exaggeration_and_elementary_rejection(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F5-05: 비4점 Lean 정리 혼입 시 verify 실패 및 manifest formal_class 과장 시 복구."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_formal_exag")
    pfile = ctx.require_repo_artifact("verification/params/2027/COM-10.json", iso)
    pdata = json.loads(pfile.read_text(encoding="utf-8"))
    pdata["primary_theorems"].append("CSAT2027." + ("Elementary" + ".q10_fake"))
    pfile.write_text(json.dumps(pdata, ensure_ascii=False, indent=2), encoding="utf-8")

    proc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso)
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "COM-10" in combined and "미발견" in combined

    # Also verify manifest formal_class exaggeration is detected as stale and repaired
    iso2 = ctx.create_isolated_repo(tmp_path, "iso_manifest_exag")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso2)
    mdata = json.loads(mfile.read_text(encoding="utf-8"))
    mdata["items"]["COM-10"]["formal_class"] = "model_to_answer"
    mfile.write_text(json.dumps(mdata, ensure_ascii=False, indent=2), encoding="utf-8")
    out_rep = tmp_path / "repaired_exag.json"
    proc2 = ctx.run_cli(["verify", "--year", "2027", "--changed-only", "--output", str(out_rep)], cwd=iso2)
    assert proc2.returncode == 0
    rep_json = json.loads(out_rep.read_text(encoding="utf-8"))
    assert "COM-10" in rep_json["verification"]["rerun_items"]
    repaired_manifest = json.loads(mfile.read_text(encoding="utf-8"))
    assert repaired_manifest["items"]["COM-10"]["formal_class"] == "partial"


@pytest.mark.tier2
@pytest.mark.f5
def test_t2_f5_06_choice_mismatch_or_missing_alt_id_rejected(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F5-06: 선택번호 불일치 또는 alt-GEO-30-1 변조 시 verify가 원인 메시지와 함께 실패."""
    ctx.ensure_cli_available(repo_root)
    iso1 = ctx.create_isolated_repo(tmp_path, "iso_choice_mismatch")
    dfile = ctx.require_repo_artifact("data/years/2027.json", iso1)
    data = json.loads(dfile.read_text(encoding="utf-8"))
    for it in data["items"]:
        if it["id"].endswith("COM-09"):
            it["forms"]["even"]["official_answer"] = 3
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    p1 = ctx.run_cli(["verify", "--year", "2027"], cwd=iso1)
    assert p1.returncode != 0
    c1 = p1.stderr + p1.stdout
    assert "AttributeError" not in c1
    assert "COM-09" in c1 and "정답 번호 불일치" in c1

    iso2 = ctx.create_isolated_repo(tmp_path, "iso_alt_drop")
    pgeo = ctx.require_repo_artifact("verification/params/2027/GEO-30.json", iso2)
    gdata = json.loads(pgeo.read_text(encoding="utf-8"))
    gdata["alternatives"][0]["id"] = "alt-GEO-30-MISSING"
    pgeo.write_text(json.dumps(gdata, ensure_ascii=False, indent=2), encoding="utf-8")
    p2 = ctx.run_cli(["verify", "--year", "2027"], cwd=iso2)
    assert p2.returncode != 0
    c2 = p2.stderr + p2.stdout
    assert "AttributeError" not in c2
    assert "별해" in c2 or "alt-GEO-30-MISSING" in c2


@pytest.mark.tier2
@pytest.mark.f5
@pytest.mark.requires_lean
def test_t2_f5_07_lean_sorry_or_unauthorized_native_decide_rejected(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F5-07: Lean 모듈에 sorry/admit/axiom/unsafe 삽입 시 verify --lean 실패(비-Probability native_decide 차단은 T1-F5-06 담당)."""
    ctx.ensure_cli_available(repo_root)
    ctx.check_wsl_lean_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_lean_case")
    lean_file = ctx.require_repo_artifact("verification/lean/CommonA.lean", iso)
    lean_file.write_text(
        lean_file.read_text(encoding="utf-8")
        + "\ntheorem e2e_injected_sorry : 1 = 1 := by sorry\n",
        encoding="utf-8",
    )

    proc = ctx.run_cli(["verify", "--year", "2027", "--lean"], cwd=iso, timeout=300)
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "금지된 선언(sorry/admit/axiom/unsafe)" in combined, combined


# ---------------------------------------------------------------------------
# F6 PDF 조판·링크·가터 경계 케이스 (6건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t2_f6_01_gutter_ink_violation_caught_by_qa(repo_root: Path, tmp_path: Path) -> None:
    """T2-F6-01: A4 2단 가터(7mm) 잉크 침범 변조 시 빌드 PDF QA가 실패."""
    ctx.ensure_cli_available(repo_root)
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_gutter_bad")
    tpl = ctx.require_repo_artifact("templates/typst/두단.typ", iso)
    tpl_txt = tpl.read_text(encoding="utf-8")
    patched = tpl_txt.replace(
        "columns(2, gutter: 7mm, body)",
        "columns(2, gutter: 7mm, [\n  #place(top + left, dx: 91mm, dy: 120mm)[#rect(width: 4mm, height: 12mm, fill: black)]\n  #body\n])",
    )
    assert patched != tpl_txt
    tpl.write_text(patched, encoding="utf-8")

    proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "print", "--out", str(tmp_path / "dist_g")],
        cwd=iso,
        timeout=240,
    )
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "2단 가터 침범" in combined


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t2_f6_02_footer_violation_or_empty_column_caught_by_qa(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F6-02: 꼬리말 침범 또는 빈 단 유발 변조 Typst 템플릿 빌드 시 QA 실패."""
    ctx.ensure_cli_available(repo_root)
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_footer_bad")
    tpl = ctx.require_repo_artifact("templates/typst/두단.typ", iso)
    tpl_txt = tpl.read_text(encoding="utf-8")
    patched = tpl_txt.replace(
        "columns(2, gutter: 7mm, body)",
        'columns(2, gutter: 7mm, [\n  #place(bottom + left, dy: 14mm)[#text(size: 12pt)[FOOTER_INVASION_TEST]]\n  #body\n])',
    )
    assert patched != tpl_txt
    tpl.write_text(patched, encoding="utf-8")

    proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "print", "--out", str(tmp_path / "dist_f")],
        cwd=iso,
        timeout=240,
    )
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert any(
        k in combined
        for k in ("꼬리말 침범", "꼬리말 구분선 침범", "꼬리말 영역 누락", "빈 단 발생", "페이지 가장자리 침범")
    ), combined


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t2_f6_03_raw_tex_typst_code_or_missing_glyph_caught_by_qa(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F6-03: PDF 본문에 생 TeX(\\frac) 또는 조판 코드(rgb(\"#) 노출 시 QA 실패."""
    ctx.ensure_cli_available(repo_root)
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_raw_tex")
    dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
    data = json.loads(dfile.read_text(encoding="utf-8"))
    data["items"][0]["first_idea"] = 'raw \\frac{1}{2} and rgb("#ff0000") leaked'
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "print", "--out", str(tmp_path / "dist_tex")],
        cwd=iso,
        timeout=240,
    )
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert any(k in combined for k in ("수식 조판 코드 노출", "TeX 원문 노출")), combined


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t2_f6_04_disallowed_external_uri_caught_by_qa(repo_root: Path, tmp_path: Path) -> None:
    """T2-F6-04: 비허용 외부 URL(https://evil.example.com) PDF 삽입 시 QA 실패."""
    ctx.ensure_cli_available(repo_root)
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_bad_uri")
    tpl = ctx.require_repo_artifact("templates/typst/판형.typ", iso)
    txt = tpl.read_text(encoding="utf-8")
    patched = txt.replace(
        "#heading(level: 2, outlined: true, bookmarked: true)[#title]",
        '#heading(level: 2, outlined: true, bookmarked: true)[#title] #link("https://evil.example.com")[evil]',
    )
    assert patched != txt
    tpl.write_text(patched, encoding="utf-8")

    proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "print", "--out", str(tmp_path / "dist_uri")],
        cwd=iso,
        timeout=240,
    )
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "비허용 외부 URI 링크" in combined and "evil.example.com" in combined, combined


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t2_f6_05_official_ref_below_clue_or_wrong_col_caught(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F6-05: #official-ref 위치가 '첫 단서' 아래로 밀린 변조 템플릿 빌드 시 QA 실패."""
    ctx.ensure_cli_available(repo_root)
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_ref_order")
    tpl = ctx.require_repo_artifact("templates/typst/판형.typ", iso)
    txt = tpl.read_text(encoding="utf-8")
    patched = txt.replace("#let official-ref(", "#let official-ref-orig(")
    assert patched != txt
    patched += "\n#let official-ref(..args) = place(dy: 45pt)[#official-ref-orig(..args)]\n"
    tpl.write_text(patched, encoding="utf-8")

    proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "print", "--out", str(tmp_path / "dist_ref")],
        cwd=iso,
        timeout=240,
    )
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "문항 헤더·공식링크·첫단서 순서/단 분리" in combined, combined


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t2_f6_06_internal_review_phrases_in_pdf_caught_by_qa(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F6-06: PDF 본문에 내부 검수 문구 주입 시 QA 실패."""
    ctx.ensure_cli_available(repo_root)
    ctx.check_typst_available()
    iso = ctx.create_isolated_repo(tmp_path, "iso_internal_pdf")
    tpl = ctx.require_repo_artifact("templates/typst/판형.typ", iso)
    txt = tpl.read_text(encoding="utf-8")
    phrase = ("a" + "gy ") + ("지적" + "에 따라") + " 수정"
    patched = txt.replace(
        "#heading(level: 2, outlined: true, bookmarked: true)[#title]",
        f"#heading(level: 2, outlined: true, bookmarked: true)[#title] #text(size: 7pt)[{phrase}]",
    )
    assert patched != txt
    tpl.write_text(patched, encoding="utf-8")

    proc = ctx.run_cli(
        ["build", "--year", "2027", "--format", "print", "--out", str(tmp_path / "dist_int")],
        cwd=iso,
        timeout=240,
    )
    assert proc.returncode != 0
    combined = proc.stderr + proc.stdout
    assert "AttributeError" not in combined
    assert "금지 문구 노출" in combined, combined


# ---------------------------------------------------------------------------
# F7 정적 웹 & KICE PDF.js 뷰어 경계 케이스 (6건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t2_f7_01_com07_com09_odd_even_toggle_switches_page_without_refetch(
    repo_root: Path, live_network: bool
) -> None:
    """T2-F7-01: COM-07·COM-09 자동 렌더 후 홀/짝 전환 시 페이지·정답 즉시 변경 및 PDF 재다운로드 0건."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url, ctx.mock_kice_cors_server() as mock_kice:
        with ctx.launch_playwright_page() as page:
            ctx.attach_kice_route_if_local(page, mock_kice, live_network)
            for item_id, odd_ans, even_ans in (("COM-07", "②", "④"), ("COM-09", "④", "②")):
                page.goto(f"{base_url}/2027/{item_id}/index.html", wait_until="networkidle")
                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('canvas.viewer-canvas');
                        return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0 && c.height > 0);
                    }""",
                    timeout=15000,
                )
                req_count_before = len(mock_kice["requests"])
                odd_snap = page.locator("canvas.viewer-canvas").first.evaluate("c => c.toDataURL()")

                page.locator('[data-form-btn="even"]').click()
                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('canvas.viewer-canvas');
                        return Boolean(c && !c.hidden && c.dataset.renderedForm === 'even' && c.width > 0 && c.height > 0);
                    }""",
                    timeout=15000,
                )
                even_snap = page.locator("canvas.viewer-canvas").first.evaluate("c => c.toDataURL()")
                assert odd_snap != even_snap, f"{item_id}: canvas did not update on even toggle"
                if not live_network:
                    assert len(mock_kice["requests"]) == req_count_before, (
                        f"{item_id}: PDF refetched on odd/even toggle"
                    )
                body_txt = page.locator("body").inner_text()
                assert odd_ans in body_txt and even_ans in body_txt


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t2_f7_02_kice_pdf_404_or_offline_shows_graceful_fallback(repo_root: Path) -> None:
    """T2-F7-02: KICE PDF 404/네트워크 차단 시 크래시·큰 빈칸 없이 컴팩트 안내, HTML 선택지 및 공식 링크 유지."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url, ctx.mock_kice_cors_server(fail_404=True) as mock_404:
        with ctx.launch_playwright_page() as page:
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            ctx.attach_kice_route_if_local(page, mock_404, live=False)
            page.goto(f"{base_url}/2027/COM-09/index.html", wait_until="networkidle")
            page.wait_for_function(
                "() => { const s = document.querySelector('.viewer-status'); return Boolean(s && !s.hidden && s.textContent.includes('불러오지 못했습니다')); }",
                timeout=15000,
            )
            assert not page_errors, f"Unhandled page errors on 404 fallback: {page_errors}"
            assert page.locator("canvas.viewer-canvas").first.evaluate(
                "c => Boolean(c.hidden && !c.dataset.renderedForm)"
            )
            wrap_box = page.locator(".viewer-canvas-wrap").first.bounding_box()
            assert wrap_box is not None and wrap_box["height"] < 120
            choices_box = page.locator('.choices-list[data-choices-form="odd"]').first.bounding_box()
            assert choices_box is not None and choices_box["height"] > 15
            assert page.locator("a[href*='27DaeSuneung_2.pdf']").count() >= 1
            assert page.locator("a[href*='suneung.re.kr']").count() >= 1


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t2_f7_03_kice_cors_missing_content_range_zero_206_errors(repo_root: Path) -> None:
    """T2-F7-03: Content-Range 미노출 CORS 서버에서 클릭 없이 자동 요청/렌더 및 206 오류 0건."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url, ctx.mock_kice_cors_server() as mock_kice:
        with ctx.launch_playwright_page() as page:
            console_errors: list[str] = []
            page.on(
                "console",
                lambda m: console_errors.append(m.text) if m.type == "error" else None,
            )
            ctx.attach_kice_route_if_local(page, mock_kice, live=False)
            page.goto(f"{base_url}/2027/COM-09/index.html", wait_until="networkidle")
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
            assert non_white > 50, f"Canvas rendered blank (non_white={non_white})"
            assert len(mock_kice["requests"]) == 1, "Expected single HTTP request to mock KICE CORS server"
            assert not any("Content-Range" in e or "206" in e for e in console_errors), (
                f"Range/CORS console errors: {console_errors}"
            )


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t2_f7_04_mobile_390_math_overflow_x_no_page_scroll(repo_root: Path) -> None:
    """T2-F7-04: 모바일(390x844) 긴 수식 페이지 전체 수평 overflow 없음."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url:
        with ctx.launch_playwright_page((390, 844)) as page:
            for item_id in ("CALC-28", "COM-09"):
                page.goto(f"{base_url}/2027/{item_id}/index.html", wait_until="networkidle")
                overflow = page.evaluate(
                    "() => document.documentElement.scrollWidth > window.innerWidth"
                )
                assert not overflow, f"{item_id}: mobile 390px horizontal page overflow detected"


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t2_f7_05_2pt_3pt_item_no_4pt_panel_and_no_overlap(repo_root: Path) -> None:
    """T2-F7-05: 2점 문항(/2027/COM-01/index.html)에서 4점 전용 검증 코드 패널 미노출."""
    built = ctx.ensure_built_artifacts(2027, "web")
    with ctx.serve_static_dir(built["site"]) as base_url:
        with ctx.launch_playwright_page() as page:
            page.goto(f"{base_url}/2027/COM-01/index.html", wait_until="networkidle")
            assert page.locator('[data-testid="verification-panel"]').count() == 0
            assert page.locator("[data-copy-code]").count() == 0
            assert page.locator('section[aria-label="기본 풀이"]').first.is_visible()


@pytest.mark.tier2
@pytest.mark.f7
def test_t2_f7_06_static_site_outputs_zero_forbidden_strings(repo_root: Path) -> None:
    """T2-F7-06: 정적 웹 전체 산출물(HTML/JS/JSON) 내 절대경로·내부문구·stem 노출 0건."""
    built = ctx.ensure_built_artifacts(2027, "web")
    forbidden = ref.forbidden_abs_path_patterns() + ref.forbidden_internal_phrases()
    hits: list[str] = []
    for path in built["site"].rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".html", ".js", ".json"}:
            continue
        if "vendor" in path.parts:
            continue
        txt = path.read_text(encoding="utf-8", errors="ignore")
        for pat in forbidden:
            if pat in txt:
                hits.append(f"{pat!r} in {path.relative_to(built['site'])}")
        if path.suffix.lower() == ".json" and '"stem"' in txt:
            hits.append(f"stem key in {path.relative_to(built['site'])}")
    assert not hits, f"Forbidden strings in site output: {hits[:10]}"


# ---------------------------------------------------------------------------
# F9 E2E 자가검증·증분 stale 경계 케이스 (5건)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f9
def test_t2_f9_01_manifest_tampered_hash_detected_as_stale(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F9-01: manifest_2027.json의 특정 문항 dependency_hash 구버전 변조 시 stale 감지 및 복구."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_stale_manifest")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
    mdata = json.loads(mfile.read_text(encoding="utf-8"))
    before_items = mdata["items"]
    mdata["items"]["COM-12"]["dependency_hash"] = "0" * 64
    mfile.write_text(json.dumps(mdata, ensure_ascii=False, indent=2), encoding="utf-8")

    out_json = tmp_path / "stale_check.json"
    proc = ctx.run_cli(
        ["verify", "--year", "2027", "--changed-only", "--output", str(out_json)],
        cwd=iso,
    )
    assert proc.returncode == 0
    report = json.loads(out_json.read_text(encoding="utf-8"))
    ver_summary = report["verification"]
    assert "rerun_items" in ver_summary
    assert set(ver_summary["rerun_items"]) == {"COM-12"}
    after_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]
    assert after_items["COM-12"]["dependency_hash"] != "0" * 64
    assert after_items["COM-12"]["status"] == "passed"
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        if item_id != "COM-12":
            assert after_items[item_id]["verified_at"] == before_items[item_id]["verified_at"]


@pytest.mark.tier2
@pytest.mark.f9
def test_t2_f9_02_shared_sympy_module_edit_stales_only_dependents(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F9-02: 공유 SymPy 모듈(common_a.py) 수정 시 의존 문항군만 stale, PROB-28/GEO-30 제외."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_shared_sympy")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
    before_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]

    common_a = ctx.require_repo_artifact("verification/sympy/common_a.py", iso)
    common_a.write_text(
        common_a.read_text(encoding="utf-8") + "\n# e2e hash bump\n",
        encoding="utf-8",
    )
    out_json = tmp_path / "shared_stale.json"
    proc = ctx.run_cli(
        ["verify", "--year", "2027", "--changed-only", "--output", str(out_json)],
        cwd=iso,
    )
    assert proc.returncode == 0
    report = json.loads(out_json.read_text(encoding="utf-8"))
    ver_summary = report["verification"]
    assert "rerun_items" in ver_summary
    rerun = set(ver_summary["rerun_items"])
    assert ref.COMMON_A_ITEMS <= rerun, f"Expected common_a items stale, got {rerun}"
    assert "PROB-28" not in rerun and "GEO-30" not in rerun

    after_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]
    assert after_items["PROB-28"]["verified_at"] == before_items["PROB-28"]["verified_at"]
    assert after_items["GEO-30"]["verified_at"] == before_items["GEO-30"]["verified_at"]


@pytest.mark.tier2
@pytest.mark.f9
def test_t2_f9_03_alternative_edit_stales_only_target_item_and_alt(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F9-03: GEO-30 별해 수정 시 GEO-30만 stale 재판정, 나머지 18문항 불변."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_alt_stale")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
    before_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]

    dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
    data = json.loads(dfile.read_text(encoding="utf-8"))
    for it in data["items"]:
        if it["id"].endswith("GEO-30"):
            it["alternatives"][0]["steps"][0] += " "
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    out_json = tmp_path / "alt_stale.json"
    proc = ctx.run_cli(
        ["verify", "--year", "2027", "--changed-only", "--output", str(out_json)],
        cwd=iso,
    )
    assert proc.returncode == 0
    report = json.loads(out_json.read_text(encoding="utf-8"))
    ver_summary = report["verification"]
    assert "rerun_items" in ver_summary
    assert set(ver_summary["rerun_items"]) == {"GEO-30"}, f"Expected only GEO-30 stale, got {ver_summary}"

    after_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]
    assert after_items["GEO-30"]["verified_at"] != before_items["GEO-30"]["verified_at"]
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        if item_id != "GEO-30":
            assert after_items[item_id]["verified_at"] == before_items[item_id]["verified_at"]


@pytest.mark.tier2
@pytest.mark.f9
def test_t2_f9_04_fail_closed_guard_never_skips_missing_artifacts(repo_root: Path) -> None:
    """T2-F9-04: tests/e2e/ 내 skip 호출 0건 및 Fail-Closed 가드 실제 실패 확인."""
    e2e_dir = repo_root / "tests" / "e2e"
    skip_call = "pytest." + "skip("
    for py_file in sorted(e2e_dir.glob("*.py")):
        txt = py_file.read_text(encoding="utf-8")
        assert skip_call not in txt, f"{py_file.name} uses forbidden skip call"

    with pytest.raises(pytest.fail.Exception, match="Fail-Closed"):
        ctx.require_repo_artifact("nonexistent_m2_artifact_sentinel_12345.json", repo_root)


@pytest.mark.tier2
@pytest.mark.f9
def test_t2_f9_05_changed_only_with_zero_changes_fast_noop(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F9-05: 변경 0건 상태에서 --changed-only 실행 시 19문항 전부 스킵·verified_at 불변."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_noop_stale")
    mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
    before_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]

    out_json = tmp_path / "noop_stale.json"
    proc = ctx.run_cli(
        ["verify", "--year", "2027", "--changed-only", "--output", str(out_json)],
        cwd=iso,
    )
    assert proc.returncode == 0
    report = json.loads(out_json.read_text(encoding="utf-8"))
    ver_summary = report["verification"]
    assert "rerun_items" in ver_summary and "skipped_unchanged_items" in ver_summary
    assert ver_summary["rerun_items"] == []
    assert set(ver_summary["skipped_unchanged_items"]) == set(ref.FOUR_POINT_ITEMS_2027)

    after_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]
    for item_id in ref.FOUR_POINT_ITEMS_2027:
        assert after_items[item_id]["verified_at"] == before_items[item_id]["verified_at"]
        assert after_items[item_id]["dependency_hash"] == before_items[item_id]["dependency_hash"]


# ---------------------------------------------------------------------------
# F10 허용목록·보안·금지문자·릴리스 경계 케이스 (6건)
# ---------------------------------------------------------------------------


def _run_allowlist_gate_or_assert(iso: Path, tmp_path: Path) -> None:
    """Execute repository allowlist test/check in isolated repo and assert failure."""
    allowlist_test = iso / "tests" / "test_allowlist.py"
    # Copy tests/test_allowlist.py if present in REPO_ROOT (isolated_repo skips tests/)
    src_allow = ctx.REPO_ROOT / "tests" / "test_allowlist.py"
    if src_allow.is_file():
        allowlist_test.parent.mkdir(parents=True, exist_ok=True)
        allowlist_test.write_text(src_allow.read_text(encoding="utf-8"), encoding="utf-8")
        venv_py = ctx.find_venv_python(ctx.REPO_ROOT)
        if venv_py is None:
            ctx.fail_closed(".venv Python 미존재로 allowlist 테스트 실행 불가")
            return
        proc = subprocess.run(
            [str(venv_py), "-m", "pytest", str(allowlist_test), "-q"],
            cwd=str(iso),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        assert proc.returncode != 0, f"test_allowlist.py passed despite forbidden injection:\n{proc.stdout}"
    else:
        proc = ctx.run_cli(["verify", "--year", "2027", "--allowlist"], cwd=iso)
        assert proc.returncode != 0, "Allowlist gate failed to reject injected violation"


@pytest.mark.tier2
@pytest.mark.f10
def test_t2_f10_01_allowlist_catches_injected_forbidden_files(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F10-01: *DaeSuneung*.pdf, 금지된 비공개 폴더, *.xlsx 침투 시 허용목록 차단."""
    ctx.require_repo_artifact(".gitignore", repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_allow_files")
    (iso / "27DaeSuneung_2.pdf").write_bytes(b"%PDF-1.4\n")
    excerpt_dir = iso / ("원문" + "발췌")
    excerpt_dir.mkdir(exist_ok=True)
    (excerpt_dir / "x.svg").write_text("<svg/>", encoding="utf-8")
    (iso / "bad.xlsx").write_bytes(b"PK")
    _run_allowlist_gate_or_assert(iso, tmp_path)


@pytest.mark.tier2
@pytest.mark.f10
def test_t2_f10_02_allowlist_catches_injected_abs_paths(repo_root: Path, tmp_path: Path) -> None:
    """T2-F10-02: 공개 파일에 로컬 절대경로 문자열 침투 시 허용목록 차단."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_allow_paths")
    bad_path = ("D:" + "\\") + ("Drop" + "box\\secret")
    (iso / "README.md").write_text(
        (iso / "README.md").read_text(encoding="utf-8") + f"\n{bad_path}\n",
        encoding="utf-8",
    )
    _run_allowlist_gate_or_assert(iso, tmp_path)


@pytest.mark.tier2
@pytest.mark.f10
def test_t2_f10_03_allowlist_catches_injected_secrets_and_env(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F10-03: .env 또는 토큰 패턴 침투 시 비밀정보 스캔 실패."""
    iso = ctx.create_isolated_repo(tmp_path, "iso_allow_secrets")
    tok = ("gh" + "p_") + ("A1B2C3D4" * 4)
    (iso / ".env").write_text(f"TOKEN={tok}\n", encoding="utf-8")
    (iso / "README.md").write_text(
        (iso / "README.md").read_text(encoding="utf-8") + f"\n{tok}\n",
        encoding="utf-8",
    )
    _run_allowlist_gate_or_assert(iso, tmp_path)


@pytest.mark.tier2
@pytest.mark.f10
def test_t2_f10_04_allowlist_catches_injected_internal_review_phrases(
    repo_root: Path, tmp_path: Path
) -> None:
    """T2-F10-04: README.md 및 src/csat_math/*.py 내부 검수 문구 침투 시 허용목록 감사 실패."""
    phrase = ("car" + "bon ") + ("지적" + "에 따라")

    iso_readme = ctx.create_isolated_repo(tmp_path, "iso_allow_phrases_readme")
    (iso_readme / "README.md").write_text(
        (iso_readme / "README.md").read_text(encoding="utf-8") + f"\n{phrase}\n",
        encoding="utf-8",
    )
    _run_allowlist_gate_or_assert(iso_readme, tmp_path)

    iso_src = ctx.create_isolated_repo(tmp_path, "iso_allow_phrases_src")
    cli_file = ctx.require_repo_artifact("src/csat_math/cli.py", iso_src)
    cli_file.write_text(
        cli_file.read_text(encoding="utf-8") + f"\n# {phrase}\n",
        encoding="utf-8",
    )
    _run_allowlist_gate_or_assert(iso_src, tmp_path)


@pytest.mark.tier2
@pytest.mark.f10
def test_t2_f10_05_gitignore_covers_all_build_cache_and_pdf_patterns(repo_root: Path) -> None:
    """T2-F10-05: .gitignore가 dist/, build/, .venv/, __pycache__/, .lake/, *.pdf, .env 모두 포함."""
    gi = ctx.require_repo_artifact(".gitignore", repo_root).read_text(encoding="utf-8")
    for pat in ("dist/", "build/", ".venv/", "__pycache__/", ".lake/", "*.pdf", ".env"):
        assert pat in gi, f".gitignore missing pattern: {pat}"


@pytest.mark.tier2
@pytest.mark.f10
def test_t2_f10_06_site_bundle_contains_zero_agpl_gpl_artifacts(repo_root: Path) -> None:
    """T2-F10-06: 정적 웹 산출물(dist/site/) 내 pymupdf/fitz/pandoc 아티팩트 0건."""
    built = ctx.ensure_built_artifacts(2027, "web")
    bad = []
    for path in built["site"].rglob("*"):
        low = str(path.relative_to(built["site"])).lower()
        if any(tok in low for tok in ("pymupdf", "fitz", "pandoc")):
            bad.append(low)
    assert not bad, f"AGPL/GPL artifacts leaked into dist/site: {bad}"
