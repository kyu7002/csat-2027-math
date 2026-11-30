# 수능 수학 공개 해설

[![CI](https://github.com/kyu7002/csat-2027-math/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kyu7002/csat-2027-math/actions/workflows/ci.yml)
[![GitHub Release](https://img.shields.io/github/v/release/kyu7002/csat-2027-math?label=PDF)](https://github.com/kyu7002/csat-2027-math/releases/latest)
[![MIT License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**2027학년도 수능 수학 46문항의 해설과 4점 19문항의 검증 코드**를 공개합니다. 풀이의 첫 단서부터 별해와 심화 증명까지 문항별로 읽을 수 있습니다. 검증 항목을 열면 Lean이 증명한 명제와 SymPy·Python으로 확인한 계산을 해당 풀이와 함께 볼 수 있습니다.

**[2027학년도 해설 읽기](https://kyu7002.github.io/csat-2027-math/2027/)** · [2026학년도 해설](https://kyu7002.github.io/csat-2027-math/2026/) · [인쇄판 PDF](https://github.com/kyu7002/csat-2027-math/releases/latest/download/csat-2027-print.pdf) · [모바일판 PDF](https://github.com/kyu7002/csat-2027-math/releases/latest/download/csat-2027-mobile.pdf)

## 해설 읽기

- **웹**에서 과목과 번호를 고르면 문제와 함께 첫 단서, 기본 풀이가 바로 이어집니다. 별해와 성취기준·검증 범위는 필요할 때 펼쳐 볼 수 있고, 심화 증명이 있는 문항은 풀이 뒤에 이어서 실었습니다.
- **문항을 열면** 공식 문제지에서 해당 문제가 바로 표시됩니다. 2027학년도 공통 7·9번과 2026학년도 공통 7·8번처럼 선지 순서가 다른 문항은 홀수형·짝수형을 바꿔 확인할 수 있습니다. 문제 아래의 링크에서 원본 PDF도 열 수 있습니다.
- **PDF**는 A4 2단 인쇄판과 휴대폰에서 읽기 좋은 1단 모바일판을 제공합니다. 빠른 정답표에서 해당 해설로 이동할 수 있습니다.

| 어떤 내용을 볼 수 있나요? | 대표 문항 |
| --- | --- |
| 풀이에 필요한 점의 위치를 도해로 따라가기 | [공통 14번 · 로그함수와 평행이동](https://kyu7002.github.io/csat-2027-math/2027/COM-14/) |
| 손풀이의 경우 분류와 코드의 전수 열거를 대조하기 | [확률과 통계 30번 · 세 시행의 조건부확률](https://kyu7002.github.io/csat-2027-math/2027/PROB-30/) |
| 기본 풀이 뒤의 심화 증명과 Lean 정리 살펴보기 | [기하 30번 · 교선 원과 정사영](https://kyu7002.github.io/csat-2027-math/2027/GEO-30/) |

<a href="https://kyu7002.github.io/csat-2027-math/2027/COM-14/"><img src="assets/diagrams/com14.svg" width="540" alt="공통 14번 풀이 도해. 두 로그함수의 그래프와 교점 P, Q, R을 표시한 그림" /></a>

## 검증이 확인하는 것

4점 문항의 **검증 범위**를 펼치면 검증이 출발한 가정, 확인한 결론, 별해에 연결된 정리를 볼 수 있습니다. 화면에서 Lean 정리와 Python 코드를 복사하거나, 발행에 사용한 커밋의 소스로 이동할 수 있습니다.

| 방법 | 확인하는 범위 |
| --- | --- |
| **Lean** | **10문항**은 원문 조건을 옮겨 만든 수학적 모형의 가정에서 정답까지 증명합니다. **9문항**은 풀이에 쓰이는 중간 명제나 계산을 확인합니다. 문항마다 모형에 옮기는 과정과 증명 범위를 기록했습니다. |
| **SymPy·Python** | 문제의 수치를 입력해 식을 다시 계산합니다. 기호 계산, 정확한 유리수 계산, 경우의 수 전수 열거 중 문항에 맞는 방법을 사용합니다. |
| **입력·결과 검사** | 수학적으로 얻은 값과 홀수형·짝수형의 정답 번호를 구분해 비교합니다. 분수 입력의 경계 사례를 검사하고, 풀이·검증 코드·입력의 변경이 기존 결과에 영향을 주면 해당 문항을 재계산합니다. |

예를 들어 **확률과 통계 30번**에서는 한 시행에서 가능한 20가지 결과를 바탕으로 세 시행의 8,000가지를 전수 열거합니다. 조건에 맞는 2,808가지 중 분자에 해당하는 경우는 432가지이고, 두 수의 비는 `2/13`입니다. 웹 해설에는 경우를 나누는 기준이 있고, 검증 기록에는 코드가 확인한 집계와 가정이 있습니다.

[문항별 검증 기록](verification/results/manifest_2027.json) · [Lean 컴파일·공리 검사 결과](verification/results/lean_receipt_2027.json) · [분수 입력 검사 코드](verification/sympy/fraction_checks.py)

## 내 컴퓨터에서 실행하기

### 문항 한 개 검산

[uv](https://docs.astral.sh/uv/)로 Python **3.13.14**와 의존성을 맞춥니다. 현재 공용 CLI는 검산할 때도 PDF 모듈을 불러오므로 `qa` 그룹을 함께 설치합니다. 저장소 루트에서 실행합니다.

```sh
uv sync --locked --no-default-groups --group qa
uv run --locked --no-default-groups --group qa csat-math verify --year 2027 --item PROB-30
```

전체 4점 문항을 계산하려면 `--item PROB-30`을 빼면 됩니다. 저장된 검증 기록과 비교해 영향받은 문항만 재계산하려면 `--changed-only`를 사용합니다.

### 웹과 PDF 만들기

PDF 생성에는 **Typst 0.15.1**과 **Noto Sans KR·Noto Serif KR** 글꼴이 필요합니다. `uv sync --locked`는 PDF 검수와 웹 테스트에 필요한 Python 패키지도 설치합니다.

```sh
uv sync --locked
uv run --locked csat-math build --year 2027 --format all
uv run --locked csat-math preview --year 2026 --item COM-04 --format print
```

전체 출력은 `dist/`, 웹 파일은 `dist/site/`에 생성됩니다. 모바일 화면 테스트는 프로젝트에 고정된 Playwright의 Chromium으로 실행할 수 있습니다.

```sh
uv run --locked playwright install chromium
uv run --locked pytest tests/test_web_e2e.py -q
```

### Lean과 MCP

Lean 검증은 **Lean 4.19.0**과 고정된 **Mathlib 커밋**을 사용합니다. Linux 또는 Windows의 WSL에 Lean 작업 환경을 준비한 뒤 다음 명령을 실행합니다. 환경을 만드는 순서는 [CI의 Lean 검사 작업](.github/workflows/ci.yml#L51)을 참고할 수 있습니다.

```sh
uv run --locked csat-math verify --year 2027 --lean --lean-installation /opt/csat2027-lean
```

`uv run --locked csat-math mcp`로 로컬 읽기 전용 MCP 서버를 실행할 수 있습니다. 문항 목록, 해설과 별해, 검증 범위를 조회하는 데 사용합니다. 전체 의존성은 [버전 고지](NOTICE.md)와 [잠금 파일](uv.lock)에 기록돼 있습니다.

## 프로젝트 구성

웹과 두 종류의 PDF는 **학년도별 해설 데이터**에서 생성합니다. 별해를 추가할 때는 해당 별해가 사용하는 주장과 검증 근거를 연결합니다. 다른 학년도를 추가할 때는 시험의 과목 구성, 배점, 문항 번호와 공식 자료를 학년도 설정에 적습니다. 2026학년도와 2027학년도는 같은 생성기와 템플릿을 사용합니다.

| 위치 | 들어 있는 내용 |
| --- | --- |
| [`configs/years/`](configs/years) · [`data/years/`](data/years) | 학년도 설정, 정답, 해설, 별해, 심화 증명 |
| [`assets/diagrams/`](assets/diagrams) · [`templates/`](templates) | 직접 그린 풀이 도해와 웹·Typst 템플릿 |
| [`verification/`](verification) | 문항별 검증 입력값, Lean 증명, Python 검산, 실행 결과 |
| [`src/csat_math/`](src/csat_math) · [`tests/`](tests) | 실행 명령, 출력 생성기, MCP, 시험 코드 |

## 기여하기

더 짧은 풀이, 보완할 조건, 읽기 어려운 도해를 발견했다면 [GitHub Issues](https://github.com/kyu7002/csat-2027-math/issues/new)에 남겨 주세요. **학년도와 문항 번호, 바꾸려는 단계, 이유**를 함께 적어 주시면 대조하기 쉽습니다. 별해를 제안할 때는 첫 발상과 기존 풀이에서 줄어드는 계산을 알려 주세요. 저장소에서 문항을 검토하거나 고치는 절차는 [문항 편집 스킬](SKILL.md)에 정리했습니다.

## 출처와 라이선스

프로젝트의 자체 해설·도해와 코드는 [MIT License](LICENSE)를 따릅니다. 시험지 저작권은 한국교육과정평가원에 있습니다. 공식 문제지는 평가원·EBSi 공식 서버의 PDF를 브라우저에서 직접 열람합니다. 외부 자료 출처와 라이브러리·글꼴의 이용 조건은 [NOTICE](NOTICE.md)에 정리했습니다.
