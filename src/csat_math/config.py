"""학년도 설정, 공개 정본 데이터 및 2015 개정 성취기준 카탈로그 로더/검증기."""

from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
import re
from typing import Any


FORBIDDEN_DATA_KEYS = ("stem", "crop", "research", "research_edition")
FORBIDDEN_READER_TOKENS = (
    "a" + "gy",
    "chat" + "gpt",
    "car" + "bon",
    "지적에 " + "따라",
    "조언에 " + "따라",
    chr(100) + ":\\",
    chr(99) + ":\\",
    "/users" + "/",
    "drop" + "box",
)
CIRCLE_NUMBERS = "①②③④⑤"


def repo_root(start: Path | None = None) -> Path:
    """저장소 루트 경로를 탐색한다."""
    cur = (start or Path(__file__)).resolve()
    if cur.is_file():
        cur = cur.parent
    for candidate in (cur, *cur.parents):
        if (candidate / "pyproject.toml").is_file() and (candidate / "configs" / "years").is_dir():
            return candidate
    raise FileNotFoundError("저장소 루트(pyproject.toml, configs/years)를 찾을 수 없습니다.")


def list_years(root: Path | None = None) -> list[int]:
    """설정된 학년도 목록을 오름차순으로 반환한다."""
    base = repo_root(root) / "configs" / "years"
    years = []
    for path in sorted(base.glob("*.json")):
        if path.stem.isdigit():
            years.append(int(path.stem))
    return sorted(years)


def load_year_config(year: int, root: Path | None = None) -> dict[str, Any]:
    """학년도 설정 JSON(`configs/years/<year>.json`)을 로드한다."""
    base = repo_root(root)
    cfg_path = base / "configs" / "years" / f"{year}.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"지원하지 않는 학년도 설정입니다: {cfg_path}")
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def load_year_data(year: int, root: Path | None = None) -> dict[str, Any]:
    """공개 정본 문항 데이터 JSON(`data/years/<year>.json`)을 로드한다."""
    base = repo_root(root)
    cfg = load_year_config(year, base)
    data_path = base / cfg["data_file"]
    if not data_path.is_file():
        raise FileNotFoundError(f"학년도 정본 데이터를 찾을 수 없습니다: {data_path}")
    return json.loads(data_path.read_text(encoding="utf-8"))


def load_standards(cfg: dict[str, Any], root: Path | None = None) -> dict[str, dict[str, str]]:
    """교육부 2015 개정 성취기준 CSV를 로드한다."""
    base = repo_root(root)
    csv_path = base / cfg["curriculum"]["catalog"]
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        return {row["성취기준 코드"]: row for row in csv.DictReader(f)}


def item_short_id(row: dict[str, Any]) -> str:
    """문항 객체에서 `COM-09` 형태의 단축 ID를 추출한다."""
    return f"{row['section']}-{row['number']:02d}"


def resolve_items(data: dict[str, Any], item_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """요청된 문항 ID 목록을 정본 문항 객체 리스트로 해석한다."""
    rows = data["items"]
    if not item_ids:
        return list(rows)
    by_short = {item_short_id(r): r for r in rows}
    by_full = {r["id"]: r for r in rows}
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in item_ids:
        token = raw.strip()
        row = by_short.get(token) or by_full.get(token)
        if row is None:
            raise ValueError(f"{data['exam_year']}학년도 데이터에 존재하지 않는 문항 ID입니다: {raw}")
        sid = item_short_id(row)
        if sid not in seen:
            selected.append(row)
            seen.add(sid)
    return selected


def _need(cond: bool, msg: Any) -> None:
    if not cond:
        raise ValueError(str(msg))


def _check_no_forbidden_keys(obj: Any, path: str = "") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_DATA_KEYS:
                raise ValueError(f"금지된 비공개 필드가 포함되어 있습니다: {path}.{k}")
            _check_no_forbidden_keys(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            _check_no_forbidden_keys(v, f"{path}[{idx}]")


def validate_year_data(
    cfg: dict[str, Any],
    data: dict[str, Any],
    standards: dict[str, dict[str, str]],
    item_ids: list[str] | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """공개 정본 JSON 및 학년도 설정의 무결성을 검증한다."""
    base = repo_root(root)
    _check_no_forbidden_keys(data)

    year = cfg["exam_year"]
    _need(data["exam_year"] == year, ("exam_year mismatch", data["exam_year"], year))

    expected_std_count = cfg["curriculum"].get("expected_standards_count")
    if expected_std_count is not None:
        _need(len(standards) == expected_std_count, ("성취기준 개수 불일치", len(standards)))

    sections = cfg["sections"]
    section_codes = [s["code"] for s in sections]
    electives = set(section_codes[1:])
    expected_ids = [
        (s["code"], n)
        for s in sections
        for n in range(s["start_number"], s["end_number"] + 1)
    ]

    all_rows = data["items"]
    if item_ids is None:
        _need([(r["section"], r["number"]) for r in all_rows] == expected_ids, (year, "문항 순서 불일치"))

    target_rows = resolve_items(data, item_ids)
    id_prefix = cfg["id_prefix"]
    even_offset = cfg["source_document"].get("even_page_offset", 20)
    allowed_prefixes = tuple(cfg["source_document"].get("allowed_external_prefixes", []))
    core_subjects = {k: set(v) for k, v in cfg["curriculum"]["core_subjects"].items()}

    # 공식 뷰어 URL 화이트리스트 검증
    cfg_src_doc = cfg["source_document"]
    src_doc = data["source_document"]
    for doc_label, doc_obj in (("config", cfg_src_doc), ("data", src_doc)):
        for url_key in ("official_page_url", "question_pdf_url", "answer_pdf_url"):
            url_val = doc_obj.get(url_key)
            if url_val:
                _need(
                    any(url_val.startswith(p) for p in allowed_prefixes),
                    (year, "비허용 외부 URL", doc_label, url_key, url_val),
                )
        form_urls = doc_obj.get("form_pdf_urls") or {}
        if form_urls:
            _need(
                isinstance(form_urls, dict) and set(form_urls) <= {"odd", "even"},
                (year, "form_pdf_urls 형식 오류", doc_label),
            )
            for fk, furl in form_urls.items():
                if furl:
                    _need(
                        any(str(furl).startswith(p) for p in allowed_prefixes),
                        (year, "비허용 외부 URL", doc_label, f"form_pdf_urls.{fk}", furl),
                    )

    counts: Counter[str] = Counter()
    for r in target_rows:
        sec, n = r["section"], r["number"]
        key = item_short_id(r)
        _need(r["id"] == f"{id_prefix}{key}", (year, key, r["id"]))
        _need(r.get("solution") and r.get("difficulty_reason") and r.get("first_idea"), (year, key))
        _need(len(r["choices"]) == (5 if r["response_type"] == "객관식" else 0), (year, key))

        forms = r.get("forms")
        _need(
            isinstance(forms, dict) and set(forms) == {"odd", "even"},
            (year, key, "forms 키 불일치", sorted(forms) if isinstance(forms, dict) else type(forms).__name__),
        )
        for form, meta in forms.items():
            ans = meta.get("official_answer")
            if r["response_type"] == "객관식":
                _need(
                    isinstance(ans, int) and not isinstance(ans, bool) and 1 <= ans <= 5,
                    (year, key, form, "객관식 정답 범위 오류", ans),
                )
            else:
                _need(
                    isinstance(ans, int) and not isinstance(ans, bool) and ans >= 0,
                    (year, key, form, "단답형 정답 형식 오류", ans),
                )
            _need(
                meta["source_page"] == meta["form_page"] + (even_offset if form == "even" else 0),
                (year, key, form, "페이지 오프셋"),
            )
            order = meta.get("choice_order_in_odd") or []
            if order:
                _need(sorted(order) == [1, 2, 3, 4, 5], (year, key, form))
            counts["형별 메타"] += 1

        viewer = r.get("official_viewer") or {}
        if viewer.get("official_page_url"):
            _need(
                any(viewer["official_page_url"].startswith(p) for p in allowed_prefixes),
                (year, key, "viewer official_page_url"),
            )
        if viewer.get("pdf_url"):
            _need(
                any(viewer["pdf_url"].startswith(p) for p in allowed_prefixes),
                (year, key, "viewer pdf_url"),
            )

        rates = r.get("response_rates") or []
        groups = electives if sec == section_codes[0] else {sec}
        _need(
            {(v["form"], v["cohort"]) for v in rates}
            == {(form, grp) for form in ("odd", "even") for grp in groups},
            (year, key, "정답률 코호트"),
        )
        for v in rates:
            table = data["rate_sources"][v["source_id"]]
            _need(0 <= v["correct_pct"] <= 100 and table["observed_at"].endswith("+09:00"), (year, key))
            _need(v["form"] == table["form"] and v["cohort"] == table["cohort"], (year, key))
        counts["정답률"] += len(rates)

        _need(set(r["standards"]) == {s["code"] for s in r["standard_steps"]}, (year, key, "성취기준 집합"))
        for s in r["standard_steps"]:
            st = standards[s["code"]]
            if st.get("교육부 고시 대조 표기"):
                _need(
                    st["성취기준 원문"] == s.get("source_text", s["text"])
                    and st["교육부 고시 대조 표기"] == s.get("verified_text", s["text"]),
                    (year, key, s["code"]),
                )
            else:
                _need(st["성취기준 원문"] == s["text"], (year, key, s["code"]))
            _need(1 <= s["step"] <= len(r["solution"]) and s["application"], (year, key, s["code"]))

        if sec in core_subjects:
            core = {s["subject"] for s in r["standard_steps"] if s["role"] == "핵심"}
            _need(core and core <= core_subjects[sec], (year, key, "핵심 교과", core))
            permitted = core_subjects[sec] | {"수학"}
            if sec != section_codes[0]:
                permitted |= core_subjects[section_codes[0]]
            _need(all(s["subject"] in permitted for s in r["standard_steps"]), (year, key, "선수 범위"))

        comp = r.get("comparison")
        if cfg.get("comparison_year") is not None:
            _need(comp is not None, (year, key, "comparison 누락"))
            prev_year = cfg["comparison_year"]
            _need(
                comp["same_position_id"] == f"CSAT-{prev_year}-MATH-{key}" and comp["reason"],
                (year, key, "comparison"),
            )
            if comp.get("analog_id"):
                _need(
                    (comp["analog_section"], comp["analog_number"]) in expected_ids
                    and comp.get("analog_reason"),
                    (year, key, "analog"),
                )

        reader_text = [
            r.get("title") or "",
            r["difficulty_reason"],
            r["first_idea"],
            *r["solution"],
            *(r.get("choices") or []),
            r.get("teaching_note") or "",
        ]
        if comp:
            reader_text.extend([
                comp.get("direction") or "",
                comp.get("reason") or "",
                comp.get("analog_direction") or "",
                comp.get("analog_reason") or "",
            ])
        if r.get("solution_diagram") and r["solution_diagram"].get("caption"):
            reader_text.append(r["solution_diagram"]["caption"])
        if r.get("step_labels"):
            labels = r["step_labels"]
            _need(len(labels) == len(r["solution"]) and all(labels), (year, key, "step_labels"))
            reader_text.extend(labels)

        proof = r.get("deep_dive")
        if proof:
            _need(proof.get("title") and proof.get("sections"), (year, key, "deep_dive"))
            reader_text.append(proof["title"])
            if (proof.get("diagram") or {}).get("caption"):
                reader_text.append(proof["diagram"]["caption"])
            for sec_title, sec_body in proof["sections"]:
                _need(sec_title and sec_body, (year, key, "deep_dive section"))
                reader_text.extend((sec_title, sec_body))
            counts["심화 증명"] += 1

        for alt in r.get("alternatives") or []:
            _need(alt.get("title") and alt.get("steps") and not alt.get("source_urls"), (year, key, "alt"))
            reader_text.extend([alt["title"], *alt["steps"], *(alt.get("step_labels") or [])])
        counts["다른 풀이"] += len(r.get("alternatives") or [])
        counts["지도 메모"] += bool(r.get("teaching_note"))

        for txt in reader_text:
            _need("://" not in txt, (year, key, "본문 외부 링크 금지", txt[:60]))
            _need(("원문" + "발췌") not in txt, (year, key, "원문 이미지 경로 참조 금지"))
            low = txt.lower()
            for tok in FORBIDDEN_READER_TOKENS:
                _need(tok not in low, (year, key, "금지 토큰", tok))

        placements = [
            (r.get("solution_diagram"), "after_step", r["solution"]),
            ((proof or {}).get("diagram"), "after_section", (proof or {}).get("sections", [])),
        ]
        for diag, pos_key, sections_list in placements:
            if not diag:
                continue
            asset = diag["asset"]
            _need(not asset.startswith("편집/") and ("원문" + "발췌") not in asset, (year, key, asset))
            _need((base / asset).is_file(), (year, key, "도해 파일 누락", asset))
            _need(1 <= diag[pos_key] <= len(sections_list), (year, key, pos_key))
            counts["보조 도해"] += 1

    if item_ids is None:
        sec_pts = cfg["curriculum"]["section_points"]
        for sec, expected_pts in sec_pts.items():
            actual_pts = sum(r["points"] for r in all_rows if r["section"] == sec)
            _need(actual_pts == expected_pts, (year, sec, "배점 합", actual_pts, expected_pts))

    return {"exam_year": year, "item_count": len(target_rows), **counts}
