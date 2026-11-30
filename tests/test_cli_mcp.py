"""공용 CLI (`csat-math`) 및 읽기 전용 최소 MCP 서버 E2E 테스트."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from csat_math.config import repo_root


ROOT = repo_root()


def test_cli_verify_and_preview(tmp_path: Path) -> None:
    # 1. verify 단일 문항은 실저장소 manifest_2027.json을 덮어쓰지 않도록 격리 복사본에서 실행
    iso_repo = tmp_path / "iso_repo"
    iso_repo.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "pyproject.toml", iso_repo / "pyproject.toml")
    ignore_cache = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
    for rel_dir in ("src", "configs", "data", "assets", "verification"):
        shutil.copytree(ROOT / rel_dir, iso_repo / rel_dir, ignore=ignore_cache)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(iso_repo / "src")

    out_json = tmp_path / "verify_com10.json"
    proc_v = subprocess.run(
        [sys.executable, "-m", "csat_math.cli", "verify", "--year", "2027", "--item", "COM-10", "--output", str(out_json)],
        cwd=iso_repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    payload = json.loads(proc_v.stdout)
    assert payload["status"] == "passed"
    assert payload["checked_items"] == ["COM-10"]
    assert payload["verification"]["checked_items"] == ["COM-10"]
    assert out_json.is_file()
    out_data = json.loads(out_json.read_text(encoding="utf-8"))
    assert out_data["checked_items"] == ["COM-10"]

    # 2. preview 2026 선택 문항
    preview_dir = tmp_path / "preview2026"
    proc_p = subprocess.run(
        [
            sys.executable,
            "-m",
            "csat_math.cli",
            "preview",
            "--year",
            "2026",
            "--item",
            "COM-04",
            "--item",
            "PROB-29",
            "--item",
            "GEO-28",
            "--format",
            "print",
            "--out",
            str(preview_dir),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    p_data = json.loads(proc_p.stdout)
    assert p_data["outputs"]["print"]["qa"]["items"] == 3
    assert (preview_dir / "csat-2026-preview-print.pdf").is_file()


def test_readonly_mcp_server_stdio_e2e() -> None:
    async def _run() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "csat_math.cli", "mcp"],
            cwd=str(ROOT),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools_res = await session.list_tools()
                tool_names = {t.name for t in tools_res.tools}
                assert tool_names == {"list_years", "list_items", "get_item", "get_verification_scope"}

                years_res = await session.call_tool("list_years", {})
                assert "2027" in str(years_res.content) and "2026" in str(years_res.content)

                items_res = await session.call_tool("list_items", {"year": 2026, "section": "GEO"})
                assert "GEO-28" in str(items_res.content)

                item_res = await session.call_tool("get_item", {"year": 2027, "item_id": "COM-09"})
                item_text = str(item_res.content)
                assert "CSAT-2027-MATH-COM-09" in item_text
                assert '"stem"' not in item_text

                scope_res = await session.call_tool("get_verification_scope", {"year": 2027, "item_id": "GEO-30"})
                scope_text = str(scope_res.content)
                assert "partial" in scope_text
                assert "q30_plane_distance_squared" in scope_text

    asyncio.run(_run())
