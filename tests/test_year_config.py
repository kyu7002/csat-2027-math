"""학년도 설정(2027/2026) 분리 및 템플릿 재사용 호환성 테스트."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from csat_math.config import (
    item_short_id,
    list_years,
    load_standards,
    load_year_config,
    load_year_data,
    validate_year_data,
)
from csat_math.typst_builder import build_pdfs, compose_manuscript


def test_years_configs_and_canonical_data() -> None:
    years = list_years()
    assert years == [2026, 2027]

    for y in years:
        cfg = load_year_config(y)
        data = load_year_data(y)
        standards = load_standards(cfg)
        report = validate_year_data(cfg, data, standards)
        assert report["exam_year"] == y
        assert report["item_count"] == 46


def test_2026_config_differs_from_2027_and_handles_nulls() -> None:
    cfg26 = load_year_config(2026)
    cfg27 = load_year_config(2027)
    d26 = load_year_data(2026)
    d27 = load_year_data(2027)

    assert cfg26["source_document"]["pdf_viewer_mode"] == "ebsi_pdfjs_cors"
    assert cfg27["source_document"]["pdf_viewer_mode"] == "kice_pdfjs_cors"
    assert cfg26["source_document"]["pdf_page_field"] == "form_page"
    assert cfg27["source_document"].get("pdf_page_field", "source_page") == "source_page"
    assert set(cfg26["source_document"]["form_pdf_urls"]) == {"odd", "even"}
    assert cfg26["source_document"]["question_pdf_url"] is None
    assert cfg26["comparison_year"] is None
    assert cfg27["comparison_year"] == 2026
    assert cfg26["source_document"]["question_pdf"] == "26DaeSuneung_2a.pdf"
    assert cfg27["source_document"]["question_pdf"] == "27DaeSuneung_2.pdf"

    # 홀/짝 정답 번호가 다른 문항이 데이터로부터 동적으로 식별되어야 함
    diff26 = [item_short_id(r) for r in d26["items"] if r["forms"]["odd"]["official_answer"] != r["forms"]["even"]["official_answer"]]
    diff27 = [item_short_id(r) for r in d27["items"] if r["forms"]["odd"]["official_answer"] != r["forms"]["even"]["official_answer"]]
    assert diff26 == ["COM-07", "COM-08"]
    assert diff27 == ["COM-07", "COM-09"]

    # 2026은 comparison=None, alternatives=[], solution_diagram=None 이어야 함
    for r in d26["items"]:
        assert r["comparison"] is None
        assert r["alternatives"] == []
        assert r["solution_diagram"] is None
        assert r["official_viewer"]["mode"] == "external_link_only"


def test_2026_subset_preview_and_full_manuscript_reuse(tmp_path: Path) -> None:
    cfg26 = load_year_config(2026)
    d26 = load_year_data(2026)
    selected = ["COM-04", "PROB-29", "GEO-28"]

    typ_src, md_src = compose_manuscript(cfg26, d26, item_ids=selected)
    assert "2026학년도 대학수학능력시험" in typ_src
    assert "2027학년도" not in typ_src
    assert "COM-04" in typ_src and "PROB-29" in typ_src and "GEO-28" in typ_src
    assert "#official-ref(" in typ_src
    assert "공식 기출 자료실에서 원문 보기" in md_src

    res = build_pdfs(cfg26, d26, tmp_path, fmt="print", item_ids=selected, verify=True)
    qa = res["print"]["qa"]
    assert qa["items"] == 3
    assert qa["official_refs"] == 3
    assert qa["uri_links_checked"] == 3


def test_validate_year_data_rejects_bad_answers_missing_forms_and_forbidden_fields() -> None:
    """D4 회귀: official_answer 범위, forms 키, title/caption/choices 등 금지 토큰·링크 차단."""
    cfg = load_year_config(2027)
    base_data = load_year_data(2027)
    standards = load_standards(cfg)

    for bad_ans in (0, 6, True):
        d_ans = deepcopy(base_data)
        d_ans["items"][0]["forms"]["odd"]["official_answer"] = bad_ans
        with pytest.raises(ValueError, match="객관식 정답 범위 오류"):
            validate_year_data(cfg, d_ans, standards, item_ids=["COM-01"])

    d_forms = deepcopy(base_data)
    del d_forms["items"][0]["forms"]["even"]
    with pytest.raises(ValueError, match="forms 키 불일치"):
        validate_year_data(cfg, d_forms, standards, item_ids=["COM-01"])

    d_extra = deepcopy(base_data)
    d_extra["items"][0]["forms"]["extra"] = deepcopy(d_extra["items"][0]["forms"]["odd"])
    with pytest.raises(ValueError, match="forms 키 불일치"):
        validate_year_data(cfg, d_extra, standards, item_ids=["COM-01"])

    bad_tok = "drop" + "box"
    d_title = deepcopy(base_data)
    d_title["items"][0]["title"] = f"테스트 {bad_tok}"
    with pytest.raises(ValueError, match="금지 토큰"):
        validate_year_data(cfg, d_title, standards, item_ids=["COM-01"])

    d_choice = deepcopy(base_data)
    d_choice["items"][0]["choices"][0] = "https://example.invalid/bad"
    with pytest.raises(ValueError, match="외부 링크"):
        validate_year_data(cfg, d_choice, standards, item_ids=["COM-01"])

    d_caption = deepcopy(base_data)
    diag_item = next(r for r in d_caption["items"] if r.get("solution_diagram"))
    diag_id = item_short_id(diag_item)
    diag_item["solution_diagram"]["caption"] = f"캡션 {bad_tok}"
    with pytest.raises(ValueError, match="금지 토큰"):
        validate_year_data(cfg, d_caption, standards, item_ids=[diag_id])
