"""정적 웹 사이트, 공식 PDF 자동 크롭·캐시 뷰어, 반응형/접근성 및 SEO/AI 안내 실브라우저 E2E 테스트."""

from __future__ import annotations

from collections.abc import Iterator
import functools
import http.server
import json
from pathlib import Path
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import urllib.request
import xml.etree.ElementTree as ET

from playwright.sync_api import BrowserContext, Page, sync_playwright
import pytest

from csat_math.config import load_year_data, repo_root
from csat_math.web_builder import PUBLIC_SITE_URL, _math_equal, build_web, render_prose_html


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
                renderedSourcePage: canvas.dataset.renderedSourcePage || '',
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
    assert (site_dir / "sitemap.xml").is_file()
    assert (site_dir / "llms.txt").is_file()
    assert (site_dir / "robots.txt").is_file()
    assert (site_dir / "vendor" / "katex" / "katex.min.js").is_file()
    assert (site_dir / "vendor" / "katex" / "contrib" / "auto-render.min.js").is_file()
    assert (site_dir / "vendor" / "pdfjs" / "pdf.min.mjs").is_file()
    assert (site_dir / "vendor" / "pdfjs" / "pdf.worker.min.mjs").is_file()

    d27 = load_year_data(2027)
    d26 = load_year_data(2026)
    assert len(list((site_dir / "2027").glob("*/index.html"))) == len(d27["items"]) == 46
    assert len(list((site_dir / "2026").glob("*/index.html"))) == len(d26["items"]) == 46

    forbidden_tokens = (
        "car" + "bon",
        "chat" + "gpt",
        "지적에 " + "따라",
        "원문" + "발췌",
    )
    for out_file in list(site_dir.rglob("*.html")) + [
        site_dir / "sitemap.xml",
        site_dir / "llms.txt",
        site_dir / "robots.txt",
    ]:
        low = out_file.read_text(encoding="utf-8").lower()
        for forbidden in forbidden_tokens:
            assert forbidden not in low, f"{out_file} contains {forbidden}"


def test_auto_render_cache_odd_even_choices_and_large_figure(built_site_url: tuple[Path, str]) -> None:
    _, base_url = built_site_url

    with sync_playwright() as p:
        browser, context = _new_clipboard_context(p)
        try:
            page = context.new_page()
            kice_reqs: list[str] = []
            ebsi_reqs: list[str] = []
            page.on(
                "request",
                lambda req: (
                    kice_reqs.append(req.url)
                    if "27DaeSuneung_2.pdf" in req.url
                    else (ebsi_reqs.append(req.url) if "live_main_paper_" in req.url else None)
                ),
            )

            # 1. 2027 COM-07, COM-09: 클릭 없이 자동 렌더, 두 번째 문항부터 로컬 캐시 재사용, 홀/짝 선지 순서 전환
            for idx, (item_id, odd_page, even_page, first_odd, first_even) in enumerate(
                (
                    ("COM-07", "2", "22", "31", "19"),
                    ("COM-09", "3", "23", "9", "13"),
                )
            ):
                reqs_before = len(kice_reqs)
                page.goto(f"{base_url}/2027/{item_id}/", wait_until="domcontentloaded")
                assert page.locator(".btn-view-problem").count() == 0

                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('.viewer-canvas');
                        return c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0;
                    }""",
                    timeout=30000,
                )
                if idx == 0:
                    assert len(kice_reqs) == reqs_before + 1
                else:
                    assert len(kice_reqs) == reqs_before, (
                        f"{item_id}: second visit refetched KICE PDF instead of reusing local CacheStorage"
                    )

                odd_stats = _canvas_pixel_stats(page)
                assert odd_stats["ready"] is True
                assert odd_stats["renderedPage"] == odd_page
                assert int(odd_stats["nonWhite"]) > 200, f"{item_id} odd canvas looks blank: {odd_stats}"

                # 캔버스 완성 시 HTML 선택지는 시각적 중복 없이 숨겨지되 스크린리더용 DOM 순서는 활성 형과 일치
                odd_choice_info = page.evaluate(
                    """() => {
                        const active = document.querySelector('.choices-list:not([hidden])');
                        const rect = active.getBoundingClientRect();
                        return { form: active.dataset.choicesForm, text: active.textContent, height: rect.height };
                    }"""
                )
                assert odd_choice_info["form"] == "odd"
                assert odd_choice_info["height"] <= 2
                assert odd_choice_info["text"].index(first_odd) < odd_choice_info["text"].index(first_even)
                assert "정답" not in page.locator("#problem").inner_text()
                assert "홀수형 정답" in page.locator("[data-active-form-answer]").inner_text()

                # 짝수형 전환 시 페이지·캔버스 픽셀·선지 순서·보조 링크가 함께 바뀜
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
                assert int(even_stats["nonWhite"]) > 200
                assert odd_stats["hash"] != even_stats["hash"]

                even_choice_info = page.evaluate(
                    """() => {
                        const active = document.querySelector('.choices-list:not([hidden])');
                        return { form: active.dataset.choicesForm, text: active.textContent };
                    }"""
                )
                assert even_choice_info["form"] == "even"
                assert even_choice_info["text"].index(first_even) < even_choice_info["text"].index(first_odd)
                direct_href = page.locator(".viewer-direct-page-link").get_attribute("href") or ""
                assert direct_href.endswith(f"#page={even_page}")

            # 2. 기하 30번(GEO-30): 그림이 큰 문항에서 전체 영역이 잘리지 않고 비공백으로 들어오는지 확인
            kice_before_geo = len(kice_reqs)
            page.goto(f"{base_url}/2027/GEO-30/", wait_until="domcontentloaded")
            page.wait_for_function(
                """() => {
                    const c = document.querySelector('.viewer-canvas');
                    return c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0;
                }""",
                timeout=30000,
            )
            assert len(kice_reqs) == kice_before_geo
            geo_stats = _canvas_pixel_stats(page)
            assert int(geo_stats["height"]) > int(geo_stats["width"])
            assert int(geo_stats["nonWhite"]) > 5000
            geo_fit = page.evaluate(
                """() => {
                    const c = document.querySelector('.viewer-canvas');
                    const wrap = document.querySelector('.viewer-canvas-wrap');
                    const cr = c.getBoundingClientRect();
                    const wr = wrap.getBoundingClientRect();
                    return {
                        fitsWrapWidth: cr.width <= wr.width + 1,
                        aspectRatio: cr.height / cr.width,
                        bottomVisibleInDoc: cr.bottom <= document.documentElement.scrollHeight,
                    };
                }"""
            )
            assert geo_fit["fitsWrapWidth"] is True
            assert 1.25 <= geo_fit["aspectRatio"] <= 1.55
            assert geo_fit["bottomVisibleInDoc"] is True
            page.set_viewport_size({"width": 1280, "height": 500})
            page.wait_for_function("getComputedStyle(document.querySelector('#problem')).position !== 'sticky'")
            page.set_viewport_size({"width": 1280, "height": 800})

            # 3. 2026학년도 COM-07, COM-08: EBSi 공식 홀/짝 분리 PDF 자동 렌더 및 선택지 전환 검증
            for idx26, (item26, f_odd, f_even) in enumerate(
                (("COM-07", "18", "16"), ("COM-08", "3", "−"))
            ):
                ebsi_odd_before = sum(1 for u in ebsi_reqs if "paper_1_math" in u)
                page.goto(f"{base_url}/2026/{item26}/", wait_until="domcontentloaded")
                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('.viewer-canvas');
                        return c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0;
                    }""",
                    timeout=30000,
                )
                ebsi_odd_after = sum(1 for u in ebsi_reqs if "paper_1_math" in u)
                if idx26 == 0:
                    assert ebsi_odd_after == ebsi_odd_before + 1
                else:
                    assert ebsi_odd_after == ebsi_odd_before

                odd26_stats = _canvas_pixel_stats(page)
                assert odd26_stats["ready"] is True and int(odd26_stats["nonWhite"]) > 200
                odd26_txt = page.locator('.choices-list[data-choices-form="odd"]').text_content() or ""

                page.locator('[data-form-btn="even"]').click()
                page.wait_for_function(
                    """() => {
                        const c = document.querySelector('.viewer-canvas');
                        return c && !c.hidden && c.dataset.renderedForm === 'even' && c.width > 0;
                    }""",
                    timeout=30000,
                )
                even26_stats = _canvas_pixel_stats(page)
                assert even26_stats["ready"] is True and int(even26_stats["nonWhite"]) > 200
                assert odd26_stats["hash"] != even26_stats["hash"]
                even26_txt = page.locator('.choices-list[data-choices-form="even"]').text_content() or ""
                assert odd26_txt != even26_txt
                assert odd26_txt.index(f_odd) < odd26_txt.index(f_even) or item26 == "COM-08"
                assert "ebsi.co.kr" in (page.locator(".viewer-links a").last.get_attribute("href") or "")

            page.close()
        finally:
            context.close()
            browser.close()


def test_pdf_failure_compact_fallback_does_not_obscure_solution(
    built_site_url: tuple[Path, str],
    tmp_path: Path,
) -> None:
    _, base_url = built_site_url

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 390, "height": 844})
        try:
            page = context.new_page()
            page_errors: list[str] = []
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.route("**/cdn2.kice.re.kr/**", lambda route: route.fulfill(status=404, body="not found"))

            page.goto(f"{base_url}/2027/COM-07/", wait_until="networkidle")
            page.wait_for_function(
                """() => {
                    const s = document.querySelector('.viewer-status');
                    return Boolean(s && !s.hidden && s.textContent.includes('불러오지 못했습니다'));
                }""",
                timeout=15000,
            )
            assert not page_errors
            layout = page.evaluate(
                """() => {
                    const wrap = document.querySelector('.viewer-canvas-wrap').getBoundingClientRect();
                    const choices = document.querySelector('.choices-list:not([hidden])').getBoundingClientRect();
                    const sol = document.querySelector('section[aria-label="기본 풀이"]').getBoundingClientRect();
                    return {
                        wrapHeight: wrap.height,
                        choicesHeight: choices.height,
                        solVisibleTop: sol.top,
                    };
                }"""
            )
            # 실패 시 큰 빈 박스로 밀지 않고 HTML 선택지와 공식 보조 링크, 기본 풀이가 바로 보임
            assert layout["wrapHeight"] < 110
            assert layout["choicesHeight"] > 15
            assert layout["solVisibleTop"] < 650
            assert page.locator("a[href*='27DaeSuneung_2.pdf']").count() >= 1
            assert page.locator("a[href*='suneung.re.kr']").count() >= 1
            page.close()
        finally:
            context.close()
            browser.close()

    # 학년도 설정이 external_link_only인 경우에도 폴백 안내와 공식 링크가 정상 렌더되는지 검증
    base = repo_root()
    iso = tmp_path / "iso_ext_only"
    shutil.copytree(base / "configs", iso / "configs")
    shutil.copytree(base / "data", iso / "data")
    shutil.copytree(base / "assets", iso / "assets")
    shutil.copytree(base / "templates", iso / "templates")
    (iso / "pyproject.toml").write_text((base / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    cfg26_file = iso / "configs" / "years" / "2026.json"
    cfg26_obj = json.loads(cfg26_file.read_text(encoding="utf-8"))
    cfg26_obj["source_document"]["pdf_viewer_mode"] = "external_link_only"
    cfg26_file.write_text(json.dumps(cfg26_obj, ensure_ascii=False, indent=2), encoding="utf-8")

    ext_site = tmp_path / "ext_only_site"
    build_web(2026, ext_site, items=["COM-07"], root=iso)
    ext_html = (ext_site / "2026" / "COM-07" / "index.html").read_text(encoding="utf-8")
    assert 'class="viewer-config"' not in ext_html
    assert "ebsi.co.kr" in ext_html


def test_mobile_320_390_412_1440_reflow_a11y_and_github_links(built_site_url: tuple[Path, str]) -> None:
    _, base_url = built_site_url
    target_paths = [
        "/",
        "/2027/",
        "/2026/",
        "/2027/COM-09/",
        "/2027/COM-21/",
        "/2027/CALC-28/",
        "/2027/CALC-30/",
        "/2027/GEO-30/",
        "/2026/GEO-28/",
    ]
    viewports = [
        ("mobile-320", 320, 720),
        ("mobile-390", 390, 844),
        ("mobile-412", 412, 915),
        ("desktop-1440", 1440, 900),
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            for label, vw, vh in viewports:
                context = browser.new_context(viewport={"width": vw, "height": vh})
                page = context.new_page()
                # 원격 네트워크 변동과 무관하게 레이아웃·수식·접근성 감사가 빠르게 돌도록 로컬에서는 PDF 요청 즉시 응답
                page.route("**/cdn2.kice.re.kr/**", lambda route: route.abort())
                page.route("**/wdown.ebsi.co.kr/**", lambda route: route.abort())
                console_errors: list[str] = []
                page.on("pageerror", lambda err: console_errors.append(str(err)))

                for path in target_paths:
                    page.goto(f"{base_url}{path}", wait_until="networkidle")
                    page.wait_for_function(
                        "() => document.documentElement.dataset.katexRendered === 'true'",
                        timeout=15000,
                    )

                    metrics = page.evaluate(
                        """() => {
                            const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).map(
                                h => Number(h.tagName.slice(1))
                            );
                            let skippedHeading = false;
                            for (let i = 1; i < headings.length; i++) {
                                if (headings[i] > headings[i - 1] + 1) skippedHeading = true;
                            }
                            const ghLinks = Array.from(document.querySelectorAll('a')).filter(
                                a => a.textContent.includes('GitHub') && a.href === 'https://github.com/kyu7002/csat-2027-math'
                            );
                            const controls = Array.from(
                                document.querySelectorAll('button, summary, nav a, .hero-actions a, .quick-answer-cell, .viewer-links a, .footer-links a, .item-nav-bar a')
                            );
                            const undersized = controls.filter(el => {
                                const cs = getComputedStyle(el);
                                if (cs.display === 'none' || cs.visibility === 'hidden' || el.hidden) return false;
                                const closedDetails = el.closest('details:not([open])');
                                if (closedDetails && el.tagName !== 'SUMMARY' && !el.closest('summary')) return false;
                                const r = el.getBoundingClientRect();
                                return r.width > 0 && r.height > 0 && (r.width < 24 || r.height < 24);
                            }).map(el => el.textContent.trim().slice(0, 20));
                            return {
                                scrollWidth: document.documentElement.scrollWidth,
                                innerWidth: window.innerWidth,
                                htmlOverflowX: getComputedStyle(document.documentElement).overflowX,
                                bodyOverflowX: getComputedStyle(document.body).overflowX,
                                mains: document.querySelectorAll('main').length,
                                navs: document.querySelectorAll('nav').length,
                                h1Count: headings.filter(x => x === 1).length,
                                skippedHeading,
                                ghLinkCount: ghLinks.length,
                                undersized,
                                katexCount: document.querySelectorAll('.katex').length,
                                katexErrors: document.querySelectorAll('.katex-error').length,
                                brokenImages: Array.from(document.querySelectorAll('img')).filter(
                                    img => img.complete && img.naturalWidth === 0
                                ).length,
                            };
                        }"""
                    )
                    assert metrics["scrollWidth"] <= metrics["innerWidth"], (
                        f"{label} horizontal overflow on {path}: {metrics}"
                    )
                    assert metrics["htmlOverflowX"] not in ("clip", "hidden")
                    assert metrics["bodyOverflowX"] not in ("clip", "hidden")
                    assert metrics["mains"] == 1
                    assert metrics["navs"] >= 1
                    assert metrics["h1Count"] == 1
                    assert metrics["skippedHeading"] is False, f"Heading jump on {path}: {metrics}"
                    assert metrics["ghLinkCount"] >= 1, f"Missing visible GitHub repo link on {path}"
                    assert not metrics["undersized"], f"Undersized (<24px) targets on {label} {path}: {metrics['undersized']}"
                    if path not in ("/", "/2026/"):
                        assert metrics["katexCount"] > 0, f"KaTeX did not render on {path}"
                    assert metrics["katexErrors"] == 0, f"KaTeX parse error on {path}: {metrics}"
                    assert metrics["brokenImages"] == 0, f"Broken diagram image on {path}: {metrics}"

                    if path == "/2027/CALC-30/":
                        outline = page.get_by_role("navigation", name="이 페이지에서")
                        assert outline.get_by_role("link").all_text_contents() == [
                            "문제", "기본 풀이", "별해", "심화 증명", "검증",
                        ]
                        outline.get_by_role("link", name="심화 증명").click()
                        assert page.url.endswith("#proof")
                        assert outline.get_by_role("link", name="심화 증명").get_attribute("aria-current") == "location"
                        outline_box = outline.bounding_box()
                        outline_bottom = outline_box["y"] + outline_box["height"]
                        heading_top = page.locator("#proof h2").bounding_box()["y"]
                        assert heading_top >= outline_bottom, (label, heading_top, outline_bottom)
                        outline.get_by_role("link", name="검증").click()
                        verification = page.get_by_test_id("verification-panel")
                        assert verification.get_attribute("open") is not None
                        command = verification.locator(".cmd-code")
                        assert command.locator("span").last.inner_text() == "CALC-30"
                        assert command.evaluate("(el) => el.scrollWidth <= el.clientWidth")

                    if path == "/" and vw <= 412:
                        home_top = page.evaluate(
                            """() => {
                                const readBtn = Array.from(document.querySelectorAll('a')).find(
                                    a => a.textContent.trim() === '2027학년도 해설 읽기'
                                );
                                const secJump = document.querySelector('.subject-jump');
                                const bodyTxt = document.body.innerText;
                                return {
                                    hasReadBtn: Boolean(readBtn),
                                    readBtnTop: readBtn ? readBtn.getBoundingClientRect().top : 9999,
                                    secJumpTop: secJump ? secJump.getBoundingClientRect().top : 9999,
                                    hasNoisyBadges: bodyTxt.includes('Open Edition') || bodyTxt.includes('빌드됨 · 전체 문항 보기'),
                                };
                            }"""
                        )
                        assert home_top["hasReadBtn"] is True
                        assert home_top["readBtnTop"] < vh * 0.65
                        assert home_top["secJumpTop"] < vh * 0.85
                        assert home_top["hasNoisyBadges"] is False

                # focus-visible 및 prefers-reduced-motion 동작 확인
                page.goto(f"{base_url}/", wait_until="networkidle")
                page.keyboard.press("Tab")
                page.keyboard.press("Tab")
                outline_style = page.evaluate("() => getComputedStyle(document.activeElement).outlineStyle")
                assert outline_style != "none"

                page.emulate_media(reduced_motion="reduce")
                reduced_transition = page.evaluate(
                    "() => getComputedStyle(document.querySelector('.quick-answer-cell')).transitionProperty"
                )
                assert "transform" not in reduced_transition

                assert not console_errors, f"Uncaught JS errors on {label}: {console_errors}"
                context.close()
        finally:
            browser.close()


def test_seo_metadata_sitemap_llms_robots_preview_noindex_and_sequential_builds(
    built_site_url: tuple[Path, str],
    tmp_path: Path,
) -> None:
    site_dir, base_url = built_site_url

    # 1. 홈 / 학년도 / 문항의 제목·설명·디렉터리 canonical·Open Graph 정합성
    checks = [
        (
            site_dir / "index.html",
            f"{PUBLIC_SITE_URL}/",
            "website",
            ("수능 수학 공개 해설",),
        ),
        (
            site_dir / "2027" / "index.html",
            f"{PUBLIC_SITE_URL}/2027/",
            "website",
            ("2027학년도", "수학"),
        ),
        (
            site_dir / "2027" / "COM-14" / "index.html",
            f"{PUBLIC_SITE_URL}/2027/COM-14/",
            "article",
            ("2027학년도", "공통 14번", "로그함수의 평행이동과 무게중심"),
        ),
        (
            site_dir / "2026" / "GEO-28" / "index.html",
            f"{PUBLIC_SITE_URL}/2026/GEO-28/",
            "article",
            ("2026학년도", "기하 28번", "구 위의 직각 조건과 정사영"),
        ),
    ]
    for html_path, expected_canonical, expected_og_type, title_tokens in checks:
        raw = html_path.read_text(encoding="utf-8")
        assert 'name="robots" content="noindex"' not in raw
        title_m = re.search(r"<title>(.*?)</title>", raw)
        desc_m = re.search(r'<meta name="description" content="([^"]+)"', raw)
        canon_m = re.search(r'<link rel="canonical" href="([^"]+)"', raw)
        og_url_m = re.search(r'<meta property="og:url" content="([^"]+)"', raw)
        og_type_m = re.search(r'<meta property="og:type" content="([^"]+)"', raw)
        og_title_m = re.search(r'<meta property="og:title" content="([^"]+)"', raw)
        og_desc_m = re.search(r'<meta property="og:description" content="([^"]+)"', raw)

        assert title_m and desc_m and canon_m and og_url_m and og_type_m and og_title_m and og_desc_m
        for tok in title_tokens:
            assert tok in title_m.group(1)
        assert len(desc_m.group(1)) >= 30 and "$" not in desc_m.group(1)
        assert canon_m.group(1) == expected_canonical
        assert og_url_m.group(1) == expected_canonical
        assert og_type_m.group(1) == expected_og_type
        assert canon_m.group(1).endswith("/") and not canon_m.group(1).endswith("/index.html")

    # 디렉터리 URL과 /index.html 양쪽 모두 200 응답 및 동일한 디렉터리 canonical 반환
    for url_variant in (f"{base_url}/2027/COM-14/", f"{base_url}/2027/COM-14/index.html"):
        with urllib.request.urlopen(url_variant, timeout=10) as resp:
            assert resp.status == 200
            body = resp.read().decode("utf-8")
            assert f'<link rel="canonical" href="{PUBLIC_SITE_URL}/2027/COM-14/" />' in body

    # 2. sitemap.xml: 중복 없음, 95개 실제 생성 경로, 전수 HTTP 200 (404 0건)
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    xml_root = ET.fromstring((site_dir / "sitemap.xml").read_text(encoding="utf-8"))
    locs = [el.text or "" for el in xml_root.findall(f"{ns}url/{ns}loc")]
    assert len(locs) == 95
    assert len(set(locs)) == 95
    for loc in locs:
        assert loc.startswith(f"{PUBLIC_SITE_URL}/") and loc.endswith("/")
        rel_path = loc.removeprefix(PUBLIC_SITE_URL)
        with urllib.request.urlopen(f"{base_url}{rel_path}", timeout=10) as resp:
            assert resp.status == 200, f"Sitemap URL 404: {loc}"

    # 3. llms.txt & robots.txt 내용, 링크 유효성 및 과장·금지 문구 부재 검증
    with urllib.request.urlopen(f"{base_url}/llms.txt", timeout=10) as resp:
        assert resp.status == 200
        llms_txt = resp.read().decode("utf-8")
    assert "2027학년도 수능 수학 해설 목차" in llms_txt
    assert "2026학년도 수능 수학 해설 목차" in llms_txt
    assert "구 위의 직각 조건과 정사영" in llms_txt
    assert "https://github.com/kyu7002/csat-2027-math" in llms_txt
    assert "MIT License" in llms_txt
    assert "model_to_answer" in llms_txt and "partial" in llms_txt
    assert f"{PUBLIC_SITE_URL}/sitemap.xml" in llms_txt
    assert "보장" not in llms_txt
    assert "2026학년도 2026학년도" not in llms_txt

    for site_link in re.findall(rf"{re.escape(PUBLIC_SITE_URL)}(/[^\s)]*)", llms_txt):
        with urllib.request.urlopen(f"{base_url}{site_link}", timeout=10) as resp:
            assert resp.status == 200, f"Broken link in llms.txt: {site_link}"

    with urllib.request.urlopen(f"{base_url}/robots.txt", timeout=10) as resp:
        assert resp.status == 200
        robots_txt = resp.read().decode("utf-8")
    assert f"Sitemap: {PUBLIC_SITE_URL}/sitemap.xml" in robots_txt
    assert "호스트 루트(https://kyu7002.github.io/robots.txt)에서만" in robots_txt

    # 4. 역순 연속 빌드(2026 -> 2027) 및 단일 학년도 빌드에서 덮어쓰기·누락 없음 검증
    only27_dir = tmp_path / "only_2027"
    build_web(2027, only27_dir)
    locs_only27 = [
        el.text or ""
        for el in ET.fromstring((only27_dir / "sitemap.xml").read_text(encoding="utf-8")).findall(f"{ns}url/{ns}loc")
    ]
    assert len(locs_only27) == 48
    assert not any("/2026/" in u for u in locs_only27)

    rev_dir = tmp_path / "rev_2026_then_2027"
    build_web(2026, rev_dir, commit_sha="deadbeef1234")
    build_web(2027, rev_dir, commit_sha="deadbeef1234")
    locs_rev = [
        el.text or ""
        for el in ET.fromstring((rev_dir / "sitemap.xml").read_text(encoding="utf-8")).findall(f"{ns}url/{ns}loc")
    ]
    assert locs_rev == locs
    assert 'href="../2027/"' in (rev_dir / "2026" / "index.html").read_text(encoding="utf-8")
    assert 'href="../2026/"' in (rev_dir / "2027" / "index.html").read_text(encoding="utf-8")
    assert 'href="../2026/"' in (site_dir / "2027" / "index.html").read_text(encoding="utf-8")

    # 5. CLI preview 빌드: noindex 적용 및 사이트맵 미생성 검증
    prev_out = tmp_path / "preview_cli_out"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "csat_math.cli",
            "preview",
            "--year",
            "2027",
            "--item",
            "COM-09",
            "--format",
            "web",
            "--out",
            str(prev_out),
        ],
        cwd=repo_root(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert proc.returncode == 0
    prev_site = prev_out / "site"
    assert not (prev_site / "sitemap.xml").exists()
    for p_html in (
        prev_site / "index.html",
        prev_site / "2027" / "index.html",
        prev_site / "2027" / "COM-09" / "index.html",
    ):
        assert '<meta name="robots" content="noindex" />' in p_html.read_text(encoding="utf-8")


def test_four_point_verification_copy_buttons_and_commit_links(
    built_site_url: tuple[Path, str],
    tmp_path: Path,
) -> None:
    site_dir, base_url = built_site_url
    base = repo_root()
    manifest_file = base / "verification" / "results" / "manifest_2027.json"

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
            page.goto(f"{test_base_url}/2027/COM-09/", wait_until="networkidle")

            panel = page.get_by_test_id("verification-panel")
            assert panel.count() == 1
            assert panel.get_attribute("open") is None

            panel.locator("summary").click()
            assert panel.get_attribute("open") is not None

            cmd_btn = panel.locator("[data-copy-command]")
            cmd_btn.click()
            copied_cmd = page.evaluate("() => navigator.clipboard.readText()")
            assert copied_cmd == "uv run csat-math verify --year 2027 --item COM-09"

            commit_href = panel.locator("a.commit-source-link").first.get_attribute("href") or ""
            assert commit_href.startswith("https://github.com/kyu7002/csat-2027-math/blob/deadbeef1234/")

            copy_code_btn = panel.locator("[data-copy-code]").first
            target_id = copy_code_btn.get_attribute("data-copy-code")
            expected_plain = page.locator(f"#{target_id}").inner_text()
            copy_code_btn.click()
            copied_code = page.evaluate("() => navigator.clipboard.readText()")
            assert copied_code.replace("\r\n", "\n") == expected_plain.replace("\r\n", "\n")
            assert "<span" not in copied_code and len(copied_code.strip()) > 10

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

                page_geo30 = context.new_page()
                page_geo30.goto(f"{base_url}/2027/GEO-30/", wait_until="networkidle")
                geo_panel = page_geo30.get_by_test_id("verification-panel")
                assert "부분 정리" in geo_panel.locator("summary").inner_text()
                geo_panel.locator("summary").click()
                assert "alt-GEO-30-1" in geo_panel.inner_text()
                page_geo30.close()

            page26 = context.new_page()
            page26.goto(f"{base_url}/2026/GEO-28/", wait_until="networkidle")
            assert page26.locator(".btn-view-problem").count() == 0
            viewer_hrefs = [
                el.get_attribute("href") or ""
                for el in page26.locator(".viewer-links a").all()
            ]
            assert any("ebsi.co.kr" in h for h in viewer_hrefs)
            page26.close()

            page_calc30 = context.new_page()
            page_calc30.goto(f"{base_url}/2027/CALC-30/", wait_until="networkidle")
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
            if manifest_file.is_file():
                alt_det.get_by_role("link", name="별해의 검증 범위 보기").click()
                claim_row = page_calc30.locator("tr.is-highlighted-row")
                assert claim_row.get_attribute("data-alt-claim-row") == "alt-CALC-30-1"
                assert claim_row.is_visible()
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

    m1 = json.loads(orig_text)
    m1["items"]["COM-09"]["exact_math_answer"] = "9999"
    manifest_path.write_text(json.dumps(m1, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="integrity_sha256"):
        build_web(2027, tmp_path / "out_1", items=["COM-09"], root=iso)

    m2 = json.loads(orig_text)
    m2["items"]["COM-09"]["exact_math_answer"] = "9999"
    _rehash(m2["items"]["COM-09"])
    manifest_path.write_text(json.dumps(m2, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="exact_math_answer"):
        build_web(2027, tmp_path / "out_2", items=["COM-09"], root=iso)

    m3 = json.loads(orig_text)
    m3["items"]["COM-09"]["formal_class"] = "partial"
    _rehash(m3["items"]["COM-09"])
    manifest_path.write_text(json.dumps(m3, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="formal_class"):
        build_web(2027, tmp_path / "out_3", items=["COM-09"], root=iso)

    m4 = json.loads(orig_text)
    m4["items"]["COM-09"]["status"] = "failed"
    _rehash(m4["items"]["COM-09"])
    manifest_path.write_text(json.dumps(m4, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="passed"):
        build_web(2027, tmp_path / "out_4", items=["COM-09"], root=iso)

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

    manifest_path.unlink()
    with pytest.raises(ValueError, match="매니페스트"):
        build_web(2027, tmp_path / "out_5", items=["COM-09"], root=iso)


def test_web_title_xss_escape_and_prose_placeholder_collision(tmp_path: Path) -> None:
    """D3/D5 회귀: <title>·OG 메타 XSS 이스케이프, @@CSATMATH_99@@ 충돌 방어, pi 수식 파싱."""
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
    """GitHub Pages 서브패스(/csat-2027-math/) 디렉터리 URL 및 /index.html 모두에서 자동 렌더링이 200으로 동작하는지 검증한다."""
    mount_root = tmp_path / "pages_root"
    sub_site = mount_root / "csat-2027-math"
    build_web(2027, sub_site, items=["COM-07"], commit_sha="deadbeef1234")
    build_web(2026, sub_site, items=["COM-07"], commit_sha="deadbeef1234")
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
                for subpath in (
                    "/csat-2027-math/",
                    "/csat-2027-math/2027/COM-07/",
                    "/csat-2027-math/2027/COM-07/index.html",
                    "/csat-2027-math/2026/COM-07/",
                ):
                    page.goto(f"{root_url}{subpath}", wait_until="domcontentloaded")
                    if "COM-07" in subpath:
                        page.wait_for_function(
                            """() => {
                                const c = document.querySelector('.viewer-canvas');
                                return c && !c.hidden && c.dataset.renderedForm === 'odd' && c.width > 0;
                            }""",
                            timeout=30000,
                        )
                        stats = _canvas_pixel_stats(page)
                        assert stats["ready"] is True and int(stats["nonWhite"]) > 200
                assert not bad_statuses, f"서브패스 배포에서 4xx/5xx 응답 발생: {bad_statuses}"
                page.close()
            finally:
                context.close()
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
