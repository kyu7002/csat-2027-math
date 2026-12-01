"""정적 웹 사이트 빌더, 공식 PDF 자동 크롭 뷰어 및 검색/AI 안내 산출물 생성기."""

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
PUBLIC_SITE_URL = "https://kyu7002.github.io/csat-2027-math"
PDFJS_VIEWER_MODES = {"kice_pdfjs_cors", "ebsi_pdfjs_cors", "form_pdfjs_cors"}
NOINDEX_MARKER = 'content="noindex"'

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


def _normalize_site_url(raw_url: str | None) -> str:
    cleaned = (raw_url or "").strip().rstrip("/")
    return cleaned or PUBLIC_SITE_URL


def _canonical_dir_url(site_url: str, rel_dir: str = "") -> str:
    base = _normalize_site_url(site_url)
    clean_rel = rel_dir.strip("/")
    if not clean_rel:
        return f"{base}/"
    return f"{base}/{clean_rel}/"


def _clean_plain_summary(text: str | None, max_len: int = 145) -> str:
    """메타 설명(description/OG)용으로 마크다운·LaTeX 기호를 읽기 쉬운 한국어 평문으로 정돈한다."""
    if not text:
        return ""
    s = str(text)
    s = BOLD_RE.sub(r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"(\1)/(\2)", s)
    s = re.sub(r"\\sqrt\s*\{([^{}]+)\}", r"√(\1)", s)
    s = re.sub(r"\\sqrt\s*([0-9A-Za-z])", r"√\1", s)
    replacements = (
        ("\\cdot", "·"),
        ("\\times", "×"),
        ("\\le", "≤"),
        ("\\leq", "≤"),
        ("\\ge", "≥"),
        ("\\geq", "≥"),
        ("\\ne", "≠"),
        ("\\neq", "≠"),
        ("\\pi", "π"),
        ("\\alpha", "α"),
        ("\\beta", "β"),
        ("\\theta", "θ"),
        ("\\left", ""),
        ("\\right", ""),
        ("$$", ""),
        ("$", ""),
        ("{", ""),
        ("}", ""),
        ("\\", ""),
    )
    for src_tok, dst_tok in replacements:
        s = s.replace(src_tok, dst_tok)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= max_len:
        return s
    cut = s[: max_len - 1].rsplit(" ", 1)[0].rstrip(".,· ")
    return f"{cut}…"


def _render_seo_meta(
    *,
    title: str,
    description: str,
    canonical_url: str,
    og_type: str = "website",
    noindex: bool = False,
) -> str:
    lines = []
    if noindex:
        lines.append('  <meta name="robots" content="noindex" />')
    lines.extend(
        [
            f'  <meta name="description" content="{_esc(description)}" />',
            f'  <link rel="canonical" href="{_esc(canonical_url)}" />',
            f'  <meta property="og:type" content="{_esc(og_type)}" />',
            '  <meta property="og:site_name" content="수능 수학 공개 해설" />',
            '  <meta property="og:locale" content="ko_KR" />',
            f'  <meta property="og:title" content="{_esc(title)}" />',
            f'  <meta property="og:description" content="{_esc(description)}" />',
            f'  <meta property="og:url" content="{_esc(canonical_url)}" />',
        ]
    )
    return "\n".join(lines)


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
                    f'<th scope="col" style="text-align:{al}">{_format_inline_text(h_cell, math_tokens, token_prefix=token_prefix)}</th>'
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


def _render_choices_html(row: dict[str, Any]) -> str:
    choices = row.get("choices") or []
    if not choices:
        return ""

    odd_order = row["forms"]["odd"].get("choice_order_in_odd") or list(range(1, len(choices) + 1))
    even_order = row["forms"]["even"].get("choice_order_in_odd") or list(odd_order)

    lists_out: list[str] = []
    for form_key, order, is_hidden in (("odd", odd_order, False), ("even", even_order, True)):
        li_items = []
        for idx, odd_pos in enumerate(order, start=1):
            choice_raw = choices[int(odd_pos) - 1]
            li_items.append(
                f'<li class="choice-item"><span>{CIRCLE_NUMBERS[idx - 1]}</span>'
                f'<span class="choice-item-body">{render_prose_html(choice_raw)}</span></li>'
            )
        hidden_attr = " hidden" if is_hidden else ""
        form_kor = "홀수형" if form_key == "odd" else "짝수형"
        lists_out.append(
            f'<ol class="choices-list" data-choices-form="{form_key}" aria-label="{form_kor} 선택지"{hidden_attr}>'
            f'{"".join(li_items)}'
            "</ol>"
        )
    return "".join(lists_out)


def _resolve_viewer_mode_and_forms(
    cfg: dict[str, Any],
    row: dict[str, Any],
) -> tuple[str, str, str | None, dict[str, dict[str, Any]]]:
    src_doc = cfg["source_document"]
    viewer = row.get("official_viewer") or {}
    cfg_mode = src_doc.get("pdf_viewer_mode") or "external_link_only"
    if cfg_mode in PDFJS_VIEWER_MODES or cfg_mode == "external_link_only":
        mode = cfg_mode
    else:
        mode = viewer.get("mode") or cfg_mode

    official_page_url = src_doc.get("official_page_url") or viewer.get("official_page_url") or ""
    default_pdf_url = viewer.get("pdf_url") or src_doc.get("question_pdf_url")
    form_pdf_urls = src_doc.get("form_pdf_urls") or {}
    page_field = src_doc.get("pdf_page_field") or ("form_page" if form_pdf_urls else "source_page")

    forms_payload: dict[str, dict[str, Any]] = {}
    for form_key in ("odd", "even"):
        f_row = row["forms"][form_key]
        v_form = ((viewer.get("forms") or {}).get(form_key)) or {}
        form_page = int(f_row["form_page"])
        source_page = int(f_row["source_page"])
        if page_field == "form_page":
            render_page = form_page
        else:
            render_page = int(v_form.get("page") or source_page)
        bbox_pt = v_form.get("bbox_pt") or f_row["bbox_pt"]
        form_pdf_url = form_pdf_urls.get(form_key) or default_pdf_url

        meta: dict[str, Any] = {
            "page": render_page,
            "direct_page": render_page,
            "form_page": form_page,
            "source_page": source_page,
            "bbox_pt": bbox_pt,
            "answer_label": _format_answer_choice(row, form_key),
        }
        if form_pdf_url:
            meta["pdf_url"] = form_pdf_url
        forms_payload[form_key] = meta

    return mode, official_page_url, default_pdf_url, forms_payload


def _render_viewer_card(year: int, sec_name: str, cfg: dict[str, Any], row: dict[str, Any]) -> str:
    mode, official_page_url, default_pdf_url, forms_payload = _resolve_viewer_mode_and_forms(cfg, row)
    odd_meta = forms_payload["odd"]
    even_meta = forms_payload["even"]
    choices_html = _render_choices_html(row)

    odd_even_diff = (
        row["forms"]["odd"]["official_answer"] != row["forms"]["even"]["official_answer"]
        or (row["forms"]["odd"].get("choice_order_in_odd") != row["forms"]["even"].get("choice_order_in_odd"))
    )
    form_note = '<p class="viewer-note">홀수형과 짝수형의 선지 순서가 다릅니다.</p>' if odd_even_diff else ""

    portal_label = "평가원 기출 자료실 ↗" if "suneung.re.kr" in official_page_url else "공식 기출 자료실 ↗"
    has_pdf_urls = bool(odd_meta.get("pdf_url") or default_pdf_url)

    if mode in PDFJS_VIEWER_MODES and has_pdf_urls:
        viewer_payload: dict[str, Any] = {
            "mode": mode,
            "official_page_url": official_page_url,
            "forms": forms_payload,
        }
        if default_pdf_url:
            viewer_payload["pdf_url"] = default_pdf_url
        json_payload = json.dumps(viewer_payload, ensure_ascii=False).replace("</", "<\\/")
        odd_pdf_url = odd_meta.get("pdf_url") or default_pdf_url or ""
        canvas_label = f"{year}학년도 {sec_name} {row['number']}번 공식 시험지 문항 영역"

        return (
            '<section class="pdf-viewer-card" id="problem" aria-label="공식 시험지 문제">'
            '<script type="application/json" class="viewer-config">'
            f"{json_payload}"
            "</script>"
            '<div class="viewer-header">'
            '<h2 class="viewer-title">문제</h2>'
            '<div class="viewer-controls" role="group" aria-label="문제지 형 선택">'
            '<button type="button" class="btn btn-tab active" data-form-btn="odd" aria-pressed="true">홀수형</button>'
            '<button type="button" class="btn btn-tab" data-form-btn="even" aria-pressed="false">짝수형</button>'
            "</div>"
            "</div>"
            '<div class="viewer-canvas-wrap">'
            '<div class="viewer-status">'
            '<span class="viewer-status-text" role="status">문제 이미지를 불러오는 중…</span>'
            '<button type="button" class="btn btn-tab btn-retry-problem" hidden>다시 시도</button>'
            "</div>"
            f'<canvas class="viewer-canvas" role="img" aria-label="{_esc(canvas_label)}" hidden></canvas>'
            "</div>"
            f"{choices_html}"
            f"{form_note}"
            '<div class="viewer-links">'
            f'<a class="viewer-direct-page-link" href="{_esc(odd_pdf_url)}#page={odd_meta["direct_page"]}" target="_blank" rel="noopener noreferrer">'
            f'원본 PDF 홀수형 {odd_meta["form_page"]}쪽 ↗</a>'
            f'<a href="{_esc(official_page_url)}" target="_blank" rel="noopener noreferrer">{portal_label}</a>'
            "</div>"
            "</section>"
        )

    # external_link_only 폴백 모드
    form_tabs_html = ""
    if choices_html and odd_even_diff:
        form_tabs_html = (
            '<div class="viewer-controls" role="group" aria-label="선택지 형 전환">'
            f'<button type="button" class="btn btn-tab active" data-form-btn="odd" aria-pressed="true">홀수형 ({odd_meta["form_page"]}쪽)</button>'
            f'<button type="button" class="btn btn-tab" data-form-btn="even" aria-pressed="false">짝수형 ({even_meta["form_page"]}쪽)</button>'
            "</div>"
        )
    else:
        form_tabs_html = f'<span class="viewer-note">홀수형 {odd_meta["form_page"]}쪽 · 짝수형 {even_meta["form_page"]}쪽</span>'

    return (
        '<section class="pdf-viewer-card" id="problem" aria-label="공식 기출 문제 안내">'
        '<div class="viewer-header">'
        '<h2 class="viewer-title">문제 안내</h2>'
        f"{form_tabs_html}"
        "</div>"
        f"{form_note}"
        '<p class="prose-body" style="font-size:0.9rem;color:var(--quiet);margin:0;">'
        "원문 시험지는 아래 공식 기출 자료실 링크에서 확인할 수 있습니다."
        "</p>"
        f"{choices_html}"
        '<div class="viewer-links">'
        f'<a href="{_esc(official_page_url)}" target="_blank" rel="noopener noreferrer">{portal_label}</a>'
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
    status_label = {"passed": "통과", "failed": "미통과"}.get(ver["status"], ver["status"])

    odd_choice = _format_answer_choice(row, "odd")
    even_choice = _format_answer_choice(row, "even")
    math_ans = str(ver["exact_math_answer"])
    choice_table = (
        '<div class="table-wrap"><table class="data-table">'
        '<thead><tr><th scope="col">구분</th><th scope="col">값</th><th scope="col">비고</th></tr></thead>'
        "<tbody>"
        f"<tr><td>수학적 계산 답</td><td>{render_prose_html(math_ans)}</td><td>SymPy/해설 정본 값</td></tr>"
        f"<tr><td>정본 데이터 값</td><td>{render_prose_html(row.get('answer_value', ''))}</td><td><code>answer_value</code></td></tr>"
        f"<tr><td>홀수형 공식 정답</td><td><strong>{_esc(odd_choice)}</strong></td><td>{row['forms']['odd']['form_page']}쪽</td></tr>"
        f"<tr><td>짝수형 공식 정답</td><td><strong>{_esc(even_choice)}</strong></td><td>{row['forms']['even']['form_page']}쪽</td></tr>"
        "</tbody></table></div>"
    )

    scope_html = ""
    if ver["scope_summary"]:
        scope_html += (
            '<div class="verify-block">'
            '<p class="verify-block-title">검증 범위 설명</p>'
            f'<div class="prose-body">{render_prose_html(ver["scope_summary"])}</div>'
            "</div>"
        )
    if ver.get("formal_new"):
        scope_html += (
            '<div class="verify-block">'
            '<p class="verify-block-title">최신 형식화 범위</p>'
            f'<div class="prose-body">{render_prose_html(ver["formal_new"])}</div>'
            "</div>"
        )
    if short_id == "COM-09":
        scope_html += (
            '<div class="verify-block">'
            '<p class="verify-block-title">모듈별 범위 구분</p>'
            '<div class="prose-body"><p>'
            "<code>Common.lean</code>은 다항식 인수분해·구간 부호·끝값 합으로의 대수적 환원 정리를, "
            "<code>CommonA.lean</code>(<code>q09_distance_integral</code>)은 정적분과 부정적분 연결까지 증명합니다."
            "</p></div></div>"
        )
    if ver["assumptions"]:
        li_a = "".join(f"<li>{render_prose_html(a)}</li>" for a in ver["assumptions"])
        scope_html += (
            '<div class="verify-block">'
            '<p class="verify-block-title">가정 및 형식화 범위 밖(formal_gap)</p>'
            f'<ul class="verify-list">{li_a}</ul>'
            "</div>"
        )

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
                '<div class="verify-block"><p class="verify-block-title">SymPy 기호 검산 항목</p>'
                '<div class="table-wrap"><table class="data-table">'
                '<thead><tr><th scope="col">검산 항목</th><th scope="col">상태</th><th scope="col">내용</th></tr></thead>'
                f"<tbody>{''.join(sc_rows)}</tbody></table></div></div>"
            )

    theorems_html = ""
    if ver["primary_theorems"]:
        li_t = "".join(_format_theorem_entry(t) for t in ver["primary_theorems"])
        theorems_html += (
            '<div class="verify-block"><p class="verify-block-title">주요 Lean 정리</p>'
            f'<ul class="verify-list">{li_t}</ul></div>'
        )
    if ver["supporting_lemmas"]:
        li_l = "".join(_format_theorem_entry(t) for t in ver["supporting_lemmas"])
        theorems_html += (
            '<details class="meta-details verify-subdetails">'
            "<summary>"
            f'<span class="summary-main"><span class="summary-title">보조 레마 ({len(ver["supporting_lemmas"])}개)</span></span>'
            '<span class="summary-toggle" aria-hidden="true"></span>'
            "</summary>"
            f'<div class="meta-body"><ul class="verify-list">{li_l}</ul></div></details>'
        )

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
                f'<tr data-alt-claim-row="{_esc(aid)}"><td><code>{_esc(aid)}</code></td><td>{render_prose_html(claim)}</td>'
                f"<td>{_esc(ascope)}</td><td><code>{_esc(scheck)}</code></td><td><code>{_esc(lthms)}</code></td></tr>"
            )
        alts_claims_html = (
            '<div class="verify-block" id="verification-alternatives"><p class="verify-block-title">별해별 주장·검증 범위 연결</p>'
            '<div class="table-wrap"><table class="data-table">'
            '<thead><tr><th scope="col">별해 ID</th><th scope="col">수학적 주장</th><th scope="col">범위</th><th scope="col">SymPy 검산</th><th scope="col">연결 Lean 정리</th></tr></thead>'
            f"<tbody>{''.join(rows_html)}</tbody></table></div></div>"
        )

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
                '<details class="meta-details verify-subdetails">'
                "<summary>"
                '<span class="summary-main">'
                f'<span class="summary-title">독립 분수 입력 회귀 테스트 ({fc.get("case_count", len(fc["cases"]))}건)</span>'
                f'<span class="verify-summary-bar">{_esc(fc.get("status", "passed"))}</span>'
                "</span>"
                '<span class="summary-toggle" aria-hidden="true"></span>'
                "</summary>"
                '<div class="meta-body"><div class="table-wrap"><table class="data-table">'
                '<thead><tr><th scope="col">케이스</th><th scope="col">입력 조건</th><th scope="col">직접 판정</th><th scope="col">결과/거부 사유</th><th scope="col">일치</th></tr></thead>'
                f"<tbody>{''.join(case_rows)}</tbody></table></div></div></details>"
            )
        else:
            frac_html = (
                '<div class="first-idea-box" style="margin-top:0.75rem;">'
                '<span class="box-label">독립 분수 입력 회귀 테스트</span>'
                f'<div class="prose-body">{_esc(json.dumps(fc, ensure_ascii=False) if isinstance(fc, (dict, list)) else str(fc))}</div>'
                "</div>"
            )

    code_entries: list[tuple[str, str, str, str]] = []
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
            f'<div class="code-tabs" aria-label="검증 소스 코드 파일 선택">{"".join(tab_btns)}</div>'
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
    command_parts = " ".join(f"<span>{_esc(part)}</span>" for part in ver["cli_verify_cmd"].split())

    return (
        '<details class="verification-details" id="verification" data-testid="verification-panel">'
        "<summary>"
        '<span class="summary-main">'
        '<span class="summary-title">4점 검증 · Lean 4 &amp; SymPy</span>'
        f'<span class="verify-summary-bar">{_esc(ver["scope_label"])} · {_esc(status_label)}</span>'
        "</span>"
        '<span class="summary-toggle" aria-hidden="true"></span>'
        "</summary>"
        '<div class="verification-body">'
        '<div class="cmd-box">'
        f'<code class="cmd-code">{command_parts}</code>'
        '<div class="cmd-actions">'
        f'<button type="button" class="btn btn-tab" data-copy-command="{_esc(ver["cli_verify_cmd"])}">실행 명령 복사</button>'
        f'<a href="{_esc(manifest_url)}" target="_blank" rel="noopener noreferrer" class="commit-source-link verify-manifest-link">커밋 매니페스트 ↗</a>'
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
    base: Path,
    commit_sha: str,
    site_url: str,
    preview: bool,
    item_template: str,
) -> str:
    short_id = item_short_id(row)
    section_names = {section["code"]: section["name"] for section in cfg["sections"]}
    sec_name = section_names.get(row["section"], row["section"])
    base_path = "../.."

    nav_links = [
        f'<a href="../">{year} 목차</a>',
        f'<a href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub</a>',
    ]

    prev_link = (
        f'<a rel="prev" href="../{item_short_id(prev_row)}/">← {_esc(section_names[prev_row["section"]])} {prev_row["number"]}번</a>'
        if prev_row
        else '<span></span>'
    )
    next_link = (
        f'<a rel="next" href="../{item_short_id(next_row)}/">{_esc(section_names[next_row["section"]])} {next_row["number"]}번 →</a>'
        if next_row
        else '<span></span>'
    )

    # 기본 풀이 단계 + 도해
    step_labels = row.get("step_labels") or []
    sol_diag = row.get("solution_diagram")
    steps_html: list[str] = []
    for idx, step_body in enumerate(row["solution"], start=1):
        label = step_labels[idx - 1] if idx - 1 < len(step_labels) else ""
        title_html = f'<span class="step-title">{_esc(label)}</span>' if label else ""
        step_header = (
            f'<div class="step-header"><span class="step-num">{idx}.</span>{title_html}</div>'
            if len(row["solution"]) > 1 or label else ""
        )
        steps_html.append(
            '<div class="solution-step">'
            f"{step_header}"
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
        verification_link = (
            f'<a class="alt-verification-link" href="#verification" data-target-alt-claim="{_esc(alt_id)}">별해의 검증 범위 보기</a>'
            if ver and alt_id in ver["alternatives_claims"] else ""
        )
        alts_html.append(
            f'<details class="alt-details" id="{_esc(alt_id)}">'
            "<summary>"
            f'<span class="summary-main"><span class="summary-title">{_esc(alt["title"])}</span></span>'
            '<span class="summary-toggle" aria-hidden="true"></span>'
            "</summary>"
            f'<div class="alt-body">{"".join(alt_steps)}{verification_link}</div>'
            "</details>"
        )

    # 심화 증명 (유효한 제목 계층: h2 -> h3)
    deep_dive_html = ""
    proof = row.get("deep_dive")
    if proof:
        p_diag = proof.get("diagram")
        sec_blocks: list[str] = []
        for sec_idx, (sec_t, sec_b) in enumerate(proof.get("sections") or [], start=1):
            sec_blocks.append(
                '<div class="deep-dive-section">'
                f"<h3>{_esc(sec_t)}</h3>"
                f'<div class="prose-body">{render_prose_html(sec_b)}</div>'
                "</div>"
            )
            if p_diag and p_diag.get("after_section") == sec_idx:
                sec_blocks.append(_render_diagram_html(p_diag, base_path))
        deep_dive_html = (
            '<section class="deep-dive-card" id="proof" aria-label="심화 증명">'
            '<h2 class="section-subhead">심화 증명</h2>'
            f'<p class="deep-dive-heading">{_esc(proof["title"])}</p>'
            f'{"".join(sec_blocks)}'
            "</section>"
        )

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
                '<div class="comparison-entry">'
                f'<p class="comparison-title">유사 개념 문항 ({_esc(comp["analog_section"])} {comp["analog_number"]}번)</p>'
                f'<div class="prose-body">{render_prose_html(comp.get("analog_reason", ""))}</div>'
                "</div>"
            )
        comparison_html = (
            '<div class="comparison-box">'
            '<div class="comparison-entry">'
            f'<p class="comparison-title">전년 같은 번호 비교 ({_esc(comp["direction"])})</p>'
            f'<div class="prose-body">{render_prose_html(comp["reason"])}</div>'
            "</div>"
            f"{analog_txt}"
            "</div>"
        )

    # 성취기준 & 정답률 & 난도 근거 (필요할 때 여는 부가 메타데이터, 정적 HTML 보존)
    standards_codes = " · ".join(_esc(code) for code in row.get("standards") or [])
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
        "<summary>"
        '<span class="summary-main"><span class="summary-title">성취기준·정답률 및 출제 메모</span></span>'
        '<span class="summary-toggle" aria-hidden="true"></span>'
        "</summary>"
        '<div class="meta-body">'
        f'<p class="prose-body" style="margin:0 0 0.6rem;color:var(--quiet);">{_esc(row["difficulty_reason"])}</p>'
        + (f'<p class="standards-codes">2015 개정 교육과정 · {standards_codes}</p>' if standards_codes else "")
        + '<div class="table-wrap"><table class="data-table">'
        '<thead><tr><th scope="col">코드</th><th scope="col">과목</th><th scope="col">역할</th><th scope="col">적용</th></tr></thead>'
        f"<tbody>{''.join(std_rows)}</tbody></table></div>"
        + (
            '<div class="table-wrap"><table class="data-table">'
            '<thead><tr><th scope="col">형</th><th scope="col">응시 집단</th><th scope="col">예상 정답률</th><th scope="col">체감 난도</th></tr></thead>'
            f"<tbody>{''.join(rate_rows)}</tbody></table></div>"
            if rate_rows
            else ""
        )
        + "</div></details>"
    )

    odd_ans_str = _format_answer_choice(row, "odd")
    even_ans_str = _format_answer_choice(row, "even")
    if odd_ans_str != even_ans_str:
        forms_answer_html = (
            f'<span data-active-form-answer>홀수형 정답 {_esc(odd_ans_str)}</span>'
            f' · <span>홀 {_esc(odd_ans_str)} / 짝 {_esc(even_ans_str)}</span>'
        )
    else:
        forms_answer_html = f"홀·짝 공통 {_esc(odd_ans_str)}"

    outline_links = ['<a href="#problem">문제</a>', '<a href="#solution">기본 풀이</a>']
    alternatives_html = ""
    if alts_html:
        outline_links.append('<a href="#alternatives">별해</a>')
        alternatives_html = (
            '<section class="alternatives-section" id="alternatives">'
            '<h2 class="section-subhead">별해</h2>'
            f'{"".join(alts_html)}</section>'
        )
    if proof:
        outline_links.append('<a href="#proof">심화 증명</a>')
    if ver:
        outline_links.append('<a href="#verification">검증</a>')

    main_html = (
        '<header class="item-header">'
        f'<h1 class="item-title">{_esc(row["title"])}</h1>'
        '<p class="item-context">'
        f'<strong>{year}학년도 {_esc(sec_name)} {row["number"]}번</strong>'
        f'<span>{row["points"]}점 · {_esc(row["response_type"])} · 난도 {_esc(row["difficulty"])}</span>'
        "</p></header>"
        f'<nav class="item-outline" aria-label="이 페이지에서">{"".join(outline_links)}</nav>'
        '<div class="item-workspace">'
        f'<div class="viewer-column">{_render_viewer_card(year, sec_name, cfg, row)}</div>'
        '<div class="solution-column">'
        '<section class="solution-section" id="solution" aria-label="기본 풀이">'
        '<h2 class="section-subhead">기본 풀이</h2>'
        '<div class="first-idea-box">'
        '<span class="box-label">첫 단서</span>'
        f'<div class="prose-body">{render_prose_html(row["first_idea"])}</div>'
        "</div>"
        f'{"".join(steps_html)}'
        '<div class="answer-box">'
        f'<div class="answer-main"><span class="answer-label">정답</span> {render_prose_html(row["answer_value"])}</div>'
        f'<div class="answer-forms">{forms_answer_html}</div>'
        "</div>"
        "</section>"
        f"{alternatives_html}"
        f"{deep_dive_html}"
        f"{teaching_html}"
        f"{comparison_html}"
        f"{meta_html}"
        f"{_render_verification_panel(year, row, ver, base, commit_sha)}"
        "</div>"
        "</div>"
        '<nav class="item-nav-bar" aria-label="문항 이동">'
        f"{prev_link}"
        f'<a href="../#sec-{_esc(row["section"])}">{_esc(sec_name)} 목록</a>'
        f"{next_link}</nav>"
    )

    official_src_url = cfg["source_document"]["official_page_url"]
    src_link_label = "평가원 기출 자료실 ↗" if "suneung.re.kr" in official_src_url else "공식 기출 출처 ↗"
    footer_html = (
        '<div class="footer-links">'
        '<a href="../../">홈</a>'
        f'<a href="../">{year}학년도 목차</a>'
        f'<a href="{_esc(official_src_url)}" target="_blank" rel="noopener noreferrer">{src_link_label}</a>'
        f'<a href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub</a>'
        "</div>"
        "<div>자체 해설·자체 도해 SVG 및 수학적 검증 코드 공개판 · 원문 시험지 PDF는 공식 출처에서 브라우저로 직접 표시합니다.</div>"
    )

    raw_page_title = f"{year}학년도 수능 수학 {sec_name} {row['number']}번 — {row['title']} | 공개 해설"
    idea_summary = _clean_plain_summary(row["first_idea"], max_len=85)
    ver_note = f" Lean 4·SymPy {ver['scope_label']} 검증 포함." if ver else ""
    raw_desc = (
        f"{year}학년도 수능 수학 {sec_name} {row['number']}번({row['title']}, {row['points']}점) 풀이."
        f" 첫 단서: {idea_summary}{ver_note}"
    )
    canonical_url = _canonical_dir_url(site_url, f"{year}/{short_id}")
    seo_meta = _render_seo_meta(
        title=raw_page_title,
        description=raw_desc,
        canonical_url=canonical_url,
        og_type="article",
        noindex=preview,
    )

    return _render_template(
        item_template,
        {
            "PAGE_TITLE": _esc(raw_page_title),
            "SEO_META": seo_meta,
            "BASE_PATH": base_path,
            "HOME_HREF": "../../",
            "TOP_NAV": "".join(nav_links),
            "MAIN_CONTENT": main_html,
            "FOOTER_CONTENT": footer_html,
        },
    )


def _render_section_jump_bar(cfg: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    present_codes = {r["section"] for r in rows}
    links = []
    for sec in cfg["sections"]:
        if sec["code"] not in present_codes:
            continue
        links.append(
            f'<a class="subject-jump" href="#sec-{_esc(sec["code"])}">'
            f'{_esc(sec["name"])} {sec["start_number"]}~{sec["end_number"]}</a>'
        )
    links.append('<a class="subject-jump" href="#quick-answers">빠른 정답표</a>')
    return f'<nav class="subject-jump-nav" aria-label="과목 바로가기">{"".join(links)}</nav>'


def _render_year_summary_sections(
    year: int,
    cfg: dict[str, Any],
    rows: list[dict[str, Any]],
    manifest_index: dict[str, dict[str, Any]],
    link_prefix: str,
    ver_summary: dict[str, int],
    *,
    is_home: bool = False,
    built_years: list[int] | None = None,
) -> str:
    overview = cfg.get("overview") or {}
    intro_paras = [*(overview.get("front_paragraphs") or []), *(overview.get("general_paragraphs") or [])]
    intro_html = "".join(f'<div class="prose-body">{render_prose_html(p)}</div>' for p in intro_paras)

    ver_note_inline = ""
    if (cfg.get("verification") or {}).get("enabled"):
        m2a = ver_summary.get("model_to_answer", 0)
        part = ver_summary.get("partial", 0)
        ver_note_inline = f" · 4점 검증(모형→답 {m2a} · 부분 정리 {part})"

    section_jumps = _render_section_jump_bar(cfg, rows)

    if is_home:
        years_for_cta = sorted(built_years or [year], reverse=True)
        cta_buttons = []
        if 2027 in years_for_cta:
            cta_buttons.append('<a class="btn btn-primary" href="./2027/">2027학년도 해설 읽기</a>')
            for yr in years_for_cta:
                if yr != 2027:
                    cta_buttons.append(f'<a class="btn" href="./{yr}/">{yr}학년도 해설</a>')
        else:
            first_yr = years_for_cta[0]
            cta_buttons.append(f'<a class="btn btn-primary" href="./{first_yr}/">{first_yr}학년도 해설 읽기</a>')
            for yr in years_for_cta[1:]:
                cta_buttons.append(f'<a class="btn" href="./{yr}/">{yr}학년도 해설</a>')

        hero_html = (
            '<section class="card hero-card">'
            '<h1 class="hero-title">수능 수학 공개 해설</h1>'
            f'<p class="hero-subtitle">{_esc(cfg["exam_name"])} {len(rows)}문항 풀이{ver_note_inline}</p>'
            f'<div class="hero-actions">{"".join(cta_buttons)}</div>'
            f"{section_jumps}"
            "</section>"
        )
    else:
        hero_html = (
            '<section class="card hero-card">'
            f'<h1 class="hero-title">{_esc(cfg["exam_name"])}</h1>'
            f'<p class="hero-subtitle">{_esc(cfg.get("subtitle", ""))} · 총 {len(rows)}문항{ver_note_inline}</p>'
            f"{section_jumps}"
            "</section>"
        )

    overview_details_html = ""
    if intro_html:
        overview_details_html = (
            '<details class="meta-details">'
            f"<summary><span>{year}학년도 출제 경향 및 총평</span></summary>"
            f'<div class="meta-body">{intro_html}</div>'
            "</details>"
        )

    qa_cells = []
    for r in rows:
        sid = item_short_id(r)
        ans = _format_answer_summary(r)
        diff_cls = " odd-even-diff" if r["forms"]["odd"]["official_answer"] != r["forms"]["even"]["official_answer"] else ""
        qa_cells.append(
            f'<a class="quick-answer-cell{diff_cls}" href="{_esc(link_prefix)}{_esc(sid)}/">'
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
        area_paras_list = (overview.get("area_paragraphs") or {}).get(sec["code"], [])
        area_html = ""
        if area_paras_list:
            area_inner = "".join(f'<div class="prose-body">{render_prose_html(p)}</div>' for p in area_paras_list)
            area_html = (
                '<details class="meta-details" style="margin-bottom:0.65rem;">'
                f'<summary><span>{_esc(sec["name"])} 영역 해설 요약</span></summary>'
                f'<div class="meta-body">{area_inner}</div>'
                "</details>"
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
                f'<a class="item-card-link" href="{_esc(link_prefix)}{_esc(sid)}/">'
                '<div class="item-card-top">'
                f'<span><strong>{_esc(sid)}</strong> · {r["points"]}점 · 난도 {_esc(r["difficulty"])}</span>'
                f"{fbadge}"
                "</div>"
                f'<div class="item-card-title">{_esc(r["title"])}</div>'
                f'<div style="font-size:0.81rem;color:var(--quiet);">정답 {_esc(_format_answer_summary(r))}</div>'
                "</a>"
            )
        sec_blocks.append(
            f'<section id="sec-{_esc(sec["code"])}">'
            f'<h2 class="section-heading"><span>{_esc(sec["name"])} ({sec["start_number"]}~{sec["end_number"]}번)</span>'
            f'<span style="font-size:0.84rem;color:var(--quiet);">{len(sec_rows)}문항</span></h2>'
            f"{area_html}"
            f'<div class="item-list-grid">{"".join(cards)}</div>'
            "</section>"
        )

    return (
        f"{hero_html}"
        '<section class="card" id="quick-answers">'
        '<h2 style="margin:0 0 0.25rem;font-size:1.1rem;">빠른 정답표</h2>'
        '<p style="margin:0;color:var(--quiet);font-size:0.84rem;">번호를 선택하면 해당 문항의 문제와 풀이로 바로 이동합니다. 홀수형·짝수형 정답이 다른 문항은 강조 표시됩니다.</p>'
        f'<div class="quick-answers-grid">{"".join(qa_cells)}</div>'
        "</section>"
        f'{"".join(sec_blocks)}'
        f"{overview_details_html}"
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


def _scan_forbidden_text(text: str, path: Path) -> None:
    low = text.lower()
    for token in FORBIDDEN_READER_TOKENS:
        if token in low:
            raise ValueError(f"웹 산출물에 금지된 내부 문자열({token})이 포함되었습니다: {path}")
    if ("원문" + "발췌") in text:
        raise ValueError(f"웹 산출물에 금지된 비공개 이미지 경로가 포함되었습니다: {path}")


def _is_indexable_html(path: Path) -> bool:
    if not path.is_file():
        return False
    head_chunk = path.read_text(encoding="utf-8", errors="ignore")[:2048].lower()
    return NOINDEX_MARKER not in head_chunk


def _existing_year_rows(out_path: Path, year: int, all_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    year_dir = out_path / str(year)
    found = [r for r in all_rows if (year_dir / item_short_id(r) / "index.html").is_file()]
    return found or list(all_rows)


def _render_year_index_file(
    *,
    year: int,
    cfg: dict[str, Any],
    rows: list[dict[str, Any]],
    manifest_index: dict[str, dict[str, Any]],
    ver_summary: dict[str, int],
    built_years: list[int],
    year_tpl: str,
    site_url: str,
    preview: bool,
    out_path: Path,
) -> None:
    year_nav = ['<a class="nav-pill" href="../">홈</a>']
    for yr in sorted(built_years, reverse=True):
        if yr == year:
            year_nav.append(f'<a class="nav-pill active" href="./" aria-current="page">{yr}학년도</a>')
        else:
            year_nav.append(f'<a class="nav-pill" href="../{yr}/">{yr}학년도</a>')
    year_nav.append(
        f'<a class="nav-pill" href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub</a>'
    )

    year_main = _render_year_summary_sections(
        year=year,
        cfg=cfg,
        rows=rows,
        manifest_index=manifest_index,
        link_prefix="./",
        ver_summary=ver_summary,
        is_home=False,
    )
    official_src_url = cfg["source_document"]["official_page_url"]
    src_link_label = "평가원 기출 자료실 ↗" if "suneung.re.kr" in official_src_url else "공식 기출 출처 ↗"
    year_footer = (
        '<div class="footer-links">'
        '<a href="../">홈</a>'
        f'<a href="{_esc(official_src_url)}" target="_blank" rel="noopener noreferrer">{src_link_label}</a>'
        f'<a href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub</a>'
        "</div>"
        "<div>자체 해설·자체 도해 SVG 및 수학적 검증 코드 공개판</div>"
    )

    raw_title = f"{cfg['exam_name']} — 해설 및 빠른 정답표"
    if (cfg.get("verification") or {}).get("enabled"):
        raw_desc = (
            f"{year}학년도 대학수학능력시험 수학 영역 공통·확률과 통계·미적분·기하 {len(rows)}문항의 "
            "빠른 정답표, 첫 단서, 기본 풀이, 별해와 4점 19문항 Lean 4·SymPy 검증 기록을 수록했습니다."
        )
    else:
        raw_desc = (
            f"{year}학년도 대학수학능력시험 수학 영역 공통·확률과 통계·미적분·기하 {len(rows)}문항의 "
            "빠른 정답표, 첫 단서, 단계별 기본 풀이와 성취기준 분석을 수록했습니다."
        )
    canonical_url = _canonical_dir_url(site_url, str(year))
    seo_meta = _render_seo_meta(
        title=raw_title,
        description=raw_desc,
        canonical_url=canonical_url,
        og_type="website",
        noindex=preview,
    )

    year_html = _render_template(
        year_tpl,
        {
            "PAGE_TITLE": _esc(raw_title),
            "SEO_META": seo_meta,
            "BASE_PATH": "..",
            "HOME_HREF": "../",
            "TOP_NAV": "".join(year_nav),
            "MAIN_CONTENT": year_main,
            "FOOTER_CONTENT": year_footer,
        },
    )
    year_index_file = out_path / str(year) / "index.html"
    _scan_forbidden_text(year_html, year_index_file)
    year_index_file.write_text(year_html, encoding="utf-8")


def _write_discovery_files(
    *,
    out_path: Path,
    base: Path,
    available_years: list[int],
    site_url: str,
) -> None:
    """실제 생성된 공개 경로(noindex 제외)만으로 sitemap.xml, llms.txt, robots.txt를 작성한다."""
    urls: list[str] = []
    seen: set[str] = set()

    def _add_url(u: str) -> None:
        if u not in seen:
            seen.add(u)
            urls.append(u)

    if _is_indexable_html(out_path / "index.html"):
        _add_url(_canonical_dir_url(site_url))

    indexable_years: list[int] = []
    year_built_items: dict[int, dict[str, dict[str, Any]]] = {}

    for yr in sorted(available_years, reverse=True):
        yr_index = out_path / str(yr) / "index.html"
        if not _is_indexable_html(yr_index):
            continue
        indexable_years.append(yr)
        _add_url(_canonical_dir_url(site_url, str(yr)))

        yr_data = load_year_data(yr, base)
        item_map: dict[str, dict[str, Any]] = {}
        for row in yr_data["items"]:
            sid = item_short_id(row)
            item_file = out_path / str(yr) / sid / "index.html"
            if _is_indexable_html(item_file):
                _add_url(_canonical_dir_url(site_url, f"{yr}/{sid}"))
                item_map[sid] = row
        year_built_items[yr] = item_map

    sitemap_url = f"{_normalize_site_url(site_url)}/sitemap.xml"
    url_entries = "\n".join(f"  <url><loc>{_esc(u)}</loc></url>" for u in urls)
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{url_entries}\n"
        "</urlset>\n"
    )
    sitemap_path = out_path / "sitemap.xml"
    _scan_forbidden_text(sitemap_xml, sitemap_path)
    sitemap_path.write_text(sitemap_xml, encoding="utf-8")

    # llms.txt 작성 (실제 생성된 연도 및 대표 문항만 연결)
    llms_lines = [
        "# 수능 수학 공개 해설",
        "",
        "> 대학수학능력시험 수학 영역의 문항별 첫 단서·기본 풀이·별해·심화 증명과 2027학년도 4점 19문항의 Lean 4·SymPy 검증 코드를 정리한 공개 정적 웹입니다.",
        "",
        "자체 해설·자체 도해 SVG·검증 코드는 MIT License로 공개하며, 원문 시험지 저작권은 한국교육과정평가원에 있습니다. 공개 저장소와 웹 산출물에는 원문 시험지 파일이나 지문 전체 전사를 수록하지 않으며, 문항 화면에서 공식 출처 PDF를 사용자 브라우저로 직접 읽어 표시합니다.",
        "",
    ]

    if indexable_years:
        llms_lines.append("## 학년도별 목차")
        llms_lines.append("")
        for yr in indexable_years:
            yr_cfg = load_year_config(yr, base)
            item_cnt = len(year_built_items.get(yr, {}))
            ver_desc = " (4점 19문항 Lean 4·SymPy 검증 포함)" if (yr_cfg.get("verification") or {}).get("enabled") else ""
            llms_lines.append(
                f"- [{yr}학년도 수능 수학 해설 목차]({_canonical_dir_url(site_url, str(yr))}): "
                f"{yr_cfg['exam_name']} {item_cnt}문항 빠른 정답표 및 과목별 풀이{ver_desc}"
            )
        llms_lines.append("")

    featured_candidates = [
        (2027, "COM-09", "공통 9번", "홀짝 선지 대조 및 정적분 모형 검증"),
        (2027, "COM-14", "공통 14번", "자체 도해 SVG와 단계별 좌표 풀이"),
        (2027, "PROB-30", "확률과 통계 30번", "경우 분류 풀이와 전수 열거 검증"),
        (2027, "CALC-30", "미적분 30번", "별해 및 심화 증명"),
        (2027, "GEO-30", "기하 30번", "심화 증명 및 보조정리 형식화"),
        (2026, "COM-07", "공통 7번", "홀수형·짝수형 선지 배치 전환"),
        (2026, "GEO-28", "기하 28번", "2026학년도 기출 단계별 풀이"),
    ]
    featured_lines = []
    for yr, sid, label, note in featured_candidates:
        row_obj = year_built_items.get(yr, {}).get(sid)
        if row_obj is not None:
            featured_lines.append(
                f"- [{yr}학년도 {label} · {row_obj['title']}]({_canonical_dir_url(site_url, f'{yr}/{sid}')}): {note}"
            )

    if featured_lines:
        llms_lines.append("## 대표 해설")
        llms_lines.append("")
        llms_lines.extend(featured_lines)
        llms_lines.append("")

    llms_lines.extend(
        [
            "## 검증 범위 및 라이선스",
            "",
            f"- [GitHub 저장소]({GITHUB_REPO_URL}): 정본 해설 데이터, Typst·웹 템플릿, Lean 4 및 SymPy 검증 코드",
            f"- [MIT License]({GITHUB_REPO_URL}/blob/main/LICENSE): 자체 해설·도해·코드 공개 라이선스",
            f"- [외부 출처 및 의존성 고지 (NOTICE)]({GITHUB_REPO_URL}/blob/main/NOTICE.md): 평가원·교육부 출처 경계 및 서드파티 고지",
            "- 2027학년도 4점 검증 구분: `model_to_answer`(10문항, 수학적 모형에서 최종 답까지 Lean 형식화)와 `partial`(9문항, 핵심 대수·기하 보조정리 Lean 증명 및 SymPy 검산, `formal_gap` 명시)로 범위를 구분합니다.",
            f"- [사이트맵 (sitemap.xml)]({sitemap_url}): 공개된 정적 페이지 경로 목록",
            "",
        ]
    )
    llms_txt = "\n".join(llms_lines)
    llms_path = out_path / "llms.txt"
    _scan_forbidden_text(llms_txt, llms_path)
    llms_path.write_text(llms_txt, encoding="utf-8")

    # 프로젝트 경로 산출물로서의 robots.txt (호스트 루트 정책과 구분 명시)
    robots_txt = (
        "# 안내: 크롤러의 robots.txt 규칙은 호스트 루트(https://kyu7002.github.io/robots.txt)에서만 표준 적용됩니다.\n"
        "# 이 파일은 프로젝트 경로 배포물에 포함된 참조용 산출물이며 사이트맵 URL을 연결합니다.\n"
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {sitemap_url}\n"
    )
    robots_path = out_path / "robots.txt"
    _scan_forbidden_text(robots_txt, robots_path)
    robots_path.write_text(robots_txt, encoding="utf-8")


def build_web(
    year: int,
    out_dir: Path,
    items: list[str] | None = None,
    commit_sha: str | None = None,
    base_url: str = PUBLIC_SITE_URL,
    preview: bool = False,
    root: Path | None = None,
) -> Path:
    """학년도 정본 데이터와 검증 매니페스트로부터 정적 웹 사이트를 빌드한다."""
    site_url = _normalize_site_url(base_url)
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
            base=base,
            commit_sha=resolved_sha,
            site_url=site_url,
            preview=preview,
            item_template=item_tpl,
        )
        item_out_dir = year_dir / sid
        item_out_dir.mkdir(parents=True, exist_ok=True)
        item_out_file = item_out_dir / "index.html"
        _scan_forbidden_text(item_html, item_out_file)
        item_out_file.write_text(item_html, encoding="utf-8")

    # 현재 out_path에 빌드된 학년도 집합 파악
    built_years = sorted(
        {yr for yr in available_years if yr == year or (out_path / str(yr) / "index.html").is_file()}
    )

    # 2. 현재 학년도 메인 페이지 생성 및 이미 빌드된 다른 학년도 목차의 연도 전환 네비게이션 동기화
    _render_year_index_file(
        year=year,
        cfg=cfg,
        rows=rows,
        manifest_index=manifest_index,
        ver_summary=ver_summary,
        built_years=built_years,
        year_tpl=year_tpl,
        site_url=site_url,
        preview=preview,
        out_path=out_path,
    )

    if not preview:
        for other_yr in built_years:
            if other_yr == year:
                continue
            other_index = out_path / str(other_yr) / "index.html"
            if not _is_indexable_html(other_index):
                continue
            o_cfg = load_year_config(other_yr, base)
            o_data = load_year_data(other_yr, base)
            o_rows = _existing_year_rows(out_path, other_yr, o_data["items"])
            o_manifest = _load_manifest(o_cfg, base)
            o_mindex = _index_manifest_items(o_manifest)
            _validate_manifest_for_rows(other_yr, o_cfg, o_data["items"], o_manifest, o_mindex, base)
            o_vsummary = _compute_verification_summary(o_rows, o_mindex)
            _render_year_index_file(
                year=other_yr,
                cfg=o_cfg,
                rows=o_rows,
                manifest_index=o_mindex,
                ver_summary=o_vsummary,
                built_years=built_years,
                year_tpl=year_tpl,
                site_url=site_url,
                preview=False,
                out_path=out_path,
            )

    # 3. 루트 홈 index.html 생성 (2027이 빌드되어 있으면 2027 대표, 아니면 현재 year 대표)
    primary_year = 2027 if 2027 in built_years else year
    if primary_year == year:
        p_cfg, p_rows, p_mindex, p_vsummary = cfg, rows, manifest_index, ver_summary
    else:
        p_cfg = load_year_config(primary_year, base)
        p_data = load_year_data(primary_year, base)
        p_rows = _existing_year_rows(out_path, primary_year, p_data["items"])
        p_manifest = _load_manifest(p_cfg, base)
        p_mindex = _index_manifest_items(p_manifest)
        _validate_manifest_for_rows(primary_year, p_cfg, p_data["items"], p_manifest, p_mindex, base)
        p_vsummary = _compute_verification_summary(p_rows, p_mindex)

    root_nav = []
    for yr in sorted(built_years, reverse=True):
        root_nav.append(f'<a class="nav-pill" href="./{yr}/">{yr}학년도</a>')
    root_nav.append(
        f'<a class="nav-pill" href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub</a>'
    )

    root_main = _render_year_summary_sections(
        year=primary_year,
        cfg=p_cfg,
        rows=p_rows,
        manifest_index=p_mindex,
        link_prefix=f"./{primary_year}/",
        ver_summary=p_vsummary,
        is_home=True,
        built_years=built_years,
    )
    root_footer = (
        '<div class="footer-links">'
        + "".join(f'<a href="./{yr}/">{yr}학년도 해설</a>' for yr in sorted(built_years, reverse=True))
        + f'<a href="{_esc(GITHUB_REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub</a>'
        + "</div>"
        "<div>자체 해설·자체 도해 SVG·Lean 4 &amp; SymPy 검증 공개판</div>"
    )

    years_label = "·".join(f"{yr}" for yr in sorted(built_years, reverse=True)) + "학년도"
    root_title = f"수능 수학 공개 해설 — {p_cfg['exam_name']}"
    root_desc = (
        f"{years_label} 대학수학능력시험 수학 영역 공통·확률과 통계·미적분·기하 전 문항의 "
        "첫 단서, 기본 풀이, 별해, 심화 증명과 Lean 4·SymPy 검증 범위를 제공하는 공개 해설입니다."
    )
    root_canonical = _canonical_dir_url(site_url)
    root_seo_meta = _render_seo_meta(
        title=root_title,
        description=root_desc,
        canonical_url=root_canonical,
        og_type="website",
        noindex=preview,
    )

    root_html = _render_template(
        index_tpl,
        {
            "PAGE_TITLE": _esc(root_title),
            "SEO_META": root_seo_meta,
            "BASE_PATH": ".",
            "HOME_HREF": "./",
            "TOP_NAV": "".join(root_nav),
            "MAIN_CONTENT": root_main,
            "FOOTER_CONTENT": root_footer,
        },
    )
    root_index_file = out_path / "index.html"
    _scan_forbidden_text(root_html, root_index_file)
    root_index_file.write_text(root_html, encoding="utf-8")

    # 4. 공개 빌드일 때만 sitemap.xml, llms.txt, robots.txt 생성 (미리보기는 제외)
    if not preview:
        _write_discovery_files(
            out_path=out_path,
            base=base,
            available_years=available_years,
            site_url=site_url,
        )
    elif (out_path / "sitemap.xml").is_file():
        # 동일 디렉터리에 기존 공개 사이트맵이 있던 경우에도 noindex 미리보기 경로가 섞이지 않도록 재계산
        _write_discovery_files(
            out_path=out_path,
            base=base,
            available_years=available_years,
            site_url=site_url,
        )

    return out_path
