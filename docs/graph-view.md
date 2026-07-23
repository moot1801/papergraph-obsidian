# Graph View 가이드

## 준비

노드별 크기를 적용하려면 Obsidian Community Plugin **Custom Node Size**를 설치하고 활성화한 뒤 플러그인이 읽을 속성을 `node_size`로 설정합니다.

PaperGraph는 `add`, `remove`, `migrate --all`, `render --all` 이후 다음 항목을 동기화합니다.

- 논문 Markdown의 백링크·그래프 파생 속성
- `.obsidian/graph.json`의 방향 화살표와 검색 제외 조건
- PaperGraph가 관리하는 상태·티어 색상 그룹

## 노드 크기와 색상

| 상태 | 크기 | 색상 |
|---|---:|---|
| `read` | 36 고정 | 녹색 |
| `interest` | 36 고정 | 파란색 |
| `reference` | 백링크에 따라 6~72 | `none`부터 `hub`까지 7단계 |

reference 백링크는 로컬 PaperGraph 논문 노드에서 들어오는 고유 인용 edge만 계산합니다.

- 중복 reference는 한 번만 계산합니다.
- 자기 참조와 로컬에 없는 대상은 제외합니다.
- 양수 고유 백링크 값에 dense rank를 적용합니다.
- 작은 정수 차이가 많은 분포에서도 크기와 티어가 구분됩니다.

`backlink_*`, `graph_*`, `node_size`는 렌더링 시 다시 계산되는 파생 속성입니다. 원본 API JSON에는 저장하지 않습니다.

## 상태와 사용자 태그 필터

생성 노트에는 `status`와 `tags`가 모두 있으므로 Obsidian 검색 문법으로 범위를 좁힐 수 있습니다.

예시:

```text
[status:read] OR [status:reference]
[tags:gaussian-splatting]
[tags:survey] ([status:read] OR [status:reference])
```

상태는 노드의 역할을 나타내고, 사용자 태그는 분야·논문 유형·임의 그룹을 나타냅니다. 한 `read` 논문을 `gaussian-splatting`, `slam`, `survey`처럼 여러 그룹에 포함할 수 있습니다.

## 현재 필터 제한

현재 `node_size`와 `graph_tier`는 저장된 전체 PaperGraph 그래프에서 계산됩니다. Obsidian 기본 필터가 일부 노드를 숨겨도 표시된 부분 그래프만으로 백링크를 다시 계산하지 않습니다.

따라서 필터는 노드 표시 범위와 기본 색상 그룹에는 적용되지만, reference의 상대 크기·티어는 전체 그래프 기준을 유지합니다. 필터 변경에 따른 실시간 재계산은 현재 기능에 포함되지 않습니다.

## Obsidian 설정 주의사항

- PaperGraph는 기존 링크 거리, 반발력 등 관리하지 않는 사용자 설정을 유지합니다.
- 기존 사용자 색상 그룹은 PaperGraph 관리 query와 충돌하지 않으면 유지합니다.
- `Papers.md`와 `.papergraph`는 기본 Graph 검색에서 제외합니다.
- Obsidian이 실행 중이면 메모리의 이전 `graph.json` 설정을 다시 저장할 수 있습니다.
- 최초 적용이나 색상 규칙 변경 시 Obsidian을 종료하고 `render --all`을 실행한 뒤 다시 여는 것이 안전합니다.
- PaperGraph 관리 색상 그룹을 직접 수정하면 다음 렌더링에서 기본값으로 돌아갑니다.

## 사용 팁

- 전체 흐름은 Global Graph, 직접 관계는 Local Graph가 보기 편합니다.
- references가 많으면 논문 몇 편만으로도 그래프가 빠르게 커질 수 있습니다.
- 제목 없는 노드는 ID로 표시되며 이후 메타데이터가 확보되면 같은 노드가 갱신됩니다.
- 필터와 사용자 태그를 함께 사용해 분야, 논문 유형, 프로젝트 그룹별 보기를 구성할 수 있습니다.
