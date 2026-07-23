# 데이터 및 문제 해결

## 파일 구조

| 경로 | 역할 | 직접 수정 |
|---|---|---|
| `Papers.md` | 루트 논문과 사용자 태그 기준 목록 | 지정 형식 안에서 가능 |
| `templates/paper.md.j2` | 생성 논문 노트 템플릿 | 가능 |
| `data/papers/*.json` | 정규화된 논문 기준 데이터 | 비권장 |
| `papers/*.md` | Obsidian용 생성 노트 | 비권장 |
| `.papergraph/registry.json` | 식별자와 생성 경로 인덱스 | 비권장 |
| `.papergraph/edges.json` | 로컬 인용 edge | 비권장 |
| `.papergraph/cache/providers/` | 공급자 원본 응답 캐시 | 비권장 |
| `.papergraph/migrations/` | 마이그레이션·제거 백업 | 비권장 |

생성 노트 형식을 변경하려면 `papers/*.md`가 아니라 템플릿을 수정하고 `render --all`을 실행합니다. 사용자 태그는 생성 노트가 아니라 `Papers.md`에서 관리합니다.

## 데이터 수집 범위

- 루트 논문의 확인 가능한 1단계 references를 수집합니다.
- reference의 references는 재귀 수집하지 않습니다.
- 같은 DOI 또는 arXiv ID는 기존 노드를 재사용합니다.
- DOI, arXiv, OpenAlex, Semantic Scholar ID 순으로 안정적인 식별자를 선택합니다.
- 영구 식별자가 없는 서지 항목은 `unresolved:<hash>`로 보존할 수 있습니다.
- API 데이터는 실제 PDF 참고문헌과 완전히 같다고 보장되지 않습니다.

## reference 수집 상태

| 상태 | 의미 |
|---|---|
| `complete` | 설정된 공급자에서 references 수집 완료 |
| `partial` | 일부 공급자 실패 또는 일부 메타데이터 누락 |
| `unavailable` | 공급자가 references를 제공하지 않음 |
| `not_collected` | references를 수집하지 않는 reference 노드 |

`partial`은 생성된 모든 링크가 잘못됐다는 의미가 아닙니다. 성공한 공급자의 결과와 오류 원인을 함께 보존합니다.

## 주요 오류

| 표시 또는 오류 | 원인 | 대응 |
|---|---|---|
| `HTTP 429` | 공급자 요청 한도 초과 | 안내된 시간 이후 재실행하거나 정식 한도 상향 요청 |
| Semantic Scholar `data: null` | 출판사 정책 등으로 references 미제공 | 다른 공급자 결과를 사용하며 해당 루트는 partial 처리 |
| `HTTP 404` | 해당 공급자에 논문 또는 상세 reference 없음 | DOI/arXiv 확인 후 다른 공급자 결과 사용 |
| 제목 없는 `openalex:<ID>` | reference ID는 있으나 상세 레코드 없음 | 링크를 유지하고 이후 수집에서 보완 |
| `unresolved:<hash>` | 영구 ID 없는 서지 문자열 | 원문에서 DOI/arXiv를 확인하기 전 자동 병합하지 않음 |
| 제목·저자·연도 누락 | 원본 API 필드 누락 | ID 기반 노드는 유지되며 다음 수집에서 보완 가능 |
| 오프라인 캐시 없음 | `--offline` 요청에 필요한 응답 없음 | 네트워크 승인 후 다시 실행 |

## 백업과 복구

`migrate --all`과 실제 `remove`는 변경 전 생성 상태를 `.papergraph/migrations/<timestamp>/`에 백업합니다.

제거 작업은 계획 생성 시 `Papers.md`와 전체 JSON의 지문을 저장합니다. 확인 과정에서 데이터가 바뀌면 적용 전에 중단합니다. 렌더링이나 검증 실패 시 `Papers.md`, JSON, Markdown, registry, edges를 백업에서 복구합니다.

공급자 캐시와 이전 백업은 자동으로 정리하지 않습니다.

## 무결성 문제 대응

1. `Papers.md` 형식과 중복 식별자를 확인합니다.
2. `python -m papergraph validate`를 실행합니다.
3. 템플릿 또는 Graph 파생 속성 문제면 `render --all`을 실행합니다.
4. 기준 목록, JSON, references가 불일치하면 `migrate --all`로 재구축합니다.
5. 논문을 제거할 때는 직접 삭제 대신 `remove --dry-run`으로 계획부터 확인합니다.

## 보안

- API 키를 Markdown, JSON, 명령행 인자, Git 기록에 넣지 않습니다.
- 키는 `keys add`의 숨겨진 프롬프트로 등록합니다.
- 오류 메시지와 URL에서는 키 관련 query 값을 마스킹합니다.
