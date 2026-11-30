---
name: csat-math-public
description: 2027·2026학년도 수능 수학 공개 해설 및 Lean/SymPy 검증 파이프라인을 공용 CLI와 읽기 전용 MCP로 검증·미리보기·빌드하는 로컬 스킬.
---

# 수능 수학 공개판 작업 지침 (`csat-math`)

이 스킬은 저장소 루트의 공용 CLI(`csat-math`)와 읽기 전용 MCP 도구만 사용하여 공개 해설 데이터, 인쇄/모바일 PDF, 정적 웹, 4점 19문항 검증을 수행하는 절차를 안내합니다.

---

## 1. 공통 원칙 및 저작권 경계

1. **원문 비복제 원칙**:
   - 공개 저장소(`configs/`, `data/`, `verification/`, `assets/`, `templates/`, `src/`, `tests/`)에는 평가원 시험지 PDF, 원문 문제 발췌 이미지, 문항 지문 전체 전사를 절대 포함하지 않습니다.
   - PDF는 문항 번호와 공식 페이지 링크(`#official-ref`)만 수록하며, 웹은 문항 화면을 열면 공식 PDF 좌표를 사용자 브라우저에서 직접 렌더링합니다.
2. **검증 범위 구분 원칙 (`model_to_answer` vs `partial`)**:
   - 4점 19문항의 검증 결과는 전부 동일한 수준으로 표기하지 않습니다.
   - `model_to_answer`(10문항: `COM-09, 11, 12, 13, 20, 22, PROB-28, 29, 30, CALC-29`)는 수학적 모형에서 최종 답까지 Lean으로 형식화되었습니다.
   - `partial`(9문항: `COM-10, 14, 15, 21, CALC-28, 30, GEO-28, 29, 30`)은 핵심 대수·계산 단계를 Lean으로 증명하고 자연어 전사/기하 공리는 `formal_gap`과 SymPy 검산으로 구분 명시합니다.
3. **학년도 설정 분리 원칙**:
   - 과목 구성, 배점, 교육과정 카탈로그, 공식 PDF URL/뷰어 정책(`kice_pdfjs_cors` / `ebsi_pdfjs_cors` / `external_link_only`), 인쇄 레이아웃 규칙은 `configs/years/<year>.json`에서만 읽습니다.

---

## 2. 공용 CLI 레퍼런스

```bash
# 정본 데이터 무결성 + 4점 19문항 SymPy + 분수 회귀 + 의존성 해시 검증
uv run csat-math verify --year 2027

# Lean 4.19.0 9개 모듈 컴파일 및 공리 감사까지 포함하여 검증
uv run csat-math verify --year 2027 --lean

# 특정 문항 또는 변경된 문항만 증분 재검증
uv run csat-math verify --year 2027 --item COM-10 --item GEO-30
uv run csat-math verify --year 2027 --changed-only

# 학년도/문항 선택 미리보기 (예: 2026학년도 3문항)
uv run csat-math preview --year 2026 --item COM-04 --item PROB-29 --item GEO-28 --format print

# 학년도 전체 PDF / 정적 웹 빌드 (+ 사후 QA 자동 실행)
uv run csat-math build --year 2027 --format print
uv run csat-math build --year 2027 --format mobile
uv run csat-math build --year 2026 --format print

# 전체 테스트 실행
uv run pytest
```

---

## 3. 읽기 전용 최소 MCP 서버

외부 네트워크·파일 쓰기·배포 권한 없이 정본 문항과 4점 검증 범위를 조회하는 stdio MCP 서버입니다.

```bash
uv run csat-math mcp
```

제공 도구(모두 읽기 전용):
- `list_years()`: 지원 학년도 목록 및 PDF 뷰어/검증 활성화 여부 조회
- `list_items(year, section, points)`: 학년도·과목·배점별 문항 목록 조회
- `get_item(year, item_id)`: 특정 문항의 정본 해설 데이터 및 검증 요약 조회
- `get_verification_scope(year, item_id)`: `model_to_answer` / `partial` 범위, `assumptions`, `formal_gap`, 연결된 Lean 정리, 별해 주장 조회
