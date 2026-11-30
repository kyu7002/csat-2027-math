"""Typst 2단 인쇄 PDF 및 모바일 PDF 조판·링크·가터 QA 테스트."""

from __future__ import annotations

import os
from pathlib import Path
import shutil

import pytest

from csat_math.config import load_year_config, load_year_data, repo_root
from csat_math.typst_builder import build_pdfs


def test_2027_print_and_mobile_pdf_qa(tmp_path: Path) -> None:
    cfg27 = load_year_config(2027)
    d27 = load_year_data(2027)
    d26 = load_year_data(2026)

    res = build_pdfs(cfg27, d27, tmp_path, fmt="all", prev_data=d26, verify=True)

    p_qa = res["print"]["qa"]
    assert p_qa["items"] == 46
    assert p_qa["official_refs"] == 46
    assert p_qa["uri_links_checked"] == 184
    assert p_qa["equal_images"] == 17
    assert p_qa["equal_equations"] > 2000
    assert len(p_qa["proof_pages"]) == 6

    m_qa = res["mobile"]["qa"]
    assert m_qa["items"] == 46
    assert m_qa["official_refs"] == 46
    assert m_qa["uri_links_checked"] == 184
    assert len(m_qa["proof_pages"]) == 6


def test_build_pdfs_survives_winerror32_cleanup_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """스테이징 디렉터리 정리 중 [WinError 32] 잠금이 발생해도 성공한 PDF 빌드가 실패하지 않아야 한다."""
    base = repo_root()
    iso = tmp_path / "iso_typst"
    iso.mkdir()
    (iso / "pyproject.toml").write_text((base / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    for rel in ("configs", "data", "assets", "templates"):
        shutil.copytree(base / rel, iso / rel)

    cfg27 = load_year_config(2027, iso)
    d27 = load_year_data(2027, iso)
    out_dir = tmp_path / "out"

    orig_unlink = os.unlink
    orig_rmdir = os.rmdir
    orig_path_rmdir = Path.rmdir

    def _winerr32() -> PermissionError:
        return PermissionError(
            13,
            "The process cannot access the file because it is being used by another process",
            None,
            32,
        )

    def locked_unlink(path: object, *args: object, **kwargs: object) -> None:
        if "csat-typst-" in str(path):
            raise _winerr32()
        orig_unlink(path, *args, **kwargs)  # type: ignore[arg-type]

    def locked_rmdir(path: object, *args: object, **kwargs: object) -> None:
        s = str(path)
        if "csat-typst-" in s or Path(s) == iso / "build":
            raise _winerr32()
        orig_rmdir(path, *args, **kwargs)  # type: ignore[arg-type]

    def locked_path_rmdir(self: Path) -> None:
        if "csat-typst-" in str(self) or self == iso / "build":
            raise _winerr32()
        orig_path_rmdir(self)

    with monkeypatch.context() as mp:
        mp.setattr(os, "unlink", locked_unlink)
        mp.setattr(os, "rmdir", locked_rmdir)
        mp.setattr(Path, "rmdir", locked_path_rmdir)
        mp.setattr("csat_math.typst_builder.time.sleep", lambda _sec: None)

        res = build_pdfs(
            cfg27,
            d27,
            out_dir,
            fmt="mobile",
            item_ids=["COM-09"],
            root=iso,
            verify=False,
        )

    assert Path(res["mobile"]["pdf"]).is_file()
    assert len(res["mobile"]["sha256"]) == 64


def test_2027_calc30_and_cross_section_preview_print_qa(tmp_path: Path) -> None:
    """D1 회귀: spread_methods가 있는 CALC-30 단독 및 교차 섹션 인쇄 preview QA가 통과해야 한다."""
    cfg27 = load_year_config(2027)
    d27 = load_year_data(2027)

    cases = [
        (["CALC-30"], 1, 1),
        (["COM-05", "CALC-30"], 2, 1),
        (["COM-20", "GEO-30"], 2, 2),
    ]
    for idx, (selected, expected_items, expected_proofs) in enumerate(cases):
        out_dir = tmp_path / f"preview_{idx}"
        res = build_pdfs(cfg27, d27, out_dir, fmt="print", item_ids=selected, verify=True)
        qa = res["print"]["qa"]
        assert Path(res["print"]["pdf"]).is_file()
        assert qa["items"] == expected_items
        assert qa["official_refs"] == expected_items
        assert len(qa["proof_pages"]) == expected_proofs


def test_build_pdfs_removes_empty_preexisting_build_dir(tmp_path: Path) -> None:
    """build/ 디렉터리가 사전에 빈 상태로 존재해도 빌드 종료 시 깔끔히 제거되고, 비공백 파일은 보존된다."""
    base = repo_root()
    iso = tmp_path / "iso_empty_build"
    iso.mkdir()
    (iso / "pyproject.toml").write_text((base / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    for rel in ("configs", "data", "assets", "templates"):
        shutil.copytree(base / rel, iso / rel)

    cfg27 = load_year_config(2027, iso)
    d27 = load_year_data(2027, iso)

    build_dir = iso / "build"
    build_dir.mkdir()
    res1 = build_pdfs(
        cfg27,
        d27,
        tmp_path / "out_empty",
        fmt="mobile",
        item_ids=["COM-09"],
        root=iso,
        verify=False,
    )
    assert Path(res1["mobile"]["pdf"]).is_file()
    assert not build_dir.exists(), "사전 존재한 빈 build/ 디렉터리가 제거되지 않음"

    build_dir.mkdir()
    keep_file = build_dir / "keep.txt"
    keep_file.write_text("preserve", encoding="utf-8")
    res2 = build_pdfs(
        cfg27,
        d27,
        tmp_path / "out_keep",
        fmt="mobile",
        item_ids=["COM-09"],
        root=iso,
        verify=False,
    )
    assert Path(res2["mobile"]["pdf"]).is_file()
    assert keep_file.is_file(), "비어 있지 않은 build/ 내 기존 파일이 삭제됨"
