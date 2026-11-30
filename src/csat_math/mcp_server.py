"""읽기 전용 최소 stdio MCP 서버 (외부 네트워크·쓰기·배포 권한 없음)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from csat_math.config import (
    item_short_id,
    list_years as _list_years,
    load_year_config,
    load_year_data,
    repo_root,
    resolve_items,
)

mcp = MCPServer("csat-math-readonly")


def _load_manifest(cfg: dict[str, Any], base: Path) -> dict[str, Any] | None:
    ver = cfg.get("verification") or {}
    manifest_rel = ver.get("manifest")
    if not ver.get("enabled") or not manifest_rel:
        return None
    manifest_path = base / manifest_rel
    if not manifest_path.is_file():
        return None
    return json.loads(manifest_path.read_text(encoding="utf-8"))


@mcp.tool()
def list_years() -> list[dict[str, Any]]:
    """지원하는 학년도 설정 요약 목록을 반환한다 (읽기 전용)."""
    base = repo_root()
    out = []
    for y in _list_years(base):
        cfg = load_year_config(y, base)
        out.append({
            "exam_year": cfg["exam_year"],
            "exam_name": cfg["exam_name"],
            "pdf_viewer_mode": cfg["source_document"]["pdf_viewer_mode"],
            "verification_enabled": bool((cfg.get("verification") or {}).get("enabled")),
            "comparison_year": cfg.get("comparison_year"),
        })
    return out


@mcp.tool()
def list_items(
    year: int = 2027,
    section: str | None = None,
    points: int | None = None,
) -> list[dict[str, Any]]:
    """지정 학년도의 문항 요약 목록을 조회한다 (읽기 전용)."""
    base = repo_root()
    cfg = load_year_config(year, base)
    data = load_year_data(year, base)
    manifest = _load_manifest(cfg, base)
    m_items = (manifest or {}).get("items", {})

    rows = []
    for r in data["items"]:
        if section and r["section"] != section:
            continue
        if points is not None and r["points"] != points:
            continue
        sid = item_short_id(r)
        m_info = m_items.get(sid)
        rows.append({
            "item_id": sid,
            "id": r["id"],
            "section": r["section"],
            "number": r["number"],
            "title": r["title"],
            "points": r["points"],
            "difficulty": r["difficulty"],
            "response_type": r["response_type"],
            "formal_class": m_info["formal_class"] if m_info else None,
            "alternatives_count": len(r.get("alternatives") or []),
            "has_deep_dive": bool(r.get("deep_dive")),
        })
    return rows


@mcp.tool()
def get_item(year: int, item_id: str) -> dict[str, Any]:
    """특정 문항의 공개 해설 정본 데이터와 검증 메타를 조회한다 (원문 stem 미포함, 읽기 전용)."""
    base = repo_root()
    cfg = load_year_config(year, base)
    data = load_year_data(year, base)
    row = resolve_items(data, [item_id])[0]
    sid = item_short_id(row)
    manifest = _load_manifest(cfg, base)
    verification = (manifest or {}).get("items", {}).get(sid)
    return {
        "exam_year": year,
        "item_id": sid,
        "item": row,
        "verification": verification,
    }


@mcp.tool()
def get_verification_scope(year: int = 2027, item_id: str | None = None) -> dict[str, Any]:
    """4점 문항의 형식·기호 검증 범위(model_to_answer vs partial), 가정, Lean 정리, 별해 주장을 조회한다."""
    base = repo_root()
    cfg = load_year_config(year, base)
    manifest = _load_manifest(cfg, base)
    if manifest is None:
        return {
            "exam_year": year,
            "verification_enabled": False,
            "message": f"{year}학년도는 4점 형식/기호 검증 매니페스트가 비활성화되어 있습니다.",
        }
    if item_id is not None:
        data = load_year_data(year, base)
        sid = item_short_id(resolve_items(data, [item_id])[0])
        entry = manifest["items"].get(sid)
        if entry is None:
            return {
                "exam_year": year,
                "item_id": sid,
                "in_four_point_scope": False,
                "message": f"{sid}는 4점 형식 검증 대상이 아닙니다.",
            }
        return {"exam_year": year, "item_id": sid, "in_four_point_scope": True, **entry}
    return {
        "exam_year": year,
        "status": manifest["status"],
        "summary": manifest["summary"],
        "items": {
            k: {
                "formal_class": v["formal_class"],
                "exact_math_answer": v["exact_math_answer"],
                "assumptions": v["assumptions"],
                "formal_gap": v["formal_gap"],
                "primary_theorems": [t["name"] for t in v["primary_theorems"]],
                "alternatives_count": len(v["alternatives_claims"]),
                "status": v["status"],
            }
            for k, v in manifest["items"].items()
        },
        "alternatives_claims": manifest["alternatives_claims"],
    }


def run_stdio() -> None:
    """stdio 전송으로 읽기 전용 MCP 서버를 실행한다."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    run_stdio()
