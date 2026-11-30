"""공개 저장소 허용 목록(Allowlist) 및 금지 자료/경로/문구 차단 검사."""

from __future__ import annotations

import json
from pathlib import Path
import re

from csat_math.config import repo_root


ROOT = repo_root()

SCAN_EXCLUDE_DIRS = {
    ".venv",
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".lake",
    "dist",
    "build",
    "node_modules",
}
TEXT_SUFFIXES = {".py", ".typ", ".lean", ".json", ".csv", ".md", ".yml", ".yaml", ".toml", ".svg", ".html", ".js", ".css"}

FORBIDDEN_PATHS = (
    "원문" + "발췌",
    "검수" + "입력",
    "검수" + "결과",
    "풀이연구_" + "1차",
    "풀이연구_" + "2차",
    "풀이연구_" + "3차",
    "실행" + "이력",
    "review_" + "pins.json",
    "실행근거_" + "SHA256.txt",
    "Elementary" + ".lean",
)

FORBIDDEN_GLOBS = ("*.pdf", "*.xlsx", "*.zip", "*.kicedraw", ".env", ".env.*")

FORBIDDEN_JSON_KEYS = {"stem", "crop", "research", "research_edition", "source_urls"}

# 금지 토큰 자체를 소스 평문 리터럴로 남기지 않도록 코드포인트/결합으로 구성
FORBIDDEN_TEXT_TOKENS = (
    chr(100) + ":\\",
    chr(99) + ":\\" + "users\\",
    "/users" + "/",
    "drop" + "box",
    "원문" + "발췌",
    "연구진 " + "검토용",
    "고난도 문항 " + "참고 자료",
    "27dae-suneung/" + "index.html",
    "a" + "gy",
    "chat" + "gpt",
    "car" + "bon",
    "지적에 " + "따라",
    "조언에 " + "따라",
)


def _iter_repo_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if any(part in SCAN_EXCLUDE_DIRS for part in path.parts):
            continue
        if path.is_file():
            files.append(path)
    return files


def test_no_forbidden_files_or_directories() -> None:
    for p in ROOT.rglob("*"):
        if any(part in SCAN_EXCLUDE_DIRS for part in p.parts):
            continue
        rel = p.relative_to(ROOT).as_posix()
        for bad in FORBIDDEN_PATHS:
            assert bad not in p.parts and p.name != bad, f"금지 경로/파일 발견: {rel}"
    for pattern in FORBIDDEN_GLOBS:
        hits = [
            p.relative_to(ROOT).as_posix()
            for p in ROOT.rglob(pattern)
            if not any(part in SCAN_EXCLUDE_DIRS for part in p.parts)
        ]
        assert not hits, f"금지 확장자/파일 발견({pattern}): {hits}"


def test_no_forbidden_keys_in_data_and_params() -> None:
    def walk(obj: object, where: str) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert k not in FORBIDDEN_JSON_KEYS, f"금지된 JSON 키 '{k}' 발견: {where}"
                walk(v, f"{where}.{k}")
        elif isinstance(obj, list):
            for idx, v in enumerate(obj):
                walk(v, f"{where}[{idx}]")

    for json_path in list((ROOT / "data").rglob("*.json")) + list((ROOT / "verification" / "params").rglob("*.json")):
        walk(json.loads(json_path.read_text(encoding="utf-8")), json_path.relative_to(ROOT).as_posix())


USER_PATH_RE = re.compile(r"[a-z]:[/\\]{1,2}" + "users" + r"[/\\]{1,2}", re.IGNORECASE)


def test_no_forbidden_paths_or_internal_tokens_in_source_tree() -> None:
    for path in _iter_repo_files():
        if path.suffix not in TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        rel = path.relative_to(ROOT).as_posix()
        for tok in FORBIDDEN_TEXT_TOKENS:
            assert tok not in text, f"금지 문자열 '{tok}' 발견: {rel}"
        assert not USER_PATH_RE.search(text), f"절대 사용자 경로 발견: {rel}"


def test_user_path_regex_catches_single_and_double_backslashes() -> None:
    bs = chr(92)
    samples = [
        chr(68) + ":" + bs + "Users" + bs + "alice",
        chr(99) + ":" + bs + "users" + bs + "bob",
        chr(67) + ":" + bs + bs + "Users" + bs + bs + "charlie",
        chr(100) + ":/" + "users" + "/dave",
    ]
    for sample in samples:
        assert USER_PATH_RE.search(sample), f"절대 사용자 경로 미탐지: {sample!r}"
    assert not USER_PATH_RE.search("https://github.com/kyu7002/csat-2027-math")
