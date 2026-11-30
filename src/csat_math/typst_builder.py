"""Typst 원고 생성, A4 2단 인쇄 배치, PDF 컴파일 및 조판 QA 검증기."""

from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any

from PIL import Image
import pymupdf
import pypandoc

from csat_math.config import CIRCLE_NUMBERS, FORBIDDEN_READER_TOKENS, item_short_id, repo_root, resolve_items

MARKER = "CSATMATHSPLITW8432719"
INSERTED = " // @print-columns"
REPLACED = " // @original-layout "
FOLIO = re.compile(r"\s*(\d+)\s*쪽(\s*→)?\s*")
MM = 72 / 25.4


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require(cond: bool, msg: Any) -> None:
    if not cond:
        raise ValueError(str(msg))


def _quote(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def _math_cleanup(s: str) -> str:
    return re.sub(r"([A-Za-z])\\prime\b", r"\1'", s)


def _spaced(body: str) -> str:
    """수식 밖의 긴 한국어 문단을 문장 경계에서 자연스럽게 나눈다."""
    if len(body) < 185:
        return body
    groups: list[str] = []
    for paragraph in body.split("\n\n"):
        if "$$" in paragraph or (paragraph.startswith("$") and paragraph.endswith("$")) or len(paragraph) < 185:
            groups.append(paragraph)
            continue
        current = ""
        for sentence in re.split(r"(?<=[다자]\.) +", paragraph):
            if len(current) >= 122 and current.count("$") % 2 == 0 and len(sentence) > 30:
                groups.append(current)
                current = ""
            current = (current + " " + sentence).strip()
        if current:
            groups.append(current)
    assert "".join("".join(groups).split()) == "".join(body.split())
    return "\n\n".join(groups)


def _answers_grid(r: dict[str, Any]) -> str:
    odd = r["forms"]["odd"]["official_answer"]
    even = r["forms"]["even"]["official_answer"]
    if r["choices"]:
        return CIRCLE_NUMBERS[odd - 1] if odd == even else f"{CIRCLE_NUMBERS[odd - 1]} / {CIRCLE_NUMBERS[even - 1]}"
    return str(odd)


def _odd_even_note(r: dict[str, Any]) -> str | None:
    odd = r["forms"]["odd"]
    even = r["forms"]["even"]
    if odd["official_answer"] == even["official_answer"]:
        return None
    if r["choices"]:
        o_str = CIRCLE_NUMBERS[odd["official_answer"] - 1]
        e_str = CIRCLE_NUMBERS[even["official_answer"] - 1]
    else:
        o_str = str(odd["official_answer"])
        e_str = str(even["official_answer"])
    return f"홀·짝 선지 배치 상이: 홀수형({odd['form_page']}쪽) {o_str} / 짝수형({even['source_page']}쪽) {e_str}"


def _rate(rows: list[dict[str, Any]], section: str, number: int, cohort: str) -> float:
    item = next(r for r in rows if (r["section"], r["number"]) == (section, number))
    return next(v["correct_pct"] for v in item["response_rates"] if v["form"] == "odd" and v["cohort"] == cohort)


class _Typesetter:
    def __init__(self, cfg: dict[str, Any], rows: list[dict[str, Any]]) -> None:
        self.cfg = cfg
        self.rows = rows
        self.parts: list[str] = []
        self.fragments: list[str] = []
        self.markdown: list[str] = []

    def add(self, s: str) -> None:
        self.parts.append(s)

    def prose(self, s: str) -> str:
        self.fragments.append(_math_cleanup(s))
        return f"@@CSATFRAGMENT{len(self.fragments) - 1}@@"

    def paragraph(self, s: str) -> None:
        self.add(self.prose(s) + "\n")
        self.markdown.extend([s, ""])

    def labeled(self, command: str, label: str, body: str) -> None:
        self.add(f"#{command}[{self.prose(body)}]")
        self.markdown.extend([f"**{label}**", "", body, ""])

    def diagram(self, figure: dict[str, Any]) -> None:
        src = figure["asset"]
        caption = figure.get("caption") or ""
        desc = figure.get("description") or caption.replace("$", "")
        width = f', width-limit: {figure["width_mm"]}mm' if figure.get("width_mm") else ""
        self.add(f"#diagram({_quote(src)}, {_quote(desc)}, [{self.prose(caption)}]{width})")
        self.markdown.extend([f"![{desc}]({src})", caption, ""])

    def step(self, n: int, body: str, title: str = "") -> None:
        self.add(f"#solution-step({n}, title: [{self.prose(title)}])[{self.prose(body)}]")
        header = f"**{n}. {title}**" if title else f"**{n}.**"
        self.markdown.extend([header, "", body, ""])

    def summary_table(self, title: str, rows: list[list[Any]], columns: str) -> None:
        self.add(f"#label-line[{title}]")
        cells = ", ".join("[" + str(value) + "]" for row in rows for value in row)
        self.add(
            f"#block[ #set text(size: if mobile {{ 9pt }} else {{ 10pt }})\n"
            f"#table(columns: ({columns}), inset: (x: 2pt, y: 3pt), align: center + horizon, {cells}) ]"
        )
        self.markdown.extend([
            "### " + title,
            "",
            "| " + " | ".join(map(str, rows[0])) + " |",
            "|" + "---|" * len(rows[0]),
        ])
        self.markdown.extend("| " + " | ".join(map(str, row)) + " |" for row in rows[1:])
        self.markdown.append("")

    def _inject_methods(self) -> None:
        layout_cfg = self.cfg.get("print_layout", {})
        spread_arg = "(" + "".join(_quote(x) + ", " for x in layout_cfg.get("spread_methods", [])) + ")"
        sep_arg = "(" + "".join(_quote(x) + ", " for x in layout_cfg.get("separate_tail_methods", [])) + ")"
        across_arg = "(" + "".join(_quote(x) + ", " for x in layout_cfg.get("across_column_methods", [])) + ")"
        sec_names = {s["code"]: s["name"] for s in self.cfg["sections"]}

        for row in reversed(self.rows):
            key = item_short_id(row)
            methods = row.get("alternatives") or []
            if not methods:
                # 짧은 3점/4점 문항에서 마지막 풀이와 지도메모·전년비교를 묶어 유지
                if (
                    row.get("teaching_note")
                    and len(row["solution"][-1]) <= 320
                    and not row.get("deep_dive")
                    and not row.get("solution_diagram")
                ):
                    head = next(
                        i
                        for i, v in enumerate(self.parts)
                        if v.endswith(f"<q-{key}>") and v.startswith("#metadata")
                    )
                    answer = next(
                        i for i in range(head, len(self.parts)) if self.parts[i].startswith("#answer-line[")
                    )
                    if self.parts[answer + 1 : answer + 3] == ["]", "#block(breakable: false)["]:
                        del self.parts[answer + 1 : answer + 3]
                diag = row.get("solution_diagram")
                if (
                    row["points"] == 3
                    and diag
                    and diag["after_step"] == len(row["solution"]) - 1
                    and not row.get("deep_dive")
                ):
                    head = next(
                        i
                        for i, v in enumerate(self.parts)
                        if v.endswith(f"<q-{key}>") and v.startswith("#metadata")
                    )
                    plot = next(i for i in range(head, len(self.parts)) if self.parts[i].startswith("#diagram("))
                    comp_idx = next(
                        (i for i in range(plot, len(self.parts)) if self.parts[i].startswith("#comparison(")),
                        None,
                    )
                    if comp_idx is not None:
                        last = self.parts.index("]", comp_idx)
                        self.parts.insert(last + 1, "]")
                        self.parts.insert(plot, "#block(breakable: false)[")
                continue

            base = "basic-" + key
            ids = [alt.get("id") or f"alt-{key}-{i + 1}" for i, alt in enumerate(methods)]
            head = next(
                i for i, v in enumerate(self.parts) if v.endswith(f"<q-{key}>") and v.startswith("#metadata")
            )
            basic = self.parts.index("#label-line[기본 풀이]", head)
            answer = next(i for i in range(basic, len(self.parts)) if self.parts[i].startswith("#answer-line["))
            # 끝 경계 탐색: @item-tail-end-<key> 마커까지
            tail_end = self.parts.index(f"// @item-tail-end-{key}", answer)
            old = self.parts[answer + 1 : tail_end]
            if old[0] != "]" or sum(x.startswith("#alt-title[") for x in old) != len(methods):
                raise ValueError(f"{key} 기존 별해 구조가 예상과 다릅니다.")
            tail_parts = [v for v in old if v.startswith(("#teaching-note[", "#comparison(", "#note-link("))]
            tail = "#block(breakable: false)[\n" + "\n".join(tail_parts) + "\n]" if tail_parts else ""

            new_parts = ["]"]
            anchor = f'<a id="q-{key.lower()}"></a>'
            mb = self.markdown.index("**기본 풀이**", self.markdown.index(anchor))
            for index, method in enumerate(methods):
                labels = method.get("step_labels") or [""] * len(method["steps"])
                if len(labels) != len(method["steps"]):
                    raise ValueError(f"{key} 별해 소제목 개수가 단계 수와 다릅니다.")
                chunks = []
                for label, para in zip(labels, method["steps"]):
                    label_tex = self.prose(label) if label else ""
                    chunks.append("([" + label_tex + "], [" + self.prose(_spaced(para)) + "])")
                area = sec_names[row["section"]] + f" {row['number']}번"
                tail_arg = "[" + tail + "]" if (index == len(methods) - 1 and tail) else "[]"
                args = [
                    _quote(ids[index]),
                    _quote(base),
                    _quote(area),
                    str(index + 1),
                    str(len(methods)),
                    "[" + self.prose(method["title"]) + "]",
                    "(" + ",".join(chunks) + ",)",
                    tail_arg,
                    f"spread-ids: {spread_arg}",
                    f"separate-tail-ids: {sep_arg}",
                    f"across-column-ids: {across_arg}",
                ]
                new_parts.append("#method-block(" + ", ".join(args) + ")")

                title_md = "**다른 풀이 · " + method["title"] + "**"
                pos = self.markdown.index(title_md, mb)
                original = self.markdown[pos : pos + 2 + 2 * len(method["steps"])]
                if original[2::2] != method["steps"]:
                    raise ValueError(key + " 별해 마크다운 순서 불일치")
                heading = "다른 풀이" + (" " + str(index + 1) if len(methods) > 1 else "")
                md = [f'<a id="{ids[index].lower()}"></a>', "", "#### " + heading + " · " + method["title"], ""]
                for label, para in zip(labels, method["steps"]):
                    if label:
                        md.extend(["**" + label + "**", ""])
                    md.extend([_spaced(para), ""])
                md.extend([f"[↑ 기본 풀이로](#{base.lower()})", ""])
                self.markdown[pos : pos + len(original)] = md

            self.parts[answer + 1 : tail_end] = new_parts
            entries = [f"({_quote(dest)}, [{self.prose(method['title'])}])" for dest, method in zip(ids, methods)]
            self.parts[basic:basic] = ["#method-index(" + _quote(base) + ", (" + ",".join(entries) + ",))"]
            links = [
                f'[다른 풀이{(" " + str(i + 1)) if len(ids) > 1 else ""} · {methods[i]["title"]}](#{dest.lower()})'
                for i, dest in enumerate(ids)
            ]
            self.markdown[mb:mb] = [f'<a id="{base.lower()}"></a>', "", " · ".join(links), ""]

    def render_sources(self) -> tuple[str, str]:
        self._inject_methods()
        command = [
            pypandoc.get_pandoc_path(),
            "-f",
            "markdown+tex_math_dollars-smart",
            "-t",
            "typst",
            "--wrap=none",
        ]
        input_text = ("\n\n" + MARKER + "\n\n").join(self.fragments)
        result = subprocess.run(command, input=input_text.encode("utf-8"), capture_output=True, check=True)
        if result.stderr:
            raise RuntimeError("Pandoc stderr: " + result.stderr.decode("utf-8", "replace"))
        converted = [
            re.sub(r"\bsect\b", "∩", x.strip())
            for x in result.stdout.decode("utf-8").replace("\r", "").split(MARKER)
        ]
        if len(converted) != len(self.fragments):
            raise RuntimeError("Pandoc 변환 조각 수 불일치")
        source = "\n".join(p for p in self.parts if not p.startswith("// @item-tail-end-"))
        source = re.sub(r"@@CSATFRAGMENT(\d+)@@", lambda m: converted[int(m[1])], source)
        # 기존 layout.py의 cases 여백 보정 및 좁은 비교 열 줄바꿈 보정
        source = re.sub(
            r'(?m)^.*\bcases\(delim: "[{]".+$',
            lambda m: m[0].replace(r" & \(", r" & quad \("),
            source,
        )
        source = re.sub(
            r"(?m)^#comparison\(.*$",
            lambda m: m[0].replace("적분상수 계산", "#box[적분상수] 계산"),
            source,
        )
        return source + "\n", "\n".join(self.markdown) + "\n"


def compose_manuscript(
    cfg: dict[str, Any],
    data: dict[str, Any],
    prev_data: dict[str, Any] | None = None,
    item_ids: list[str] | None = None,
) -> tuple[str, str]:
    """학년도 설정과 정본 데이터로 1단 기준 Typst 원고와 Markdown을 생성한다."""
    selected_rows = resolve_items(data, item_ids)
    is_subset = item_ids is not None
    b = _Typesetter(cfg, selected_rows)

    year = cfg["exam_year"]
    short_title = cfg["short_title"]
    subtitle = cfg["subtitle"]
    doc_title = f"{cfg['exam_name']} — {subtitle}"
    running_header = cfg["running_header"]
    sec_names = {s["code"]: s["name"] for s in cfg["sections"]}

    b.add('#import "/templates/typst/판형.typ": *')
    b.add('#import "/templates/typst/별해판형.typ": method-index, method-block')
    b.add(
        f"#show: book.with(doc-title: {_quote(doc_title)}, doc-author: {_quote(cfg['author'])}, running-header: {_quote(running_header)})"
    )
    b.add('#metadata("목차") <contents>')
    b.add(f"#v(if mobile {{ 3mm }} else {{ 13mm }})\n#tag[{short_title}]\n#v(3mm)")
    b.add('#text(font: serif, size: if mobile { 30pt } else { 45pt }, weight: "bold", fill: ink)[수학 영역]\n#v(0.5mm)')
    b.add(f'#text(font: sans, size: if mobile {{ 16pt }} else {{ 23pt }}, weight: "medium", fill: accent-color)[{subtitle}]\n#v(7mm)')
    b.markdown.extend([f"# {cfg['exam_name']}", "", f"## {subtitle}", ""])

    overview = cfg.get("overview", {})
    for p in overview.get("front_paragraphs", []):
        b.paragraph(p)

    # 실제로 포함된 섹션만 목차/본문 구성
    included_sections = [
        (s["code"], s["name"])
        for s in cfg["sections"]
        if any(r["section"] == s["code"] for r in selected_rows)
    ]

    b.add("#v(3mm)\n#label-line[목차]")
    toc = [("review", "전체 총평"), ("answers", "빠른 정답표")] + [
        (f"unit-{sec}", f"{name} 총평과 해설") for sec, name in included_sections
    ]
    b.markdown.extend(["## 목차", ""])
    for anchor, title in toc:
        b.add(f"#toc-line(<{anchor}>)[{title}]")
        b.markdown.append(f"- [{title}](#{anchor.lower()})")

    b.add("#chapter-break()\n#section-title[전체 총평] <review>")
    b.markdown.extend(["", '<a id="review"></a>', "## 전체 총평", ""])
    for p in overview.get("general_paragraphs", []):
        b.paragraph(p)

    if (
        not is_subset
        and overview.get("has_comparison_table")
        and cfg.get("comparison_year") is not None
        and all(r.get("comparison") for r in selected_rows)
    ):
        cols = ["과목", "쉬워짐", "비슷함", "어려워짐"]
        lines = [cols]
        for sec, name in included_sections:
            c = Counter(r["comparison"]["direction"] for r in selected_rows if r["section"] == sec)
            lines.append([name, c["쉬워짐"], c["비슷함"], c["어려워짐"]])
        b.summary_table("전년 같은 번호와 비교한 문항 수", lines, "1.45fr, 1fr, 1fr, 1fr")

    for p in overview.get("comparison_notes", []):
        b.paragraph(p)

    if data.get("rate_sources"):
        at = next(iter(data["rate_sources"].values()))["observed_at"]
        time_str = f"{at[:4]}년 {int(at[5:7])}월 {int(at[8:10])}일 {int(at[11:13])}시 {int(at[14:16])}분(한국시간)"
        if not is_subset:
            b.paragraph(
                "정답률은 메가스터디 풀서비스에서 홀수형으로 채점한 수험생을 기준으로 한다. "
                f"정답률 집계는 {time_str} 기준이며, 문제와 정답은 한국교육과정평가원 공식 자료를 따랐다."
            )

    b.add("#chapter-break()\n#section-title[빠른 정답표] <answers>")
    b.markdown.extend(['<a id="answers"></a>', "## 빠른 정답표", ""])
    odd_even_diffs = [
        f"{sec_names[r['section']]} {r['number']}번"
        for r in selected_rows
        if r["forms"]["odd"]["official_answer"] != r["forms"]["even"]["official_answer"]
    ]
    if odd_even_diffs:
        diff_desc = ", ".join(odd_even_diffs)
        b.paragraph(f"문항 번호를 누르면 해설로 이동한다. {diff_desc}은 홀수형과 짝수형의 정답 번호가 달라 홀수형을 먼저 적었다.")
    else:
        b.paragraph("문항 번호를 누르면 해설로 이동한다.")

    for sec, name in included_sections:
        group = [r for r in selected_rows if r["section"] == sec]
        b.add(f"#label-line[{name}]")
        b.markdown.extend([f"### {name}", ""])
        cells = []
        for r in group:
            k = item_short_id(r)
            ans = _answers_grid(r)
            cells.append(f'[#answer-cell(<q-{k}>, {r["number"]})[{ans}]]')
            b.markdown.append(f'[{r["number"]}번 {ans}](#q-{k.lower()})　')
        b.add(
            "#grid(columns: if mobile { (1fr,)*4 } else { (1fr,)*8 }, "
            "inset: if mobile { 2pt } else { (x: 2pt, y: 5pt) }, "
            "stroke: 0.35pt + rule, align: center + horizon, " + ",\n".join(cells) + ")"
        )
        b.markdown.append("")

    src_doc = cfg["source_document"]
    portal_url = src_doc["official_page_url"]
    pdf_url = src_doc.get("question_pdf_url")

    for sec, name in included_sections:
        group = [r for r in selected_rows if r["section"] == sec]
        b.add(f"#unit-break()\n#block(breakable: false)[\n#section-title[{name} 총평] <unit-{sec}>")
        b.markdown.extend([f'<a id="unit-{sec.lower()}"></a>', f"## {name} 총평", ""])
        for p in overview.get("area_paragraphs", {}).get(sec, []):
            b.paragraph(p)

        rate_nums = overview.get("rate_tables", {}).get(sec)
        if not is_subset and rate_nums and prev_data is not None:
            old_rows = prev_data["items"]
            all_new_rows = data["items"]
            if sec == cfg["sections"][0]["code"]:
                title = f"홀수형 정답률 · {cfg['comparison_year']}학년도 → {year}학년도"
                lines = [["선택과목", *(f"{num}번" for num in rate_nums)]]
                for cohort_sec in [s["code"] for s in cfg["sections"][1:]]:
                    lines.append([
                        sec_names[cohort_sec],
                        *(
                            f"{_rate(old_rows, sec, n, cohort_sec):g}% → {_rate(all_new_rows, sec, n, cohort_sec):g}%"
                            for n in rate_nums
                        ),
                    ])
                cols_spec = ", ".join(["1fr"] * (1 + len(rate_nums)))
            else:
                title = "전년 같은 번호와 비교 · 홀수형"
                lines = [["문항", "풀이 난도", f"{cfg['comparison_year']} 정답률", f"{year} 정답률"]]
                for item in all_new_rows:
                    n = item["number"]
                    if item["section"] == sec and n in rate_nums and item.get("comparison"):
                        lines.append([
                            f"{n}번",
                            item["comparison"]["direction"],
                            f"{_rate(old_rows, sec, n, sec):g}%",
                            f"{_rate(all_new_rows, sec, n, sec):g}%",
                        ])
                cols_spec = "0.6fr, 1fr, 1fr, 1fr"
            b.summary_table(title, lines, cols_spec)

        b.add("#label-line[문항 바로가기]")
        b.add(" ".join(f'#link(<q-{item_short_id(r)}>)[{r["number"]}]#h(0.25em)' for r in group))
        b.add("]")

        for r in group:
            k = item_short_id(r)
            box = r["forms"]["odd"]["bbox_pt"]
            tall_crop_with_steps = bool(r.get("step_labels")) and (box[3] - box[1] > 280)
            alternatives = r.get("alternatives") or []
            full = bool(
                tall_crop_with_steps
                or r["difficulty"] == "상"
                or alternatives
                or r.get("solution_diagram")
                or len(r["solution"]) >= 4
            )
            anchor = "q-" + k
            b.add("#item-break()")
            b.add("#block(breakable: false, sticky: true)[" if full else "#block(breakable: false)[")
            b.add(f"#metadata({_quote(r['id'])}) <{anchor}>")
            b.add(f"#entry-head({_quote(name)}, {r['number']}, [{b.prose(r['title'])}], {r['points']}, {_quote(r['difficulty'])})")
            b.markdown.extend([
                f'<a id="{anchor.lower()}"></a>',
                f"### {name} {r['number']}번 · {r['title']}",
                "",
                f"{r['points']}점 · 난도 {r['difficulty']}",
                "",
            ])
            form = r["forms"]["odd"]
            oe_note = _odd_even_note(r)
            pdf_arg = _quote(pdf_url) if pdf_url else "none"
            oe_arg = _quote(oe_note) if oe_note else "none"
            b.add(
                f"#official-ref({_quote(k)}, {_quote(name)}, {r['number']}, {r['points']}, "
                f"{form['form_page']}, {pdf_arg}, {_quote(portal_url)}, odd-even-note: {oe_arg})"
            )
            if pdf_url:
                b.markdown.extend([
                    f"[공식 문제지 홀수형 {form['form_page']}쪽 보기]({pdf_url}#page={form['source_page']}) · "
                    f"[평가원 기출 자료실]({portal_url})",
                    "",
                ])
            else:
                b.markdown.extend([f"[공식 기출 자료실에서 원문 보기]({portal_url})", ""])

            b.labeled("approach", "첫 단서", r["first_idea"])
            if full:
                b.add("]")

            b.add("#label-line[기본 풀이]")
            b.markdown.extend(["**기본 풀이**", ""])
            note = r.get("teaching_note")
            comp = r.get("comparison")
            proof = r.get("deep_dive")

            last_step_open = False
            for j, step_text in enumerate(r["solution"], 1):
                if full and j == len(r["solution"]):
                    b.add("#block(breakable: false)[")
                    last_step_open = True
                if len(r["solution"]) >= 4 or r.get("step_labels"):
                    step_label = (r.get("step_labels") or [""] * len(r["solution"]))[j - 1]
                    b.step(j, step_text, step_label)
                else:
                    b.paragraph(step_text)
                diag = r.get("solution_diagram")
                if diag and diag["after_step"] == j:
                    b.diagram(diag)

            ans = _answers_grid(r)
            if r["choices"]:
                ans = ans + "　" + r["answer_value"]
                if r["forms"]["odd"]["official_answer"] != r["forms"]["even"]["official_answer"]:
                    ans = (
                        "홀수형 "
                        + CIRCLE_NUMBERS[r["forms"]["odd"]["official_answer"] - 1]
                        + " / 짝수형 "
                        + CIRCLE_NUMBERS[r["forms"]["even"]["official_answer"] - 1]
                        + "　"
                        + r["answer_value"]
                    )
            b.add(f"#answer-line[{b.prose(ans)}]")
            b.markdown.extend(["**정답** " + ans, ""])

            has_tail = bool(note or comp or proof)
            if alternatives:
                if full and last_step_open:
                    b.add("]")
                    last_step_open = False
                short_alt = bool(
                    full and len(alternatives) == 1 and not note and sum(len(s) for s in alternatives[0]["steps"]) <= 200
                )
                if short_alt:
                    b.add("#block(breakable: false)[")
                for i_alt, alt in enumerate(alternatives):
                    b.add("#alt-title[" + b.prose(alt["title"]) + "]")
                    b.markdown.extend(["**다른 풀이 · " + alt["title"] + "**", ""])
                    for j_step, p_text in enumerate(alt["steps"]):
                        if (
                            full
                            and not short_alt
                            and not note
                            and i_alt == len(alternatives) - 1
                            and j_step == len(alt["steps"]) - 1
                        ):
                            b.add("#block(breakable: false)[")
                        b.paragraph(p_text)
                if note:
                    if full:
                        b.add("#block(breakable: false)[")
                    b.labeled("teaching-note", "지도 메모", note)
                if comp:
                    _emit_comparison(b, comp, sec_names)
                if proof:
                    b.add(f"#note-link(<p-{k}>)[다음 쪽 심화 증명 →]")
                    b.markdown.extend([f"[다음 심화 증명](#p-{k.lower()})", ""])
                if full or short_alt or note:
                    b.add("]")
            else:
                if full and not last_step_open and has_tail:
                    b.add("#block(breakable: false)[")
                    last_step_open = True
                if note:
                    b.labeled("teaching-note", "지도 메모", note)
                if comp:
                    _emit_comparison(b, comp, sec_names)
                if proof:
                    b.add(f"#note-link(<p-{k}>)[다음 쪽 심화 증명 →]")
                    b.markdown.extend([f"[다음 심화 증명](#p-{k.lower()})", ""])
                if not full or last_step_open:
                    b.add("]")
                    last_step_open = False

            b.add(f"// @item-tail-end-{k}")

            if proof:
                b.add("#chapter-break()")
                b.add(f"#metadata({_quote(k)}) <p-{k}>")
                b.add(f"#proof-head({_quote(name)}, {r['number']}, {_quote(proof['title'])})")
                b.markdown.extend([f'<a id="p-{k.lower()}"></a>', f"#### 심화 증명 · {proof['title']}", ""])
                for j_sec, (label, body) in enumerate(proof["sections"], 1):
                    b.add(f"#proof-section([{b.prose(label)}])[{b.prose(body)}]")
                    b.markdown.extend([f"**{label}**", "", body, ""])
                    dd_diag = proof.get("diagram")
                    if dd_diag and dd_diag["after_section"] == j_sec:
                        b.diagram(dd_diag)
                b.add(f"#note-link(<q-{k}>)[← 문항으로 돌아가기]")
                b.markdown.extend([f"[문항으로 돌아가기](#q-{k.lower()})", ""])
                b.add("#chapter-break()")

    return b.render_sources()


def _emit_comparison(b: _Typesetter, c: dict[str, Any], sec_names: dict[str, str]) -> None:
    analog = c.get("analog_id") and c["analog_id"] != c["same_position_id"]
    more = ""
    analog_title = ""
    if analog:
        analog_title = f"전년 {sec_names[c['analog_section']]} {c['analog_number']}번과 비교 · {c['analog_direction']}"
        more = f", analog: {_quote(analog_title)}, detail: [{b.prose(c['analog_reason'])}]"
    b.add(f"#comparison({_quote(c['direction'])}, [{b.prose(c['reason'])}]{more})")
    b.markdown.extend([f"**전년 같은 번호 · {c['direction']}**　{c['reason']}", ""])
    if analog:
        b.markdown.extend([f"**{analog_title}**　{c['analog_reason']}", ""])


def _compact_boundaries(lines: list[str], keep_stem_items: set[str]) -> set[int]:
    cuts: set[int] = set()
    for start, line in enumerate(lines):
        if line.strip() != "#item-break()" or lines[start + 1].strip() != "#block(breakable: false)[":
            continue
        basic = next((i for i in range(start + 1, len(lines)) if lines[i].strip() == "#label-line[기본 풀이]"), None)
        if basic is None:
            continue
        answer = next((i for i in range(basic + 1, len(lines)) if lines[i].startswith("#answer-line[")), None)
        if answer is None:
            continue
        if not any(f"<q-{k}>" in lines[start + 2] for k in keep_stem_items):
            cuts.add(basic)
        second_step = next(
            (i for i in range(basic + 1, answer) if lines[i].startswith("#solution-step(2,")),
            None,
        )
        if second_step is None:
            second_step = next(
                (
                    i
                    for i in range(basic + 2, answer)
                    if not lines[i - 1].strip()
                    and lines[i].strip()
                    and not lines[i].startswith(("$ ", "#"))
                ),
                None,
            )
        if second_step is not None:
            cuts.add(second_step)
    return cuts


def arrange_two_column(source: str, cfg: dict[str, Any]) -> str:
    """1단 기준원고를 바이트 가역성 검증 하에 A4 2단 인쇄 원고로 래핑한다."""
    _require(INSERTED not in source and REPLACED not in source, "원고에 예약 마커가 포함되어 있습니다.")
    layout_cfg = cfg.get("print_layout", {})
    id_prefix = cfg["id_prefix"]
    keep_stem = set(layout_cfg.get("keep_stem_with_basic", []))
    spreads = tuple(layout_cfg.get("spread_methods", []))
    sentence_splits = set(layout_cfg.get("sentence_step_splits", []))
    line_keep_rules = layout_cfg.get("line_keep_rules", {})

    original = source.splitlines(keepends=True)
    result: list[str] = []
    columns_open = wide_page = False
    cuts = _compact_boundaries(original, keep_stem)

    def add(markup: str) -> None:
        result.append(markup + INSERTED + "\n")

    question: str | None = None
    for i, line in enumerate(original):
        raw = line.strip()
        if raw.startswith(f'#metadata("{id_prefix}'):
            question = raw.split(id_prefix, 1)[1].split('"', 1)[0]
        if columns_open and raw in {"#chapter-break()", "#unit-break()"}:
            add("]")
            columns_open = False
        if raw == "#item-break()" and not columns_open:
            if not wide_page:
                add("#set page(margin: col.two-margin)")
                wide_page = True
            add("#col.items[")
            columns_open = True
        if raw == "#unit-break()":
            result.append(line)
            add("#set page(margin: col.two-margin)")
            wide_page = True
            continue
        if spreads and raw.startswith(tuple(f'#method-block("{m}"' for m in spreads)):
            add("]")
            add("#pagebreak(weak: true)")
            add("#col.items[")
        if raw.startswith('#metadata("') and " <p-" in line:
            add("#set page(margin: col.proof-margin)")
            wide_page = False
        if i and original[i - 1].strip() == "#item-break()":
            if raw != "#block(breakable: false)[":
                _require(raw == "#block(breakable: false, sticky: true)[", "알 수 없는 문항 블록 헤더: " + raw)
                line = line.replace(raw, "#block(breakable: false)[" + REPLACED + raw)
        if i in cuts:
            add("]")
            add("#block(breakable: false)[")

        if question and question in line_keep_rules:
            kept = raw
            for pat in line_keep_rules[question]:
                if pat.startswith("$"):
                    kept = kept.replace(pat, "#box[" + pat + "]")
                else:
                    match = re.search(pat, kept)
                    if match:
                        kept = kept[: match.start()] + "#box[" + match[0] + "]" + kept[match.end() :]
            if kept != raw:
                line = line.replace(raw, kept + REPLACED + raw)

        if question in sentence_splits and raw.startswith("#solution-step(1, title: ["):
            title_part, body = raw.removeprefix("#solution-step(1, title: [").split("])[", 1)
            opening, end, rest = body.removesuffix("]").partition("다. ")
            _require(
                raw.endswith("]") and end and rest and opening.count("$") % 2 == 0,
                f"{question} 첫 문장 분할 규칙 불일치",
            )
            wrapped = f"#col.sentence-step(1, title: [{title_part}], [{opening}다.], [{rest}])"
            line = line.replace(raw, wrapped + REPLACED + raw)

        result.append(line)
        if raw.startswith("#show: book"):
            add('#import "/templates/typst/두단.typ" as col')
            for name in ("item-break", "diagram", "solution-step"):
                add(f"#let {name} = col.{name}")
    if columns_open:
        add("]")

    replay = "".join(
        line.split(REPLACED, 1)[-1] for line in result if not line.rstrip("\r\n").endswith(INSERTED)
    )
    _require(replay == source, "2단 인쇄 래핑이 기준 원고 내용을 변경했습니다.")
    return "".join(result)


@lru_cache(maxsize=1)
def _available_typst_fonts() -> frozenset[str]:
    proc = subprocess.run(["typst", "fonts"], capture_output=True, text=True, encoding="utf-8", check=False)
    if proc.returncode != 0:
        return frozenset()
    return frozenset(line.strip() for line in proc.stdout.splitlines() if line.strip())


def _typst_font_inputs() -> list[str]:
    installed = _available_typst_fonts()
    if not installed:
        return []
    sans_list = [f for f in ("Noto Sans KR", "Noto Sans CJK KR") if f in installed]
    serif_list = [f for f in ("Noto Serif KR", "Noto Serif CJK KR", "Noto Sans KR", "Noto Sans CJK KR") if f in installed]
    args: list[str] = []
    if sans_list:
        args.extend(["--input", f"sans_fonts={','.join(sans_list)}"])
    if serif_list:
        args.extend(["--input", f"serif_fonts={','.join(serif_list)}"])
    return args


def compile_typst(typ_path: Path, pdf_path: Path, root: Path, edition: str = "print") -> None:
    """Typst 소스를 지정된 판형(`print` 또는 `mobile`)으로 컴파일한다."""
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "typst",
            "compile",
            "--root",
            str(root),
            "--input",
            f"edition={edition}",
            *_typst_font_inputs(),
            str(typ_path),
            str(pdf_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Typst 컴파일 실패 ({edition}):\n{proc.stderr}\n{proc.stdout}")


def _typst_query(root: Path, source: Path, expr: str, edition: str = "print") -> Any:
    proc = subprocess.run(
        [
            "typst",
            "eval",
            "--root",
            str(root),
            "--input",
            f"edition={edition}",
            *_typst_font_inputs(),
            "--in",
            str(source),
            expr,
        ],
        capture_output=True,
        encoding="utf-8",
    )
    if proc.returncode or proc.stderr.strip():
        raise RuntimeError(f"Typst eval 오류:\n{proc.stderr}")
    return json.loads(proc.stdout)


def _pdf_lines(page: pymupdf.Page):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            yield "".join(span["text"] for span in line["spans"]), pymupdf.Rect(line["bbox"])


CONTINUATION = re.compile(r".+?\d+번\s*·\s*다른\s*풀이(?:\s*\d+)?\s*\(계속\)")


def _reading_text(doc: pymupdf.Document, running_header: str) -> tuple[str, list[tuple[int, int, pymupdf.Rect]]]:
    chunks: list[str] = []
    references: list[tuple[int, int, pymupdf.Rect]] = []
    for page in doc:
        for text, rect in _pdf_lines(page):
            if rect.y0 < 37 and text.strip() in (running_header, "수학 영역"):
                continue
            if rect.y0 > 790 and text.strip() in ("목차", "정답표", str(page.number + 1)):
                continue
            if CONTINUATION.fullmatch(text.strip()):
                continue
            folio = FOLIO.fullmatch(text)
            if folio:
                references.append((page.number + 1, int(folio[1]), rect))
                text = folio[2] or ""
            chunks.append(text)
    return re.sub(r"\s+", "", "".join(chunks)), references


def _at_target(link: dict[str, Any], anchor: dict[str, Any]) -> bool:
    point = link.get("to")
    return (
        link.get("page", -1) + 1 == anchor["page"]
        and point is not None
        and abs(point.x - anchor["x"]) < 0.15
        and abs(point.y + 10 - anchor["y"]) < 0.15
    )


def verify_pdf_edition(
    cfg: dict[str, Any],
    data: dict[str, Any],
    mode: str,
    pdf_path: Path,
    source_typ: Path,
    root: Path,
    single_typ: Path | None = None,
    reference_pdf: Path | None = None,
    item_ids: list[str] | None = None,
) -> dict[str, Any]:
    """생성된 인쇄/모바일 PDF의 구조·외부링크 화이트리스트·official_ref 앵커·가터·수식동치성을 검증한다."""
    mobile = mode == "mobile"
    selected_rows = resolve_items(data, item_ids)
    is_subset = item_ids is not None
    allowed_prefixes = tuple(cfg["source_document"].get("allowed_external_prefixes", []))
    id_prefix = cfg["id_prefix"]
    running_header = cfg["running_header"]

    with pymupdf.open(pdf_path) as doc:
        toc = doc.get_toc(simple=False)
        item_heads = [h for h in toc if h[0] == 2]
        _require(len(item_heads) == len(selected_rows), (mode, "책갈피 수 불일치"))
        for h, r in zip(item_heads, selected_rows):
            if "$" not in r["title"]:
                _require(h[1] == r["title"], (mode, "책갈피 불일치", h[1], r["title"]))
            else:
                plain_parts = [p for p in re.split(r"\$[^$]+\$", r["title"]) if p.strip()]
                _require(all(p.strip() in h[1] for p in plain_parts) and "$" not in h[1], (mode, "수식 책갈피", h[1]))

        proven_items = [(i, r["deep_dive"]) for i, r in enumerate(selected_rows) if r.get("deep_dive")]
        proof_positions = [i for i, h in enumerate(toc) if h[0] == 3]
        _require(
            [toc[i][1] for i in proof_positions] == [p["title"] for _, p in proven_items],
            (mode, "심화 증명 책갈피 불일치"),
        )
        proof_pages: list[int] = []
        for (i, proof), pos in zip(proven_items, proof_positions):
            head = item_heads[i]
            _require(toc[pos - 1] == head, (mode, proof["title"], "문항 하위 책갈피"))
            start = head[2] - 1
            target_page = toc[pos][2] - 1
            proof_pages.append(target_page + 1)
            following_page = toc[pos + 1][2] - 1 if pos + 1 < len(toc) else len(doc)
            _require(target_page > start and following_page == target_page + 1, (mode, proof["title"], "인접 쪽"))
            _require(
                any(lk["kind"] == 1 and lk["page"] == target_page for lk in doc[target_page - 1].get_links()),
                (mode, proof["title"], "심화 증명 진입 링크"),
            )
            _require(
                any(
                    lk["kind"] == 1 and lk["page"] == start and 0 <= head[3]["to"].y - lk["to"].y < 60
                    for lk in doc[target_page].get_links()
                ),
                (mode, proof["title"], "문항 복귀 링크"),
            )

        quick = next(h for h in toc if h[1] == "빠른 정답표")
        qpage = doc[quick[2] - 1]
        destinations = [
            (a["page"], round(a["to"].x, 2), round(a["to"].y, 2))
            for a in qpage.get_links()
            if a["kind"] == 1 and a["from"].y0 < qpage.rect.height * 0.9
        ]
        unique = list(dict.fromkeys(destinations))
        _require(len(unique) == len(item_heads), (mode, "정답표 링크 수 불일치", len(unique), len(item_heads)))
        if not mobile:
            printed_pages = re.findall(r"(?m)^\s*(\d+)쪽\s*$", qpage.get_text())
            _require(
                [int(v) for v in printed_pages] == [h[2] for h in item_heads],
                (mode, "빠른 정답표 인쇄 쪽수 불일치"),
            )
        for dest, head in zip(unique, item_heads):
            _require(dest[0] == head[2] - 1 and 0 <= head[3]["to"].y - dest[2] < 60, (mode, head[1], dest))

        text_lines: list[str] = []
        uri_links_count = 0
        for p in doc:
            w, h = p.rect.width, p.rect.height
            _require(abs(w * 25.4 / 72 - (100 if mobile else 210)) < 0.05, (mode, p.number + 1, "폭"))
            if not mobile:
                _require(abs(h * 25.4 / 72 - 297) < 0.05, (mode, p.number + 1, "높이"))
            for b in p.get_text("rawdict")["blocks"]:
                for line in b.get("lines", []):
                    for span in line["spans"]:
                        for ch in span["chars"]:
                            if not ch["c"].strip():
                                continue
                            x0, y0, x1, y1 = ch["bbox"]
                            _require(
                                ch["c"] != "\ufffd" and x0 > 0 and y0 > 0 and x1 < w and y1 < h,
                                (mode, p.number + 1, ch),
                            )
            if not mobile:
                blocks = p.get_text("blocks")
                footer = next(
                    (b for b in reversed(blocks) if "목차" in b[4] and "정답표" in b[4] and b[1] > h * 0.9),
                    None,
                )
                _require(footer is not None, (mode, p.number + 1, "꼬리말 영역 누락"))
                for b in blocks:
                    if b != footer:
                        _require(b[3] < footer[1], (mode, p.number + 1, "꼬리말 침범", b[4][:30]))

            for lk in p.get_links():
                if lk["kind"] == pymupdf.LINK_URI:
                    uri = lk.get("uri", "")
                    _require(
                        any(uri.startswith(pref) for pref in allowed_prefixes),
                        (mode, p.number + 1, "비허용 외부 URI 링크", uri),
                    )
                    uri_links_count += 1
                elif lk["kind"] == pymupdf.LINK_GOTO:
                    _require(0 <= lk["page"] < len(doc), (mode, p.number + 1, "내부 링크 범위 초과"))

            page_lines = [t.strip() for t in p.get_text().splitlines() if t.strip()]
            if not mobile and page_lines[:2] == [running_header, "수학 영역"]:
                _require(
                    len(page_lines) > 2 and not page_lines[2].startswith("전년 같은 번호"),
                    (mode, p.number + 1, "비교 블록 고립"),
                )
            text_lines.extend(page_lines)

        _require(
            sum(t == "첫 단서" or t.startswith("첫 단서 ") for t in text_lines) == len(selected_rows),
            (mode, "첫 단서 개수"),
        )
        _require(text_lines.count("기본 풀이") == len(selected_rows), (mode, "기본 풀이 개수"))
        _require(
            text_lines.count("지도 메모") == sum(bool(r.get("teaching_note")) for r in selected_rows),
            (mode, "지도 메모 개수"),
        )
        _require(("고난도 문항 " + "참고 자료") not in text_lines, (mode, "참고 자료 목차 노출"))
        _require(("연구진 " + "검토용") not in "\n".join(text_lines), (mode, "내부 검토 문구 노출"))
        _require(not any('rgb("#' in ln for ln in text_lines), (mode, "수식 조판 코드 노출"))
        reader_text = "\n".join(text_lines).lower()
        _require(not re.search(r"\$|\\[a-z]+", reader_text), (mode, "TeX 원문 노출"))
        for bad in (
            *FORBIDDEN_READER_TOKENS,
            "원문" + "발췌",
            chr(99) + ":\\" + "users\\",
            "/users" + "/",
        ):
            _require(bad not in reader_text, (mode, "금지 문구 노출", bad))

        # Typst 메타데이터 기반 official_ref 앵커 및 별해 왕복 링크 검증
        metadata = _typst_query(
            root,
            source_typ,
            "query(metadata).map(it => (value: it.value, page: it.location().page(), "
            "x: it.location().position().x / 1pt, y: it.location().position().y / 1pt))",
            edition=mode,
        )
        marks: dict[str, dict[str, Any]] = {}
        ref_marks: dict[str, dict[str, Any]] = {}
        methods_meta: dict[str, dict[str, Any]] = defaultdict(dict)
        for entry in metadata:
            val = entry["value"]
            pos = {k: entry[k] for k in ("page", "x", "y")}
            if isinstance(val, str):
                marks[val] = pos
            elif isinstance(val, dict) and "official_ref" in val:
                ref_marks[val["official_ref"]] = pos
            elif isinstance(val, dict) and "method" in val:
                methods_meta[val["method"]][val["part"]] = pos

        _require(
            {r["id"] for r in selected_rows} == {k for k in marks if k.startswith(id_prefix)},
            (mode, "문항 앵커 집합 불일치"),
        )
        _require(
            {item_short_id(r) for r in selected_rows} == set(ref_marks),
            (mode, "official_ref 앵커 집합 불일치"),
        )

        # official_ref 순서 및 동일 단 검증
        clues, solutions_pos = [], []
        for page in doc:
            for txt, rect in _pdf_lines(page):
                if txt.strip() in ("첫 단서", "기본 풀이"):
                    target_list = clues if txt.strip() == "첫 단서" else solutions_pos
                    target_list.append({"page": page.number + 1, "x": rect.x0, "y": rect.y0})
        _require(len(selected_rows) == len(clues) == len(solutions_pos), (mode, "단서/풀이 라벨 수"))

        def col_idx(pos: dict[str, Any]) -> tuple[int, int]:
            return pos["page"], 0 if mobile else int(pos["x"] > 295)

        for r, clue, sol_p in zip(selected_rows, clues, solutions_pos, strict=True):
            key = item_short_id(r)
            q_pos = marks[r["id"]]
            ref_pos = ref_marks[key]
            _require(
                col_idx(q_pos) == col_idx(ref_pos) == col_idx(clue) and q_pos["y"] < ref_pos["y"] < clue["y"],
                (mode, key, "문항 헤더·공식링크·첫단서 순서/단 분리"),
            )
            _require((col_idx(sol_p), sol_p["y"]) > (col_idx(clue), clue["y"]), (mode, key, "기본풀이 순서"))

        # 별해 왕복 링크 검증
        for r in selected_rows:
            key = item_short_id(r)
            for idx in range(len(r.get("alternatives") or [])):
                mname = f"alt-{key}-{idx + 1}"
                parts = methods_meta[mname]
                head_m, jump_m, end_m = parts["heading"], parts["jump"], parts["end"]
                base_m = marks["basic-" + key]
                _require(
                    any(_at_target(lk, head_m) for lk in doc[jump_m["page"] - 1].get_links()),
                    (mode, mname, "별해 이동 링크"),
                )
                _require(
                    any(_at_target(lk, base_m) for lk in doc[end_m["page"] - 1].get_links()),
                    (mode, mname, "기본풀이 복귀 링크"),
                )

        # 인쇄 2단 전용 검증: 가터 침범 검사 + 1단 기준본과 수식/도해/텍스트 동치성
        extra: dict[str, Any] = {"uri_links_checked": uri_links_count, "official_refs": len(ref_marks)}
        if not mobile:
            first_item_page = min(marks[r["id"]]["page"] for r in selected_rows)
            section_first_pages = {}
            for sec_cfg in cfg["sections"]:
                first_in_sec = next((r for r in selected_rows if r["section"] == sec_cfg["code"]), None)
                if first_in_sec:
                    p_info = marks[first_in_sec["id"]]
                    section_first_pages[p_info["page"]] = p_info["y"]
            body_top = min(16 * MM, *(marks[r["id"]]["y"] for r in selected_rows))
            proof_set = set(proof_pages)
            unit_pages = {h[2] for h in toc if h[0] == 1}
            allowed_half_pages = {len(doc)} | {p - 1 for p in proof_set | unit_pages if p > 1}

            for p in doc:
                n = p.number + 1
                raster = p.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csGRAY, alpha=False)
                mask = Image.frombytes("L", (raster.width, raster.height), raster.samples).point(
                    lambda val: 255 if val < 210 else 0
                )
                bounds = mask.getbbox()
                _require(
                    bounds and min(bounds[:2]) >= 2 and bounds[2] < raster.width - 2 and bounds[3] < raster.height - 2,
                    (mode, n, "페이지 가장자리 침범"),
                )
                if n < first_item_page or n in proof_set:
                    continue
                w = p.rect.width
                left_end = (w - 7 * MM) / 2
                right_start = w - left_end
                top = section_first_pages.get(n, body_top) - 1
                rule_y = next(
                    d["rect"].y0
                    for d in p.get_drawings()
                    if d["rect"].y0 > 785 and d["rect"].width > 500 and d["rect"].height < 0.3
                )
                y0, y1 = math.ceil(2 * top), math.floor(2 * (rule_y - 1))
                gutter = mask.crop((math.ceil(2 * (left_end + 1)), y0, math.floor(2 * (right_start - 1)), y1))
                _require(gutter.getbbox() is None, (mode, n, "2단 가터 침범"))
                col_bottoms = []
                for col_i, (x0, x1) in enumerate(((13 * MM, left_end), (right_start, w - 13 * MM))):
                    bb = mask.crop((math.floor(2 * x0), y0, math.ceil(2 * x1), y1)).getbbox()
                    if bb is None:
                        if col_i == 1 and (n in allowed_half_pages or is_subset):
                            continue
                        raise ValueError(f"빈 단 발생: p{n} col{col_i + 1}")
                    col_bottoms.append((y0 + bb[3]) / 2)
                if col_bottoms:
                    _require(max(col_bottoms) < rule_y - 3, (mode, n, "꼬리말 구분선 침범"))

            if single_typ is not None and reference_pdf is not None:
                expr = "query(math.equation).map(it => (block: it.block, body: it.body))"
                eq_single = _typst_query(root, single_typ, expr, edition="print")
                eq_two = _typst_query(root, source_typ, expr, edition="print")
                _require(eq_single == eq_two, "1단/2단 수식 트리 불일치")
                img_expr = "query(image).map(it => (source: it.source, alt: it.alt))"
                img_single = _typst_query(root, single_typ, img_expr, edition="print")
                img_two = _typst_query(root, source_typ, img_expr, edition="print")
                _require(img_single == img_two, "1단/2단 도해 목록 불일치")
                with pymupdf.open(reference_pdf) as ref_doc:
                    t1, _ = _reading_text(ref_doc, running_header)
                    t2, _ = _reading_text(doc, running_header)
                    _require(t1 == t2, "1단/2단 PDF 읽기 텍스트 불일치")
                extra["equal_equations"] = len(eq_two)
                extra["equal_images"] = len(img_two)

        return {
            "mode": mode,
            "pages": len(doc),
            "items": len(selected_rows),
            "proof_pages": proof_pages,
            **extra,
        }


def _rmtree_with_retry(path: Path, retries: int = 5, delay: float = 0.05) -> None:
    """Windows/파일 동기화 잠금([WinError 32]) 시 짧은 재시도 후 정리를 시도하고 오류를 전파하지 않는다."""
    for attempt in range(retries):
        if not path.exists():
            return
        try:
            shutil.rmtree(path)
            return
        except OSError:
            if attempt + 1 < retries:
                time.sleep(delay * (attempt + 1))


def _rmdir_if_empty_with_retry(path: Path, retries: int = 5, delay: float = 0.05) -> None:
    """빈 디렉터리 삭제 시 일시적 파일 잠금에 대해 짧게 재시도하고 OSError를 무시한다."""
    for attempt in range(retries):
        if not path.exists():
            return
        try:
            if not any(path.iterdir()):
                path.rmdir()
            return
        except OSError:
            if attempt + 1 < retries:
                time.sleep(delay * (attempt + 1))


def build_pdfs(
    cfg: dict[str, Any],
    data: dict[str, Any],
    out_dir: Path,
    fmt: str = "all",
    prev_data: dict[str, Any] | None = None,
    item_ids: list[str] | None = None,
    root: Path | None = None,
    verify: bool = True,
    prefix: str | None = None,
) -> dict[str, Any]:
    """인쇄 2단 PDF 및 모바일 PDF를 빌드하고 QA 검증을 수행한다."""
    base = repo_root(root)
    out_dir.mkdir(parents=True, exist_ok=True)
    modes = ["print", "mobile"] if fmt == "all" else [fmt]
    year = cfg["exam_year"]
    file_prefix = prefix or (f"csat-{year}-preview" if item_ids else f"csat-{year}")

    single_source, _ = compose_manuscript(cfg, data, prev_data=prev_data, item_ids=item_ids)
    two_source = arrange_two_column(single_source, cfg)

    results: dict[str, Any] = {}
    stage_parent = base / "build"
    created_parent = not stage_parent.exists()
    stage_parent.mkdir(parents=True, exist_ok=True)
    stage: Path | None = None
    try:
        with tempfile.TemporaryDirectory(
            prefix="csat-typst-", dir=stage_parent, ignore_cleanup_errors=True
        ) as td:
            stage = Path(td)
            single_typ = stage / "해설_기준원고.typ"
            two_typ = stage / "해설_인쇄원고.typ"
            single_typ.write_text(single_source, encoding="utf-8")
            two_typ.write_text(two_source, encoding="utf-8")

            for mode in modes:
                pdf_path = out_dir / f"{file_prefix}-{mode}.pdf"
                src_typ = single_typ if mode == "mobile" else two_typ
                compile_typst(src_typ, pdf_path, base, edition=mode)

                qa_report: dict[str, Any] = {"pdf": str(pdf_path), "sha256": _sha(pdf_path)}
                if verify:
                    ref_pdf = None
                    if mode == "print":
                        ref_pdf = stage / f"{file_prefix}-single-ref.pdf"
                        compile_typst(single_typ, ref_pdf, base, edition="print")
                    qa_report["qa"] = verify_pdf_edition(
                        cfg=cfg,
                        data=data,
                        mode=mode,
                        pdf_path=pdf_path,
                        source_typ=src_typ,
                        root=base,
                        single_typ=single_typ if mode == "print" else None,
                        reference_pdf=ref_pdf,
                        item_ids=item_ids,
                    )
                results[mode] = qa_report
    finally:
        if stage is not None and stage.exists():
            _rmtree_with_retry(stage)
        if created_parent:
            _rmdir_if_empty_with_retry(stage_parent)
    return results
