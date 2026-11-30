"""4점 19문항 통합 SymPy·분수·별해·Lean 공리 감사 러너 및 증분 stale 판정기."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
import tomllib
from typing import Any

import sympy as sp
from sympy.parsing.latex import parse_latex

# verification/sympy 디렉터리를 import 경로에 보장
_SYMPY_DIR = Path(__file__).resolve().parent
if str(_SYMPY_DIR) not in sys.path:
    sys.path.insert(0, str(_SYMPY_DIR))

from alternatives import run_alternative_check  # noqa: E402
from fraction_checks import check_item as run_fraction_check_item  # noqa: E402

EXPECTED_FOUR_POINT_IDS = [
    "COM-09", "COM-10", "COM-11", "COM-12", "COM-13", "COM-14", "COM-15",
    "COM-20", "COM-21", "COM-22",
    "PROB-28", "PROB-29", "PROB-30",
    "CALC-28", "CALC-29", "CALC-30",
    "GEO-28", "GEO-29", "GEO-30",
]


def _digest(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_expr(value: Any, tex: bool = False) -> Any:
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


def math_equal(a: Any, b: Any, b_tex: bool = False) -> bool:
    x = _parse_expr(a, False)
    y = _parse_expr(b, b_tex)
    if isinstance(x, str) or isinstance(y, str):
        return x == y
    return bool(sp.simplify(x - y) == 0)


def compare_official_choices(item_row: dict[str, Any], math_answer: Any) -> dict[str, Any]:
    """정답 선택 번호(홀수형/짝수형)와 계산된 수학적 답을 분리 비교한다."""
    out: dict[str, Any] = {}
    for form in ("odd", "even"):
        meta = item_row["forms"][form]
        official = meta["official_answer"]
        if item_row["choices"]:
            order = meta["choice_order_in_odd"]
            hits = [
                choice_idx
                for choice_idx, odd_idx in enumerate(order, 1)
                if math_equal(math_answer, item_row["choices"][odd_idx - 1], b_tex=True)
            ]
        else:
            hits = [official] if math_equal(math_answer, official, b_tex=False) else []
        out[form] = {
            "computed_choice_or_value": hits,
            "official_answer": official,
            "status": "passed" if hits == [official] else "failed",
        }
    return out


def _linux_path(path: Path) -> str:
    if os.name != "nt":
        return str(path)
    full = path.resolve().as_posix()
    return "/mnt/" + full[0].lower() + full[2:]


def _run_shell(command: str, timeout: int = 600) -> subprocess.CompletedProcess[str]:
    argv = ["bash", "-lc", command]
    if os.name == "nt":
        argv = ["wsl", "--exec", *argv]
    return subprocess.run(argv, capture_output=True, encoding="utf-8", errors="strict", timeout=timeout)


def compile_lean_modules(lean_dir: Path, installation: str = "/opt/csat2027-lean") -> dict[str, Any]:
    """고정 Lean 4.19.0 + Mathlib 환경에서 9개 4점 모듈을 컴파일하고 공리를 감사한다."""
    config = tomllib.loads((lean_dir / "lakefile.toml").read_text(encoding="utf-8"))
    target_names = config["defaultTargets"]
    pin = config["require"][0]["rev"]
    version = (lean_dir / "lean-toolchain").read_text(encoding="utf-8").strip().split(":v")[-1]
    allowed = {"propext", "Classical.choice", "Quot.sound", "Lean.ofReduceBool"}
    if version != "4.19.0":
        raise ValueError(f"예상하지 않은 Lean 버전입니다: {version}")

    mathlib_dir = installation.rstrip("/") + "/mathlib"
    elan_dir = installation.rstrip("/") + "/elan"
    base_cmd = f"cd {shlex.quote(mathlib_dir)} && export ELAN_HOME={shlex.quote(elan_dir)} && "
    lake_env = f"{shlex.quote(elan_dir + '/bin/lake')} env "

    probe = _run_shell(base_cmd + lake_env + "lean --version && git rev-parse HEAD", timeout=60)
    if probe.returncode != 0 or (version + ",") not in probe.stdout or pin not in probe.stdout:
        raise RuntimeError(f"Lean/Mathlib 고정 환경 확인 실패:\n{probe.stdout}\n{probe.stderr}")

    sources = [lean_dir / f"{name}.lean" for name in target_names]
    out: dict[str, Any] = {
        "version": version,
        "mathlib": pin,
        "environment": probe.stdout.strip(),
        "modules": [],
        "status": "not_run",
        "verified_at": _now(),
    }

    with tempfile.TemporaryDirectory(prefix="csat-lean-") as td:
        stage = Path(td)
        q = shlex.quote
        for src in sources:
            text = src.read_text(encoding="utf-8")
            ns = sorted(set(re.findall(r"^namespace\s+([\w.]+)", text, re.M)))
            if len(ns) > 1 or re.search(r"^\s*(?:axiom|unsafe)\b|\b(?:sorry|admit)\b", text, re.M):
                raise ValueError(f"{src.name}에 금지된 선언(sorry/admit/axiom/unsafe)이 있습니다.")
            declarations = re.findall(r"^(?:theorem|lemma)\s+(\w+)", text, re.M)
            if not declarations:
                raise ValueError(f"{src.name}에 선언된 정리가 없습니다.")
            names = [((ns[0] + ".") if ns else "") + n for n in declarations]
            target = stage / src.name
            audit_tail = "\n".join(f'#eval IO.println "CLAIM {n}"\n#check @{n}\n#print axioms {n}' for n in names)
            target.write_text(text + "\n" + audit_tail + "\n", encoding="utf-8")
            command = (
                f'export LEAN_PATH={q(_linux_path(stage))}:"$LEAN_PATH"; '
                f"exec lean -j 2 -s 32768 --root={q(_linux_path(stage))} "
                f"-o {q(_linux_path(target.with_suffix('.olean')))} {q(_linux_path(target))}"
            )
            row: dict[str, Any] = {"module": src.stem, "sha256": _sha(src), "status": "not_run"}
            out["modules"].append(row)
            t0 = time.monotonic()
            proc = _run_shell(base_cmd + lake_env + "bash -c " + q(command), timeout=600)
            log = proc.stdout + proc.stderr
            deps = {
                n: [s.strip() for s in a.split(",") if s.strip()]
                for n, a in re.findall(r"'([^']+)' depends on axioms: \[([^\]]*)\]", log)
            }
            deps.update({n: [] for n in re.findall(r"'([^']+)' does not depend on any axioms", log)})
            statements = dict(
                re.findall(
                    r"^CLAIM ([\w.]+)\r?\n([\s\S]*?)\r?\n'[^']+' (?:depends|does not depend)",
                    log,
                    re.M,
                )
            )
            passed = (
                proc.returncode == 0
                and set(names) == set(deps) == set(statements)
                and all(not (set(a) - allowed) for a in deps.values())
            )
            row.update(
                exit_code=proc.returncode,
                status="passed" if passed else "failed",
                seconds=round(time.monotonic() - t0, 2),
                theorems=[
                    {
                        "name": n,
                        "statement": statements[n].strip(),
                        "axioms": deps[n],
                        "native": "Lean.ofReduceBool" in deps[n],
                    }
                    for n in names
                    if n in deps and n in statements
                ],
            )
            row["seconds"] = round(time.monotonic() - t0, 2)
            print(f"[lean] {src.name}: {row['status']} ({row['seconds']}s)", file=sys.stderr, flush=True)
            if not passed:
                row["error"] = log[-3000:]
    out["status"] = "passed" if all(m["status"] == "passed" for m in out["modules"]) else "failed"
    return out


def _index_lean_theorems(lean_receipt: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    if not lean_receipt or lean_receipt.get("status") != "passed":
        return index
    for mod in lean_receipt.get("modules", []):
        for th in mod.get("theorems", []):
            entry = {**th, "module": mod["module"], "module_sha256": mod["sha256"]}
            index[th["name"]] = entry
            short_name = th["name"].rsplit(".", 1)[-1]
            index.setdefault(short_name, entry)
    return index


def _lean_modules_for_item(params: dict[str, Any], lean_index: dict[str, dict[str, Any]]) -> dict[str, str]:
    needed: dict[str, str] = {}
    t_names = list(params.get("primary_theorems", [])) + list(params.get("supporting_lemmas", []))
    for alt in params.get("alternatives", []):
        t_names.extend(alt.get("lean_theorems", []))
    for name in t_names:
        info = lean_index.get(name) or lean_index.get(name.rsplit(".", 1)[-1])
        if info:
            needed[info["module"]] = info["module_sha256"]
    return needed


def compute_item_dependency_hash(
    item_row: dict[str, Any],
    params: dict[str, Any],
    params_path: Path,
    lean_dir: Path,
    lean_index: dict[str, dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    mod_name = params["module"]
    code_hashes = {
        "runner.py": _sha(_SYMPY_DIR / "runner.py"),
        f"{mod_name}.py": _sha(_SYMPY_DIR / f"{mod_name}.py"),
        "alternatives.py": _sha(_SYMPY_DIR / "alternatives.py"),
    }
    if params["item_id"] in ("COM-10", "COM-14"):
        code_hashes["fraction_checks.py"] = _sha(_SYMPY_DIR / "fraction_checks.py")

    lean_mods = _lean_modules_for_item(params, lean_index)
    for mod_stem in list(lean_mods):
        lean_file = lean_dir / f"{mod_stem}.lean"
        if lean_file.is_file():
            lean_mods[mod_stem] = _sha(lean_file)

    deps = {
        "item_data_sha256": _digest(item_row),
        "params_sha256": _sha(params_path),
        "sympy_code": code_hashes,
        "lean_modules": lean_mods,
    }
    return _digest(deps), deps


def _run_model(module_name: str, item_id: str, model_inputs: dict[str, Any]) -> dict[str, Any]:
    mod = importlib.import_module(module_name)
    res = mod.evaluate(item_id, model_inputs)
    if not res.get("checks") or not all(type(c["ok"]) is bool for c in res["checks"]):
        raise ValueError(f"{item_id}: 잘못된 모형 체크 형식")
    return {
        "answer": str(res["answer"]),
        "raw_answer": res["answer"],
        "checks": res["checks"],
        "evidence": res["evidence"],
        "status": "passed" if all(c["ok"] for c in res["checks"]) else "failed",
    }


def _apply_mutation(model_inputs: dict[str, Any], mut: dict[str, Any]) -> dict[str, Any]:
    updated = deepcopy(model_inputs)
    if "patch" in mut:
        updated.update(mut["patch"])
    elif "snippet_replace" in mut:
        old, new = mut["snippet_replace"]
        snippet = updated["condition_snippet"]
        if old not in snippet:
            raise ValueError(f"스니펫에 치환 대상이 없습니다: {old}")
        updated["condition_snippet"] = snippet.replace(old, new)
    return updated


def _upper_snippet_model(item_id: str, snippet: str, approved: str, changed: str) -> dict[str, Any]:
    if snippet not in (approved, changed):
        return {"status": "unknown", "error": "대조한 조건과 지원하는 조건 변경 범위를 벗어남"}
    mod = importlib.import_module("common_a")
    try:
        res = mod.evaluate(item_id, {"condition_snippet": snippet})
    except ValueError as exc:
        return {"status": "unknown", "error": str(exc)}
    return {
        "answer": str(res["answer"]),
        "checks": res["checks"],
        "evidence": res["evidence"],
        "status": "passed" if all(c["ok"] for c in res["checks"]) else "failed",
    }


def verify_single_item(
    item_row: dict[str, Any],
    params: dict[str, Any],
    params_path: Path,
    lean_dir: Path,
    lean_receipt: dict[str, Any] | None,
) -> dict[str, Any]:
    item_id = params["item_id"]
    mod_name = params["module"]
    model_inputs = params["model_inputs"]
    lean_index = _index_lean_theorems(lean_receipt)

    base = _run_model(mod_name, item_id, model_inputs)
    if base["status"] != "passed":
        raise ValueError(f"{item_id}: 기본 SymPy 모형 검증 실패: {base['checks']}")
    if not math_equal(base["raw_answer"], params["numeric_result"]):
        raise ValueError(f"{item_id}: numeric_result 불일치: {base['raw_answer']} != {params['numeric_result']}")
    if not math_equal(base["raw_answer"], item_row["answer_value"], b_tex=True):
        raise ValueError(f"{item_id}: 정본 JSON answer_value 불일치: {base['raw_answer']} != {item_row['answer_value']}")

    choices_cmp = compare_official_choices(item_row, base["raw_answer"])
    if any(v["status"] != "passed" for v in choices_cmp.values()):
        raise ValueError(f"{item_id}: 홀/짝 공식 정답 번호 불일치: {choices_cmp}")

    anchor = params["anchor"]
    anchor_val = base["evidence"].get(anchor["path"])
    if str(anchor_val) != str(anchor["expected"]) or str(anchor_val) == str(anchor["wrong"]):
        raise ValueError(f"{item_id}: 중간값 앵커 불일치: {anchor_val} vs {anchor}")

    # 조건 변경 / 경계 / 실패 테스트
    mutation_results = []
    for mut in [params["mutation"], *params.get("extra_mutations", [])]:
        mut_inputs = _apply_mutation(model_inputs, mut)
        try:
            mut_res = _run_model(mod_name, item_id, mut_inputs)
            observed = "recomputed" if mut_res["status"] == "passed" else mut_res["status"]
            mut_ans = mut_res["raw_answer"]
        except ValueError as exc:
            observed = "unknown"
            mut_ans = None
            mut_res = {"error": str(exc)}
        if observed != mut["outcome"]:
            raise ValueError(f"{item_id}: 조건 변조 결과 불일치: {observed} != {mut['outcome']}")
        if "answer" in mut and mut_ans is not None and not math_equal(mut_ans, mut["answer"]):
            raise ValueError(f"{item_id}: 변조 답 불일치: {mut_ans} != {mut['answer']}")
        mutation_results.append({
            "outcome": observed,
            "expected_outcome": mut["outcome"],
            "reason": mut["reason"],
            "answer": str(mut_ans) if mut_ans is not None else None,
        })

    # 별해 검산 및 Lean 정리 연결 확인
    alt_results = []
    for alt in params.get("alternatives", []):
        aid = alt["id"]
        alt_check = run_alternative_check(aid, model_inputs, base["raw_answer"])
        for tname in alt.get("lean_theorems", []):
            if lean_index and tname not in lean_index and tname.rsplit(".", 1)[-1] not in lean_index:
                raise ValueError(f"{item_id} ({aid}): Lean 정리 미발견: {tname}")
        alt_results.append({
            "id": aid,
            "title": alt["title"],
            "claim": alt["claim"],
            "scope": alt["scope"],
            "lean_theorems": alt["lean_theorems"],
            "sympy_check": alt_check,
            "status": "passed",
        })

    # 주 정리 & 보조 정리 존재 확인
    lean_primary = []
    lean_supporting = []
    for tname in params.get("primary_theorems", []):
        info = lean_index.get(tname) or lean_index.get(tname.rsplit(".", 1)[-1])
        if lean_index and not info:
            raise ValueError(f"{item_id}: 주 Lean 정리 미발견: {tname}")
        lean_primary.append({
            "name": info["name"] if info else tname,
            "module": info["module"] if info else None,
            "axioms": info["axioms"] if info else [],
            "native": info["native"] if info else False,
        })
    for tname in params.get("supporting_lemmas", []):
        info = lean_index.get(tname) or lean_index.get(tname.rsplit(".", 1)[-1])
        if lean_index and not info:
            raise ValueError(f"{item_id}: 보조 Lean 정리 미발견: {tname}")
        lean_supporting.append({
            "name": info["name"] if info else tname,
            "module": info["module"] if info else None,
            "axioms": info["axioms"] if info else [],
            "native": info["native"] if info else False,
        })

    fraction_res = None
    if item_id in ("COM-10", "COM-14"):
        old_s, new_s = params["mutation"]["snippet_replace"]
        fraction_res = run_fraction_check_item(
            item_id,
            model_inputs["condition_snippet"],
            {"old": old_s, "new": new_s},
            _upper_snippet_model,
        )

    dep_hash, dep_detail = compute_item_dependency_hash(item_row, params, params_path, lean_dir, lean_index)
    record = {
        "item_id": item_id,
        "full_id": item_row["id"],
        "formal_class": params["formal_class"],
        "scope_summary": params["formal_from"],
        "formal_new": params["formal_new"],
        "formal_gap": params["formal_gap"],
        "assumptions": params["model_limits"],
        "exact_math_answer": base["answer"],
        "stored_answer_value": item_row["answer_value"],
        "official_choice_comparison": choices_cmp,
        "sympy_module": f"verification/sympy/{mod_name}.py",
        "sympy_checks": base["checks"],
        "sympy_evidence": {k: str(v) for k, v in base["evidence"].items()},
        "mutation_checks": mutation_results,
        "primary_theorems": lean_primary,
        "supporting_lemmas": lean_supporting,
        "alternatives_claims": alt_results,
        "fraction_checks": fraction_res,
        "dependency_hash": dep_hash,
        "dependencies": dep_detail,
        "cli_verify_cmd": f"uv run csat-math verify --year 2027 --item {item_id}",
        "status": "passed",
        "verified_at": _now(),
    }
    record["integrity_sha256"] = _digest({k: v for k, v in record.items() if k != "integrity_sha256"})
    return record


def _record_matches_canonical(
    record: dict[str, Any],
    item_row: dict[str, Any],
    params: dict[str, Any],
) -> bool:
    """기존 매니페스트 레코드가 조작되지 않고 정본 파라미터/정답과 일치하는지 검사한다."""
    if record.get("status") != "passed":
        return False
    expected_integrity = _digest({k: v for k, v in record.items() if k != "integrity_sha256"})
    if record.get("integrity_sha256") != expected_integrity:
        return False
    if record.get("formal_class") != params["formal_class"]:
        return False
    if record.get("stored_answer_value") != item_row["answer_value"]:
        return False
    exact_ans = record.get("exact_math_answer")
    if exact_ans is None:
        return False
    try:
        if not math_equal(exact_ans, params["numeric_result"]):
            return False
        if not math_equal(exact_ans, item_row["answer_value"], b_tex=True):
            return False
    except Exception:
        return False
    choice_cmp = record.get("official_choice_comparison")
    if not isinstance(choice_cmp, dict):
        return False
    for form in ("odd", "even"):
        f_entry = choice_cmp.get(form)
        expected_official = item_row["forms"][form]["official_answer"]
        if not isinstance(f_entry, dict):
            return False
        if f_entry.get("status") != "passed":
            return False
        if f_entry.get("official_answer") != expected_official:
            return False
        if f_entry.get("computed_choice_or_value") != [expected_official]:
            return False
    expected_alts = params.get("alternatives", [])
    actual_alts = record.get("alternatives_claims", [])
    if not isinstance(actual_alts, list) or not all(isinstance(a, dict) and "id" in a for a in actual_alts):
        return False
    if [a["id"] for a in actual_alts] != [a["id"] for a in expected_alts]:
        return False
    for act_a, exp_a in zip(actual_alts, expected_alts):
        if act_a.get("scope") != exp_a.get("scope") or act_a.get("lean_theorems") != exp_a.get("lean_theorems"):
            return False
        if act_a.get("status") != "passed":
            return False
    return True


def check_freshness(
    manifest: dict[str, Any],
    year_data: dict[str, Any],
    params_dir: Path,
    lean_dir: Path,
    lean_receipt: dict[str, Any] | None,
) -> dict[str, str]:
    """각 4점 문항의 의존성 해시와 무결성·정본 일치 여부를 검사하여 `fresh` / `stale` 상태를 반환한다."""
    rows_by_id = {f"{r['section']}-{r['number']:02d}": r for r in year_data["items"]}
    lean_index = _index_lean_theorems(lean_receipt)
    existing_items = manifest.get("items", {})
    statuses: dict[str, str] = {}
    for item_id in EXPECTED_FOUR_POINT_IDS:
        record = existing_items.get(item_id)
        params_path = params_dir / f"{item_id}.json"
        if not record or not params_path.is_file():
            statuses[item_id] = "stale"
            continue
        params = json.loads(params_path.read_text(encoding="utf-8"))
        if not _record_matches_canonical(record, rows_by_id[item_id], params):
            statuses[item_id] = "stale"
            continue
        cur_hash, _ = compute_item_dependency_hash(rows_by_id[item_id], params, params_path, lean_dir, lean_index)
        statuses[item_id] = "fresh" if cur_hash == record.get("dependency_hash") else "stale"
    return statuses


def run_verification(
    year_data: dict[str, Any],
    params_dir: Path,
    lean_dir: Path,
    manifest_path: Path,
    lean_receipt_path: Path,
    item_ids: list[str] | None = None,
    run_lean: bool = False,
    changed_only: bool = False,
    lean_installation: str = "/opt/csat2027-lean",
) -> dict[str, Any]:
    """2027학년도 4점 19문항 통합 검증을 실행하고 매니페스트를 저장한다."""
    if run_lean:
        lean_receipt = compile_lean_modules(lean_dir, lean_installation)
        lean_receipt_path.parent.mkdir(parents=True, exist_ok=True)
        lean_receipt_path.write_text(json.dumps(lean_receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if lean_receipt["status"] != "passed":
            raise RuntimeError("Lean 모듈 컴파일 또는 공리 감사에 실패했습니다.")
    else:
        lean_receipt = (
            json.loads(lean_receipt_path.read_text(encoding="utf-8"))
            if lean_receipt_path.is_file()
            else None
        )

    existing_manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.is_file()
        else {"exam_year": year_data["exam_year"], "items": {}, "alternatives_claims": []}
    )

    rows_by_id = {f"{r['section']}-{r['number']:02d}": r for r in year_data["items"]}
    requested_targets = list(item_ids) if item_ids else list(EXPECTED_FOUR_POINT_IDS)
    for tid in requested_targets:
        if tid not in EXPECTED_FOUR_POINT_IDS:
            raise ValueError(f"4점 검증 대상 문항이 아닙니다: {tid}")

    freshness = check_freshness(existing_manifest, year_data, params_dir, lean_dir, lean_receipt)
    if changed_only:
        targets = [tid for tid in requested_targets if freshness.get(tid) != "fresh"]
        skipped_unchanged = [tid for tid in requested_targets if freshness.get(tid) == "fresh"]
    else:
        targets = list(requested_targets)
        skipped_unchanged = []

    items_map: dict[str, Any] = {}
    for k, rec in existing_manifest.get("items", {}).items():
        if k in rows_by_id and (params_dir / f"{k}.json").is_file():
            p_data = json.loads((params_dir / f"{k}.json").read_text(encoding="utf-8"))
            if _record_matches_canonical(rec, rows_by_id[k], p_data):
                items_map[k] = rec
            elif k not in targets:
                # 조작되거나 불일치하는 기존 레코드가 있으면 정본 기준으로 안전하게 재검증 복구
                targets.append(k)

    for item_id in targets:
        params_path = params_dir / f"{item_id}.json"
        params = json.loads(params_path.read_text(encoding="utf-8"))
        items_map[item_id] = verify_single_item(
            item_row=rows_by_id[item_id],
            params=params,
            params_path=params_path,
            lean_dir=lean_dir,
            lean_receipt=lean_receipt,
        )

    ordered_items = {k: items_map[k] for k in EXPECTED_FOUR_POINT_IDS if k in items_map}
    all_alts = [
        {**alt, "item_id": k}
        for k in EXPECTED_FOUR_POINT_IDS
        if k in ordered_items
        for alt in ordered_items[k].get("alternatives_claims", [])
    ]
    model_to_answer_count = sum(1 for v in ordered_items.values() if v["formal_class"] == "model_to_answer")
    partial_count = sum(1 for v in ordered_items.values() if v["formal_class"] == "partial")

    all_passed = len(ordered_items) == len(EXPECTED_FOUR_POINT_IDS) and all(
        v["status"] == "passed" for v in ordered_items.values()
    )
    manifest = {
        "schema_version": "1.0",
        "exam_year": year_data["exam_year"],
        "status": "passed" if all_passed else "partial",
        "summary": {
            "total_four_point_items": len(ordered_items),
            "model_to_answer_count": model_to_answer_count,
            "partial_count": partial_count,
            "alternatives_verified": len(all_alts),
            "lean_status": lean_receipt["status"] if lean_receipt else "not_run",
            "lean_modules": len(lean_receipt["modules"]) if lean_receipt else 0,
            "checked_items": requested_targets,
            "rerun_items": targets,
            "skipped_unchanged_items": skipped_unchanged,
            "manifest_saved": all_passed,
        },
        "updated_at": _now(),
        "items": ordered_items,
        "alternatives_claims": all_alts,
    }
    if all_passed:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest
