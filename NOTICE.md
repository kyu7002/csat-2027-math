# 서드파티 의존성 및 외부 자료 출처 고지 (NOTICE)

이 저장소(`csat-2027-math`)의 자체 소스 코드, 자체 해설 텍스트, 자체 작도 도해 SVG, 검증 매니페스트 및 문서는 별도 표기가 없는 한 `LICENSE`(MIT License)를 따릅니다.

빌드·검증·웹 배포 과정에서 사용하는 모든 서드파티 소프트웨어, 글꼴, 웹 라이브러리 및 공공·외부 데이터 출처는 아래와 같이 고지합니다.

---

## 1. Python 패키지 및 런타임 (그룹 분리)

런타임/정적 웹 산출물(`dist/site/`, `dist/*.pdf`)에는 GPL/AGPL 실행 바이너리나 소스 코드가 포함되지 않으며, 빌드 시점과 개발/QA 시점 도구만 그룹으로 분리하여 사용합니다.

| 구분 | 패키지 | 고정 버전 | 라이선스 | 용도 및 고지 |
|---|---|---|---|---|
| Python | CPython | `3.13.14` | PSF-2.0 | `uv` 기반 격리 실행 런타임 |
| core | `sympy` | `1.14.0` | BSD-3-Clause | 4점 19문항 기호 계산 및 정답 비교 |
| core | `mpmath` | `1.3.0` | BSD-3-Clause | SymPy 다중정밀 산술 의존성 |
| core | `numpy` | `2.5.5` | BSD-3-Clause (외 MIT/0BSD/Zlib/CC0) | 수치 배열 보조 |
| core | `antlr4-python3-runtime` | `4.11.1` | BSD-3-Clause | `sympy.parsing.latex` LaTeX 파싱 |
| qa (빌드 도구) | `pypandoc-binary` | `1.17` | MIT (번들된 Pandoc 바이너리: **GPL-2.0-or-later**) | 빌드 시점에 TeX 수식을 Typst AST로 변환. 산출물 PDF/웹에 미포함 |
| qa (PDF 검증) | `pymupdf` | `2.1` | **AGPL-3.0-or-later** (또는 Artifex 상용 라이선스) | 개발·CI 단계 PDF 링크/텍스트/가터 자동 QA 검사 전용 (`qa` 그룹 분리). 산출물에 미포함 |
| qa (이미지 검증) | `pillow` | `12.3.0` | MIT-CMU | 2단 인쇄 PDF 래스터 가터 침범 검사 |
| mcp (선택) | `mcp` | `2.3.0` | MIT | 로컬 읽기 전용 stdio MCP 서버 |
| dev | `pytest` | `9.2.0` | MIT | 단위/통합 테스트 러너 |
| dev | `playwright` | `1.65.2` | Apache-2.0 | 정적 웹 및 원격 PDF.js E2E 테스트 |

> **순수 허용형 라이선스 검증 환경만 설치하려면**: `uv sync --locked --no-default-groups`를 사용하면 `pymupdf`(AGPL-3.0)와 `pypandoc-binary`(번들 Pandoc GPL-2.0) 없이 핵심 SymPy 검증만 실행할 수 있습니다.

---

## 2. 조판기 및 글꼴

| 구성요소 | 버전 | 라이선스 | 비고 |
|---|---|---|---|
| **Typst** | `0.15.1` | Apache-2.0 | 인쇄 A4 2단 PDF 및 모바일 PDF 컴파일러 |
| **Noto Sans KR / Noto Sans CJK KR** | 시스템/배포 패키지 | SIL Open Font License 1.1 (`OFL-1.1`) | 제목, 태그, 표, UI 텍스트 조판 |
| **Noto Serif KR** | 시스템/배포 패키지 | SIL Open Font License 1.1 (`OFL-1.1`) | 해설 본문 조판 |
| **New Computer Modern Math** | Typst 내장 | Gust Font License 1.0 (`GFL-1.0`, LPPL 호환) | Typst 수식 조판 |

---

## 3. 정적 웹 프론트엔드 라이브러리

| 구성요소 | 버전 | 라이선스 | 용도 |
|---|---|---|---|
| **KaTeX** | `0.16.x` (고정 번들) | MIT | 정적 웹 수식 조판 |
| **pdfjs-dist** | `6.5.438` (필요 최소 파일 번들) | Apache-2.0 | 사용자 클릭 시에만 KICE 공식 PDF를 브라우저에서 읽어 지정 쪽/좌표 영역을 화면에 렌더링 |

---

## 4. 형식 증명 환경

| 구성요소 | 버전 / 커밋 | 라이선스 | 용도 |
|---|---|---|---|
| **Lean 4** | `leanprover/lean4:v4.19.0` | Apache-2.0 | 4점 문항 형식 정리 컴파일 및 공리 감사 |
| **Mathlib4** | `c44e0c8ee63ca166450922a373c7409c5d26b00b` | Apache-2.0 | 실수 해석·조합·선형대수 형식 증명 라이브러리 |

---

## 5. 외부 공공·교육 데이터 출처 및 저작권 경계

1. **대학수학능력시험 기출 문제지·정답표 링크 및 좌표 참조 (한국교육과정평가원, KICE)**
   - 출처: 한국교육과정평가원 대학수학능력시험 공식 기출 자료실 (`https://www.suneung.re.kr/boardCnts/list.do?boardID=1500234&m=0403&s=suneung`)
   - 2027학년도 공식 PDF: `https://cdn2.kice.re.kr/27dae-suneung/27DaeSuneung_2.pdf` (문제지), `27DaeSuneung_2a.pdf` (정답표)
   - 2026학년도 공식 자료: `https://www.ebsi.co.kr/ebs/xip/xipa/retrieveSCVMainInfo.ebs?irecord=202511133&targetCd=D300` (`external_link_only`)
   - **원문 비복제 원칙**: 본 공개 저장소 및 Git 이력에는 평가원 시험지 PDF 파일, 원문 문제 발췌 이미지, 문항 전체 지문 전사(`stem`)를 포함하지 않습니다. PDF에는 문항 번호와 공식 페이지 링크를 표기하며, 웹에서는 사용자가 `'문제 보기'`를 누른 시점에만 평가원 공식 CDN에서 브라우저가 직접 문항 영역을 표시합니다.

2. **2015 개정 수학과 교육과정 성취기준 (교육부)**
   - `data/curriculum/standards_2015.csv`는 교육부 고시 제2015-74호 및 제2020-236호 수학과 교육과정 성취기준 213건을 정리한 목록이며, 고시 원문 대조 표기를 병기했습니다.

3. **수능 문항별 예상 정답률 (메가스터디 풀서비스)**
   - `data/years/2027.json` 및 `data/years/2026.json`의 `response_rates`는 각 `rate_sources`에 명시된 메가스터디 풀서비스 공개 집계 시점(`observed_at`) 기준 수험생 채점 정답률 메타데이터를 참조합니다.
