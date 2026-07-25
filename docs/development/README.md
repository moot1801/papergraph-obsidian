# PaperGraph 개발 문서

이 디렉터리는 사용자 설명서와 분리된 개발·유지보수 기록을 관리합니다.
루트 `README.md`와 `docs/setup.md`, `docs/usage.md`,
`docs/graph-view.md`, `docs/data-and-troubleshooting.md`는 설치와 사용을
위한 사용자 문서로 유지합니다.

## 문서 목록

| 문서 | 역할 |
|---|---|
| [유지보수 기록](maintenance.md) | Workflow benchmark, 위험 목록, 개선 이력 |
| [저장 구조 및 문서 양식 위험 분석](structural-risk-analysis.md) | 저장 모델, metadata 희소성, 문서 생성 구조의 위험 평가 |

## 문서 분류

| 분류 | 위치·이름 | 기록 내용 |
|---|---|---|
| 현재 구조 | `architecture.md` | 현재 데이터 흐름, 계층별 책임, 변경 경계 |
| 위험 목록 | `*-risk-analysis.md` | 확인 결함, 잠재 위험, 측정 근거, 완화 방안 |
| 유지보수 | `maintenance.md` | 활성 backlog, 완료 개선, 현재 성능 기준선 |
| Benchmark | `benchmarks/YYYY-MM-DD-*.md` | 환경, fixture, 명령, 원시 결과 요약 |
| 설계 결정 | `decisions/NNNN-*.md` | 선택 배경, 대안, 결과, rollback |
| Migration | `migrations/vN-to-vM.md` | 데이터 변환, 호환성, 검증, 복구 절차 |

아직 문서가 없는 분류는 실제 기록이 필요할 때 생성합니다. 빈 문서나
미래 계획만을 위한 placeholder는 만들지 않습니다.

## 필수 머리말

모든 개발 문서는 제목 바로 아래에 다음 정보를 표로 기록합니다.

| 항목 | 작성 기준 |
|---|---|
| 상태 | `Draft`, `Active`, `Superseded`, `Archived` 중 하나 |
| 최종 검토 | `YYYY-MM-DD` |
| 범위 | 분석하거나 결정한 기능과 데이터 경계 |
| 기준 버전 | commit hash, schema 또는 plugin version |
| 관련 문서 | 선행 분석, 결정, migration, 사용자 문서 |

일회성 benchmark에는 실행 환경, 데이터 규모, seed, 실행 명령과
측정 시각도 함께 기록합니다.

## 사실과 추정 구분

개발 기록은 다음 상태를 사용합니다.

| 상태 | 의미 |
|---|---|
| 확인 | 코드 경로, 테스트 또는 측정으로 현재 발생을 입증 |
| 잠재 | 구조상 발생할 수 있으나 아직 재현하지 않음 |
| 추정 | 간접 지표가 있으나 원인을 확정하지 못함 |
| 미검증 | 판단할 증거가 부족함 |
| 해결 | 회귀 테스트와 동일 조건 재측정을 완료 |

`추정`과 `잠재` 항목에는 반드시 근거 파일 경로와 검증 방법을
기록합니다. 제목 유사도처럼 오탐이 가능한 결과는 동일 논문으로
단정하지 않고 검토 후보로만 표현합니다.

## 위험 등급

| 등급 | 기준 |
|---|---|
| 치명적 | 데이터 손실·손상, 복구 불가, credential 노출 가능성 |
| 높음 | 그래프 정확성·주요 명령 신뢰성·공식 지원 규모에 큰 영향 |
| 중간 | 성능·용량·해석 가능성을 저하하지만 우회 또는 복구 가능 |
| 낮음 | 기능 정확성에 직접 영향이 적은 중복·표현·편의 문제 |

심각도와 발생 상태는 별도로 기록합니다. 예를 들어 아직 재현되지
않았더라도 데이터 손실 가능성이 크면 `치명적·잠재`로 분류합니다.

## 변경 및 갱신 정책

다음 변경은 관련 개발 문서를 같은 commit에서 갱신합니다.

- schema, canonical ID, reference 또는 edge 형식 변경
- `Papers.md`, JSON, Markdown 사이의 기준 데이터 역할 변경
- add, render, validate, migrate, remove의 저장 순서 변경
- provider, cache, retry, pagination, batching 정책 변경
- backup, rollback, writer lock, journal 정책 변경
- benchmark 결과나 공식 지원 규모 변경
- Obsidian plugin이 사용하는 frontmatter 속성 변경

측정값은 기존 값을 덮어써서 이력을 잃지 않습니다. 동일 조건의 새
결과를 추가하고 이전 결과에는 `Superseded` 또는 적용 기간을
표시합니다. 더 이상 유효하지 않은 문서는 삭제보다 `Archived` 또는
대체 문서 링크를 우선합니다.

## 사용자 문서와의 경계

사용자 문서에는 다음 내용만 포함합니다.

- 설치와 API key 설정
- 일반적인 명령과 입력 형식
- 생성 파일의 사용자 수정 범위
- 오류 메시지별 복구 절차
- Graph View와 plugin 사용법

내부 benchmark, 위험 ID, profiling, 구현 대안, 미확정 설계는
`docs/development/`에서 관리합니다. 개발 변경으로 사용자 명령이나
데이터 호환성이 달라지면 사용자 문서도 같은 commit에서 갱신합니다.

## 보안과 저장 금지 항목

개발 문서와 Git 기록에는 다음 정보를 저장하지 않습니다.

- API key, credential 원문, 인증 header
- 사용자 홈 디렉터리를 포함한 불필요한 절대 경로
- 원본 provider 응답 전체와 대량의 논문 metadata
- 재현에 필요하지 않은 개인 환경 정보
- 삭제·복구가 불가능한 파괴적 실행 절차

원시 benchmark 결과가 크면 Git에 그대로 추가하지 않고 요약값,
fixture 생성 조건, 재현 명령과 임시 결과 경로만 기록합니다.
