"""공용 CLI: `csat-math {verify|preview|build|mcp}`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from csat_math.config import (
    item_short_id,
    list_years,
    load_standards,
    load_year_config,
    load_year_data,
    repo_root,
    resolve_items,
    validate_year_data,
)
from csat_math.typst_builder import build_pdfs
from csat_math.verifier import verify_year


def _invoke_web_builder(
    year: int,
    out_dir: Path,
    commit_sha: str | None = None,
    item_ids: list[str] | None = None,
    preview: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    """M3 `web_builder` 모듈 연동 훅 (lazy import)."""
    try:
        from csat_math import web_builder  # type: ignore[attr-defined]
    except ImportError as exc:
        raise RuntimeError(
            "정적 웹 빌더(`csat_math.web_builder`)가 아직 구성되지 않았습니다. "
            "`--format print` 또는 `--format mobile`을 사용하십시오."
        ) from exc

    site_dir = out_dir / "site"
    if hasattr(web_builder, "build_web"):
        res = web_builder.build_web(
            year=year,
            out_dir=site_dir,
            items=item_ids,
            commit_sha=commit_sha,
            preview=preview,
            root=root,
        )
        return {"site_dir": str(res)}
    if hasattr(web_builder, "build_site"):
        res = web_builder.build_site(
            year=year,
            out_dir=site_dir,
            items=item_ids,
            commit_sha=commit_sha,
            preview=preview,
            root=root,
        )
        return {"site_dir": str(res)}
    raise RuntimeError("csat_math.web_builder에 build_web 또는 build_site 진입점이 없습니다.")


def _run_build_or_preview(args: argparse.Namespace, is_preview: bool) -> dict[str, Any]:
    base = repo_root()
    cfg = load_year_config(args.year, base)
    data = load_year_data(args.year, base)
    standards = load_standards(cfg, base)
    raw_items = getattr(args, "item", None)
    selected_ids = [item_short_id(r) for r in resolve_items(data, raw_items)] if raw_items else None

    validate_year_data(cfg, data, standards, item_ids=selected_ids, root=base)

    prev_data = None
    if cfg.get("comparison_year") is not None and selected_ids is None:
        prev_data = load_year_data(cfg["comparison_year"], base)

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = (base / out_dir).resolve()

    summary: dict[str, Any] = {
        "command": "preview" if is_preview else "build",
        "exam_year": args.year,
        "items": selected_ids or "all",
        "outputs": {},
    }
    fmt = args.format
    if fmt in ("print", "mobile", "all"):
        typst_fmt = "all" if fmt == "all" else fmt
        pdf_res = build_pdfs(
            cfg=cfg,
            data=data,
            out_dir=out_dir,
            fmt=typst_fmt,
            prev_data=prev_data,
            item_ids=selected_ids,
            root=base,
            verify=not args.no_verify,
        )
        summary["outputs"].update(pdf_res)

    if fmt in ("web", "all"):
        summary["outputs"]["web"] = _invoke_web_builder(
            year=args.year,
            out_dir=out_dir,
            commit_sha=getattr(args, "commit_sha", None),
            item_ids=selected_ids,
            preview=is_preview,
            root=base,
        )
    return summary


def build_parser() -> argparse.ArgumentParser:
    available_years = list_years()
    default_year = 2027 if 2027 in available_years else available_years[-1]

    parser = argparse.ArgumentParser(
        prog="csat-math",
        description="수능 수학 공개 해설·Typst PDF·웹·Lean/SymPy 검증 공용 CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify", help="정본 데이터 및 4점 Lean/SymPy/분수 검증 실행")
    p_verify.add_argument("--year", type=int, default=default_year, choices=available_years)
    p_verify.add_argument("--item", action="append", help="검증할 문항 ID (예: COM-10). 여러 번 지정 가능")
    p_verify.add_argument("--lean", action="store_true", help="WSL/Linux Lean 4.19.0 컴파일 및 공리 감사 포함")
    p_verify.add_argument("--changed-only", action="store_true", help="의존성 해시가 변경/stale인 문항만 재검증")
    p_verify.add_argument("--lean-installation", default="/opt/csat2027-lean", help="Lean/Mathlib 설치 경로")
    p_verify.add_argument("--output", type=Path, help="검증 결과 요약 JSON 저장 경로")

    p_preview = sub.add_parser("preview", help="선택 문항 또는 특정 학년도 미리보기 빌드")
    p_preview.add_argument("--year", type=int, default=default_year, choices=available_years)
    p_preview.add_argument("--item", action="append", help="미리보기할 문항 ID (예: GEO-28). 여러 번 지정 가능")
    p_preview.add_argument("--format", default="print", choices=["print", "mobile", "web", "all"])
    p_preview.add_argument("--out", default="dist/preview", help="출력 디렉터리")
    p_preview.add_argument("--no-verify", action="store_true", help="PDF 사후 조판 QA 생략")

    p_build = sub.add_parser("build", help="학년도 전체 공개본(인쇄/모바일 PDF 및 정적 웹) 빌드")
    p_build.add_argument("--year", type=int, default=default_year, choices=available_years)
    p_build.add_argument("--item", action="append", help="선택 문항만 빌드할 때 지정 (미지정 시 전체 문항)")
    p_build.add_argument("--format", default="print", choices=["print", "mobile", "web", "all"])
    p_build.add_argument("--commit-sha", help="웹 4점 소스 링크에 연결할 Git 커밋 SHA")
    p_build.add_argument("--out", default="dist", help="출력 디렉터리")
    p_build.add_argument("--no-verify", action="store_true", help="PDF 사후 조판 QA 생략")

    sub.add_parser("mcp", help="읽기 전용 최소 stdio MCP 서버 실행")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "verify":
        res = verify_year(
            year=args.year,
            item_ids=args.item,
            run_lean=args.lean,
            changed_only=args.changed_only,
            output_path=args.output,
            lean_installation=args.lean_installation,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
        return 0 if res.get("status") == "passed" else 1

    if args.command == "preview":
        res = _run_build_or_preview(args, is_preview=True)
        print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
        return 0

    if args.command == "build":
        res = _run_build_or_preview(args, is_preview=False)
        print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
        return 0

    if args.command == "mcp":
        from csat_math.mcp_server import run_stdio

        run_stdio()
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
