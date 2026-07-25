# 저장 구조 및 문서 양식 위험 분석

| 항목 | 값 |
|---|---|
| 상태 | Active |
| 최종 검토 | 2026-07-25 |
| 범위 | JSON·Markdown·edge·cache·backup 저장, API metadata 희소성 |
| 기준 버전 | commit `2a19386`, schema version 1 |
| 데이터 기준 | 1,718 papers, 2,006 edges |
| 관련 문서 | [개발 문서 관리 정책](README.md), [유지보수 기록](maintenance.md) |

## 결론

현재 저장 상태는 dangling edge, 정확한 identifier 충돌, reference
snapshot 불일치가 없는 파일 수준의 정합성을 유지합니다. 주요 위험은
학술 데이터의 의미적 중복, provider별 metadata 희소성, 영구 cache,
다중 파일 작업의 transaction 부재에 집중되어 있습니다.

배포 전에는 writer 보호와 중단 복구, unresolved 병합 정책, cache
freshness, `Papers.md`의 기준 데이터 역할을 우선 확정해야 합니다.

## 측정 결과

### 논문과 식별자

| 항목 | 값 |
|---|---:|
| 전체 문서 | 1,718 |
| read / interest / reference | 13 / 1 / 1,704 |
| DOI canonical ID | 1,115 |
| arXiv canonical ID | 25 |
| OpenAlex canonical ID | 238 |
| Semantic Scholar canonical ID | 40 |
| unresolved canonical ID | 300 |
| 전체 / 고유 edge | 2,006 / 2,006 |
| dangling edge | 0 |
| 정확한 identifier 충돌 | 0 |
| reference snapshot 불일치 | 0 |

### Metadata 희소성

| 필드 | 존재 | 누락 |
|---|---:|---:|
| title | 83.47% | 16.53% |
| year | 82.31% | 17.69% |
| authors | 82.83% | 17.17% |
| citation count | 67.81% | 32.19% |
| reference count | 67.81% | 32.19% |
| field | 66.76% | 33.24% |
| venue | 60.77% | 39.23% |
| primary topic | 36.61% | 63.39% |
| retraction 상태 | 36.61% | 63.39% |
| PDF URL | 28.58% | 71.42% |

Citation count는 OpenAlex 612개, Semantic Scholar 553개에서 왔으며
553개는 값이 없습니다. Provider와 수집 시각이 다른 값을 같은
척도로 비교하면 provider coverage가 그래프 결과에 섞일 수 있습니다.
`null`은 0 또는 false로 변환하지 않습니다.

### Reference 수집

| 항목 | 값 |
|---|---:|
| 루트 논문 | 14 |
| complete / partial | 0 / 14 |
| 외부 reference count 합계 | 944 |
| 실제 생성 edge | 2,006 |
| unresolved 발생 횟수 | 543 |
| 고유 unresolved 노드 | 300 |

모든 루트에서 수집 edge가 저장된 외부 `reference_count`보다
많았습니다. Provider별 집계 범위와 버전 차이도 원인이 될 수 있으므로
edge 초과분 전체를 중복이라고 단정하지 않습니다.

제목을 Unicode NFKC, 대소문자, 구두점을 제거해 비교한 결과 241개
그룹·504개 문서가 중복 후보였고, 그중 173개 그룹·365개 문서에
unresolved ID가 포함됐습니다. 제목 일치만으로 동일 논문을 확정할 수
없으므로 이 결과는 병합 검토 후보를 나타내는 **추정 지표**입니다.

### 저장량

| 항목 | 값 |
|---|---:|
| Canonical JSON 내용 | 4.067MiB |
| Markdown 내용 | 2.478MiB |
| Reference snapshot | 1.292MiB |
| Registry·edge index | 1.573MiB |
| Provider cache | 108개, 16.933MiB |
| Backup | 9개, 34.017MiB |
| JSON·Markdown 파일 block 할당 | 15.312MiB |
| JSON·Markdown 실제 내용 | 6.545MiB |
| 파일 block 할당 비율 | 2.34배 |

Reference snapshot은 JSON 내용의 약 31.8%입니다. Markdown
frontmatter 속성 58,412개 중 13,849개, 약 23.7%가 `null`입니다.

## 위험 등급 요약

| ID | 상태 | 등급 | 내용 |
|---|---|---|---|
| PG-S001 | 잠재 | 치명적 | 다중 파일 transaction·writer lock·journal 부재 |
| PG-S002 | 추정 | 높음 | unresolved reference의 의미적 중복과 노드 분열 |
| PG-S003 | 확인 | 높음 | Reference 완전성과 실제 수집량을 표현하지 못하는 상태 모델 |
| PG-S004 | 확인 | 높음 | 만료 없는 cache와 부정확한 metadata 갱신 시각 |
| PG-S005 | 확인 | 높음 | OpenAlex 실패 시 DOI fallback 제한 |
| PG-S006 | 확인 | 높음 | Semantic Scholar references pagination 부재 |
| PG-S007 | 확인 | 높음 | Provider별 sparse metric의 비교 편향 |
| PG-S008 | 확인 | 높음 | `Papers.md` 기준 파일 역할과 render 동작 불일치 |
| PG-S009 | 잠재 | 높음 | Identifier 승격 시 canonical node 분열 |
| PG-S010 | 확인 | 높음 | Schema·reference collection 검증 범위 부족 |
| PG-S011 | 확인 | 높음 | Cache·backup retention과 용량 상한 부재 |
| PG-S012 | 확인 | 중간 | Reference metadata snapshot 중복 저장 |
| PG-S013 | 확인 | 중간 | Sparse reference 노드의 전체 YAML·null 속성 저장 |
| PG-S014 | 확인 | 중간 | 작은 파일·논문별 디렉터리의 block·inode 비용 |
| PG-S015 | 잠재 | 중간 | Display name 변경에 따른 note path 변경 |
| PG-S016 | 잠재 | 중간 | 문자 수 기준 파일명 제한과 UTF-8 byte 초과 |
| PG-S017 | 확인 | 중간 | Reference 미수집·실패·0개를 구분하지 않는 본문 |
| PG-S018 | 확인 | 중간 | Schema version별 로컬 migration 부재 |
| PG-S019 | 확인 | 낮음 | YAML과 본문의 title·ID·year·authors 반복 |

## 주요 위험

### PG-S001 — 다중 파일 작업의 원자성

`atomic_text()`는 단일 파일을 임시 파일과 `os.replace()`로
교체하지만 add, render, migrate, remove가 갱신하는 JSON, Markdown,
index, `Papers.md` 전체를 하나의 transaction으로 보호하지 않습니다.

`add`는 JSON 저장, 전체 render, `Papers.md` 갱신 순서로 실행합니다.
마지막 단계가 실패하면 루트 JSON은 존재하지만 기준 목록에는 없는
상태가 남을 수 있습니다.

근거:

- `papergraph/repository.py`: `atomic_text`, `replace_all`, backup·restore
- `papergraph/workflow.py`: `add`, `apply_removal`, `migrate_all`
- `papergraph/renderer.py`: `render_all`

검증 계획:

1. 모든 파일 write·replace·unlink 지점에 fault injection
2. add/render/migrate/remove 단계별 강제 종료
3. 동시 writer 두 개 실행
4. 재실행 후 hash와 `validate` 결과 비교

완화 방향:

- Vault 단위 writer lock
- 작업 journal과 commit marker
- staging 상태 완성 후 전환
- add rollback
- restore 자체의 중단 안전성 보장

### PG-S002 — unresolved reference 분열

Crossref reference에 DOI가 없으면 원본 객체 전체를 hash해 unresolved
ID를 만듭니다. 같은 논문도 인용 문헌마다 저자·제목·페이지 표기가
다르면 서로 다른 노드가 됩니다.

근거:

- `papergraph/providers.py`: `_crossref_references`
- unresolved 300개
- unresolved가 포함된 제목 중복 후보 173개 그룹·365개 문서

자동 병합은 서로 다른 버전이나 동명 논문을 잘못 합칠 수 있습니다.
정규화한 제목·연도·첫 저자는 review 후보 생성에만 사용하고, 확정
병합은 강한 identifier 또는 사용자 승인으로 제한합니다.

### PG-S003 — Reference 상태와 수량 의미

현재 `reference_count`는 provider가 보고한 값이고 `references` 길이는
여러 provider 결과를 병합한 로컬 edge 수입니다. 두 값의 출처와
의미가 다르지만 명확한 필드 구분이 없습니다.

권장 필드:

```yaml
reference_count_reported: 60
reference_count_source: openalex
reference_count_collected: 79
reference_candidate_count_raw: 103
reference_unresolved_count: 24
```

Edge에는 provider, 수집 시각, 원본 identifier와 해결 상태를 저장해야
잘못된 관계를 추적하거나 특정 provider 결과만 재평가할 수 있습니다.

### PG-S004 — Cache freshness

Cache 파일이 있으면 TTL 없이 사용합니다. Cached citation count를
다시 document로 변환할 때 현재 시각이 `citation_count_updated_at`에
기록될 수 있어 실제 응답 시각보다 새 데이터처럼 보일 수 있습니다.

완화 방향:

- `cached_at`, `expires_at`, provider와 endpoint version 저장
- Citation·OA·retraction 등 변동 필드별 TTL
- API key를 제외한 cache key
- Atomic cache write
- 손상 cache 격리 후 재요청
- `--refresh`, `--max-cache-age`

### PG-S005·PG-S006 — Provider 가용성과 pagination

DOI OpenAlex 조회가 실패하고 후보가 없으면 Semantic Scholar와
Crossref 단계 전에 예외가 다시 발생합니다. Semantic Scholar
reference 요청은 `limit=1000` 한 번만 사용하고 다음 page를 처리하지
않습니다.

Provider별 실패가 전체 add 실패로 확대되지 않도록 독립적인 fallback
결과와 page 완료 여부를 `reference_collection`에 기록합니다.

### PG-S008 — `Papers.md` 역할

`Papers.md`는 alias, identifier, status, tags를 표현하지만
`render --all`은 기존 root JSON에 tags만 반영합니다. Alias와 status를
기준 데이터로 취급한다면 render에서도 동기화해야 합니다.

권장 역할:

```text
Papers.md
→ root identifier, alias, status, tags에 대한 사용자 의도

data/papers/*.json
→ 정규화한 canonical metadata

papers/*.md, registry, edges
→ 완전히 재생성 가능한 파생 데이터
```

### PG-S009 — Identifier 승격

Canonical ID 우선순위는 DOI, arXiv, OpenAlex, Semantic Scholar,
unresolved 순서입니다. OpenAlex-only 노드에 DOI가 새로 발견되면
새 canonical ID 파일을 저장하면서 이전 파일이 남을 수 있습니다.

현재 실제 identity 충돌은 0개이므로 아직 재현된 결함은 아닙니다.
영구 `paper_uid`, identifier alias table, 명시적인 merge transaction과
redirect가 필요합니다.

### PG-S010 — 검증 범위

현재 schema 검증에서 추가로 확인해야 할 항목:

- `id`, `ids`, `data_path`의 canonical 일치
- year 타입과 범위
- authors 원소 타입
- reference ID·ids 정규화와 문서 내부 중복
- collection 내부 배열·오류 타입
- `complete`와 errors·unresolved의 논리적 일치
- metric 값과 source·updated_at의 동시 존재 조건

## 저장 중복과 문서 양식

### Reference snapshot

Root reference에는 target ID뿐 아니라 ids, title, name, year, authors,
두 note path가 복사됩니다. 같은 값은 target JSON, registry,
`edges.json`, Markdown 링크에도 존재합니다.

현재 snapshot 불일치는 없지만 edge 증가에 따라 저장량과 동기화
비용이 증가합니다. 최소 구조는 target ID만 canonical하게 저장하고
표시 정보는 registry에서 파생하는 방식입니다.

### Sparse frontmatter

Reference 1,704개는 재귀 수집하지 않지만 루트와 동일한 전체
frontmatter를 사용합니다. 값이 없는 선택 속성은 조건부로 생략하고
그래프와 필터에 필요한 속성만 유지하는 경량 reference template을
검토합니다.

### File layout

논문마다 JSON 파일과 Markdown 디렉터리를 생성해 부분 손상 격리와
Obsidian node 생성에는 유리합니다. 반면 작은 파일의 block, inode,
file watcher, Git 탐색 비용이 증가합니다.

현재 최대 파일명은 149 bytes로 안전합니다. `safe_title()`은
140문자 제한이므로 한글·이모지 제목은 255-byte 파일명 제한을 넘을
수 있습니다. Byte 기준 절단과 Windows reserved name 검증이
필요합니다.

### Reference 본문

빈 reference 목록은 현재 실제 0개, 의도적 미수집, provider 실패,
출판사 제한을 같은 문장으로 표시합니다. 본문에 collection 상태와
간략한 원인을 표시하되 API error 전문은 노출하지 않습니다.

## 권장 목표 구조

```text
Papers.md
→ 사용자가 관리하는 root 의도

data/papers/*.json
→ stable paper UID와 canonical metadata

data/edges.*
→ source, target, provider, confidence, collection run

.papergraph/cache
→ 삭제 가능한 TTL 기반 provider cache

papers/*.md
→ 완전히 재생성 가능한 Obsidian 문서

registry·graph config
→ 완전히 재생성 가능한 index와 시각화 상태
```

논문 entity와 citation edge를 분리하고, 변하지 않는 내부 UID와
외부 identifier alias를 구분하는 것이 장기적인 목표입니다. 이 변경은
schema migration과 rollback이 필요하므로 profiling과 fixture 없이
즉시 전면 적용하지 않습니다.

## 개선 우선순위

### P0 — 배포 전 필수

1. Writer lock, transaction journal, 중단 복구
2. Add rollback과 restore 중단 안전성
3. Cache timestamp·TTL·atomic write
4. `Papers.md` source-of-truth 계약
5. Unresolved 중복 audit와 merge·redirect
6. Reference 수집 상태와 수량 분리
7. Identifier 승격 transaction
8. Schema 검증 강화

### P1 — 공식 지원 규모 검증 전

1. Reference snapshot 최소화
2. Cache·backup 상한과 prune
3. 변경 없는 Markdown write 제거
4. Field·edge provenance
5. Semantic Scholar pagination과 provider fallback
6. 값 없는 YAML 속성 조건부 생략
7. 로컬 schema migration

### P2 — 해석성과 편의

1. Reference 상태별 본문 메시지
2. UTF-8 byte 기준 파일명 제한
3. Stable note path 검토
4. Root·reference 템플릿 분리
5. YAML과 본문의 반복 정보 축소

## 분석 한계

- 제목 중복은 휴리스틱이며 동일 논문을 확정하지 않습니다.
- 외부 `reference_count`는 provider마다 집계 기준이 다릅니다.
- 실제 API를 다시 호출하지 않아 현재 provider 응답과 비교하지
  않았습니다.
- Obsidian indexing, file watcher, Graph View 렌더 비용은 측정하지
  않았습니다.
- 동시 실행과 강제 종료 위험은 아직 fault injection으로 재현하지
  않았습니다.

이 한계에 해당하는 항목은 `확인`이 아니라 `추정`, `잠재`,
`미검증`으로 유지합니다.
