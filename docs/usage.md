# 사용 가이드

## 논문 상태

| 상태 | 의미 | references 수집 | `Papers.md` 기록 |
|---|---|---:|---:|
| `read` | 읽은 루트 논문 | 예 | 예 |
| `interest` | 아직 읽지 않았지만 추적할 루트 논문 | 예 | 예 |
| `reference` | 루트가 인용하는 1단계 참고문헌 | 아니요 | 아니요 |

신규 논문의 기본 상태는 `read`입니다. 기존 루트에 `--status`를 생략하면 현재 상태를 유지합니다.

## 논문 추가

```bash
python -m papergraph add '10.1145/3592433' --name '3DGS'
python -m papergraph add 'arxiv:2003.08934' --name 'NeRF'
python -m papergraph add '10.1000/example' --name '관심 논문' --status interest
```

- `--name`은 Graph View에 표시할 별칭입니다.
- 조회된 제목, ID, 연도, 저자, 출처를 확인한 후 저장합니다.
- 자동화에서는 `--yes-paper`로 논문 확인을 생략할 수 있습니다.
- DOI 또는 arXiv ID가 같은 기존 노드는 재사용합니다.
- 루트의 확인 가능한 1단계 references만 수집하며 재귀 확장하지 않습니다.
- 기존 루트 상태를 바꾸려면 `--status read` 또는 `--status interest`를 명시해 다시 추가합니다.

## `Papers.md`와 사용자 태그

`Papers.md`는 루트 논문을 복원하는 기준 목록입니다.

```markdown
# Papers

## Read

- 3DGS : DOI:10.1145/3592433 | TAGS:gaussian-splatting, survey
- NeRF : ARXIV:2003.08934

## Interest

- 관심 논문 : DOI:10.1000/example | TAGS:slam, group1
```

규칙은 다음과 같습니다.

- 항목 형식은 `- 별칭 : DOI:값` 또는 `- 별칭 : ARXIV:값`입니다.
- 사용자 태그는 선택적인 `| TAGS:tag1, tag2`에 기록합니다.
- 체크박스, 일반 텍스트, 중복 DOI/arXiv, 지원하지 않는 섹션은 오류입니다.
- 상태 섹션이 없는 목록은 `read`로 해석합니다.
- `read`, `interest`, `reference` 태그는 상태에서 자동 생성하므로 `TAGS:`에 쓰지 않습니다.
- 태그에는 공백을 사용할 수 없습니다.
- 사용자 태그는 생성 노트가 아니라 `Papers.md`에서 관리해야 재구축 후에도 복원됩니다.

`add`는 확정된 루트 논문을 기준 목록에 자동 반영합니다. 같은 식별자가 있으면 항목을 중복 생성하지 않고 별칭과 상태를 갱신합니다.

## fetch, render, migrate 차이

| 명령 | 기준 | 네트워크 | 결과 |
|---|---|---:|---|
| `fetch <ID>` | 외부 API | 사용 | JSON만 수집·갱신 |
| `render --all` | `Papers.md`와 기존 JSON | 미사용 | 사용자 태그, 모든 노트, 백링크 속성, Graph 설정 재생성 |
| `migrate --all` | `Papers.md`와 외부 API | 사용 | JSON과 노트 전체 재구축 |

템플릿이나 `Papers.md`의 사용자 태그만 반영하려면 `render --all`을 사용합니다. 최신 metadata와 references까지 다시 수집하려면 `migrate --all`을 사용합니다.

마이그레이션 전에 생성 상태는 `.papergraph/migrations/`에 백업됩니다. 논문 수에 따라 API 요청과 생성 노드가 많아질 수 있습니다.

## 안전 제거

먼저 변경 계획을 확인합니다. dry run은 파일을 수정하거나 API를 호출하지 않습니다.

```bash
python -m papergraph remove '<DOI 또는 arXiv ID>' --dry-run
```

계획이 맞으면 실제 제거를 실행합니다.

```bash
python -m papergraph remove '<DOI 또는 arXiv ID>'
```

- `read`와 `interest` 루트만 직접 제거할 수 있습니다.
- 다른 루트가 인용하는 대상은 삭제하지 않고 `reference`로 강등합니다.
- 남은 루트에서 사용하지 않는 reference는 함께 제거합니다.
- 적용 전 `Papers.md`, JSON, Markdown, registry, edges를 백업합니다.
- 확인 후 상태가 바뀌면 적용 전에 중단합니다.
- 렌더링이나 검증이 실패하면 백업 상태로 복구합니다.
- 자동화에서만 `--yes` 사용을 권장합니다.

## 검증

```bash
python -m papergraph validate
```

검증 범위는 다음과 같습니다.

- `Papers.md`와 `read`/`interest` JSON의 양방향 누락
- 기준 목록과 JSON의 status 및 사용자 태그 일치
- JSON이 가리키는 reference 대상 존재
- 생성 노트와 reference 링크 대상 존재

외부 API 메타데이터가 원문 참고문헌과 완전히 일치하는지는 검증하지 않습니다.

## 표시 이름과 링크

표시 이름은 `name > title > ID` 순서입니다. 중복 판정과 실제 저장 경로는 정규화 ID를 사용하므로 제목이나 별칭이 바뀌어도 논문 정체성과 인용 관계가 유지됩니다.
