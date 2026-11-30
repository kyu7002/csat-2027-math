"""정적 웹 사이트 및 KICE 온디맨드 PDF.js 뷰어 Playwright 실브라우저 E2E 테스트."""

from __future__ import annotations

from collections.abc import Iterator
import functools
import http.server
import json
from pathlib import Path
import shutil
import socketserver
import threading

from playwright.sync_api import BrowserContext, Page, sync_playwright
import pytest

from csat_math.config import load_year_data, repo_root
from csat_math.web_builder import _math_equal, build_web, render_prose_html


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


class _ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def _serve_directory(directory: Path) -> tuple[_ThreadingHTTPServer, str]:
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = _ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


@pytest.fixture(scope="module")
def built_site_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, str]]:
    site_dir = tmp_path_factory.mktemp("csat_web_site")
    build_web(2027, site_dir, commit_sha="deadbeef1234")
    build_web(2026, site_dir, commit_sha="deadbeef1234")
    server, base_url = _serve_directory(site_dir)
    try:
        yield site_dir, base_url
    finally:
        server.shutdown()
        server.server_close()


def _canvas_pixel_stats(page: Page) -> dict[str, object]:
    return page.evaluate(
        """() => {
            const canvas = document.querySelector('.viewer-canvas');
            if (!canvas || canvas.hidden || canvas.width === 0 || canvas.height === 0) {
                return { ready: false, width: 0, height: 0, nonWhite: 0, hash: '' };
            }
            const ctx = canvas.getContext('2d');
            const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
            let nonWhite = 0;
            let hash = 2166136261;
            const step = Math.max(1, Math.floor((canvas.width * canvas.height) / 4000));
            for (let i = 0; i < data.length; i += 4) {
                const r = data[i], g = data[i + 1], b = data[i + 2];
                if (r < 245 || g < 245 || b < 245) {
                    nonWhite++;
                }
                if ((i / 4) % step === 0) {
                    hash = (hash ^ r ^ (g << 8) ^ (b << 16)) >>> 0;
                }
            }
            return {
                ready: true,
                width: canvas.width,
                height: canvas.height,
                nonWhite,
                hash: String(hash),
                renderedForm: canvas.dataset.renderedForm || '',
                renderedPage: canvas.dataset.renderedPage || '',
            };
        }"""
    )


def _new_clipboard_context(playwright_inst) -> tuple[object, BrowserContext]:
    browser = playwright_inst.chromium.launch(headless=True)
    context = browser.new_context(
        viewport={"width": 1280, "height": 800},
        permissions=["clipboard-read", "clipboard-write"],
    )
    return browser, context


def test_static_structure_all_items_and_2026(built_site_url: tuple[Path, str]) -> None:
    site_dir, _ = built_site_url
    assert (site_dir / "index.html").is_file()
    assert (site_dir / "2027" / "index.html").is_file()
    assert (site_dir / "2026" / "index.html").is_file()
    assert (site_dir / "vendor" / "katex" / "katex.min.js").is_file()
    assert (site_dir / "vendor" / "katex" / "contrib" / "auto-render.min.js").is_file()
    assert (site_dir / "vendor" / "pdfjs" / "pdf.min.mjs").is_file()
    assert (site_dir / "vendor" / "pdfjs" / "pdf.worker.min.mjs").is_file()

    d27 = load_year_data(2027)
    d26 = load_year_data(2026)
    assert len(list((site_dir / "2027").glob("*/index.html"))) == len(d27["items"]) == 46
    assert len(list((site_dir / "2026").glob("*/index.html"))) == len(d26["items"]) == 46

    # 학생용 페이지에 내부 모델명/검수 출처 노출 금지 확인
    forbidden_tokens = (
        "car" + "bon",
        "chat" + "gpt",
        "지적에 " + "따라",
        "원문" + "발췌",
    )
    for html_file in (site_dir / "2027").rglob("index.html"):
        low = html_file.read_text(encoding="utf-8").lower()
        for forbidden in forbidden_tokens:
            assert forbidden not in low, f"{html_file} contains {forbidden}"


def test_kice_pdf_lazy_load_and_odd_even_crop_switching(built_site_url: tuple[Path, str]) -> None:
    _, base_url = built_site_url

    with sync_playwright() as p:
        browser, context = _new_clipboard_context(p)
        try:
            for item_id, odd_page, even_page in (("COM-07", "2", "22"), ("COM-09", "3", "23")):
                page = context.new_page()
                requested_urls: list[str] = []
                page.on("request", lambda req, bag=requested_urls: bag.append(req.url))

                page.goto(f"{base_url}/2027/{item_id}/index.html", wait_until="networkidle")

                # 1. 초기 로드 시 PDF.js 및 27DaeSuneung_2.pdf 요청 0건
                assert not any("27DaeSuneung_2.pdf" in u for u in requested_urls), (
                    f"{item_id} initial load fetched KICE PDF unexpectedly"
                )
                assert not any("pdf.min.mjs" in u for u in requested_urls), (
                    f"{item_id} initial load imported pdf.min.mjs unexpectedly"
                )

                # 2. '문제 보기' 클릭 시에만 KICE PDF 로드 및 홀수형 캔버스 비공백 렌더
                page.get_by_role("button", name="문제 보기").click()
                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('.viewer-canvas');
                        return c && !c.hidden && c.dataset.renderedForm === 'odd';
                    }""",
                    timeout=30000,
                )
                assert any("27DaeSuneung_2.pdf" in u for u in requested_urls), (
                    f"{item_id} did not fetch KICE PDF after clicking 문제 보기"
                )
                odd_stats = _canvas_pixel_stats(page)
                assert odd_stats["ready"] is True
                assert odd_stats["renderedPage"] == odd_page
                assert int(odd_stats["nonWhite"]) > 200, f"{item_id} odd canvas looks blank: {odd_stats}"

                # 3. 짝수형 전환 시 페이지 변경 및 캔버스 픽셀 변화 확인
                page.locator('[data-form-btn="even"]').click()
                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('.viewer-canvas');
                        return c && !c.hidden && c.dataset.renderedForm === 'even';
                    }""",
                    timeout=30000,
                )
                even_stats = _canvas_pixel_stats(page)
                assert even_stats["ready"] is True
                assert even_stats["renderedPage"] == even_page
                assert int(even_stats["nonWhite"]) > 200, f"{item_id} even canvas looks blank: {even_stats}"
                assert odd_stats["hash"] != even_stats["hash"], (
                    f"{item_id} odd and even renders produced identical pixels"
                )
                page.close()
        finally:
            context.close()
            browser.close()


def test_mobile_and_desktop_katex_and_no_horizontal_overflow(built_site_url: tuple[Path, str]) -> None:
    _, base_url = built_site_url
    target_paths = [
        "/index.html",
        "/2027/COM-09/index.html",
        "/2027/COM-21/index.html",
        "/2027/CALC-30/index.html",
        "/2027/GEO-30/index.html",
        "/2026/GEO-28/index.html",
    ]
    with sync_playwright() as p:
        mobile = p.devices["Pixel 7"]
        profiles = [
            ("narrow-mobile", {**mobile, "viewport": {"width": 320, "height": 720}}),
            ("pixel-7", mobile),
            ("desktop", {"viewport": {"width": 1280, "height": 800}}),
        ]
        browser = p.chromium.launch(headless=True)
        try:
            for label, options in profiles:
                context = browser.new_context(**options)
                page = context.new_page()
                console_errors: list[str] = []
                page.on("pageerror", lambda err: console_errors.append(str(err)))

                for path in target_paths:
                    page.goto(f"{base_url}{path}", wait_until="networkidle")
                    page.wait_for_function(
                        "() => document.documentElement.dataset.katexRendered === 'true'",
                        timeout=15000,
                    )

                    metrics = page.evaluate(
                        """() => ({
                            scrollWidth: document.documentElement.scrollWidth,
                            innerWidth: window.innerWidth,
                            katexCount: document.querySelectorAll('.katex').length,
                            katexErrors: document.querySelectorAll('.katex-error').length,
                            brokenImages: Array.from(document.querySelectorAll('img')).filter(
                                img => !img.complete || img.naturalWidth === 0
                            ).length,
                        })"""
                    )
                    assert metrics["scrollWidth"] <= metrics["innerWidth"], (
                        f"{label} horizontal overflow on {path}: {metrics}"
                    )
                    if path != "/index.html":
                        assert metrics["katexCount"] > 0, f"KaTeX did not render on {path}"
                    assert metrics["katexErrors"] == 0, f"KaTeX parse error on {path}: {metrics}"
                    assert metrics["brokenImages"] == 0, f"Broken diagram image on {path}: {metrics}"

                assert not console_errors, f"Uncaught JS errors on {label}: {console_errors}"
                context.close()
        finally:
            browser.close()


def test_four_point_verification_copy_buttons_and_commit_links(
    built_site_url: tuple[Path, str],
    tmp_path: Path,
) -> None:
    site_dir, base_url = built_site_url
    base = repo_root()
    manifest_file = base / "verification" / "results" / "manifest_2027.json"

    # 실제 manifest_2027.json이 있으면 실제 빌드 사이트로 직접 검증하고,
    # 아직 생성 전인 단독 테스트 실행에서는 실제 2027.json + 실제 Lean 파일을 참조하는 임시 매니페스트로
    # 코드 보기·평문 복사·실행 명령 복사·커밋 링크 E2E를 검증한다.
    if manifest_file.is_file():
        test_base_url = base_url
        extra_server = None
    else:
        mini_repo = tmp_path / "mini_repo"
        mini_repo.mkdir(parents=True, exist_ok=True)
        for rel_dir in ("configs", "data", "assets", "templates"):
            shutil.copytree(base / rel_dir, mini_repo / rel_dir)
        (mini_repo / "pyproject.toml").write_text(
            (base / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (mini_repo / "verification" / "lean").mkdir(parents=True)
        (mini_repo / "verification" / "sympy").mkdir(parents=True)
        (mini_repo / "verification" / "results").mkdir(parents=True)
        lean_src = base / "verification" / "lean" / "Common.lean"
        if lean_src.is_file():
            (mini_repo / "verification" / "lean" / "Common.lean").write_text(
                lean_src.read_text(encoding="utf-8"), encoding="utf-8"
            )
        else:
            (mini_repo / "verification" / "lean" / "Common.lean").write_text(
                "theorem q09_ok : 7 + 5 = 12 := by decide\n", encoding="utf-8"
            )
        (mini_repo / "verification" / "sympy" / "common_a.py").write_text(
            "import sympy as sp\nassert 7 + 5 == 12\n", encoding="utf-8"
        )
        sample_manifest = {
            "items": {
                "COM-09": {
                    "item_id": "COM-09",
                    "formal_class": "model_to_answer",
                    "scope_summary": "속도 절댓값 정적분 모형에서 답까지 검증",
                    "assumptions": ["물리적 이동 거리의 정적분 정의 대응"],
                    "lean_sources": ["verification/lean/Common.lean"],
                    "sympy_sources": ["verification/sympy/common_a.py"],
                    "exact_math_answer": "12",
                    "status": "passed",
                }
            }
        }
        (mini_repo / "verification" / "results" / "manifest_2027.json").write_text(
            json.dumps(sample_manifest, ensure_ascii=False), encoding="utf-8"
        )
        mini_site = tmp_path / "mini_site"
        build_web(2027, mini_site, items=["COM-09"], commit_sha="deadbeef1234", root=mini_repo)
        extra_server, test_base_url = _serve_directory(mini_site)

    with sync_playwright() as p:
        browser, context = _new_clipboard_context(p)
        try:
            page = context.new_page()
            page.goto(f"{test_base_url}/2027/COM-09/index.html", wait_until="networkidle")

            panel = page.get_by_test_id("verification-panel")
            assert panel.count() == 1
            # 초기에는 접혀 있어 기본 풀이를 가리지 않음
            assert panel.get_attribute("open") is None

            panel.locator("summary").click()
            assert panel.get_attribute("open") is not None

            # 실행 명령 복사 버튼 검증
            cmd_btn = panel.locator("[data-copy-command]")
            cmd_btn.click()
            copied_cmd = page.evaluate("() => navigator.clipboard.readText()")
            assert copied_cmd == "uv run csat-math verify --year 2027 --item COM-09"

            # 커밋 소스 바로 가기 링크 검증
            commit_href = panel.locator("a.commit-source-link").first.get_attribute("href") or ""
            assert commit_href.startswith("https://github.com/kyu7002/csat-2027-math/blob/deadbeef1234/")

            # 평문 코드 복사 버튼 검증 (HTML 태그/줄번호 없이 원문과 동일)
            copy_code_btn = panel.locator("[data-copy-code]").first
            target_id = copy_code_btn.get_attribute("data-copy-code")
            expected_plain = page.locator(f"#{target_id}").inner_text()
            copy_code_btn.click()
            copied_code = page.evaluate("() => navigator.clipboard.readText()")
            assert copied_code.replace("\r\n", "\n") == expected_plain.replace("\r\n", "\n")
            assert "<span" not in copied_code and len(copied_code.strip()) > 10

            # 실제 manifest_2027.json이 있으면 Lean + SymPy 탭, 범위 구분, 별해 연결까지 검증
            if manifest_file.is_file():
                assert "모형 → 답" in panel.inner_text()
                sympy_tab = panel.locator('[data-code-tab^="sympy-"]')
                assert sympy_tab.count() >= 1
                sympy_tab.first.click()
                sympy_copy = panel.locator('.code-panel.active [data-copy-code]')
                sympy_target = sympy_copy.get_attribute("data-copy-code")
                sympy_expected = page.locator(f"#{sympy_target}").inner_text()
                sympy_copy.click()
                sympy_copied = page.evaluate("() => navigator.clipboard.readText()")
                assert sympy_copied.replace("\r\n", "\n") == sympy_expected.replace("\r\n", "\n")
                assert "def " in sympy_copied or "import " in sympy_copied

                # 부분 정리 구분(GEO-30) 및 별해 연결(alt-GEO-30-1) 확인
                page_geo30 = context.new_page()
                page_geo30.goto(f"{base_url}/2027/GEO-30/index.html", wait_until="networkidle")
                geo_panel = page_geo30.get_by_test_id("verification-panel")
                assert "부분 정리" in geo_panel.locator("summary").inner_text()
                geo_panel.locator("summary").click()
                assert "alt-GEO-30-1" in geo_panel.inner_text()
                page_geo30.close()

            # 2026학년도 문항은 external_link_only로 동작하는지 확인
            page26 = context.new_page()
            page26.goto(f"{base_url}/2026/GEO-28/index.html", wait_until="networkidle")
            assert page26.locator(".btn-view-problem").count() == 0
            assert "ebsi.co.kr" in (page26.locator(".viewer-links a").first.get_attribute("href") or "")
            page26.close()

            # 별해(<details>) 펼침 및 심화 증명(deep_dive)이 기본 풀이 뒤에 배치되는지 확인
            page_calc30 = context.new_page()
            page_calc30.goto(f"{base_url}/2027/CALC-30/index.html", wait_until="networkidle")
            alt_det = page_calc30.locator("details#alt-CALC-30-1")
            assert alt_det.count() == 1
            assert alt_det.get_attribute("open") is None
            alt_det.locator("summary").click()
            assert alt_det.get_attribute("open") is not None

            order_ok = page_calc30.evaluate(
                """() => {
                    const basic = document.querySelector('section[aria-label="기본 풀이"]');
                    const alt = document.querySelector('details#alt-CALC-30-1');
                    const dd = document.querySelector('section[aria-label="심화 증명"]');
                    if (!basic || !alt || !dd) return false;
                    return Boolean(
                        (basic.compareDocumentPosition(alt) & Node.DOCUMENT_POSITION_FOLLOWING) &&
                        (alt.compareDocumentPosition(dd) & Node.DOCUMENT_POSITION_FOLLOWING)
                    );
                }"""
            )
            assert order_ok is True
            page_calc30.close()
        finally:
            context.close()
            browser.close()
            if extra_server is not None:
                extra_server.shutdown()
                extra_server.server_close()


def test_build_web_rejects_tampered_or_missing_manifest(tmp_path: Path) -> None:
    """변조되거나 손상/누락된 4점 매니페스트로는 웹 빌드가 통과하지 못함을 검증한다."""
    import hashlib

    base = repo_root()
    iso = tmp_path / "iso_web_tamper"
    iso.mkdir(parents=True, exist_ok=True)
    (iso / "pyproject.toml").write_text((base / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    ignore_cache = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
    for rel_dir in ("configs", "data", "assets", "templates", "verification"):
        shutil.copytree(base / rel_dir, iso / rel_dir, ignore=ignore_cache)

    manifest_path = iso / "verification" / "results" / "manifest_2027.json"
    assert manifest_path.is_file()
    orig_text = manifest_path.read_text(encoding="utf-8")

    def _rehash(rec: dict[str, object]) -> None:
        raw = json.dumps(
            {k: v for k, v in rec.items() if k != "integrity_sha256"},
            sort_keys=True,
            ensure_ascii=False,
            default=str,
            allow_nan=False,
        ).encode("utf-8")
        rec["integrity_sha256"] = hashlib.sha256(raw).hexdigest()

    # 1. 해시 불일치 변조 (exact_math_answer 수정, 해시 미갱신)
    m1 = json.loads(orig_text)
    m1["items"]["COM-09"]["exact_math_answer"] = "9999"
    manifest_path.write_text(json.dumps(m1, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="integrity_sha256"):
        build_web(2027, tmp_path / "out_1", items=["COM-09"], root=iso)

    # 2. 해시 재계산 위조 후 exact_math_answer 변조
    m2 = json.loads(orig_text)
    m2["items"]["COM-09"]["exact_math_answer"] = "9999"
    _rehash(m2["items"]["COM-09"])
    manifest_path.write_text(json.dumps(m2, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="exact_math_answer"):
        build_web(2027, tmp_path / "out_2", items=["COM-09"], root=iso)

    # 3. 해시 재계산 위조 후 formal_class 변조
    m3 = json.loads(orig_text)
    m3["items"]["COM-09"]["formal_class"] = "partial"
    _rehash(m3["items"]["COM-09"])
    manifest_path.write_text(json.dumps(m3, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="formal_class"):
        build_web(2027, tmp_path / "out_3", items=["COM-09"], root=iso)

    # 4. status != passed 변조
    m4 = json.loads(orig_text)
    m4["items"]["COM-09"]["status"] = "failed"
    _rehash(m4["items"]["COM-09"])
    manifest_path.write_text(json.dumps(m4, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="passed"):
        build_web(2027, tmp_path / "out_4", items=["COM-09"], root=iso)

    # 5. 비정형 alternatives_claims (비-list, 비-dict 요소 혼입, id 누락 dict) 필터 우회 방지
    m_base = json.loads(orig_text)
    valid_geo30_alts = m_base["items"]["GEO-30"]["alternatives_claims"]
    for idx, malformed_alts in enumerate(
        (
            "not-a-list",
            ["garbage", *valid_geo30_alts],
            [*valid_geo30_alts, "trailing-garbage"],
            [{"scope": "only-scope-no-id"}],
        ),
        start=1,
    ):
        m_alt = json.loads(orig_text)
        m_alt["items"]["GEO-30"]["alternatives_claims"] = malformed_alts
        _rehash(m_alt["items"]["GEO-30"])
        manifest_path.write_text(json.dumps(m_alt, ensure_ascii=False, indent=2), encoding="utf-8")
        with pytest.raises(ValueError, match="alternatives_claims"):
            build_web(2027, tmp_path / f"out_alt_{idx}", items=["GEO-30"], root=iso)

    # 6. 매니페스트 파일 누락
    manifest_path.unlink()
    with pytest.raises(ValueError, match="매니페스트"):
        build_web(2027, tmp_path / "out_5", items=["COM-09"], root=iso)


def test_web_title_xss_escape_and_prose_placeholder_collision(tmp_path: Path) -> None:
    """D3/D5 회귀: <title> XSS 이스케이프, @@CSATMATH_99@@ 충돌 방어, pi 수식 파싱."""
    rendered = render_prose_html("리터럴 @@CSATMATH_99@@ 및 $x < y$ 그리고 <b>raw</b>")
    assert "@@CSATMATH_99@@" in rendered
    assert "&lt;b&gt;raw&lt;/b&gt;" in rendered
    assert "$x &lt; y$" in rendered
    assert _math_equal("pi/4", r"$\frac{\pi}{4}$", b_tex=True)
    assert _math_equal("-pi/4", r"$-\frac{\pi}{4}$", b_tex=True)

    base = repo_root()
    iso = tmp_path / "iso_web_xss"
    iso.mkdir(parents=True, exist_ok=True)
    (iso / "pyproject.toml").write_text((base / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    ignore_cache = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
    for rel_dir in ("configs", "data", "assets", "templates", "verification"):
        shutil.copytree(base / rel_dir, iso / rel_dir, ignore=ignore_cache)

    payload_title = "</title><script>window.__xss=1</script>"
    cfg_path = iso / "configs" / "years" / "2027.json"
    cfg_obj = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg_obj["exam_name"] = f"2027 {payload_title}"
    cfg_path.write_text(json.dumps(cfg_obj, ensure_ascii=False, indent=2), encoding="utf-8")

    data_path = iso / "data" / "years" / "2027.json"
    data_obj = json.loads(data_path.read_text(encoding="utf-8"))
    com01 = next(r for r in data_obj["items"] if r["id"] == "CSAT-2027-MATH-COM-01")
    com01["title"] = f"지수 법칙 {payload_title}"
    com01["solution"][0] = f"{com01['solution'][0]} (토큰 @@CSATMATH_99@@ 확인)"
    data_path.write_text(json.dumps(data_obj, ensure_ascii=False, indent=2), encoding="utf-8")

    out_site = tmp_path / "out_xss_site"
    build_web(2027, out_site, items=["COM-01"], root=iso)

    for html_path in (
        out_site / "2027" / "COM-01" / "index.html",
        out_site / "2027" / "index.html",
        out_site / "index.html",
    ):
        text = html_path.read_text(encoding="utf-8")
        assert "<script>window.__xss=1</script>" not in text
        assert "&lt;/title&gt;&lt;script&gt;window.__xss=1&lt;/script&gt;" in text
    assert "@@CSATMATH_99@@" in (out_site / "2027" / "COM-01" / "index.html").read_text(encoding="utf-8")


def test_subpath_deployment_pdfjs_asset_resolution(tmp_path: Path) -> None:
    """GitHub Pages 서브패스(/csat-2027-math/) 배포에서도 pdf_viewer.js가 PDF.js 모듈·워커를 200으로 로드하는지 검증한다."""
    mount_root = tmp_path / "pages_root"
    sub_site = mount_root / "csat-2027-math"
    build_web(2027, sub_site, items=["COM-07"], commit_sha="deadbeef1234")
    server, root_url = _serve_directory(mount_root)
    try:
        with sync_playwright() as p:
            browser, context = _new_clipboard_context(p)
            try:
                page = context.new_page()
                bad_statuses: list[tuple[int, str]] = []
                page.on(
                    "response",
                    lambda resp: bad_statuses.append((resp.status, resp.url)) if resp.status >= 400 else None,
                )
                page.goto(f"{root_url}/csat-2027-math/2027/COM-07/index.html", wait_until="networkidle")
                page.get_by_role("button", name="문제 보기").click()
                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('.viewer-canvas');
                        return c && !c.hidden && c.dataset.renderedForm === 'odd';
                    }""",
                    timeout=30000,
                )
                assert not bad_statuses, f"서브패스 배포에서 4xx/5xx 응답 발생: {bad_statuses}"
                stats = _canvas_pixel_stats(page)
                assert stats["ready"] is True and int(stats["nonWhite"]) > 200
                page.close()
            finally:
                context.close()
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
