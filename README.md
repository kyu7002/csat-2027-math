# 2027학년도 수능 수학 공개판 (`csat-2027-math`)

2027학년도 대학수학능력시험 수학 영역 전 문항(공통 22문항 + 확률과 통계·미적분·기하 각 8문항, 총 46문항)에 대한 **자체 해설·자체 작도 도해·4점 19문항 Lean/SymPy/분수 검증 파이프라인** 및 **학년도 재사용 가능한 빌드 시스템**(정적 웹, A4 2단 인쇄 PDF, 모바일 PDF)을 공개하는 저장소입니다.

> **저작권 및 공개 경계**: 이 저장소는 자체 해설·자체 도해 SVG·수학적 검증 모형 및 빌드 코드만 포함합니다. 평가원 시험지 PDF, 원문 문제 발췌 이미지, 문제 지문 전체 전사(`stem`)는 저장소와 Git 이력에 포함하지 않습니다.

---

## 주요 기능

1. **학년도 설정 분리 (`configs/years/<year>.json`)**
   - 과목 구성, 배점(74/26), 교육과정 카탈로그, 홀/짝 페이지 오프셋, 공식 출처 링크 정책(`kice_pdfjs_cors` / `external_link_only`), 인쇄 2단 레이아웃 규칙을 학년도 설정 JSON에서 읽습니다.
   - `2027`뿐만 아니라 `2026` 실제 문항(`COM-04`, `PROB-29`, `GEO-28` 등 전 문항)을 동일 템플릿·CLI로 빌드/미리보기할 수 있습니다.
2. **단일 정본 기반 멀티 포맷 빌드 (`csat-math build`)**
   - **A4 2단 인쇄 PDF** (`typst 0.15.1`): 1단 기준원고와 수식 트리·도해·텍스트 1:1 동치성을 바이트 가역적으로 검증하며, 가터(7mm)·꼬리말 침범·외부 링크 화이트리스트·`official_ref` 앵커 순서를 자동 검사합니다.
   - **모바일 PDF** (`100mm × auto`): 모바일 가독성에 맞춘 단일 단 PDF 및 자동 검증.
   - **정적 웹 (`dist/site/`)**: 안정된 문항 URL, 기본 풀이, 접힘 별해(`alt-<ID>-<n>`), 문항 직후 심화 증명, 4점 검증 코드 보기/복사/실행 명령, 온디맨드 KICE PDF.js 원문 보기.
3. **4점 19문항 형식/기호/분수 검증 (`csat-math verify`)**
   - **Lean 4.19.0 + Mathlib** (`c44e0c8e...`) 9개 4점 관련 모듈 컴파일 및 `#print axioms` 공리 감사 (`sorry`/`admit`/`axiom`/`unsafe` 0건).
   - **SymPy 1.14.0 파라미터 모형 검증**: 원문 `stem` 전사 없이 `verification/params/2027/<ID>.json`의 수학적 모형 파라미터와 짧은 조건 스니펫을 입력받아 검산.
   - **검증 범위(`formal_class`) 구분 공개**: `model_to_answer`(10문항)와 `partial`(9문항)의 성립 범위·가정·`formal_gap`을 구분 표시하며, 모든 4점 별해(`alt-<ID>-<n>`)의 주장·범위를 연결합니다.
   - **선택 번호 vs 수학적 답 분리 비교**: 홀수형·짝수형 정답 번호(`odd`/`even`)와 수학적 답(`exact_math_answer`)을 독립 비교합니다.
   - **독립 분수 입력 회귀 테스트 (`fraction_checks.py`)**: `COM-10`, `COM-14`에 대한 25건 이상의 TeX 분수 경계/오류 입력 테스트.
   - **의존성 해시 기반 증분 재판정**: 해설/파라미터/검증 코드 변경 시 영향을 받은 문항만 `stale`로 감지합니다.

---

## 지원 환경 및 설치

### 필수 도구
- **Python 3.13.14** + **`uv`** (`0.11+`)
- **Typst `0.15.1`** + 한글 글꼴 (`Noto Sans KR`, `Noto Sans CJK KR`, `Noto Serif KR`)
- *(선택, `--lean` 실행 시)* **Lean `4.19.0`** (`leanprover/lean4:v4.19.0`) + 고정 Mathlib (`c44e0c8ee63ca166450922a373c7409c5d26b00b`)

### 설치
```bash
# 전체(core + qa + dev + mcp) 동기화
uv sync --locked

# 또는 순수 BSD/MIT core 수학 검증만 설치 (AGPL/GPL 빌드·QA 도구 제외)
uv sync --locked --no-default-groups
```

---

## 공용 CLI 사용법

```bash
# 1. 4점 19문항 SymPy + 분수 + 의존성 해시 검증
uv run csat-math verify --year 2027

# 2. Lean 4.19.0 모듈 컴파일 및 공리 감사까지 포함하여 검증 (WSL/Linux Lean 환경 필요)
uv run csat-math verify --year 2027 --lean

# 3. 특정 문항만 검증 또는 변경분만 증분 검증
uv run csat-math verify --year 2027 --item COM-10 --item GEO-30
uv run csat-math verify --year 2027 --changed-only

# 4. 2027학년도 인쇄 A4 2단 PDF 및 모바일 PDF 빌드 (+ 자동 QA 검증)
uv run csat-math build --year 2027 --format print
uv run csat-math build --year 2027 --format mobile

# 5. 2026학년도 실제 문항 미리보기 및 전체 빌드 (학년도 템플릿 재사용 확인)
uv run csat-math preview --year 2026 --item COM-04 --item PROB-29 --item GEO-28 --format print
uv run csat-math build --year 2026 --format print

# 6. 읽기 전용 MCP 서버 실행 (stdio)
uv run csat-math mcp

# 7. 전체 테스트 실행
uv run pytest
```

---

## 검증 범위 요약 (2027학년도 4점 19문항)

- `model_to_answer` (10문항): `COM-09`, `COM-11`, `COM-12`, `COM-13`, `COM-20`, `COM-22`, `PROB-28`, `PROB-29`, `PROB-30`, `CALC-29`
- `partial` (9문항): `COM-10`, `COM-14`, `COM-15`, `COM-21`, `CALC-28`, `CALC-30`, `GEO-28`, `GEO-29`, `GEO-30`

상세 매니페스트는 `verification/results/manifest_2027.json`, Lean 공리 감사 증빙은 `verification/results/lean_receipt_2027.json`에서 확인할 수 있습니다. 자세한 의존성 및 라이선스 고지는 `NOTICE.md`를 참고하십시오.
