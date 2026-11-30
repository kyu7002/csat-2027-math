"""Shared Opaque-Box E2E fixtures, marker registration, and Fail-Closed helpers.

IMPORTANT:
- Do NOT create tests/e2e/pytest.ini (conflicts with root pyproject.toml / rootpath).
- Top-level imports use Python stdlib + pytest only.
- NEVER use pytest skip; missing M2/M3 artifacts or tools MUST pytest.fail("Fail-Closed: ...").
- NEVER import csat_math directly (Opaque-Box constraint).
"""
from __future__ import annotations

import contextlib
import hashlib
import http.server
import json
import os
import queue
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Iterator

import pytest

E2E_DIR = Path(__file__).resolve().parent
REPO_ROOT = E2E_DIR.parents[1]

MARKERS: list[str] = [
    "tier1: Feature coverage tests (one feature at a time)",
    "tier2: Boundary, negative, and corner case tests",
    "tier3: Cross-feature pairwise combination tests",
    "tier4: End-to-end real-world scenario tests",
    "tier5: Phase 2 적대적 커버리지 강화 테스트",
    "f1: F1 46-item independent audit packets & hash/evidence verification",
    "f2: F2 Canonical public data integrity & stem/crop exclusion",
    "f3: F3 Year-config separation & shared csat-math CLI",
    "f4: F4 2026 exam template reusability & compatibility",
    "f5: F5 4-point 19-item Lean/SymPy/fraction verification",
    "f6: F6 Print A4 2-column PDF & mobile PDF build and QA",
    "f7: F7 Public static web & lazy KICE PDF.js viewer",
    "f8: F8 Local SKILL.md & read-only stdio MCP server",
    "f9: F9 E2E self-validation & incremental stale propagation",
    "f10: F10 Documentation, licenses, allowlist & GitHub Actions workflows",
    "requires_browser: Requires Playwright Chromium browser execution",
    "requires_typst: Requires Typst CLI and PyMuPDF/Pillow QA",
    "requires_lean: Requires WSL/Linux Lean 4.19.0 + Mathlib toolchain",
    "requires_network: Optional live external network verification (--live-network)",
    "requires_local_audit: Requires local M1 private audit packet outside public repo",
    "requires_m1_complete: Requires all 46 M1 audit result JSON files",
]


def pytest_configure(config: pytest.Config) -> None:
    """Register E2E markers and ensure E2E_DIR is importable under importlib mode."""
    e2e_str = str(E2E_DIR)
    if e2e_str not in sys.path:
        sys.path.insert(0, e2e_str)
    for line in MARKERS:
        config.addinivalue_line("markers", line)


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register optional --live-network flag for live KICE CDN checks."""
    parser.addoption(
        "--live-network",
        action="store_true",
        default=False,
        help="Also test against live external KICE CDN URLs in addition to local CORS mock",
    )


def fail_closed(reason: str) -> None:
    """Immediately fail without skipping when required artifacts or tools are missing."""
    pytest.fail(f"Fail-Closed: {reason}", pytrace=False)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_audit_root() -> Path:
    """Locate local M1 audit directory via CSAT_AUDIT_ROOT env or REPO_ROOT.parent."""
    env_val = os.environ.get("CSAT_AUDIT_ROOT")
    if env_val:
        root = Path(env_val)
    else:
        root = REPO_ROOT.parent
    if not (root / "문항목록.json").is_file():
        fail_closed(f"로컬 M1 검수 기준 파일(문항목록.json) 미존재: {root}")
    return root


def require_repo_artifact(rel_path: str | Path, base: Path | None = None) -> Path:
    """Assert a required repository artifact exists; otherwise fail closed."""
    target = (base or REPO_ROOT) / rel_path
    if not target.exists():
        fail_closed(f"필수 공개저장소 산출물 누락 ({rel_path}) — M2/M3 미구현 또는 누락")
    return target


def require_module(mod_name: str) -> Any:
    """Lazy-import optional runtime dependency or fail closed."""
    import importlib

    try:
        return importlib.import_module(mod_name)
    except Exception as exc:  # noqa: BLE001
        fail_closed(f"필수 테스트 런타임 패키지 '{mod_name}' 임포트 실패: {exc}")


def find_uv_executable() -> str:
    """Find uv executable on PATH or standard user local bin."""
    found = shutil.which("uv")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / ("uv.exe" if os.name == "nt" else "uv")
    if candidate.is_file():
        return str(candidate)
    fail_closed("uv 실행기를 찾을 수 없습니다.")
    return "uv"


def find_venv_python(repo: Path) -> Path | None:
    """Return path to repo's .venv Python if present."""
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python"):
        p = repo / rel
        if p.is_file():
            return p
    return None


def _cli_base_cmd(repo: Path) -> tuple[list[str], dict[str, str]]:
    """Build subprocess command and env for invoking csat-math CLI in repo or isolated copy."""
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    # Prefer isolated repo's own src with REPO_ROOT/.venv python when running in tmp_path
    if repo.resolve() != REPO_ROOT.resolve():
        venv_py = find_venv_python(REPO_ROOT)
        if venv_py is not None:
            env["PYTHONPATH"] = str(repo / "src")
            return [str(venv_py), "-m", "csat_math.cli"], env

    uv_exe = find_uv_executable()
    cmd = [uv_exe, "run"]
    if (repo / ".venv").exists():
        cmd.append("--no-sync")
    cmd.extend(["csat-math"])
    return cmd, env


def ensure_cli_available(repo: Path | None = None) -> None:
    """Verify csat-math CLI entrypoint exists and responds to --help; else fail closed."""
    target_repo = repo or REPO_ROOT
    require_repo_artifact("pyproject.toml", target_repo)
    require_repo_artifact("src/csat_math/cli.py", target_repo)
    base_cmd, env = _cli_base_cmd(target_repo)
    proc = subprocess.run(
        [*base_cmd, "--help"],
        cwd=str(target_repo),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    if proc.returncode != 0:
        fail_closed(
            f"csat-math CLI 실행 불가 (rc={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )


def run_cli(
    args: list[str],
    cwd: Path | None = None,
    timeout: int = 180,
    require_available: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run `csat-math <args>` as an Opaque-Box subprocess."""
    target_repo = cwd or REPO_ROOT
    if require_available:
        ensure_cli_available(target_repo)
    base_cmd, env = _cli_base_cmd(target_repo)
    return subprocess.run(
        [*base_cmd, *args],
        cwd=str(target_repo),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def create_isolated_repo(tmp_path: Path, name: str = "repo") -> Path:
    """Create a clean isolated copy of REPO_ROOT under tmp_path without .venv/dist/build."""
    dest = tmp_path / name
    ignore_names = {
        ".venv",
        "dist",
        "build",
        "site",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".lake",
        ".git",
        "tests",
    }

    def _ignore(_dir: str, entries: list[str]) -> set[str]:
        return {e for e in entries if e in ignore_names or e.endswith(".pyc")}

    shutil.copytree(REPO_ROOT, dest, ignore=_ignore)
    return dest


def load_yaml_file(path: Path) -> dict[str, Any]:
    """Load YAML via PyYAML if installed, or fall back to minimal safe check."""
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore[import-not-found]

        data = yaml.safe_load(text)
        if not isinstance(data, dict):
            fail_closed(f"YAML 루트가 dict가 아닙니다: {path}")
        return data
    except ModuleNotFoundError:
        # Lightweight structural fallback when PyYAML is absent
        if not text.strip():
            fail_closed(f"빈 YAML 파일: {path}")
        return {"__raw__": text}


def check_typst_available() -> str:
    """Verify Typst CLI is available, else fail closed."""
    typst_exe = shutil.which("typst")
    if typst_exe:
        return typst_exe
    win_candidate = (
        Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "typst.exe"
    )
    if win_candidate.is_file():
        return str(win_candidate)
    fail_closed("typst CLI를 찾을 수 없습니다.")
    return "typst"


def check_wsl_lean_available() -> None:
    """Verify WSL Lean 4.19.0 environment is reachable, else fail closed."""
    if os.name == "nt":
        cmd = [
            "wsl",
            "-e",
            "bash",
            "-lc",
            'export ELAN_HOME=/opt/csat2027-lean/elan PATH="/opt/csat2027-lean/elan/bin:$PATH"; lean --version',
        ]
    else:
        cmd = ["lean", "--version"]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except FileNotFoundError:
        fail_closed("Lean/WSL 실행 환경을 찾을 수 없습니다.")
        return
    if proc.returncode != 0 or "4.19.0" not in proc.stdout:
        fail_closed(
            f"Lean 4.19.0 환경 확인 실패 (rc={proc.returncode}): {proc.stdout} {proc.stderr}"
        )


@contextlib.contextmanager
def serve_static_dir(directory: Path) -> Iterator[str]:
    """Serve a directory over 127.0.0.1 ephemeral port for Playwright E2E."""
    if not directory.is_dir():
        fail_closed(f"정적 웹 디렉터리 미존재: {directory}")

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    class ReusableThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    server = ReusableThreadingServer(("127.0.0.1", 0), QuietHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def _build_mock_kice_pdf_bytes(variant: str = "kice27") -> bytes:
    """Generate mock official PDFs matching 2027 combined (40p) or 2026 split (20p) coordinates."""
    fitz = require_module("pymupdf")
    doc = fitz.open()
    total_pages = 20 if variant.startswith("ebsi26_") else 40
    is_even_split = variant == "ebsi26_even"
    for p in range(1, total_pages + 1):
        page = doc.new_page(width=842, height=1191)
        if variant.startswith("ebsi26_"):
            label = f"EBSI 2026 {'EVEN' if is_even_split else 'ODD'} PAGE {p:02d}"
        else:
            label = f"KICE MOCK PAGE {p:02d}"
            if p == 2:
                label = "ODD FORM PAGE 02 (COM-07)"
            elif p == 3:
                label = "ODD FORM PAGE 03 (COM-09)"
            elif p == 22:
                label = "EVEN FORM PAGE 22 (COM-07)"
            elif p == 23:
                label = "EVEN FORM PAGE 23 (COM-09)"
        stroke_col = (0.75, 0.15, 0.15) if is_even_split else (0.1, 0.2, 0.7)
        y_shift = 28 if is_even_split else 0
        page.draw_rect(fitz.Rect(70, 140, 760, 740), color=stroke_col, width=3)
        page.insert_text((95, 200 + y_shift), label, fontsize=22, color=(0, 0, 0))
        page.insert_text((95, 620 - y_shift), label, fontsize=22, color=(0.8, 0.1, 0.1))
        page.insert_text((445, 200 + y_shift), label, fontsize=20, color=(0.1, 0.5, 0.1))
        page.insert_text((445, 480 - y_shift), label, fontsize=20, color=stroke_col)
    data = doc.tobytes()
    doc.close()
    return data


@contextlib.contextmanager
def mock_kice_cors_server(fail_404: bool = False) -> Iterator[dict[str, Any]]:
    """Local HTTP server mimicking KICE/EBSi CDN CORS & Accept-Ranges behavior.

    Reproduces observed KICE headers:
    - Access-Control-Allow-Origin: *
    - Accept-Ranges: bytes
    - Access-Control-Expose-Headers omits Accept-Ranges and Content-Range
    Logs every request so tests can assert auto-render and zero duplicate downloads.
    """
    pdf_map = (
        {}
        if fail_404
        else {
            "kice27": _build_mock_kice_pdf_bytes("kice27"),
            "ebsi26_odd": _build_mock_kice_pdf_bytes("ebsi26_odd"),
            "ebsi26_even": _build_mock_kice_pdf_bytes("ebsi26_even"),
        }
    )
    requests_log: list[dict[str, Any]] = []
    lock = threading.Lock()

    def _parse_byte_range(range_hdr: str | None, total: int) -> tuple[int, int] | None:
        if not range_hdr or not range_hdr.startswith("bytes="):
            return None
        spec = range_hdr.split("=", 1)[1].split(",")[0].strip()
        if "-" not in spec:
            return (-1, -1)
        start_s, end_s = spec.split("-", 1)
        if not start_s and not end_s:
            return (-1, -1)
        if not start_s:
            suffix = int(end_s)
            if suffix <= 0:
                return (-1, -1)
            start = max(0, total - suffix)
            end = total - 1
        elif not end_s:
            start = int(start_s)
            end = total - 1
        else:
            start = int(start_s)
            end = min(int(end_s), total - 1)
        if start < 0 or start > end or end >= total:
            return (-1, -1)
        return (start, end)

    class MockKiceHandler(http.server.BaseHTTPRequestHandler):
        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Range, Content-Type")
            # Faithfully reproduce KICE header quirk: Content-Range/Accept-Ranges NOT exposed
            self.send_header(
                "Access-Control-Expose-Headers",
                "Content-Type,Content-Length,Date,Transfer-Encoding",
            )

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self._send_cors_headers()
            self.end_headers()

        def _handle_get_or_head(self, send_body: bool) -> None:
            with lock:
                requests_log.append(
                    {
                        "method": "GET" if send_body else "HEAD",
                        "path": self.path,
                        "range": self.headers.get("Range"),
                    }
                )
            if fail_404 or "missing" in self.path:
                self.send_response(404)
                self._send_cors_headers()
                self.end_headers()
                return

            if "paper_1_math" in self.path or "ebsi_odd" in self.path:
                pdf_bytes = pdf_map["ebsi26_odd"]
            elif "paper_2_math" in self.path or "ebsi_even" in self.path:
                pdf_bytes = pdf_map["ebsi26_even"]
            else:
                pdf_bytes = pdf_map["kice27"]

            parsed_range = _parse_byte_range(self.headers.get("Range"), len(pdf_bytes))
            if parsed_range == (-1, -1):
                self.send_response(416)
                self._send_cors_headers()
                self.send_header("Content-Range", f"bytes */{len(pdf_bytes)}")
                self.end_headers()
                return

            if parsed_range is not None:
                start, end = parsed_range
                chunk = pdf_bytes[start : end + 1]
                self.send_response(206)
                self._send_cors_headers()
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(pdf_bytes)}")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                if send_body:
                    self.wfile.write(chunk)
                return

            self.send_response(200)
            self._send_cors_headers()
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(pdf_bytes)))
            self.end_headers()
            if send_body:
                self.wfile.write(pdf_bytes)

        def do_HEAD(self) -> None:  # noqa: N802
            self._handle_get_or_head(send_body=False)

        def do_GET(self) -> None:  # noqa: N802
            self._handle_get_or_head(send_body=True)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    class ReusableServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    server = ReusableServer(("127.0.0.1", 0), MockKiceHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "url": f"http://127.0.0.1:{port}/27DaeSuneung_2.pdf",
            "base_url": f"http://127.0.0.1:{port}",
            "requests": requests_log,
        }
    finally:
        server.shutdown()
        server.server_close()


def attach_kice_route_if_local(page: Any, mock_info: dict[str, Any], live: bool) -> None:
    """Intercept KICE & EBSi official PDF requests and fulfill via local CORS mock server."""
    if live:
        return

    def _handle(route: Any) -> None:
        req = route.request
        url = req.url
        if "missing" in url:
            target_url = f"{mock_info['base_url']}/missing.pdf"
        elif "27DaeSuneung_2.pdf" in url:
            target_url = mock_info["url"]
        elif "live_main_paper_1_math" in url:
            target_url = f"{mock_info['base_url']}/paper_1_math.pdf"
        elif "live_main_paper_2_math" in url:
            target_url = f"{mock_info['base_url']}/paper_2_math.pdf"
        else:
            route.continue_()
            return

        fwd_headers: dict[str, str] = {}
        range_val = req.headers.get("range") or req.headers.get("Range")
        if range_val:
            fwd_headers["Range"] = range_val

        http_req = urllib.request.Request(target_url, method=req.method, headers=fwd_headers)
        try:
            with urllib.request.urlopen(http_req, timeout=15) as resp:
                body = resp.read()
                resp_headers = {k: v for k, v in resp.headers.items()}
                route.fulfill(status=resp.status, headers=resp_headers, body=body)
        except urllib.error.HTTPError as err:
            body = err.read()
            resp_headers = {k: v for k, v in err.headers.items()} if err.headers else {}
            route.fulfill(status=err.code, headers=resp_headers, body=body)
        except Exception:  # noqa: BLE001
            route.abort()

    page.route("**/cdn2.kice.re.kr/**", _handle)
    page.route("**/wdown.ebsi.co.kr/**", _handle)


class McpStdioClient:
    """Minimal JSON-RPC 2.0 stdio client for `csat-math mcp`."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self._next_id = 1
        self._proc: subprocess.Popen[bytes] | None = None
        self._use_content_length = False
        self._msg_queue: queue.Queue[dict[str, Any] | Exception | None] = queue.Queue()
        self._stderr_lines: list[str] = []

    def _drain_stderr(self) -> None:
        assert self._proc is not None and self._proc.stderr is not None
        try:
            for raw in iter(self._proc.stderr.readline, b""):
                self._stderr_lines.append(raw.decode("utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            pass

    def _stdout_reader(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        try:
            while True:
                line = self._proc.stdout.readline()
                if not line:
                    self._msg_queue.put(None)
                    return
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped.lower().startswith(b"content-length:"):
                    self._use_content_length = True
                    length = int(stripped.split(b":", 1)[1].strip())
                    while True:
                        hdr = self._proc.stdout.readline()
                        if not hdr or hdr.strip() == b"":
                            break
                    body = self._proc.stdout.read(length)
                    self._msg_queue.put(json.loads(body.decode("utf-8")))
                elif stripped.startswith(b"{"):
                    self._msg_queue.put(json.loads(stripped.decode("utf-8")))
        except Exception as exc:  # noqa: BLE001
            self._msg_queue.put(exc)

    def start(self) -> None:
        ensure_cli_available(self.repo)
        base_cmd, env = _cli_base_cmd(self.repo)
        self._proc = subprocess.Popen(
            [*base_cmd, "mcp"],
            cwd=str(self.repo),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        threading.Thread(target=self._stdout_reader, daemon=True).start()
        init_resp = self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "e2e-test-client", "version": "1.0"},
            },
        )
        if "error" in init_resp:
            fail_closed(f"MCP initialize 실패: {init_resp['error']}")
        self.notify("notifications/initialized", {})

    def _send_raw(self, payload: dict[str, Any]) -> None:
        assert self._proc is not None and self._proc.stdin is not None
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if self._use_content_length:
            frame = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body
        else:
            frame = body + b"\n"
        self._proc.stdin.write(frame)
        self._proc.stdin.flush()

    def _read_message(self, timeout: float = 15.0) -> dict[str, Any]:
        try:
            item = self._msg_queue.get(timeout=timeout)
        except queue.Empty:
            err_tail = "".join(self._stderr_lines[-20:])
            fail_closed(f"MCP 서버 응답 타임아웃 ({timeout}s): {err_tail}")
            raise
        if item is None:
            err_tail = "".join(self._stderr_lines[-20:])
            fail_closed(f"MCP 서버 stdout 조기 종료: {err_tail}")
        if isinstance(item, Exception):
            err_tail = "".join(self._stderr_lines[-20:])
            fail_closed(f"MCP 서버 stdout 파싱 오류 ({item}): {err_tail}")
        assert isinstance(item, dict)
        return item

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self._send_raw(msg)

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1
        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        self._send_raw(msg)
        while True:
            resp = self._read_message()
            if resp.get("id") == req_id:
                return resp

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": arguments or {}})

    def close(self) -> None:
        if self._proc is None:
            return
        try:
            if self._proc.stdin:
                self._proc.stdin.close()
        except OSError:
            pass
        try:
            self._proc.wait(timeout=2)
        except Exception:  # noqa: BLE001
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:  # noqa: BLE001
                self._proc.kill()


@contextlib.contextmanager
def open_mcp_client(repo: Path | None = None) -> Iterator[McpStdioClient]:
    """Context manager starting `csat-math mcp` and closing cleanly."""
    client = McpStdioClient(repo or REPO_ROOT)
    client.start()
    try:
        yield client
    finally:
        client.close()


def extract_tool_payload(resp: dict[str, Any]) -> Any:
    """Decode MCP tools/call result JSON text content or return raw result."""
    if "error" in resp:
        return resp
    result = resp.get("result", {})
    if result.get("structuredContent") is not None:
        return result["structuredContent"]
    content = result.get("content", [])
    texts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
    joined = "\n".join(texts).strip()
    if joined.startswith("{") or joined.startswith("["):
        try:
            return json.loads(joined)
        except json.JSONDecodeError:
            pass
    return {"raw_text": joined, "isError": result.get("isError", False)}


def unwrap_list_payload(payload: Any) -> list[Any]:
    """Unwrap MCP FastMCP structuredContent['result'] or direct list/items wrapper."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        if isinstance(payload.get("result"), list):
            return payload["result"]
        if isinstance(payload.get("items"), list):
            return payload["items"]
    raise AssertionError(f"Expected list or wrapped result list, got {type(payload).__name__}: {payload!r}")


def assert_no_forbidden_keys_recursive(
    obj: Any,
    forbidden: set[str] | None = None,
    path: str = "",
) -> None:
    """Recursively verify no forbidden private keys (stem/crop/research) exist anywhere."""
    bad = forbidden or {"stem", "crop", "research", "research_edition", "source_urls"}
    if isinstance(obj, dict):
        for k, v in obj.items():
            cur = f"{path}.{k}" if path else str(k)
            assert k not in bad, f"Forbidden key {k!r} leaked at {cur}"
            assert_no_forbidden_keys_recursive(v, bad, cur)
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            assert_no_forbidden_keys_recursive(v, bad, f"{path}[{idx}]")


def extract_pdf_all_text(pdf_path: Path) -> str:
    """Read full text from PDF via PyMuPDF."""
    fitz = require_module("pymupdf")
    doc = fitz.open(str(pdf_path))
    try:
        return "\n".join(page.get_text("text") for page in doc)
    finally:
        doc.close()


def ensure_built_artifacts(year: int = 2027, fmt: str = "all") -> dict[str, Path]:
    """Locate or build dist artifacts via csat-math build; fail closed if CLI missing."""
    dist_dir = REPO_ROOT / "dist"
    site_index = dist_dir / "site" / "index.html"
    print_pdf = dist_dir / f"csat-{year}-print.pdf"
    mobile_pdf = dist_dir / f"csat-{year}-mobile.pdf"

    need_build = (
        (fmt in ("all", "web") and not site_index.is_file())
        or (fmt in ("all", "print") and not print_pdf.is_file())
        or (fmt in ("all", "mobile") and not mobile_pdf.is_file())
    )
    if need_build:
        proc = run_cli(
            ["build", "--year", str(year), "--format", fmt, "--out", str(dist_dir)],
            cwd=REPO_ROOT,
        )
        if proc.returncode != 0:
            fail_closed(
                f"csat-math build --year {year} --format {fmt} 실패 (rc={proc.returncode}): "
                f"{proc.stderr.strip() or proc.stdout.strip()}"
            )

    result: dict[str, Path] = {}
    if fmt in ("all", "web"):
        require_repo_artifact("dist/site/index.html")
        result["site"] = dist_dir / "site"
    if fmt in ("all", "print"):
        require_repo_artifact(f"dist/csat-{year}-print.pdf")
        result["print_pdf"] = print_pdf
    if fmt in ("all", "mobile"):
        require_repo_artifact(f"dist/csat-{year}-mobile.pdf")
        result["mobile_pdf"] = mobile_pdf
    return result


@contextlib.contextmanager
def launch_playwright_page(
    viewport: tuple[int, int] = (1280, 800),
    grant_clipboard: bool = True,
) -> Iterator[Any]:
    """Launch headless Chromium page via playwright.sync_api; fail closed if missing."""
    pw_sync = require_module("playwright.sync_api")
    with pw_sync.sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception as exc:  # noqa: BLE001
            fail_closed(f"Playwright Chromium 실행 실패: {exc}")
            return
        try:
            permissions = ["clipboard-read", "clipboard-write"] if grant_clipboard else []
            context = browser.new_context(
                viewport={"width": viewport[0], "height": viewport[1]},
                permissions=permissions,
            )
            page = context.new_page()
            yield page
            context.close()
        finally:
            browser.close()


def validate_audit_directory(
    audit_dir: Path,
    *,
    require_all_passed: bool = False,
) -> list[str]:
    """Opaque-Box contract validator for M1 46-item audit packets."""
    import reference_matrix as ref

    errors: list[str] = []
    index_path = audit_dir / "문항목록.json"
    if not index_path.is_file():
        return [f"Missing index file: {index_path}"]
    index_data = json.loads(index_path.read_text(encoding="utf-8"))
    expected_ids = set(ref.ITEM_ORDER_2027)
    if set(index_data.keys()) != expected_ids:
        missing = sorted(expected_ids - set(index_data.keys()))
        extra = sorted(set(index_data.keys()) - expected_ids)
        errors.append(f"Item index mismatch: missing={missing}, extra={extra}")

    results_dir = audit_dir / ("검수" + "결과")
    inputs_dir = audit_dir / ("검수" + "입력")
    if not results_dir.is_dir():
        return [f"Missing results dir: {results_dir}"]

    result_files = {p.stem: p for p in results_dir.glob("*.json")}
    if set(result_files.keys()) != expected_ids:
        missing = sorted(expected_ids - set(result_files.keys()))
        extra = sorted(set(result_files.keys()) - expected_ids)
        errors.append(f"Review file set mismatch: missing={missing}, extra={extra}")

    uuid_re = re.compile(
        r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
    )
    seen_conv_ids: dict[str, str] = {}

    for item_id in sorted(expected_ids & set(result_files.keys())):
        data = json.loads(result_files[item_id].read_text(encoding="utf-8"))
        if data.get("item_id") != item_id:
            errors.append(f"{item_id}: item_id field mismatch ({data.get('item_id')})")

        expected_sha = index_data.get(item_id, {}).get("packet_sha256")
        if data.get("packet_sha256") != expected_sha:
            errors.append(
                f"{item_id}: packet_sha256 mismatch ({data.get('packet_sha256')} != {expected_sha})"
            )
        pkt_file = inputs_dir / item_id / "문항.json"
        if not pkt_file.is_file():
            errors.append(f"{item_id}: missing input packet {pkt_file}")
        else:
            actual_sha = sha256_file(pkt_file)
            if actual_sha != expected_sha:
                errors.append(f"{item_id}: input sha256 mismatch ({actual_sha} != {expected_sha})")

        ev = data.get("agent_evidence")
        if not isinstance(ev, dict):
            errors.append(f"{item_id}: missing agent_evidence dict")
        else:
            cid = ev.get("conversation_id") or ev.get("reviewer_conversation_id")
            if not cid or not isinstance(cid, str) or not uuid_re.match(cid):
                errors.append(f"{item_id}: invalid or missing conversation_id ({cid!r})")
            else:
                if cid in seen_conv_ids:
                    errors.append(
                        f"{item_id}: duplicate conversation_id {cid} (also in {seen_conv_ids[cid]})"
                    )
                seen_conv_ids[cid] = item_id
            log_uri = ev.get("log_uri") or ev.get("log_absolute_uri")
            if not log_uri or not isinstance(log_uri, str):
                errors.append(f"{item_id}: missing log_uri/log_absolute_uri")

        checks = data.get("checks")
        if not isinstance(checks, list) or not checks:
            errors.append(f"{item_id}: checks must be non-empty list")
        else:
            for idx, chk in enumerate(checks):
                if not isinstance(chk, dict):
                    errors.append(f"{item_id}: check[{idx}] not dict")
                    continue
                for req_k in ("evidence_location", "actual_result", "scope", "status"):
                    if req_k not in chk:
                        errors.append(f"{item_id}: check[{idx}] missing key {req_k}")
                status = chk.get("status")
                if status not in ref.VALID_REVIEW_STATUSES:
                    errors.append(f"{item_id}: check[{idx}] invalid status {status!r}")
                elif require_all_passed and status != "passed":
                    errors.append(f"{item_id}: check[{idx}] not passed ({status!r})")

        if not isinstance(data.get("findings"), list):
            errors.append(f"{item_id}: findings must be list")

    return errors


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def audit_root() -> Path:
    return resolve_audit_root()


@pytest.fixture(scope="session")
def live_network(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--live-network"))
