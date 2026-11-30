"""Tier 5 Adversarial Coverage Hardening tests (T5-01..T5-12).

Opaque-Box adversarial & regression gate covering:
- D1: Subset / cross-section print preview QA (`CALC-30`, `COM-05+CALC-30`, `COM-20+GEO-30`)
- D2: CI `lean-audit` pytest collection under `--no-default-groups --group dev`
- D3: Web `<title>` HTML escaping, `@@CSATMATH_*@@` token collision, KaTeX safety
- D4: CLI/config boundary checks (`official_answer`, `forms`, `title`/`caption`, `\\cap`)
- D5: Manifest tampering/recovery, missing `lean_receipt`, missing-manifest `--item` guard, `pi` math
- Multi-item viewer cache & `cmaps`/`standard_fonts`, `--commit-sha` fallback/safety,
  multi-module SymPy `--changed-only` propagation, MCP composite filters, allowlist blind spots,
  and GitHub Actions CLI/artifact parity.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

import pytest

import conftest as ctx
import reference_matrix as ref


# ---------------------------------------------------------------------------
# Helpers (Opaque-Box, stdlib-only)
# ---------------------------------------------------------------------------


def _manifest_digest(entry: dict[str, Any]) -> str:
    payload = {k: v for k, v in entry.items() if k != "integrity_sha256"}
    raw = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        default=str,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _extract_cli_options_from_help(help_text: str) -> set[str]:
    return set(re.findall(r"--[a-z0-9][a-z0-9-]*", help_text))


def _collect_workflow_run_scripts(wf_path: Path) -> list[str]:
    data = ctx.load_yaml_file(wf_path)
    if "__raw__" in data:
        return [str(data["__raw__"])]
    scripts: list[str] = []
    jobs = data.get("jobs") or {}
    for job in jobs.values():
        if not isinstance(job, dict):
            continue
        for step in job.get("steps") or []:
            if isinstance(step, dict) and isinstance(step.get("run"), str):
                scripts.append(step["run"])
    return scripts


def _run_allowlist_gate(iso: Path) -> subprocess.CompletedProcess[str]:
    src_allow = ctx.REPO_ROOT / "tests" / "test_allowlist.py"
    if not src_allow.is_file():
        ctx.fail_closed("tests/test_allowlist.py 미존재로 allowlist 게이트 실행 불가")
    dst_allow = iso / "tests" / "test_allowlist.py"
    dst_allow.parent.mkdir(parents=True, exist_ok=True)
    dst_allow.write_text(src_allow.read_text(encoding="utf-8"), encoding="utf-8")
    venv_py = ctx.find_venv_python(ctx.REPO_ROOT)
    if venv_py is None:
        ctx.fail_closed(".venv Python 미존재로 allowlist 테스트 실행 불가")
        raise AssertionError("unreachable")
    return subprocess.run(
        [str(venv_py), "-m", "pytest", str(dst_allow), "-q"],
        cwd=str(iso),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


# ---------------------------------------------------------------------------
# T5-01 .. T5-12
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.f3
@pytest.mark.f6
@pytest.mark.requires_typst
def test_t5_01_preview_calc30_and_cross_section_print_pdf(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-01 (F3 x F6 / D1): CALC-30 단독 및 교차 섹션 print preview 조판 QA 통과 확인."""
    ctx.check_typst_available()
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_t5_01")
    fitz = ctx.require_module("pymupdf")

    cases = [
        ("calc30_only", ["CALC-30"], ["미적분 30번", "심화 증명"]),
        ("com05_calc30", ["COM-05", "CALC-30"], ["공통 5번", "미적분 30번", "심화 증명"]),
        ("com20_geo30", ["COM-20", "GEO-30"], ["공통 20번", "기하 30번", "심화 증명"]),
    ]

    for slug, items, expected_markers in cases:
        out_dir = tmp_path / slug
        args = ["preview", "--year", "2027"]
        for item_id in items:
            args.extend(["--item", item_id])
        args.extend(["--format", "print", "--out", str(out_dir)])

        proc = ctx.run_cli(args, cwd=iso, timeout=180)
        assert proc.returncode == 0, (
            f"preview {items} failed (rc={proc.returncode}):\n{proc.stderr}\n{proc.stdout}"
        )
        assert "빈 단 발생" not in (proc.stderr + proc.stdout)

        pdfs = sorted(out_dir.rglob("*.pdf"))
        assert pdfs, f"No PDF produced for preview {items}"
        pdf_path = pdfs[0]
        doc = fitz.open(str(pdf_path))
        try:
            toc_titles = " ".join(entry[1] for entry in doc.get_toc())
            full_text = "\n".join(page.get_text("text") for page in doc)
            uris = [lk.get("uri", "") for pg in doc for lk in pg.get_links() if lk.get("uri")]
        finally:
            doc.close()

        for marker in expected_markers:
            assert marker in full_text or marker in toc_titles, (
                f"preview {items} PDF missing marker {marker!r}"
            )
        assert any("suneung.re.kr" in u for u in uris), f"preview {items} missing official URI"


@pytest.mark.tier5
@pytest.mark.f9
@pytest.mark.f10
def test_t5_02_ci_lean_audit_collection_under_dev_group_only(repo_root: Path) -> None:
    """T5-02 (F9 x F10 / D2): ci.yml lean-audit 의존성 차단 환경에서 pytest 수집 재현."""
    ci_path = ctx.require_repo_artifact(".github/workflows/ci.yml", repo_root)
    ci_data = ctx.load_yaml_file(ci_path)
    if "__raw__" in ci_data:
        ctx.fail_closed("PyYAML 미설치로 ci.yml 구조 파싱 불가")

    lean_job = (ci_data.get("jobs") or {}).get("lean-audit")
    assert isinstance(lean_job, dict), "ci.yml missing lean-audit job"

    sync_cmd = ""
    pytest_line = ""
    for step in lean_job.get("steps") or []:
        run_txt = step.get("run") if isinstance(step, dict) else None
        if not isinstance(run_txt, str):
            continue
        for raw_line in run_txt.splitlines():
            line = raw_line.strip()
            if "uv sync" in line:
                sync_cmd = line
            if "pytest" in line and "requires_lean" in line:
                pytest_line = line

    assert sync_cmd, "lean-audit missing uv sync step"
    assert pytest_line, "lean-audit missing pytest requires_lean step"

    # Extract pytest args exactly as configured in ci.yml (strip -v so -q prints node IDs)
    tokens = shlex.split(pytest_line)
    pytest_idx = next(i for i, tok in enumerate(tokens) if tok == "pytest" or tok.endswith("/pytest"))
    pytest_args = tokens[pytest_idx + 1 :]
    collect_args = [a for a in pytest_args if a not in ("-v", "--verbose")] + ["--collect-only", "-q"]

    # Determine which optional dependency groups are absent from lean-audit's uv sync
    blocked_roots: list[str] = []
    if "--no-default-groups" in sync_cmd:
        if "--group qa" not in sync_cmd:
            blocked_roots.extend(["PIL", "pymupdf", "fitz", "pypandoc"])
        if "--group mcp" not in sync_cmd:
            blocked_roots.append("mcp")

    py_exe = ctx.find_venv_python(repo_root) or Path(sys.executable)
    probe_code = "\n".join(
        [
            "import importlib.abc, sys",
            f"BLOCKED_ROOTS = set({blocked_roots!r})",
            "class Blocker(importlib.abc.MetaPathFinder):",
            "    def find_spec(self, fullname, path, target=None):",
            "        mod_root = fullname.split('.')[0]",
            "        if mod_root in BLOCKED_ROOTS:",
            "            raise ModuleNotFoundError(f'No module named {fullname!r}', name=fullname)",
            "        return None",
            "sys.meta_path.insert(0, Blocker())",
            "import pytest",
            f"raise SystemExit(pytest.main({collect_args!r}))",
        ]
    )
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    proc = subprocess.run(
        [str(py_exe), "-c", probe_code],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, (
        f"ci.yml lean-audit pytest collection failed under blocked groups {blocked_roots} "
        f"(args={pytest_args}, rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
    )
    collected = [ln for ln in proc.stdout.splitlines() if "::test_" in ln]
    assert len(collected) >= 2, f"Expected >=2 requires_lean tests collected, got {collected}"


@pytest.mark.tier5
@pytest.mark.f7
@pytest.mark.f2
@pytest.mark.requires_browser
def test_t5_03_web_title_xss_math_token_collision_and_katex_safety(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-03 (F7 x F2 / D3): <title> XSS 이스케이프, @@CSATMATH_99@@ 무충돌, $x < y$ & <b>raw</b> 안전성."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_t5_03")
    dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
    data = json.loads(dfile.read_text(encoding="utf-8"))

    xss_title = ("</ti" + "tle><scr" + "ipt>window.__t5xss=1</scr" + "ipt>")
    math_sentinel = "@@CSATMATH_99@@"
    raw_tag = "<b>raw</b>"

    for row in data["items"]:
        if row["id"].endswith("COM-01"):
            row["title"] = xss_title
            row["solution"].append(f"부등식 $x < y$ 와 리터럴 {raw_tag} 및 {math_sentinel} 테스트")
            break
    dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    out_dir = tmp_path / "web_t5_03"
    proc = ctx.run_cli(
        ["preview", "--year", "2027", "--item", "COM-01", "--format", "web", "--out", str(out_dir)],
        cwd=iso,
    )
    assert proc.returncode == 0, (
        f"preview web crashed on XSS/token collision (rc={proc.returncode}):\n{proc.stderr}\n{proc.stdout}"
    )

    html_file = out_dir / "site" / "2027" / "COM-01" / "index.html"
    assert html_file.is_file()
    html_text = html_file.read_text(encoding="utf-8")
    head_match = re.search(r"<head>([\s\S]*?)</head>", html_text, re.IGNORECASE)
    assert head_match is not None
    head_html = head_match.group(1)
    assert ("<scr" + "ipt>window.__t5xss") not in head_html, "Unescaped script tag in <head>"
    assert "&lt;/title&gt;" in head_html or "&lt;script&gt;" in head_html

    with ctx.serve_static_dir(out_dir / "site") as base_url:
        with ctx.launch_playwright_page((1280, 800)) as page:
            page.goto(f"{base_url}/2027/COM-01/index.html", wait_until="networkidle")
            assert page.evaluate("() => window.__t5xss") is None, "XSS payload executed!"
            assert page.locator(".katex-error").count() == 0, "KaTeX failed on $x < y$"
            assert page.locator(".step-body b").count() == 0, "Raw <b> HTML tag was not escaped"
            step_txt = "\n".join(page.locator(".step-body").all_inner_texts())
            assert raw_tag in step_txt
            assert math_sentinel in step_txt


@pytest.mark.tier5
@pytest.mark.f7
@pytest.mark.requires_browser
def test_t5_04_multi_item_viewer_desktop_mobile_cache_and_pdfjs_assets(
    repo_root: Path, live_network: bool
) -> None:
    """T5-04 (F7): 다중 문항 데스크톱/모바일 뷰어, 연속 홀/짝 클릭 캐시 재사용 및 cmaps/standard_fonts 200."""
    built = ctx.ensure_built_artifacts(2027, "web")
    target_items = ["COM-01", "PROB-29", "CALC-28", "GEO-30"]

    with ctx.serve_static_dir(built["site"]) as base_url, ctx.mock_kice_cors_server() as mock_kice:
        for asset_rel in (
            "/vendor/pdfjs/cmaps/Adobe-Korea1-UCS2.bcmap",
            "/vendor/pdfjs/standard_fonts/LiberationSans-Regular.ttf",
        ):
            with urllib.request.urlopen(f"{base_url}{asset_rel}", timeout=10) as resp:
                assert resp.status == 200
                assert len(resp.read()) > 0

        for viewport in ((1280, 800), (390, 844)):
            with ctx.launch_playwright_page(viewport) as page:
                ctx.attach_kice_route_if_local(page, mock_kice, live_network)
                console_errs: list[str] = []
                page_errs: list[str] = []
                page.on(
                    "console",
                    lambda m: console_errs.append(m.text) if m.type == "error" else None,
                )
                page.on("pageerror", lambda exc: page_errs.append(str(exc)))

                for item_id in target_items:
                    reqs_before = len(mock_kice["requests"])
                    resp = page.goto(f"{base_url}/2027/{item_id}/index.html", wait_until="networkidle")
                    assert resp is not None and resp.status == 200
                    assert len(mock_kice["requests"]) == reqs_before, (
                        f"{item_id}: PDF fetched eagerly before clicking view button"
                    )

                    if viewport[0] <= 390:
                        overflow = page.evaluate(
                            "() => document.documentElement.scrollWidth > window.innerWidth"
                        )
                        assert not overflow, f"{item_id}: mobile horizontal overflow"

                    page.locator(".btn-view-problem").click()
                    page.wait_for_function(
                        """() => {
                            const c = document.querySelector('canvas.viewer-canvas');
                            return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0);
                        }""",
                        timeout=15000,
                    )
                    reqs_after_first = len(mock_kice["requests"])
                    if not live_network:
                        assert reqs_after_first > reqs_before

                    page.locator('[data-form-btn="even"]').click()
                    page.wait_for_function(
                        """() => {
                            const c = document.querySelector('canvas.viewer-canvas');
                            return Boolean(c && !c.hidden && c.dataset.renderedForm === 'even' && c.width > 0);
                        }""",
                        timeout=15000,
                    )
                    page.locator('[data-form-btn="odd"]').click()
                    page.wait_for_function(
                        """() => {
                            const c = document.querySelector('canvas.viewer-canvas');
                            return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0);
                        }""",
                        timeout=15000,
                    )
                    page.locator(".btn-view-problem").click()
                    page.wait_for_function(
                        """() => {
                            const c = document.querySelector('canvas.viewer-canvas');
                            return Boolean(c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0);
                        }""",
                        timeout=15000,
                    )

                    cache_keys = page.evaluate("() => Object.keys(window.__kicePdfCache || {})")
                    assert len(cache_keys) >= 1, f"{item_id}: __kicePdfCache empty"
                    assert len(mock_kice["requests"]) == reqs_after_first, (
                        f"{item_id}: duplicate PDF network request after cache populated"
                    )

                assert not console_errs, f"Console errors at {viewport}: {console_errs}"
                assert not page_errs, f"Page errors at {viewport}: {page_errs}"


@pytest.mark.tier5
@pytest.mark.f7
@pytest.mark.f3
@pytest.mark.requires_browser
def test_t5_05_commit_sha_fallback_and_special_chars_safety(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-05 (F7 x F3): --commit-sha 생략 시 /blob/main/ 폴백 및 특수문자 SHA 속성/XSS 안전성."""
    ctx.ensure_cli_available(repo_root)
    iso = ctx.create_isolated_repo(tmp_path, "iso_t5_05")
    assert not (iso / ".git").exists()

    out_fallback = tmp_path / "web_fallback"
    p_fb = ctx.run_cli(
        ["build", "--year", "2027", "--format", "web", "--out", str(out_fallback)],
        cwd=iso,
    )
    assert p_fb.returncode == 0, f"fallback build failed: {p_fb.stderr}"
    calc30_fb = (out_fallback / "site" / "2027" / "CALC-30" / "index.html").read_text(
        encoding="utf-8"
    )
    assert "https://github.com/kyu7002/csat-2027-math/blob/main/" in calc30_fb

    special_sha = 'abc" onclick="window.__t5sha=1" data-x="'
    out_special = tmp_path / "web_special"
    p_sp = ctx.run_cli(
        [
            "build",
            "--year",
            "2027",
            "--format",
            "web",
            "--commit-sha",
            special_sha,
            "--out",
            str(out_special),
        ],
        cwd=iso,
    )
    assert p_sp.returncode == 0, f"special sha build failed: {p_sp.stderr}"

    with ctx.serve_static_dir(out_special / "site") as base_url:
        with ctx.launch_playwright_page((1280, 800)) as page:
            page_errs: list[str] = []
            page.on("pageerror", lambda exc: page_errs.append(str(exc)))
            page.goto(f"{base_url}/2027/CALC-30/index.html", wait_until="networkidle")
            panel = page.locator('[data-testid="verification-panel"]').first
            if panel.get_attribute("open") is None:
                panel.locator(":scope > summary").click()
            links = panel.locator("a.commit-source-link")
            assert links.count() >= 1
            for i in range(links.count()):
                lk = links.nth(i)
                assert lk.get_attribute("onclick") is None
                href = lk.get_attribute("href") or ""
                assert href.startswith("https://github.com/kyu7002/csat-2027-math/blob/")
            assert page.evaluate("() => window.__t5sha") is None
            assert not page_errs


@pytest.mark.tier5
@pytest.mark.f3
@pytest.mark.f2
def test_t5_06_cli_nested_out_duplicate_items_and_data_validation_boundaries(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-06 (F3 x F2 / D4a): 중첩 --out, 중복 --item 정규화, 정답/오프셋/성취기준/forms 변조 차단."""
    ctx.ensure_cli_available(repo_root)
    iso_cli = ctx.create_isolated_repo(tmp_path, "iso_t5_06_cli")

    deep_report = tmp_path / "deep" / "nested" / "verify" / "report.json"
    p_dup = ctx.run_cli(
        [
            "verify",
            "--year",
            "2027",
            "--item",
            "COM-09",
            "--item",
            "COM-09",
            "--output",
            str(deep_report),
        ],
        cwd=iso_cli,
    )
    assert p_dup.returncode == 0, p_dup.stderr
    assert deep_report.is_file()
    rep = json.loads(deep_report.read_text(encoding="utf-8"))
    assert rep["checked_items"] == ["COM-09"]
    assert rep["verification"]["checked_items"] == ["COM-09"]

    deep_web = tmp_path / "deep" / "nested" / "preview_web"
    p_web = ctx.run_cli(
        [
            "preview",
            "--year",
            "2027",
            "--item",
            "COM-09",
            "--item",
            "COM-09",
            "--format",
            "web",
            "--out",
            str(deep_web),
        ],
        cwd=iso_cli,
    )
    assert p_web.returncode == 0, p_web.stderr
    assert (deep_web / "site" / "2027" / "COM-09" / "index.html").is_file()

    def _mutate_com01(case_name: str, mutator: Any) -> subprocess.CompletedProcess[str]:
        iso = ctx.create_isolated_repo(tmp_path, f"iso_d4a_{case_name}")
        dfile = ctx.require_repo_artifact("data/years/2027.json", iso)
        data = json.loads(dfile.read_text(encoding="utf-8"))
        for item in data["items"]:
            if item["id"].endswith("COM-01"):
                mutator(item)
                break
        dfile.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return ctx.run_cli(["verify", "--year", "2027"], cwd=iso)

    mutations: list[tuple[str, Any]] = [
        ("ans_zero", lambda it: it["forms"]["odd"].__setitem__("official_answer", 0)),
        ("ans_six", lambda it: it["forms"]["odd"].__setitem__("official_answer", 6)),
        ("even_offset", lambda it: it["forms"]["even"].__setitem__("source_page", 999)),
        ("standards_empty", lambda it: it.__setitem__("standards", [])),
        ("forms_no_even", lambda it: it["forms"].pop("even")),
    ]
    failures: list[str] = []
    for name, fn in mutations:
        proc = _mutate_com01(name, fn)
        if proc.returncode == 0:
            failures.append(name)
    assert not failures, f"verify unexpectedly passed for invalid 2027.json mutations: {failures}"


@pytest.mark.tier5
@pytest.mark.f6
@pytest.mark.f2
@pytest.mark.requires_typst
def test_t5_07_pdf_cap_symbol_no_sect_and_title_caption_forbidden_tokens(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-07 (F6 x F2 / D4b): \\cap -> ∩(sect 미노출) 및 title/diagram.caption 금지 토큰 차단."""
    ctx.check_typst_available()
    built = ctx.ensure_built_artifacts(2027, "all")
    for kind in ("print_pdf", "mobile_pdf"):
        txt = ctx.extract_pdf_all_text(built[kind])
        assert "∩" in txt, f"{kind} missing intersection symbol ∩"
        assert re.search(r"\bsect\b", txt) is None, f"{kind} leaked raw 'sect' token"

    bad_title_tok = "drop" + "box"
    iso_t = ctx.create_isolated_repo(tmp_path, "iso_d4b_title")
    d_t = ctx.require_repo_artifact("data/years/2027.json", iso_t)
    data_t = json.loads(d_t.read_text(encoding="utf-8"))
    for it in data_t["items"]:
        if it["id"].endswith("COM-01"):
            it["title"] = f"{it['title']} ({bad_title_tok})"
            break
    d_t.write_text(json.dumps(data_t, ensure_ascii=False, indent=2), encoding="utf-8")

    p_vt = ctx.run_cli(["verify", "--year", "2027"], cwd=iso_t)
    assert p_vt.returncode != 0, "verify failed to reject forbidden token in title"
    p_pt = ctx.run_cli(
        ["preview", "--year", "2027", "--item", "COM-01", "--format", "print", "--out", str(tmp_path / "p_t")],
        cwd=iso_t,
    )
    assert p_pt.returncode != 0, "preview --format print failed to reject forbidden token in title"

    bad_cap_tok = "a" + "gy"
    iso_c = ctx.create_isolated_repo(tmp_path, "iso_d4b_caption")
    d_c = ctx.require_repo_artifact("data/years/2027.json", iso_c)
    data_c = json.loads(d_c.read_text(encoding="utf-8"))
    for it in data_c["items"]:
        if it["id"].endswith("COM-19"):
            it["solution_diagram"]["caption"] = f"{it['solution_diagram']['caption']} [{bad_cap_tok}]"
            break
    d_c.write_text(json.dumps(data_c, ensure_ascii=False, indent=2), encoding="utf-8")

    p_vc = ctx.run_cli(["verify", "--year", "2027"], cwd=iso_c)
    assert p_vc.returncode != 0, "verify failed to reject forbidden token in solution_diagram.caption"
    p_pc = ctx.run_cli(
        ["preview", "--year", "2027", "--item", "COM-19", "--format", "print", "--out", str(tmp_path / "p_c")],
        cwd=iso_c,
    )
    assert p_pc.returncode != 0, (
        "preview --format print failed to reject forbidden token in solution_diagram.caption"
    )


@pytest.mark.tier5
@pytest.mark.f5
@pytest.mark.f9
def test_t5_08_all_shared_sympy_modules_changed_only_propagation(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-08 (F5 x F9): geometry_sequence/advanced/probability/fraction_checks 변경 시 의존 문항만 재검증."""
    ctx.ensure_cli_available(repo_root)
    module_dependents: dict[str, set[str]] = {
        "geometry_sequence.py": {"COM-20", "COM-22", "GEO-29", "GEO-30"},
        "advanced.py": {"COM-21", "CALC-28", "CALC-29", "CALC-30"},
        "probability.py": {"COM-12", "PROB-28", "PROB-29", "PROB-30", "GEO-28"},
        "fraction_checks.py": {"COM-10", "COM-14"},
    }
    all_four_pt = set(ref.FOUR_POINT_ITEMS_2027)

    for mod_file, expected_set in module_dependents.items():
        iso = ctx.create_isolated_repo(tmp_path, f"iso_prop_{mod_file.replace('.', '_')}")
        mfile = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso)
        before_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]

        sym_path = ctx.require_repo_artifact(f"verification/sympy/{mod_file}", iso)
        sym_path.write_text(
            sym_path.read_text(encoding="utf-8") + "\n# t5 propagation probe\n",
            encoding="utf-8",
        )

        out_json = tmp_path / f"report_{mod_file}.json"
        proc = ctx.run_cli(
            ["verify", "--year", "2027", "--changed-only", "--output", str(out_json)],
            cwd=iso,
        )
        assert proc.returncode == 0, f"{mod_file} changed-only verify failed: {proc.stderr}"
        ver = json.loads(out_json.read_text(encoding="utf-8"))["verification"]
        assert set(ver["rerun_items"]) == expected_set, (
            f"{mod_file}: expected rerun {expected_set}, got {ver['rerun_items']}"
        )
        assert set(ver["skipped_unchanged_items"]) == (all_four_pt - expected_set)

        after_items = json.loads(mfile.read_text(encoding="utf-8"))["items"]
        for item_id in ref.FOUR_POINT_ITEMS_2027:
            if item_id in expected_set:
                assert after_items[item_id]["status"] == "passed"
                assert after_items[item_id]["verified_at"] != before_items[item_id]["verified_at"]
            else:
                assert after_items[item_id]["verified_at"] == before_items[item_id]["verified_at"]
                assert after_items[item_id]["dependency_hash"] == before_items[item_id]["dependency_hash"]


@pytest.mark.tier5
@pytest.mark.f5
def test_t5_09_manifest_tampering_missing_lean_receipt_and_partial_item_guard(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-09 (F5 / D5): 별해/해시 위조 거부 및 복구, lean_receipt 누락, 매니페스트 부재 단건 방어, pi 수식."""
    ctx.ensure_cli_available(repo_root)

    # 1) Tamper GEO-30 alternatives_claims + forge integrity_sha256
    iso1 = ctx.create_isolated_repo(tmp_path, "iso_t5_09_tamper")
    mfile1 = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso1)
    mdata1 = json.loads(mfile1.read_text(encoding="utf-8"))
    geo30 = mdata1["items"]["GEO-30"]
    geo30["alternatives_claims"][0]["scope"] = "tampered_scope"
    geo30["alternatives_claims"][0]["lean_theorems"] = ["nonexistent_tampered_theorem"]
    geo30["integrity_sha256"] = _manifest_digest(geo30)
    mfile1.write_text(json.dumps(mdata1, ensure_ascii=False, indent=2), encoding="utf-8")

    p_bad_build = ctx.run_cli(
        ["build", "--year", "2027", "--format", "web", "--out", str(tmp_path / "t5_09_bad_web")],
        cwd=iso1,
    )
    assert p_bad_build.returncode != 0, "build unexpectedly accepted forged alternatives_claims"

    rep1 = tmp_path / "t5_09_recover.json"
    p_rec = ctx.run_cli(["verify", "--year", "2027", "--changed-only", "--output", str(rep1)], cwd=iso1)
    assert p_rec.returncode == 0, p_rec.stderr
    assert "GEO-30" in json.loads(rep1.read_text(encoding="utf-8"))["verification"]["rerun_items"]
    p_ok_build = ctx.run_cli(
        ["build", "--year", "2027", "--format", "web", "--out", str(tmp_path / "t5_09_ok_web")],
        cwd=iso1,
    )
    assert p_ok_build.returncode == 0, f"build failed after auto-recovery: {p_ok_build.stderr}"

    # 2) Missing lean_receipt_2027.json under --changed-only
    iso2 = ctx.create_isolated_repo(tmp_path, "iso_t5_09_nolean")
    ctx.require_repo_artifact("verification/results/lean_receipt_2027.json", iso2).unlink()
    rep2 = tmp_path / "t5_09_nolean.json"
    p_nl = ctx.run_cli(["verify", "--year", "2027", "--changed-only", "--output", str(rep2)], cwd=iso2)
    assert p_nl.returncode == 0, f"verify crashed without lean_receipt: {p_nl.stderr}"
    r2 = json.loads(rep2.read_text(encoding="utf-8"))
    assert r2["verification"]["lean_status"] == "not_run"
    m2 = json.loads((iso2 / "verification" / "results" / "manifest_2027.json").read_text(encoding="utf-8"))
    assert len(m2["items"]) == 19 and all(v["status"] == "passed" for v in m2["items"].values())

    # 3) Missing manifest_2027.json + single --item COM-10 (D5b)
    iso3 = ctx.create_isolated_repo(tmp_path, "iso_t5_09_nomani")
    mfile3 = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso3)
    mfile3.unlink()
    rep3_path = tmp_path / "t5_09_partial.json"
    p_part = ctx.run_cli(
        ["verify", "--year", "2027", "--item", "COM-10", "--output", str(rep3_path)],
        cwd=iso3,
    )
    if p_part.returncode == 0:
        rep3 = json.loads(rep3_path.read_text(encoding="utf-8"))
        if mfile3.is_file():
            m3 = json.loads(mfile3.read_text(encoding="utf-8"))
            assert m3.get("status") == "passed" and m3["summary"]["total_four_point_items"] == 19, (
                f"manifest_2027.json polluted into partial state: status={m3.get('status')!r}, "
                f"items={m3.get('summary', {}).get('total_four_point_items')}"
            )
        else:
            assert rep3.get("status") != "passed", (
                "Single-item verify without manifest_2027.json reported top-level status='passed'"
            )

    # 4) pi expression compatibility in manifest/web validation (D5a)
    iso4 = ctx.create_isolated_repo(tmp_path, "iso_t5_09_pi")
    dfile4 = ctx.require_repo_artifact("data/years/2027.json", iso4)
    data4 = json.loads(dfile4.read_text(encoding="utf-8"))
    pi_tex = "$\\frac{\\pi}{4}$"
    for row in data4["items"]:
        if row["id"].endswith("COM-09"):
            row["answer_value"] = pi_tex
            row["choices"][3] = pi_tex
            break
    dfile4.write_text(json.dumps(data4, ensure_ascii=False, indent=2), encoding="utf-8")

    pfile4 = ctx.require_repo_artifact("verification/params/2027/COM-09.json", iso4)
    pdata4 = json.loads(pfile4.read_text(encoding="utf-8"))
    pdata4["numeric_result"] = "pi/4"
    pfile4.write_text(json.dumps(pdata4, ensure_ascii=False, indent=2), encoding="utf-8")

    mfile4 = ctx.require_repo_artifact("verification/results/manifest_2027.json", iso4)
    mdata4 = json.loads(mfile4.read_text(encoding="utf-8"))
    com09_rec = mdata4["items"]["COM-09"]
    com09_rec["exact_math_answer"] = "pi/4"
    com09_rec["stored_answer_value"] = pi_tex
    com09_rec["integrity_sha256"] = _manifest_digest(com09_rec)
    mfile4.write_text(json.dumps(mdata4, ensure_ascii=False, indent=2), encoding="utf-8")

    p_pi = ctx.run_cli(
        ["build", "--year", "2027", "--format", "web", "--item", "COM-09", "--out", str(tmp_path / "t5_09_pi_web")],
        cwd=iso4,
    )
    assert p_pi.returncode == 0, f"pi expression failed in build --format web: {p_pi.stderr}\n{p_pi.stdout}"


@pytest.mark.tier5
@pytest.mark.f8
def test_t5_10_mcp_composite_filters_empty_full_scope_and_46_items_clean(repo_root: Path) -> None:
    """T5-10 (F8): MCP 복합 필터(section+points), 빈 결과, 전체 스코프 요약 및 46문항 재귀 무유출."""
    with ctx.open_mcp_client(repo_root) as mcp:
        calc_4pt = ctx.unwrap_list_payload(
            ctx.extract_tool_payload(
                mcp.call_tool("list_items", {"year": 2027, "section": "CALC", "points": 4})
            )
        )
        assert [it["item_id"] for it in calc_4pt] == ["CALC-28", "CALC-29", "CALC-30"]

        empty_res = ctx.unwrap_list_payload(
            ctx.extract_tool_payload(
                mcp.call_tool("list_items", {"year": 2027, "section": "NONE", "points": 99})
            )
        )
        assert empty_res == []

        full_scope = ctx.extract_tool_payload(
            mcp.call_tool("get_verification_scope", {"year": 2027})
        )
        assert full_scope.get("status") == "passed"
        assert len(full_scope.get("items", {})) == 19
        assert len(full_scope.get("alternatives_claims", [])) == 16

        for item_id in ref.ITEM_ORDER_2027:
            resp = mcp.call_tool("get_item", {"year": 2027, "item_id": item_id})
            assert "error" not in resp, f"MCP get_item error for {item_id}: {resp}"
            payload = ctx.extract_tool_payload(resp)
            assert payload.get("item_id") == item_id
            ctx.assert_no_forbidden_keys_recursive(payload)


@pytest.mark.tier5
@pytest.mark.f10
def test_t5_11_allowlist_blind_spots_svg_extensionless_mjs_and_ruff_cache(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-11 (F10): SVG/확장자 없는 파일/.mjs/verification 허용목록 감사 및 SVG/.ruff_cache 경계 검증."""
    forbidden_tokens = [
        t.lower()
        for t in (
            ref.forbidden_abs_path_patterns()
            + ref.forbidden_internal_phrases()
            + ref.forbidden_secret_prefixes()
            + ref.forbidden_extra_allowlist_tokens()
        )
    ]
    forbidden_json_keys = {"stem", "crop", "research", "research_edition", "source_urls"}

    svg_files = sorted((repo_root / "assets" / "diagrams").glob("*.svg"))
    assert len(svg_files) >= 17
    for svg_path in svg_files:
        txt_low = svg_path.read_text(encoding="utf-8").lower()
        for meta in ("inkscape:", "sodipodi:", "kicedraw", "<!--"):
            assert meta not in txt_low, f"Editor metadata {meta!r} found in {svg_path.name}"
        for tok in forbidden_tokens:
            assert tok not in txt_low, f"Forbidden token {tok!r} found in {svg_path.name}"

    blind_spot_files: list[Path] = [
        ctx.require_repo_artifact("LICENSE", repo_root),
        ctx.require_repo_artifact(".gitignore", repo_root),
        ctx.require_repo_artifact("verification/lean/lean-toolchain", repo_root),
        *sorted((repo_root / "templates").rglob("*.mjs")),
        *sorted(p for p in (repo_root / "verification" / "params").rglob("*") if p.is_file()),
        *sorted(p for p in (repo_root / "verification" / "results").rglob("*") if p.is_file()),
    ]
    for path in blind_spot_files:
        txt_low = path.read_text(encoding="utf-8", errors="ignore").lower()
        for tok in forbidden_tokens:
            assert tok not in txt_low, f"Forbidden token {tok!r} in {path.relative_to(repo_root)}"
        if path.suffix.lower() == ".json":
            obj = json.loads(path.read_text(encoding="utf-8"))
            ctx.assert_no_forbidden_keys_recursive(obj, forbidden=forbidden_json_keys)

    # Isolated injection into SVG
    iso_svg = ctx.create_isolated_repo(tmp_path, "iso_t5_11_svg")
    svg_target = ctx.require_repo_artifact("assets/diagrams/com09.svg", iso_svg)
    svg_target.write_text(
        svg_target.read_text(encoding="utf-8") + f"\n<!-- {'drop' + 'box'} -->\n",
        encoding="utf-8",
    )
    p_svg = _run_allowlist_gate(iso_svg)
    assert p_svg.returncode != 0, "test_allowlist.py passed despite forbidden token in SVG"

    # Isolated injection at .ruff_cache boundary (excluded cache dir covered by .gitignore)
    gitignore_txt = ctx.require_repo_artifact(".gitignore", repo_root).read_text(encoding="utf-8")
    assert ".ruff_cache/" in gitignore_txt
    iso_ruff = ctx.create_isolated_repo(tmp_path, "iso_t5_11_ruff")
    ruff_dir = iso_ruff / ".ruff_cache"
    ruff_dir.mkdir(parents=True, exist_ok=True)
    (ruff_dir / "CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55\n", encoding="utf-8")
    (ruff_dir / "leak.json").write_text(
        json.dumps({"path": ("D:" + "\\") + ("drop" + "box")}),
        encoding="utf-8",
    )
    p_ruff = _run_allowlist_gate(iso_ruff)
    assert p_ruff.returncode == 0, f"test_allowlist.py failed to exclude .ruff_cache: {p_ruff.stdout}\n{p_ruff.stderr}"


@pytest.mark.tier5
@pytest.mark.f10
@pytest.mark.f3
def test_t5_12_github_workflows_cli_flags_and_artifact_paths_parity(
    repo_root: Path, tmp_path: Path
) -> None:
    """T5-12 (F10 x F3): ci/pages/release.yml CLI 플래그 vs --help 대조 및 아티팩트 경로 정합."""
    ctx.ensure_cli_available(repo_root)

    help_options: dict[str, set[str]] = {}
    for subcmd in ("verify", "preview", "build"):
        proc = ctx.run_cli([subcmd, "--help"], cwd=repo_root)
        assert proc.returncode == 0, f"{subcmd} --help failed"
        help_options[subcmd] = _extract_cli_options_from_help(proc.stdout)

    workflow_files = ("ci.yml", "pages.yml", "release.yml")
    found_invocations = 0
    for wf_name in workflow_files:
        wf_path = ctx.require_repo_artifact(f".github/workflows/{wf_name}", repo_root)
        for script in _collect_workflow_run_scripts(wf_path):
            for raw_line in script.splitlines():
                line = raw_line.strip()
                if "csat-math " not in line:
                    continue
                sanitized = line.replace("${{ github.sha }}", "deadbeef")
                tokens = shlex.split(sanitized)
                if "csat-math" not in tokens:
                    continue
                idx = tokens.index("csat-math")
                if idx + 1 >= len(tokens):
                    continue
                subcmd = tokens[idx + 1]
                assert subcmd in help_options, f"{wf_name}: unknown subcommand {subcmd!r}"
                found_invocations += 1
                used_flags = [t for t in tokens[idx + 2 :] if t.startswith("--")]
                for fl in used_flags:
                    assert fl in help_options[subcmd], (
                        f"{wf_name}: phantom flag {fl!r} not in `csat-math {subcmd} --help` "
                        f"({sorted(help_options[subcmd])})"
                    )

    assert found_invocations >= 7, f"Expected >=7 csat-math invocations across workflows, got {found_invocations}"

    # Verify pages.yml and release.yml artifact paths match actual build outputs
    pages_txt = (repo_root / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    release_txt = (repo_root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

    iso = ctx.create_isolated_repo(tmp_path, "iso_t5_12")
    web_out = tmp_path / "t5_12_dist"
    p_web = ctx.run_cli(["build", "--year", "2027", "--format", "web", "--out", str(web_out)], cwd=iso)
    assert p_web.returncode == 0, p_web.stderr
    assert (web_out / "site" / "index.html").is_file()
    assert "path: dist/site" in pages_txt

    built = ctx.ensure_built_artifacts(2027, "all")
    assert f"dist/{built['print_pdf'].name}" in release_txt
    assert f"dist/{built['mobile_pdf'].name}" in release_txt
    assert "dist/SHA256SUMS.txt" in release_txt
    assert (built["site"] / "index.html").is_file()
