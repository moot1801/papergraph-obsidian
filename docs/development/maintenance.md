# PaperGraph 유지보수 기록

| 항목 | 값 |
|---|---|
| 상태 | Active |
| 최종 검토 | 2026-07-25 |
| 범위 | Workflow 성능, 무결성, 복구 가능성 |
| 관련 정책 | [개발 문서 관리 정책](README.md) |
| 관련 분석 | [저장 구조 및 문서 양식 위험 분석](structural-risk-analysis.md) |

## 목적

PaperGraph의 정확성, 데이터 무결성, 복구 가능성, 확장성을 재현 가능한 테스트와 benchmark로 검증합니다. 확인된 결함과 아직 검증되지 않은 위험을 구분하며, profiling 근거 없이 대규모 재작성을 진행하지 않습니다.

## 현재 데이터 흐름

```text
CLI
→ PaperGraph workflow
→ CitationProviders / Papers.md
→ PaperRepository JSON
→ GraphSynchronizer
→ PaperRenderer Markdown
→ registry.json / edges.json / Obsidian graph.json
```

주요 책임:

| 계층 | 파일 | 책임 |
|---|---|---|
| CLI | `papergraph/cli.py` | 명령 파싱, 확인, 결과 출력 |
| Workflow | `papergraph/workflow.py` | add, render, validate, remove, migrate 조정 |
| Provider | `papergraph/providers.py` | API, cache, metadata/reference 병합 |
| Repository | `papergraph/repository.py` | JSON·index 저장, backup·restore, 기본 검증 |
| Graph sync | `papergraph/graph_sync.py` | reference 정합화, 지표 계산, render 연결 |
| Renderer | `papergraph/renderer.py` | Jinja Markdown 생성, stale note 정리 |
| Removal | `papergraph/removal.py` | 안전한 제거 계획과 상태 fingerprint |

## 2026-07-25 workflow baseline

환경:

- Python 3.13.14
- Linux 6.8.0 x86_64
- seed `20260725`
- API 요청 없음
- 합성 root 비율 10%

### 변경 전

| Papers / Edges | Operation | Seconds | JSON reads | Atomic replaces | Python peak |
|---:|---|---:|---:|---:|---:|
| 100 / 900 | unchanged render | 0.094 | 200 | 103 | 3.8MiB |
| 100 / 900 | validate | 0.051 | 200 | 0 | 1.6MiB |
| 100 / 900 | plan remove | 0.097 | 300 | 0 | 3.0MiB |
| 1,000 / 10,000 | unchanged render | 1.500 | 2,000 | 1,003 | 41.8MiB |
| 1,000 / 10,000 | validate | 0.821 | 2,000 | 0 | 17.6MiB |
| 1,000 / 10,000 | plan remove | 1.520 | 3,000 | 0 | 32.2MiB |
| 10,000 / 100,000 | unchanged render | 9.902 | 20,000 | 10,003 | 410.4MiB |
| 10,000 / 100,000 | validate | 5.953 | 20,000 | 0 | 166.6MiB |
| 10,000 / 100,000 | plan remove | 67.456 | 30,000 | 0 | 323.6MiB |
| 10,000 / 100,000 | apply removal | 26.720 | 49,996 | 20,002 | 568.4MiB |

10,000개 fixture의 process peak RSS는 약 1.41GiB였습니다. 최초 render 후 디스크 사용량은 114.66MiB, remove backup과 새 상태를 함께 보관한 뒤에는 229.24MiB였습니다.

### Remove identity index 적용 후

| Papers / Edges | Operation | Before | After | 변화 |
|---:|---|---:|---:|---:|
| 10,000 / 100,000 | plan remove | 67.456초 | 10.128초 | 약 85.0% 감소 |

변경 내용:

- remaining root마다 전체 document를 다시 검색하던 `O(R × N)` 실행 경로 제거
- 모든 document identity를 한 번 index한 뒤 `O(1)` 평균 조회
- 전체 계획 계산을 `O(N + R + E)` 범위로 제한
- 동일 identifier가 여러 document에 존재할 때 제거 거부 동작 유지

변하지 않은 항목:

- `plan_remove`의 JSON 30,000회 로드
- 사전 `validate`와 state fingerprint
- 제거 결과, backup, apply·rollback 절차

## 위험 목록

| ID | 상태 | 심각도 | 내용 | 근거 |
|---|---|---:|---|---|
| PG-R001 | 해결 | 높음 | remove 계획의 root별 전체 identity 재탐색 | 10k에서 67.456초 재현, index 후 10.128초 |
| PG-R002 | 확인 | 높음 | 변경 없는 render도 모든 Markdown과 index를 replace | 10k에서 10,003회 replace |
| PG-R003 | 확인 | 중간 | validate가 JSON을 최소 두 번 전체 로드 | 모든 규모에서 정확히 `2N` reads |
| PG-R004 | 확인 | 높음 | apply removal이 반복 전체 로드·rewrite 수행 | 10k에서 49,996 reads, 20,002 replaces |
| PG-R005 | 확인 | 중간 | migration/remove backup에 retention 정책 없음 | repository backup은 생성만 하고 prune 없음 |
| PG-R006 | 잠재 | 높음 | SIGKILL·전원 중단 시 다중 파일 transaction 복구 불가 | exception rollback은 있으나 journal·commit marker 없음 |
| PG-R007 | 확인 | 높음 | migrate prepare가 reference마다 기존 JSON 전체 탐색 | `_preserve_existing()` → `find_by_identity()` → `documents()` |
| PG-R008 | 확인 | 높음 | 대량 reference 병합이 누적 목록 선형 탐색 | `merge_document_list()` 최악 `O(N²)` |
| PG-R009 | 잠재 | 높음 | 동시 add/render/remove의 writer lock 부재 | lock 구현 미확인, 동시성 재현 테스트 필요 |
| PG-R010 | 미검증 | 높음 | 100k papers / 1M edges의 메모리·graceful failure | 아직 초대규모 benchmark 미실행 |

상태 정의:

- `확인`: 코드 경로 또는 benchmark로 현재 발생을 입증
- `잠재`: 코드상 가능하지만 fault injection으로 재현 전
- `미검증`: 증거가 부족하여 결론을 내리지 않음
- `해결`: 회귀 테스트와 동일 조건 재측정 완료

## 개선 우선순위

1. 변경 없는 JSON·Markdown·index의 atomic replace 생략
2. validate와 plan_remove가 같은 document snapshot을 재사용하도록 개선
3. render의 Papers.md identity 대조를 index화
4. migrate prepare용 repository identity snapshot 구성
5. `merge_document_list()`의 충돌 안전 identity index 적용
6. writer lock과 interruption journal 설계·fault injection
7. backup retention·용량 경고·명시적 prune 정책
8. 10k 반복 측정 안정화 후 100k/1M isolated benchmark
9. 실제 Obsidian indexing·file watcher·Graph View 비용 별도 측정

## 호환성과 rollback

이번 remove identity index 변경은 저장 schema와 생성 파일 형식을 바꾸지 않습니다. 문제가 발생하면 `papergraph/removal.py`의 identity index 변경만 되돌릴 수 있으며 data migration이나 backup 복원은 필요하지 않습니다.

아직 해결하지 않은 위험은 성능이 느리다는 이유만으로 저장 형식이나 transaction 경계를 변경하지 않습니다. 데이터 포맷 변경이 필요한 경우 별도의 migration·rollback 계획과 interruption test를 먼저 작성합니다.
