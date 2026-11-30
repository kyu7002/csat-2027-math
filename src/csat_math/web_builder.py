"""정적 웹 사이트 빌더 및 KICE 온디맨드 PDF.js 뷰어 HTML 생성기."""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
from typing import Any

import sympy as sp
from sympy.parsing.latex import parse_latex

from csat_math.config import (
    CIRCLE_NUMBERS,
    FORBIDDEN_READER_TOKENS,
    item_short_id,
    list_years,
    load_standards,
    load_year_config,
    load_year_data,
    repo_root,
    resolve_items,
    validate_year_data,
)

GITHUB_REPO_URL = "https://github.com/kyu7002/csat-2027-math"
MATH_BLOCK_RE = re.compile(r"\$\$(.+?)\$\$|\$([^$\n]+?)\$", re.DOTALL)
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
TABLE_SEP_RE = re.compile(r"^\|(?:\s*:?-{2,}:?\s*\|)+\s*$")


def _detect_commit_sha(base: Path, explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=base,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        sha = proc.stdout.strip()
        if proc.returncode == 0 and re.fullmatch(r"[0-9a-fA-F]{7,40}", sha):
            return sha
    except OSError:
        pass
    return "main"


def _github_blob_url(commit_sha: str, rel_path: str) -> str:
    clean = rel_path.replace("\\", "/").lstrip("/")
    return f"{GITHUB_REPO_URL}/blob/{commit_sha}/{clean}"


def _esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def _format_answer_choice(row: dict[str, Any], form_key: str) -> str:
    val = row["forms"][form_key]["official_answer"]
    if row["choices"]:
        idx = int(val)
        return CIRCLE_NUMBERS[idx - 1]
    return str(val)


def _format_answer_summary(row: dict[str, Any]) -> str:
    odd_str = _format_answer_choice(row, "odd")
    even_str = _format_answer_choice(row, "even")
    if odd_str == even_str:
        return odd_str
    return f"홀 {odd_str} / 짝 {even_str}"


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _parse_alignments(sep_line: str) -> list[str]:
    aligns: list[str] = []
    for cell in _split_table_row(sep_line):
        if cell.startswith(":") and cell.endswith(":"):
            aligns.append("center")
        elif cell.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def _restore_math(
    escaped_html: str,
    math_tokens: list[tuple[bool, str]],
    token_prefix: str = "@@CSATMATH_",
) -> str:
    def _repl(match: re.Match[str]) -> str:
        idx = int(match.group(1))
        is_display, raw = math_tokens[idx]
        safe_math = html.escape(raw, quote=False)
        if is_display:
            return f'<div class="math-display">$${safe_math}$$</div>'
        return f"${safe_math}$"

    pattern = re.compile(re.escape(token_prefix) + r"(\d+)@@")
    return pattern.sub(_repl, escaped_html)


def _format_inline_text(
    text: str,
    math_tokens: list[tuple[bool, str]],
    token_prefix: str = "@@CSATMATH_",
) -> str:
    escaped = html.escape(text, quote=False)
    escaped = BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    escaped = escaped.replace("\n", "<br />")
    return _restore_math(escaped, math_tokens, token_prefix=token_prefix)


def render_prose_html(text: str | None) -> str:
    """마크다운(문단/굵게/파이프 표)과 LaTeX($...$, $$...$$)을 안전한 HTML로 변환한다."""
    if not text:
        return ""

    nonce = secrets.token_hex(8)
    while f"CSATMATH_{nonce}_" in text:
        nonce = secrets.token_hex(8)
    token_prefix = f"@@CSATMATH_{nonce}_"

    math_tokens: list[tuple[bool, str]] = []

    def _stash_math(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            math_tokens.append((True, match.group(1)))
        else:
            math_tokens.append((False, match.group(2)))
        return f"{token_prefix}{len(math_tokens) - 1}@@"

    protected = MATH_BLOCK_RE.sub(_stash_math, text.strip())
    blocks = re.split(r"\n\s*\n", protected)
    rendered_blocks: list[str] = []

    for block in blocks:
        block = block.strip()
        if not block:
            continue
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if (
            len(lines) >= 2
            and lines[0].startswith("|")
            and TABLE_SEP_RE.match(lines[1])
        ):
            headers = _split_table_row(lines[0])
            aligns = _parse_alignments(lines[1])
            ths = []
            for i, h_cell in enumerate(headers):
                al = aligns[i] if i < len(aligns) else "left"
                ths.append(
                    f'<th style="text-align:{al}">{_format_inline_text(h_cell, math_tokens, token_prefix=token_prefix)}</th>'
                )
            body_rows = []
            for row_line in lines[2:]:
                if not row_line.startswith("|"):
                    continue
                cells = _split_table_row(row_line)
                tds = []
                for i, c_cell in enumerate(cells):
                    al = aligns[i] if i < len(aligns) else "left"
                    tds.append(
                        f'<td style="text-align:{al}">{_format_inline_text(c_cell, math_tokens, token_prefix=token_prefix)}</td>'
                    )
                body_rows.append(f"<tr>{''.join(tds)}</tr>")
            rendered_blocks.append(
                '<div class="table-wrap"><table class="data-table">'
                f"<thead><tr>{''.join(ths)}</tr></thead>"
                f"<tbody>{''.join(body_rows)}</tbody>"
                "</table></div>"
            )
            continue

        inline_html = _format_inline_text(block, math_tokens, token_prefix=token_prefix)
        # 단독 display math 블록이 <p>로 이중 래핑되는 경우 정리
        if re.fullmatch(r'<div class="math-display">\$\$[\s\S]*\$\$</div>', inline_html):
            rendered_blocks.append(inline_html)
        else:
            rendered_blocks.append(f"<p>{inline_html}</p>")

    return "\n".join(rendered_blocks)


def _render_template(template_text: str, slots: dict[str, str]) -> str:
    out = template_text
    for key, val in slots.items():
        out = out.replace(f"<!--SLOT:{key}-->", val)
    return out


def _manifest_digest(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _parse_math_expr(value: Any, tex: bool = False) -> Any:
    s = str(value).strip().strip("$").strip()
    if any(ch in s for ch in ("ㄱ", "ㄴ", "ㄷ")):
        return "".join(s.split())
    if tex and "\\" in s:
        s = re.sub(r"\\sqrt(\d)", r"\\sqrt{\1}", s)
        return parse_latex(s, strict=True).subs({sp.Symbol("e"): sp.E, sp.Symbol("pi"): sp.pi})
    if not re.fullmatch(r"[\d\sEesqrtpi*/()+.^-]+", s):
        raise ValueError(f"지원하지 않는 수치식입니다: {s}")
    if not all(tok in {"e", "E", "sqrt", "pi"} for tok in re.findall(r"[A-Za-z]+", s)):
        raise ValueError(f"지원하지 않는 수치식입니다: {s}")
    return sp.sympify(s.replace("^", "**"), locals={"e": sp.E, "E": sp.E, "pi": sp.pi})


def _math_equal(a: Any, b: Any, b_tex: bool = False) -> bool:
    x = _parse_math_expr(a, False)
    y = _parse_math_expr(b, b_tex)
    if isinstance(x, str) or isinstance(y, str):
        return x == y
    return bool(sp.simplify(x - y) == 0)


def _load_manifest(cfg: dict[str, Any], base: Path) -> dict[str, Any] | None:
    ver_cfg = cfg.get("verification") or {}
    if not ver_cfg.get("enabled") or not ver_cfg.get("manifest"):
        return None
    manifest_path = base / ver_cfg["manifest"]
    if not manifest_path.is_file():
        raise ValueError(f"4점 검증 매니페스트 파일이 존재하지 않습니다: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("status") != "passed":
        raise ValueError(f"4점 검증 매니페스트 상태가 유효하지 않습니다: {manifest_path}")
    return manifest


def _validate_manifest_record(
    year: int,
    cfg: dict[str, Any],
    row: dict[str, Any],
    entry: dict[str, Any],
    base: Path,
) -> None:
    """4점 문항 매니페스트 레코드의 상태·무결성 해시·정본 데이터/파라미터 일치를 fail-closed 검증한다."""
    ver_cfg = cfg.get("verification") or {}
    if not ver_cfg.get("enabled") or row.get("points") != 4:
        return
    short_id = item_short_id(row)
    if not isinstance(entry, dict) or not entry:
        raise ValueError(f"{short_id}: 4점 검증 매니페스트 레코드가 누락되었습니다.")
    if entry.get("status") != "passed":
        raise ValueError(f"{short_id}: 4점 검증 상태가 'passed'가 아닙니다 ({entry.get('status')!r}).")

    recorded_sha = entry.get("integrity_sha256")
    expected_sha = _manifest_digest({k: v for k, v in entry.items() if k != "integrity_sha256"})
    if not recorded_sha or recorded_sha != expected_sha:
        raise ValueError(f"{short_id}: 매니페스트 무결성 해시(integrity_sha256)가 일치하지 않습니다.")

    if entry.get("stored_answer_value") != row.get("answer_value"):
        raise ValueError(f"{short_id}: 매니페스트 stored_answer_value가 정본 데이터와 일치하지 않습니다.")

    params_rel = f"{ver_cfg.get('params_dir', f'verification/params/{year}')}/{short_id}.json"
    params_path = base / params_rel
    if not params_path.is_file():
        raise ValueError(f"{short_id}: 정본 파라미터 파일이 존재하지 않습니다: {params_rel}")
    params = json.loads(params_path.read_text(encoding="utf-8"))

    formal_class = entry.get("formal_class")
    if formal_class != params.get("formal_class") or formal_class not in ("model_to_answer", "partial"):
        raise ValueError(
            f"{short_id}: 매니페스트 formal_class({formal_class!r})가 정본({params.get('formal_class')!r})과 일치하지 않습니다."
        )

    exact_ans = entry.get("exact_math_answer")
    if exact_ans is None:
        raise ValueError(f"{short_id}: 매니페스트 exact_math_answer가 누락되었습니다.")
    try:
        if not _math_equal(exact_ans, params["numeric_result"]):
            raise ValueError(
                f"{short_id}: 매니페스트 exact_math_answer({exact_ans!r})가 정본 numeric_result({params['numeric_result']!r})와 불일치합니다."
            )
        if not _math_equal(exact_ans, row["answer_value"], b_tex=True):
            raise ValueError(
                f"{short_id}: 매니페스트 exact_math_answer({exact_ans!r})가 정본 answer_value({row['answer_value']!r})와 불일치합니다."
            )
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"{short_id}: 매니페스트 exact_math_answer 검증 중 오류가 발생했습니다: {exc}") from exc

    choice_cmp = entry.get("official_choice_comparison")
    if not isinstance(choice_cmp, dict):
        raise ValueError(f"{short_id}: 매니페스트 official_choice_comparison이 누락되었습니다.")
    for form in ("odd", "even"):
        f_entry = choice_cmp.get(form)
        expected_official = row["forms"][form]["official_answer"]
        if (
            not isinstance(f_entry, dict)
            or f_entry.get("status") != "passed"
            or f_entry.get("official_answer") != expected_official
            or f_entry.get("computed_choice_or_value") != [expected_official]
        ):
            raise ValueError(f"{short_id}: 매니페스트 {form}형 official_choice_comparison이 정본과 일치하지 않습니다.")

    expected_alts = params.get("alternatives", [])
    actual_alts = entry.get("alternatives_claims", [])
    if (
        not isinstance(actual_alts, list)
        or not all(isinstance(a, dict) and "id" in a for a in actual_alts)
        or [a["id"] for a in actual_alts] != [a["id"] for a in expected_alts]
    ):
        raise ValueError(f"{short_id}: 매니페스트 alternatives_claims 목록이 정본 파라미터와 일치하지 않습니다.")
    for act_a, exp_a in zip(actual_alts, expected_alts):
        if (
            act_a.get("scope") != exp_a.get("scope")
            or act_a.get("lean_theorems") != exp_a.get("lean_theorems")
            or act_a.get("status") != "passed"
        ):
            raise ValueError(f"{short_id}: 매니페스트 별해({exp_a['id']}) 검증 정보가 정본과 일치하지 않습니다.")


def _validate_manifest_for_rows(
    year: int,
    cfg: dict[str, Any],
    all_rows: list[dict[str, Any]],
    manifest: dict[str, Any] | None,
    manifest_index: dict[str, dict[str, Any]],
    base: Path,
) -> None:
    ver_cfg = cfg.get("verification") or {}
    if not ver_cfg.get("enabled"):
        return
    if manifest is None:
        raise ValueError(f"{year}학년도 4점 검증 매니페스트가 로드되지 않았습니다.")
    for r in all_rows:
        if r.get("points") == 4:
            sid = item_short_id(r)
            entry = manifest_index.get(sid) or manifest_index.get(r["id"]) or {}
            _validate_manifest_record(year, cfg, r, entry, base)


def _index_manifest_items(manifest: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not manifest:
        return {}
    raw_items = manifest.get("items") or manifest.get("results") or manifest
    indexed: dict[str, dict[str, Any]] = {}
    if isinstance(raw_items, dict):
        for k, v in raw_items.items():
            if isinstance(v, dict) and ("formal_class" in v or "status" in v or "item_id" in v or "lean_sources" in v or "sympy_sources" in v):
                short = k.split("-")[-2:] if k.count("-") >= 3 else [k]
                key = "-".join(short) if len(short) == 2 and k.startswith("CSAT-") else k
                indexed[key] = v
                indexed[k] = v
    elif isinstance(raw_items, list):
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            raw_id = str(entry.get("item_id") or entry.get("item") or "")
            if not raw_id:
                continue
            key = "-".join(raw_id.split("-")[-2:]) if raw_id.startswith("CSAT-") else raw_id
            indexed[key] = entry
            indexed[raw_id] = entry
    return indexed


def _normalize_path_list(raw: Any, default_prefix: str, default_suffix: str) -> list[str]:
    if not raw:
        return []
    paths: list[str] = []
    if isinstance(raw, str):
        raw = [raw]
    for item in raw:
        s = str(item).strip().replace("\\", "/")
        if not s:
            continue
        if "/" in s or s.endswith(default_suffix):
            paths.append(s)
        else:
            paths.append(f"{default_prefix}/{s}{default_suffix}")
    seen: set[str] = set()
    uniq: list[str] = []
    for p in paths:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


_LEAN_PREFIX_MAP = {
    "CSAT2027.Common": "Common.lean",
    "CSAT2027.RoundTwo.CommonA": "CommonA.lean",
    "CSAT2027.StageTwoGeometry": "GeometrySequence.lean",
    "CSATAudit.Geometry": "Geometry.lean",
    "CSATAudit.Probability": "Probability.lean",
    "ExamCalculus": "Calculus.lean",
    "RoundTwo.Cards": "CardCompleteness.lean",
    "RoundTwoAdvanced": "Advanced.lean",
}


def _infer_lean_sources(
    entry: dict[str, Any],
    primary_theorems: list[Any],
    supporting_lemmas: list[Any],
    alt_claims_map: dict[str, dict[str, Any]],
    base: Path,
) -> list[str]:
    explicit = _normalize_path_list(
        entry.get("lean_sources") or entry.get("lean_files") or entry.get("lean_modules"),
        "verification/lean",
        ".lean",
    )
    if explicit:
        return explicit

    lean_dir = base / "verification" / "lean"
    if not lean_dir.is_dir():
        return []

    lean_texts = {p.name: p.read_text(encoding="utf-8") for p in sorted(lean_dir.glob("*.lean"))}
    candidate_names: list[str] = []
    for t in [*primary_theorems, *supporting_lemmas]:
        if isinstance(t, dict):
            if t.get("module"):
                candidate_names.append(str(t["module"]))
            if t.get("name"):
                candidate_names.append(str(t["name"]))
        else:
            candidate_names.append(str(t))
    for ac in alt_claims_map.values():
        for lt in ac.get("lean_theorems") or []:
            candidate_names.append(str(lt))

    found_files: list[str] = []
    for raw_name in candidate_names:
        matched_file: str | None = None
        for prefix, fname in _LEAN_PREFIX_MAP.items():
            if raw_name.startswith(prefix) and fname in lean_texts:
                matched_file = fname
                break
        if matched_file is None:
            short_thm = raw_name.rsplit(".", 1)[-1]
            if short_thm:
                pat = re.compile(rf"\b(?:theorem|lemma|def)\s+{re.escape(short_thm)}\b")
                for fname, txt in lean_texts.items():
                    if pat.search(txt):
                        matched_file = fname
                        break
        if matched_file is not None:
            rel = f"verification/lean/{matched_file}"
            if rel not in found_files:
                found_files.append(rel)
    return found_files


def _extract_item_verification(
    year: int,
    cfg: dict[str, Any],
    row: dict[str, Any],
    manifest: dict[str, Any] | None,
    manifest_index: dict[str, dict[str, Any]],
    base: Path,
) -> dict[str, Any] | None:
    ver_cfg = cfg.get("verification") or {}
    if not ver_cfg.get("enabled") or row.get("points") != 4:
        return None

    short_id = item_short_id(row)
    entry = manifest_index.get(short_id) or manifest_index.get(row["id"]) or {}
    _validate_manifest_record(year, cfg, row, entry, base)

    formal_class = str(entry.get("formal_class") or "pending")
    scope_label = {
        "model_to_answer": "모형 → 답",
        "partial": "부분 정리",
    }.get(formal_class, "검증 대기")

    status = str(entry.get("status") or ("passed" if entry else "pending"))
    cli_cmd = str(entry.get("cli_verify_cmd") or f"uv run csat-math verify --year {year} --item {short_id}")

    primary_theorems = entry.get("primary_theorems") or entry.get("theorems") or entry.get("formal") or []
    supporting_lemmas = entry.get("supporting_lemmas") or []

    alt_claims_raw = entry.get("alternatives_claims") or entry.get("alternatives") or {}
    alt_claims_map: dict[str, dict[str, Any]] = {}
    if isinstance(alt_claims_raw, list):
        for ac in alt_claims_raw:
            if isinstance(ac, dict):
                aid = str(ac.get("alt_id") or ac.get("id") or "")
                if aid:
                    alt_claims_map[aid] = ac
    elif isinstance(alt_claims_raw, dict):
        for aid, ac in alt_claims_raw.items():
            if isinstance(ac, dict):
                alt_claims_map[str(aid)] = ac

    lean_sources = _infer_lean_sources(entry, primary_theorems, supporting_lemmas, alt_claims_map, base)

    raw_sympy = entry.get("sympy_sources") or entry.get("sympy_files") or entry.get("sympy_modules")
    if not raw_sympy and entry.get("sympy_module"):
        raw_sympy = [entry["sympy_module"]]
    sympy_sources = _normalize_path_list(raw_sympy, "verification/sympy", ".py")
    if entry.get("fraction_checks") and (base / "verification" / "sympy" / "fraction_checks.py").is_file():
        if "verification/sympy/fraction_checks.py" not in sympy_sources:
            sympy_sources.append("verification/sympy/fraction_checks.py")

    params_rel = f"{ver_cfg.get('params_dir', f'verification/params/{year}')}/{short_id}.json"
    params_sources = [params_rel] if (base / params_rel).is_file() else []

    raw_assumptions = entry.get("assumptions") or entry.get("model_limits") or []
    if isinstance(raw_assumptions, str):
        assumptions = [raw_assumptions]
    else:
        assumptions = [str(x) for x in raw_assumptions if str(x).strip()]

    raw_gaps = entry.get("formal_gap")
    if raw_gaps:
        if isinstance(raw_gaps, str):
            assumptions.append(f"형식화 범위 밖(formal_gap): {raw_gaps}")
        elif isinstance(raw_gaps, list):
            for g in raw_gaps:
                assumptions.append(f"형식화 범위 밖(formal_gap): {g}")

    return {
        "short_id": short_id,
        "manifest_loaded": manifest is not None and bool(entry),
        "manifest_path": ver_cfg.get("manifest") or f"verification/results/manifest_{year}.json",
        "formal_class": formal_class,
        "scope_label": scope_label,
        "status": status,
        "scope_summary": str(entry.get("scope_summary") or entry.get("scope") or ""),
        "formal_new": str(entry.get("formal_new") or ""),
        "assumptions": assumptions,
        "primary_theorems": primary_theorems,
        "supporting_lemmas": supporting_lemmas,
        "lean_sources": lean_sources,
        "sympy_sources": sympy_sources,
        "params_sources": params_sources,
        "sympy_checks": entry.get("sympy_checks") or [],
        "fraction_checks": entry.get("fraction_checks"),
        "exact_math_answer": entry.get("exact_math_answer") or entry.get("math_answer") or row.get("answer_value"),
        "official_choice": entry.get("official_choice")
        or entry.get("official_choice_comparison")
        or {
            "odd": _format_answer_choice(row, "odd"),
            "even": _format_answer_choice(row, "even"),
        },
        "cli_verify_cmd": cli_cmd,
        "alternatives_claims": alt_claims_map,
    }


def _render_diagram_html(diag: dict[str, Any] | None, base_path: str) -> str:
    if not diag:
        return ""
    asset = str(diag["asset"]).lstrip("/")
    caption = diag.get("caption") or ""
    desc = diag.get("description") or caption.replace("$", "")
    return (
        '<figure class="diagram-figure">'
        f'<img src="{_esc(base_path)}/{_esc(asset)}" alt="{_esc(desc)}" loading="lazy" />'
        + (f"<figcaption>{render_prose_html(caption)}</figcaption>" if caption else "")
        + "</figure>"
    )


def _render_viewer_card(cfg: dict[str, Any], row: dict[str, Any]) -> str:
    viewer = row.get("official_viewer") or {}
    src_doc = cfg["source_document"]
    mode = viewer.get("mode") or src_doc.get("pdf_viewer_mode", "external_link_only")
    official_page_url = viewer.get("official_page_url") or src_doc["official_page_url"]
    pdf_url = viewer.get("pdf_url") or src_doc.get("question_pdf_url")

    odd_meta = (viewer.get("forms") or {}).get("odd") or {
        "page": row["forms"]["odd"]["source_page"],
        "form_page": row["forms"]["odd"]["form_page"],
        "bbox_pt": row["forms"]["odd"]["bbox_pt"],
    }
    even_meta = (viewer.get("forms") or {}).get("even") or {
        "page": row["forms"]["even"]["source_page"],
        "form_page": row["forms"]["even"]["form_page"],
        "bbox_pt": row["forms"]["even"]["bbox_pt"],
    }

    choices_html = ""
    if row["choices"]:
        li_items = []
        for idx, choice in enumerate(row["choices"], start=1):
            li_items.append(
                f'<li class="choice-item"><span>{CIRCLE_NUMBERS[idx - 1]}</span>'
                f'<span>{render_prose_html(choice)}</span></li>'
            )
        choices_html = f'<ul class="choices-list" aria-label="선지">{"".join(li_items)}</ul>'

    odd_even_diff = row["forms"]["odd"]["official_answer"] != row["forms"]["even"]["official_answer"]
    odd_even_banner = ""
    if odd_even_diff:
        odd_even_banner = (
            '<div class="badge badge-warm" style="margin-bottom:0.65rem;">'
            f'홀·짝 선지 배치 상이 (홀 {_esc(_format_answer_choice(row, "odd"))} / '
            f'짝 {_esc(_format_answer_choice(row, "even"))})'
            "</div>"
        )

    if mode == "kice_pdfjs_cors" and pdf_url:
        viewer_payload = {
            "mode": mode,
            "pdf_url": pdf_url,
            "official_page_url": official_page_url,
            "forms": {
                "odd": odd_meta,
                "even": even_meta,
            },
        }
        json_payload = json.dumps(viewer_payload, ensure_ascii=False).replace("</", "<\\/")
        return (
            '<section class="pdf-viewer-card" aria-label="평가원 원문 문제 보기">'
            '<script type="application/json" class="viewer-config">'
            f"{json_payload}"
            "</script>"
            '<div class="viewer-header">'
            '<h2 class="viewer-title">원문 문제 보기 (평가원 공식 PDF)</h2>'
            f'<span class="badge">홀수형 {odd_meta["form_page"]}쪽 · 짝수형 {even_meta["form_page"]}쪽</span>'
            "</div>"
            f"{odd_even_banner}"
            '<div class="viewer-controls">'
            '<button type="button" class="btn btn-primary btn-view-problem" aria-expanded="false">문제 보기</button>'
            f'<button type="button" class="btn btn-tab active" data-form-btn="odd" aria-pressed="true">홀수형 ({odd_meta["form_page"]}쪽)</button>'
            f'<button type="button" class="btn btn-tab" data-form-btn="even" aria-pressed="false">짝수형 ({even_meta["form_page"]}쪽)</button>'
            "</div>"
            '<div class="viewer-canvas-wrap">'
            '<div class="viewer-status">상단 <strong>문제 보기</strong> 버튼을 누르면 평가원 공식 CDN에서 해당 문항 영역만 화면에 표시합니다. (초기 로드 시 PDF를 내려받지 않습니다.)</div>'
            '<canvas class="viewer-canvas" hidden></canvas>'
            "</div>"
            f"{choices_html}"
            '<div class="viewer-links">'
            f'<a class="viewer-direct-page-link" href="{_esc(pdf_url)}#page={odd_meta["page"]}" target="_blank" rel="noopener noreferrer">'
            f'원본 PDF 홀수형 {odd_meta["page"]}쪽 열기 ↗</a>'
            f'<a href="{_esc(official_page_url)}" target="_blank" rel="noopener noreferrer">평가원 공식 기출 자료실 ↗</a>'
            "</div>"
            "</section>"
        )

    # external_link_only (예: 2026학년도)
    return (
        '<section class="pdf-viewer-card" aria-label="공식 기출 문제 안내">'
        '<div class="viewer-header">'
        '<h2 class="viewer-title">원문 문제 안내 (공식 기출 자료)</h2>'
        f'<span class="badge">홀수형 {odd_meta["form_page"]}쪽 · 짝수형 {even_meta["form_page"]}쪽</span>'
        "</div>"
        f"{odd_even_banner}"
        '<p class="prose-body" style="font-size:0.92rem;color:var(--quiet);margin-top:0;">'
        "이 학년도는 원문 PDF 직접 임베드 대신 공식 기출 자료실 링크를 제공합니다. 아래 링크에서 해당 쪽의 원문 문제를 확인하세요."
        "</p>"
        f"{choices_html}"
        '<div class="viewer-links">'
        f'<a class="btn btn-primary" href="{_esc(official_page_url)}" target="_blank" rel="noopener noreferrer">공식 기출 자료실에서 원문 보기 ↗</a>'
        "</div>"
        "</section>"
    )


def _format_theorem_entry(entry: Any) -> str:
    if isinstance(entry, dict):
        name = entry.get("name") or ""
        mod = entry.get("module") or ""
        native = entry.get("native")
        native_tag = " [native_decide]" if native else ""
        stmt = entry.get("statement") or ""
        prefix = f"[{mod}] " if mod else ""
        return f"<li><code>{_esc(prefix + name + native_tag)}</code>" + (
            f"<div style='font-size:0.82rem;color:var(--quiet);margin-top:0.2rem;'><code>{_esc(stmt)}</code></div>"
            if stmt
            else ""
        ) + "</li>"
    return f"<li><code>{_esc(entry)}</code></li>"


def _render_verification_panel(
    year: int,
    row: dict[str, Any],
    ver: dict[str, Any] | None,
    base: Path,
    commit_sha: str,
) -> str:
    if not ver:
        return ""

    short_id = ver["short_id"]
    badge_cls = f"badge-scope-{ver['formal_class']}" if ver["formal_class"] in ("model_to_answer", "partial") else "badge"
    status_cls = "badge-status-passed" if ver["status"] == "passed" else "badge-status-pending"

    # 선택 번호 vs 수학적 답 분리 비교
    odd_choice = _format_answer_choice(row, "odd")
    even_choice = _format_answer_choice(row, "even")
    math_ans = str(ver["exact_math_answer"])
    choice_table = (
        '<div class="table-wrap"><table class="data-table">'
        "<thead><tr><th>구분</th><th>값</th><th>비고</th></tr></thead>"
        "<tbody>"
        f"<tr><td>수학적 계산 답</td><td>{render_prose_html(math_ans)}</td><td>SymPy/해설 정본 값</td></tr>"
        f"<tr><td>정본 데이터 값</td><td>{render_prose_html(row.get('answer_value', ''))}</td><td><code>answer_value</code></td></tr>"
        f"<tr><td>홀수형 공식 정답</td><td><strong>{_esc(odd_choice)}</strong></td><td>{row['forms']['odd']['form_page']}쪽</td></tr>"
        f"<tr><td>짝수형 공식 정답</td><td><strong>{_esc(even_choice)}</strong></td><td>{row['forms']['even']['form_page']}쪽</td></tr>"
        "</tbody></table></div>"
    )

    # 범위 & 가정
    scope_html = ""
    if ver["scope_summary"]:
        scope_html += f'<div class="prose-body" style="margin-top:0.5rem;"><strong>검증 범위 설명:</strong> {render_prose_html(ver["scope_summary"])}</div>'
    if ver.get("formal_new"):
        scope_html += f'<div class="prose-body" style="margin-top:0.4rem;"><strong>최신 형식화 범위:</strong> {render_prose_html(ver["formal_new"])}</div>'
    if short_id == "COM-09":
        scope_html += (
            '<div class="prose-body" style="margin-top:0.4rem;">'
            "<strong>모듈별 범위 구분:</strong> <code>Common.lean</code>은 다항식 인수분해·구간 부호·끝값 합으로의 대수적 환원 정리를, "
            "<code>CommonA.lean</code>(<code>q09_distance_integral</code>)은 정적분과 부정적분 연결까지 증명합니다."
            "</div>"
        )
    if ver["assumptions"]:
        li_a = "".join(f"<li>{render_prose_html(a)}</li>" for a in ver["assumptions"])
        scope_html += f'<div style="margin-top:0.5rem;"><strong>가정 및 형식화 범위 밖(formal_gap):</strong><ul>{li_a}</ul></div>'

    # SymPy 검산 체크
    sympy_checks_html = ""
    if ver.get("sympy_checks"):
        sc_rows = []
        for sc in ver["sympy_checks"]:
            if isinstance(sc, dict):
                ok_txt = "통과" if sc.get("ok") else "미통과"
                sc_rows.append(
                    f"<tr><td>{_esc(sc.get('name', ''))}</td><td><strong>{_esc(ok_txt)}</strong></td>"
                    f"<td>{render_prose_html(str(sc.get('detail', '')))}</td></tr>"
                )
        if sc_rows:
            sympy_checks_html = (
                '<div style="margin-top:0.75rem;"><strong>SymPy 기호 검산 항목</strong>'
                '<div class="table-wrap"><table class="data-table">'
                "<thead><tr><th>검산 항목</th><th>상태</th><th>내용</th></tr></thead>"
                f"<tbody>{''.join(sc_rows)}</tbody></table></div></div>"
            )

    # 정리 목록
    theorems_html = ""
    if ver["primary_theorems"]:
        li_t = "".join(_format_theorem_entry(t) for t in ver["primary_theorems"])
        theorems_html += f'<div style="margin-top:0.75rem;"><strong>주요 Lean 정리:</strong><ul>{li_t}</ul></div>'
    if ver["supporting_lemmas"]:
        li_l = "".join(_format_theorem_entry(t) for t in ver["supporting_lemmas"])
        theorems_html += f'<details class="meta-details" style="margin-top:0.5rem;"><summary>보조 레마 ({len(ver["supporting_lemmas"])}개)</summary><div class="meta-body"><ul>{li_l}</ul></div></details>'

    # 별해별 주장/범위 연결 표
    alts_claims_html = ""
    if ver["alternatives_claims"]:
        rows_html = []
        for aid, ac in ver["alternatives_claims"].items():
            claim = ac.get("claim") or ""
            raw_ascope = ac.get("scope") or ""
            ascope = {"model_to_answer": "모형 → 답", "partial": "부분 정리"}.get(raw_ascope, raw_ascope)
            raw_scheck = ac.get("sympy_check")
            if isinstance(raw_scheck, dict):
                scheck = ", ".join(f"{k}={v}" for k, v in raw_scheck.items())
            else:
                scheck = str(raw_scheck or "")
            lthms = ", ".join(ac.get("lean_theorems") or [])
            rows_html.append(
                f"<tr><td><code>{_esc(aid)}</code></td><td>{render_prose_html(claim)}</td>"
                f"<td>{_esc(ascope)}</td><td><code>{_esc(scheck)}</code></td><td><code>{_esc(lthms)}</code></td></tr>"
            )
        alts_claims_html = (
            '<div style="margin-top:0.75rem;"><strong>별해별 주장·검증 범위 연결</strong>'
            '<div class="table-wrap"><table class="data-table">'
            "<thead><tr><th>별해 ID</th><th>수학적 주장</th><th>범위</th><th>SymPy 검산</th><th>연결 Lean 정리</th></tr></thead>"
            f"<tbody>{''.join(rows_html)}</tbody></table></div></div>"
        )

    # 분수 테스트 요약
    frac_html = ""
    if ver.get("fraction_checks"):
        fc = ver["fraction_checks"]
        if isinstance(fc, dict) and isinstance(fc.get("cases"), list):
            case_rows = []
            for c in fc["cases"]:
                cname = c.get("case") or ""
                snippet = c.get("input_snippet") or ""
                direct = c.get("direct") or {}
                d_status = direct.get("status") or ""
                d_ans = direct.get("answer") or direct.get("reason") or ""
                match = c.get("match") or ""
                case_rows.append(
                    f"<tr><td><code>{_esc(cname)}</code></td><td>{render_prose_html(snippet)}</td>"
                    f"<td>{_esc(d_status)}</td><td><code>{_esc(d_ans)}</code></td><td>{_esc(match)}</td></tr>"
                )
            frac_html = (
                f'<details class="meta-details" style="margin-top:0.75rem;">'
                f'<summary><span>독립 분수 입력 회귀 테스트 ({fc.get("case_count", len(fc["cases"]))}건)</span>'
                f'<span class="badge badge-status-passed">{_esc(fc.get("status", "passed"))}</span></summary>'
                '<div class="meta-body"><div class="table-wrap"><table class="data-table">'
                "<thead><tr><th>케이스</th><th>입력 조건</th><th>직접 판정</th><th>결과/거부 사유</th><th>일치</th></tr></thead>"
                f"<tbody>{''.join(case_rows)}</tbody></table></div></div></details>"
            )
        else:
            frac_html = (
                '<div class="first-idea-box" style="margin-top:0.75rem;">'
                '<span class="box-label">독립 분수 입력 회귀 테스트</span>'
                f'<div class="prose-body">{_esc(json.dumps(fc, ensure_ascii=False) if isinstance(fc, (dict, list)) else str(fc))}</div>'
                "</div>"
            )

    # 소스 코드 탭 (Lean + SymPy + 파라미터)
    code_entries: list[tuple[str, str, str, str]] = []  # (tab_id, label, rel_path, source_text)
    for idx, rel in enumerate(ver["lean_sources"]):
        fpath = base / rel
        if fpath.is_file():
            code_entries.append((f"lean-{idx}", f"Lean: {Path(rel).name}", rel, fpath.read_text(encoding="utf-8")))
    for idx, rel in enumerate(ver["sympy_sources"]):
        fpath = base / rel
        if fpath.is_file():
            code_entries.append((f"sympy-{idx}", f"SymPy: {Path(rel).name}", rel, fpath.read_text(encoding="utf-8")))
    for idx, rel in enumerate(ver["params_sources"]):
        fpath = base / rel
        if fpath.is_file():
            code_entries.append((f"params-{idx}", f"Params: {Path(rel).name}", rel, fpath.read_text(encoding="utf-8")))

    code_tabs_html = ""
    if code_entries:
        tab_btns = []
        tab_panels = []
        for i, (tid, label, rel_path, src_text) in enumerate(code_entries):
            active_cls = " active" if i == 0 else ""
            aria_sel = "true" if i == 0 else "false"
            code_dom_id = f"plain-code-{short_id}-{tid}"
            blob_url = _github_blob_url(commit_sha, rel_path)
            tab_btns.append(
                f'<button type="button" class="btn btn-tab{active_cls}" data-code-tab="{_esc(tid)}" aria-selected="{aria_sel}">'
                f"{_esc(label)}</button>"
            )
            tab_panels.append(
                f'<div class="code-panel{active_cls}" data-code-panel="{_esc(tid)}">'
                '<div class="code-panel-header">'
                f'<span><code>{_esc(rel_path)}</code></span>'
                '<div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;">'
                f'<a href="{_esc(blob_url)}" target="_blank" rel="noopener noreferrer" class="commit-source-link">해당 커밋 소스 바로 가기 ↗</a>'
                f'<button type="button" class="btn-copy-sm" data-copy-code="{_esc(code_dom_id)}">평문 코드 복사</button>'
                "</div>"
                "</div>"
                f'<pre class="code-block"><code id="{_esc(code_dom_id)}">{html.escape(src_text)}</code></pre>'
                "</div>"
            )
        code_tabs_html = (
            f'<div data-tab-group="verify-{_esc(short_id)}">'
            f'<div class="code-tabs" role="tablist">{"".join(tab_btns)}</div>'
            f'{"".join(tab_panels)}'
            "</div>"
        )
    else:
        manifest_blob = _github_blob_url(commit_sha, ver["manifest_path"])
        code_tabs_html = (
            '<p class="prose-body" style="color:var(--quiet);font-size:0.9rem;">'
            "현재 출력에 연결된 Lean/SymPy 소스 파일이 아직 생성되지 않았습니다. "
            f'<a href="{_esc(manifest_blob)}" target="_blank" rel="noopener noreferrer" class="commit-source-link">저장소 검증 디렉터리 바로 가기 ↗</a>'
            "</p>"
        )

    manifest_url = _github_blob_url(commit_sha, ver["manifest_path"])

    return (
        '<details class="verification-details" data-testid="verification-panel">'
        "<summary>"
        "<span>4점 수학적 검증 근거 · Lean 4 &amp; SymPy</span>"
        '<span class="verify-summary-bar">'
        f'<span class="badge {badge_cls}">{_esc(ver["scope_label"])}</span>'
        f'<span class="badge {status_cls}">{_esc(ver["status"])}</span>'
        "</span>"
        "</summary>"
        '<div class="verification-body">'
        '<div class="cmd-box">'
        f'<code class="cmd-code">{_esc(ver["cli_verify_cmd"])}</code>'
        '<div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;">'
        f'<button type="button" class="btn btn-tab" data-copy-command="{_esc(ver["cli_verify_cmd"])}">실행 명령 복사</button>'
        f'<a href="{_esc(manifest_url)}" target="_blank" rel="noopener noreferrer" class="btn commit-source-link">커밋 매니페스트 ↗</a>'
        "</div>"
        "</div>"
        f"{scope_html}"
        f"{choice_table}"
        f"{sympy_checks_html}"
        f"{theorems_html}"
        f"{alts_claims_html}"
        f"{frac_html}"
        f"{code_tabs_html}"
        "</div>"
        "</details>"
    )


def _render_item_page(
    year: int,
    cfg: dict[str, Any],
    row: dict[str, Any],
    prev_row: dict[str, Any] | None,
    next_row: dict[str, Any] | None,
    ver: dict[str, Any] | None,
    available_years: list[int],
    base: Path,
    commit_sha: str,
    item_template: str,
) -> str:
    short_id = item_short_id(row)
    sec_name = next((s["name"] for s in cfg["sections"] if s["code"] == row["section"]), row["section"])
    base_path = "../.."

    nav_links = [
        f'<a class="nav-pill" href="{base_path}/index.html">전체 홈</a>',
        f'<a class="nav-pill" href="../index.html">{year} 목차</a>',
        f'<a class="nav-pill" href="../index.html#quick-answers">빠른 정답표</a>',
    ]
    for yr in available_years:
        cls = " active" if yr == year else ""
        nav_links.append(f'<a class="nav-pill{cls}" href="{base_path}/{yr}/index.html">{yr}학년도</a>')

    prev_link = (
        f'<a class="btn" href="../{item_short_id(prev_row)}/index.html">← {item_short_id(prev_row)}</a>'
        if prev_row
        else '<span></span>'
    )
    next_link = (
        f'<a class="btn" href="../{item_short_id(next_row)}/index.html">{item_short_id(next_row)} →</a>'
        if next_row
        else '<span></span>'
    )

    standards_badges = "".join(
        f'<span class="badge">{_esc(code)}</span>' for code in row.get("standards") or []
    )
    scope_badge = ""
    if ver:
        bcls = f"badge-scope-{ver['formal_class']}" if ver["formal_class"] in ("model_to_answer", "partial") else "badge"
        scope_badge = f'<span class="badge {bcls}">검증 범위: {_esc(ver["scope_label"])}</span>'

    # 기본 풀이 단계 + 도해
    step_labels = row.get("step_labels") or []
    sol_diag = row.get("solution_diagram")
    steps_html: list[str] = []
    for idx, step_body in enumerate(row["solution"], start=1):
        label = step_labels[idx - 1] if idx - 1 < len(step_labels) else ""
        title_html = f'<span class="step-title">{_esc(label)}</span>' if label else ""
        steps_html.append(
            '<div class="solution-step">'
            '<div class="step-header">'
            f'<span class="step-num">{idx}.</span>'
            f"{title_html}"
            "</div>"
            f'<div class="step-body">{render_prose_html(step_body)}</div>'
            "</div>"
        )
        if sol_diag and sol_diag.get("after_step") == idx:
            steps_html.append(_render_diagram_html(sol_diag, base_path))

    # 펼칠 수 있는 별해 (<details>)
    alts_html: list[str] = []
    for alt_idx, alt in enumerate(row.get("alternatives") or [], start=1):
        alt_id = alt.get("id") or f"alt-{short_id}-{alt_idx}"
        alt_labels = alt.get("step_labels") or []
        alt_steps: list[str] = []
        for s_idx, s_body in enumerate(alt.get("steps") or [], start=1):
            s_label = alt_labels[s_idx - 1] if s_idx - 1 < len(alt_labels) else ""
            s_title = f'<span class="step-title">{_esc(s_label)}</span>' if s_label else ""
            alt_steps.append(
                '<div class="solution-step">'
                '<div class="step-header">'
                f'<span class="step-num">{s_idx}.</span>'
                f"{s_title}"
                "</div>"
                f'<div class="step-body">{render_prose_html(s_body)}</div>'
                "</div>"
            )
        claim_badge = ""
        claim_box = ""
        if ver and alt_id in ver["alternatives_claims"]:
            ac = ver["alternatives_claims"][alt_id]
            claim_badge = f'<span class="badge badge-accent">{_esc(ac.get("scope") or "검증 연결")}</span>'
            if ac.get("claim"):
                claim_box = (
                    '<div class="first-idea-box" style="margin-top:0.75rem;">'
                    f'<span class="box-label">검증 연결 ({_esc(alt_id)})</span>'
                    f'<div class="prose-body">{render_prose_html(ac["claim"])}</div>'
                    "</div>"
                )
        alts_html.append(
            f'<details class="alt-details" id="{_esc(alt_id)}">'
            "<summary>"
            f'<span>다른 풀이 · {_esc(alt["title"])}</span>'
            f'<span class="badge-row"><span class="badge">{_esc(alt_id)}</span>{claim_badge}</span>'
            "</summary>"
            f'<div class="alt-body">{claim_box}{"".join(alt_steps)}</div>'
            "</details>"
        )

    # 심화 증명 (해당 문제 바로 뒤 배치)
    deep_dive_html = ""
    proof = row.get("deep_dive")
    if proof:
        p_diag = proof.get("diagram")
        sec_blocks: list[str] = []
        for sec_idx, (sec_t, sec_b) in enumerate(proof.get("sections") or [], start=1):
            sec_blocks.append(
                '<div class="deep-dive-section">'
                f"<h4>{_esc(sec_t)}</h4>"
                f'<div class="prose-body">{render_prose_html(sec_b)}</div>'
                "</div>"
            )
            if p_diag and p_diag.get("after_section") == sec_idx:
                sec_blocks.append(_render_diagram_html(p_diag, base_path))
        deep_dive_html = (
            '<section class="card deep-dive-card" aria-label="심화 증명">'
            '<span class="box-label">심화 증명</span>'
            f'<h3 style="margin:0.15rem 0 0.5rem;">{_esc(proof["title"])}</h3>'
            f'{"".join(sec_blocks)}'
            "</section>"
        )

    # 지도 메모 & 전년 비교
    teaching_html = ""
    if row.get("teaching_note"):
        teaching_html = (
            '<div class="teaching-note-box">'
            '<span class="box-label box-label-warm">지도 메모</span>'
            f'<div class="prose-body">{render_prose_html(row["teaching_note"])}</div>'
            "</div>"
        )

    comparison_html = ""
    comp = row.get("comparison")
    if comp:
        analog_txt = ""
        if comp.get("analog_id"):
            analog_txt = (
                f'<div style="margin-top:0.35rem;"><strong>유사 개념 문항 ({_esc(comp["analog_section"])} {comp["analog_number"]}번):</strong> '
                f'{render_prose_html(comp.get("analog_reason", ""))}</div>'
            )
        comparison_html = (
            '<div class="comparison-box">'
            f'<div><strong>전년 같은 번호 비교 ({_esc(comp["direction"])}):</strong> {render_prose_html(comp["reason"])}</div>'
            f"{analog_txt}"
            "</div>"
        )

    # 성취기준 & 정답률 (접힘 부가 정보)
    std_rows = []
    for st in row.get("standard_steps") or []:
        std_rows.append(
            f"<tr><td><code>{_esc(st['code'])}</code></td><td>{_esc(st['subject'])}</td>"
            f"<td>{_esc(st['role'])} ({st['step']}단계)</td><td>{_esc(st['application'])}</td></tr>"
        )
    rate_rows = []
    for vr in row.get("response_rates") or []:
        form_kor = "홀수형" if vr["form"] == "odd" else "짝수형"
        rate_rows.append(
            f"<tr><td>{form_kor}</td><td>{_esc(vr['cohort'])}</td>"
            f"<td>{vr['correct_pct']:.1f}%</td><td>{_esc(vr.get('provider_difficulty', ''))}</td></tr>"
        )
    meta_html = (
        '<details class="meta-details">'
        "<summary><span>성취기준 적용 및 정답률 정보</span><span class='badge'>2015 개정 교육과정</span></summary>"
        '<div class="meta-body">'
        '<div class="table-wrap"><table class="data-table">'
        "<thead><tr><th>코드</th><th>과목</th><th>역할</th><th>적용</th></tr></thead>"
        f"<tbody>{''.join(std_rows)}</tbody></table></div>"
        + (
            '<div class="table-wrap"><table class="data-table">'
            "<thead><tr><th>형</th><th>응시 집단</th><th>예상 정답률</th><th>체감 난도</th></tr></thead>"
            f"<tbody>{''.join(rate_rows)}</tbody></table></div>"
            if rate_rows
            else ""
        )
        + "</div></details>"
    )

    odd_ans_str = _format_answer_choice(row, "odd")
    even_ans_str = _format_answer_choice(row, "even")
    forms_answer_text = (
        f"홀수형 {odd_ans_str} · 짝수형 {even_ans_str}"
        if odd_ans_str != even_ans_str
        else f"홀·짝 공통 {odd_ans_str}"
    )

    main_html = (
        '<div class="item-nav-bar">'
        f"{prev_link}"
        f'<a class="nav-pill" href="../index.html#quick-answers">{year} 빠른 정답표 바로 가기</a>'
        f"{next_link}"
        "</div>"
        '<article class="card item-header">'
        '<div class="item-header-meta">'
        f'<div class="badge-row"><span class="badge badge-accent">{_esc(sec_name)} {row["number"]}번</span>'
        f'<span class="badge">{row["points"]}점</span>'
        f'<span class="badge">난도 {_esc(row["difficulty"])}</span>'
        f'<span class="badge">{_esc(row["response_type"])}</span>'
        f"{scope_badge}</div>"
        f'<div class="badge-row">{standards_badges}</div>'
        "</div>"
        f'<h1 class="item-title">{_esc(row["title"])}</h1>'
        f'<p style="margin:0;color:var(--quiet);font-size:0.92rem;">{_esc(row["difficulty_reason"])}</p>'
        "</article>"
        '<div class="item-workspace">'
        f'<div class="viewer-column">{_render_viewer_card(cfg, row)}</div>'
        '<div class="solution-column">'
        '<section class="card" aria-label="기본 풀이">'
        '<div class="answer-box">'
        f'<div class="answer-main">정답: {render_prose_html(row["answer_value"])}</div>'
        f'<div class="answer-forms">{_esc(forms_answer_text)}</div>'
        "</div>"
        '<div class="first-idea-box">'
        '<span class="box-label">첫 단서</span>'
        f'<div class="prose-body">{render_prose_html(row["first_idea"])}</div>'
        "</div>"
        '<h2 style="font-size:1.08rem;margin:0.5rem 0 0.25rem;">기본 풀이</h2>'
        f'{"".join(steps_html)}'
        "</section>"
        f'{"".join(alts_html)}'
        f"{deep_dive_html}"
        f"{teaching_html}"
        f"{comparison_html}"
        f"{meta_html}"
        f"{_render_verification_panel(year, row, ver, base, commit_sha)}"
        "</div>"
        "</div>"
    )

    footer_html = (
        '<div class="footer-links">'
        f'<a href="{base_path}/index.html">전체 홈</a>'
        f'<a href="../index.html">{year}학년도 목차</a>'
        f'<a href="{_esc(cfg["source_document"]["official_page_url"])}" target="_blank" rel="noopener noreferrer">공식 기출 출처 ↗</a>'
        f'<a href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub 저장소 ↗</a>'
        "</div>"
        "<div>자체 해설·자체 도해 SVG 및 수학적 검증 코드 공개판 · 원문 시험지 PDF는 공식 출처에서만 브라우저로 직접 표시합니다.</div>"
    )

    return _render_template(
        item_template,
        {
            "PAGE_TITLE": _esc(f"{year} 수능 수학 {sec_name} {row['number']}번 · {row['title']}"),
            "BASE_PATH": base_path,
            "EXAM_YEAR": f"{year}학년도",
            "TOP_NAV": "".join(nav_links),
            "MAIN_CONTENT": main_html,
            "FOOTER_CONTENT": footer_html,
        },
    )


def _render_year_summary_sections(
    year: int,
    cfg: dict[str, Any],
    rows: list[dict[str, Any]],
    manifest_index: dict[str, dict[str, Any]],
    link_prefix: str,
    ver_summary: dict[str, int],
) -> str:
    overview = cfg.get("overview") or {}
    intro_html = "".join(
        f'<div class="prose-body">{render_prose_html(p)}</div>'
        for p in [*(overview.get("front_paragraphs") or []), *(overview.get("general_paragraphs") or [])]
    )

    ver_badges = ""
    if (cfg.get("verification") or {}).get("enabled"):
        m2a = ver_summary.get("model_to_answer", 0)
        part = ver_summary.get("partial", 0)
        ver_badges = (
            '<div class="badge-row" style="margin-top:0.75rem;">'
            f'<span class="badge badge-scope-model_to_answer">4점 검증 · 모형→답 {m2a}문항</span>'
            f'<span class="badge badge-scope-partial">부분 정리 {part}문항</span>'
            '<span class="badge">Lean 4 + SymPy + 분수 회귀</span>'
            "</div>"
        )

    qa_cells = []
    for r in rows:
        sid = item_short_id(r)
        ans = _format_answer_summary(r)
        diff_cls = " odd-even-diff" if r["forms"]["odd"]["official_answer"] != r["forms"]["even"]["official_answer"] else ""
        qa_cells.append(
            f'<a class="quick-answer-cell{diff_cls}" href="{_esc(link_prefix)}{_esc(sid)}/index.html">'
            f'<span class="qa-num">{_esc(sid)}</span>'
            f'<span class="qa-ans">{_esc(ans)}</span>'
            f'<span class="qa-meta">{r["points"]}점 · {_esc(r["difficulty"])}</span>'
            "</a>"
        )

    sec_blocks = []
    for sec in cfg["sections"]:
        sec_rows = [r for r in rows if r["section"] == sec["code"]]
        if not sec_rows:
            continue
        area_paras = "".join(
            f'<div class="prose-body">{render_prose_html(p)}</div>'
            for p in (overview.get("area_paragraphs") or {}).get(sec["code"], [])
        )
        cards = []
        for r in sec_rows:
            sid = item_short_id(r)
            mentry = manifest_index.get(sid) or manifest_index.get(r["id"]) or {}
            fclass = mentry.get("formal_class")
            fbadge = ""
            if fclass == "model_to_answer":
                fbadge = '<span class="badge badge-scope-model_to_answer">모형→답</span>'
            elif fclass == "partial":
                fbadge = '<span class="badge badge-scope-partial">부분 정리</span>'
            cards.append(
                f'<a class="item-card-link" href="{_esc(link_prefix)}{_esc(sid)}/index.html">'
                '<div class="item-card-top">'
                f'<span><strong>{_esc(sid)}</strong> · {r["points"]}점 · 난도 {_esc(r["difficulty"])}</span>'
                f"{fbadge}"
                "</div>"
                f'<div class="item-card-title">{_esc(r["title"])}</div>'
                f'<div style="font-size:0.82rem;color:var(--quiet);">정답 {_esc(_format_answer_summary(r))}</div>'
                "</a>"
            )
        sec_blocks.append(
            f'<section id="sec-{_esc(sec["code"])}">'
            f'<h2 class="section-heading"><span>{_esc(sec["name"])} ({sec["start_number"]}~{sec["end_number"]}번)</span>'
            f'<span style="font-size:0.85rem;color:var(--quiet);">{len(sec_rows)}문항</span></h2>'
            f"{area_paras}"
            f'<div class="item-list-grid" style="margin-top:0.75rem;">{"".join(cards)}</div>'
            "</section>"
        )

    return (
        '<section class="card hero-card">'
        f'<h1 class="hero-title">{_esc(cfg["exam_name"])}</h1>'
        f'<p class="hero-subtitle">{_esc(cfg.get("subtitle", ""))} · 총 {len(rows)}문항</p>'
        f"{intro_html}"
        f"{ver_badges}"
        "</section>"
        '<section class="card" id="quick-answers">'
        '<h2 style="margin:0 0 0.3rem;font-size:1.15rem;">빠른 정답표</h2>'
        '<p style="margin:0;color:var(--quiet);font-size:0.85rem;">각 문항을 누르면 해설 페이지로 바로 이동합니다. 홀수형·짝수형 정답 번호가 다른 문항은 강조 표시됩니다.</p>'
        f'<div class="quick-answers-grid">{"".join(qa_cells)}</div>'
        "</section>"
        f'{"".join(sec_blocks)}'
    )


def _compute_verification_summary(
    rows: list[dict[str, Any]],
    manifest_index: dict[str, dict[str, Any]],
) -> dict[str, int]:
    summary = {"model_to_answer": 0, "partial": 0}
    for r in rows:
        if r.get("points") != 4:
            continue
        sid = item_short_id(r)
        entry = manifest_index.get(sid) or manifest_index.get(r["id"]) or {}
        fc = entry.get("formal_class")
        if fc in summary:
            summary[fc] += 1
    return summary


def _sync_tree(src_dir: Path, dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for src_item in src_dir.rglob("*"):
        rel = src_item.relative_to(src_dir)
        dst_item = dst_dir / rel
        if src_item.is_dir():
            dst_item.mkdir(parents=True, exist_ok=True)
        else:
            if dst_item.is_file():
                s_stat = src_item.stat()
                d_stat = dst_item.stat()
                if s_stat.st_size == d_stat.st_size and int(s_stat.st_mtime) == int(d_stat.st_mtime):
                    continue
            shutil.copy2(src_item, dst_item)


def _copy_static_assets(base: Path, out_dir: Path) -> None:
    web_tpl_dir = base / "templates" / "web"
    assets_out = out_dir / "assets"
    assets_out.mkdir(parents=True, exist_ok=True)
    for fname in ("styles.css", "app.js", "pdf_viewer.js"):
        shutil.copy2(web_tpl_dir / fname, assets_out / fname)

    for vendor_name in ("katex", "pdfjs"):
        _sync_tree(web_tpl_dir / "vendor" / vendor_name, out_dir / "vendor" / vendor_name)

    diagrams_src = base / "assets" / "diagrams"
    if diagrams_src.is_dir():
        _sync_tree(diagrams_src, assets_out / "diagrams")


def _scan_forbidden_text(html_text: str, path: Path) -> None:
    low = html_text.lower()
    for token in FORBIDDEN_READER_TOKENS:
        if token in low:
            raise ValueError(f"웹 산출물에 금지된 내부 문자열({token})이 포함되었습니다: {path}")
    if ("원문" + "발췌") in html_text:
        raise ValueError(f"웹 산출물에 금지된 비공개 이미지 경로가 포함되었습니다: {path}")


def build_web(
    year: int,
    out_dir: Path,
    items: list[str] | None = None,
    commit_sha: str | None = None,
    base_url: str = "",
    root: Path | None = None,
) -> Path:
    """학년도 정본 데이터와 검증 매니페스트로부터 정적 웹 사이트를 빌드한다."""
    del base_url  # 모든 링크는 배포 루트 독립적인 상대 경로를 사용한다.
    base = repo_root(root)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    cfg = load_year_config(year, base)
    data = load_year_data(year, base)
    standards = load_standards(cfg, base)
    validate_year_data(cfg, data, standards, item_ids=items, root=base)

    rows = resolve_items(data, items)
    manifest = _load_manifest(cfg, base)
    manifest_index = _index_manifest_items(manifest)
    _validate_manifest_for_rows(year, cfg, data["items"], manifest, manifest_index, base)
    ver_summary = _compute_verification_summary(rows, manifest_index)
    resolved_sha = _detect_commit_sha(base, commit_sha)

    _copy_static_assets(base, out_path)

    tpl_dir = base / "templates" / "web"
    index_tpl = (tpl_dir / "index.html").read_text(encoding="utf-8")
    year_tpl = (tpl_dir / "year.html").read_text(encoding="utf-8")
    item_tpl = (tpl_dir / "item.html").read_text(encoding="utf-8")

    available_years = list_years(base)
    year_dir = out_path / str(year)
    year_dir.mkdir(parents=True, exist_ok=True)

    # 1. 학년도 개별 문항 페이지 생성 (<out_dir>/<year>/<ID>/index.html)
    for idx, row in enumerate(rows):
        sid = item_short_id(row)
        prev_row = rows[idx - 1] if idx > 0 else None
        next_row = rows[idx + 1] if idx + 1 < len(rows) else None
        ver = _extract_item_verification(year, cfg, row, manifest, manifest_index, base)
        item_html = _render_item_page(
            year=year,
            cfg=cfg,
            row=row,
            prev_row=prev_row,
            next_row=next_row,
            ver=ver,
            available_years=available_years,
            base=base,
            commit_sha=resolved_sha,
            item_template=item_tpl,
        )
        item_out_dir = year_dir / sid
        item_out_dir.mkdir(parents=True, exist_ok=True)
        item_out_file = item_out_dir / "index.html"
        _scan_forbidden_text(item_html, item_out_file)
        item_out_file.write_text(item_html, encoding="utf-8")

    # 2. 학년도 메인 페이지 생성 (<out_dir>/<year>/index.html)
    year_nav = [f'<a class="nav-pill" href="../index.html">전체 홈</a>']
    for yr in available_years:
        cls = " active" if yr == year else ""
        year_nav.append(f'<a class="nav-pill{cls}" href="../{yr}/index.html">{yr}학년도</a>')
    year_nav.append('<a class="nav-pill" href="#quick-answers">빠른 정답표</a>')

    year_main = _render_year_summary_sections(
        year=year,
        cfg=cfg,
        rows=rows,
        manifest_index=manifest_index,
        link_prefix="./",
        ver_summary=ver_summary,
    )
    year_footer = (
        '<div class="footer-links">'
        '<a href="../index.html">전체 홈</a>'
        f'<a href="{_esc(cfg["source_document"]["official_page_url"])}" target="_blank" rel="noopener noreferrer">공식 기출 출처 ↗</a>'
        f'<a href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub 저장소 ↗</a>'
        "</div>"
        "<div>자체 해설·자체 도해 SVG 및 수학적 검증 코드 공개판</div>"
    )
    year_html = _render_template(
        year_tpl,
        {
            "PAGE_TITLE": _esc(f"{cfg['exam_name']} — 해설 및 빠른 정답표"),
            "BASE_PATH": "..",
            "EXAM_YEAR": f"{year}학년도",
            "TOP_NAV": "".join(year_nav),
            "MAIN_CONTENT": year_main,
            "FOOTER_CONTENT": year_footer,
        },
    )
    year_index_file = year_dir / "index.html"
    _scan_forbidden_text(year_html, year_index_file)
    year_index_file.write_text(year_html, encoding="utf-8")

    # 3. 루트 포털 index.html 생성 (2027이 이미 빌드되었으면 2027 대표, 아니면 현재 year 대표)
    primary_year = 2027 if (out_path / "2027" / "index.html").is_file() else year
    if primary_year == year:
        p_cfg, p_rows, p_mindex, p_vsummary = cfg, rows, manifest_index, ver_summary
    else:
        p_cfg = load_year_config(primary_year, base)
        p_data = load_year_data(primary_year, base)
        p_rows = p_data["items"]
        p_manifest = _load_manifest(p_cfg, base)
        p_mindex = _index_manifest_items(p_manifest)
        _validate_manifest_for_rows(primary_year, p_cfg, p_rows, p_manifest, p_mindex, base)
        p_vsummary = _compute_verification_summary(p_rows, p_mindex)

    built_years = [yr for yr in available_years if (out_path / str(yr) / "index.html").is_file()]
    root_nav = [f'<a class="nav-pill active" href="./index.html">홈</a>']
    for yr in built_years:
        root_nav.append(f'<a class="nav-pill" href="./{yr}/index.html">{yr}학년도</a>')
    root_nav.append('<a class="nav-pill" href="#quick-answers">빠른 정답표</a>')

    year_switcher_cards = []
    for yr in available_years:
        yr_cfg = load_year_config(yr, base)
        is_built = yr in built_years
        href = f"./{yr}/index.html"
        status_note = "빌드됨 · 전체 문항 보기" if is_built else "설정 준비됨"
        year_switcher_cards.append(
            f'<a class="item-card-link" href="{href}">'
            f'<div class="item-card-top"><span><strong>{yr}학년도</strong></span><span class="badge">{_esc(status_note)}</span></div>'
            f'<div class="item-card-title">{_esc(yr_cfg["exam_name"])}</div>'
            "</a>"
        )

    root_main = (
        '<section class="card">'
        '<h2 style="margin:0 0 0.5rem;font-size:1.1rem;">학년도 선택</h2>'
        f'<div class="item-list-grid">{"".join(year_switcher_cards)}</div>'
        "</section>"
        + _render_year_summary_sections(
            year=primary_year,
            cfg=p_cfg,
            rows=p_rows,
            manifest_index=p_mindex,
            link_prefix=f"./{primary_year}/",
            ver_summary=p_vsummary,
        )
    )
    root_footer = (
        '<div class="footer-links">'
        + "".join(f'<a href="./{yr}/index.html">{yr}학년도 해설</a>' for yr in built_years)
        + f'<a href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub 저장소 ↗</a>'
        "</div>"
        "<div>자체 해설·자체 도해 SVG·Lean 4 &amp; SymPy 검증 공개판</div>"
    )
    root_html = _render_template(
        index_tpl,
        {
            "PAGE_TITLE": _esc(f"{p_cfg['exam_name']} · 공개 해설 포털"),
            "BASE_PATH": ".",
            "TOP_NAV": "".join(root_nav),
            "MAIN_CONTENT": root_main,
            "FOOTER_CONTENT": root_footer,
        },
    )
    root_index_file = out_path / "index.html"
    _scan_forbidden_text(root_html, root_index_file)
    root_index_file.write_text(root_html, encoding="utf-8")

    return out_path
