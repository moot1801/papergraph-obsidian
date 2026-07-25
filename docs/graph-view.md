# Graph View 가이드

## 준비

저장소에 포함된 **PaperGraph Dynamic Graph** 플러그인을 설치합니다.

```bash
conda run -n papergraph npm ci --prefix obsidian-plugin/papergraph-dynamic-graph
bash scripts/install-obsidian-plugin.sh
```

Obsidian의 커뮤니티 플러그인 설정에서 다음 상태를 확인한 뒤 Obsidian을 다시 로드합니다.

| 플러그인 | 상태 |
|---|---|
| PaperGraph Dynamic Graph | 활성 |
| Custom Node Size | 비활성 |
| Graph Presets | 기존 프리셋 가져오기 확인 후 비활성 |

PaperGraph Dynamic Graph 0.2.0은 최초 실행 시 기존 Graph Presets의 이름과 Graph 옵션을 자동으로 가져옵니다. 기존 `.obsidian/plugins/graph-presets/data.json`은 수정하거나 삭제하지 않으므로, 문제가 생기면 Graph Presets를 다시 활성화할 수 있습니다.

프리셋마다 저장 용량이 크게 증가하고 필터 변경 후 오래된 상태가 되기 쉬운 `nodePositions`는 가져오지 않습니다.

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

플러그인이 활성화되면 reference 백링크는 **현재 각 Graph View에 표시된 PaperGraph 논문 노드**에서 들어오는 고유 인용 edge만 계산합니다.

- 중복 reference는 한 번만 계산합니다.
- 자기 참조와 로컬에 없는 대상은 제외합니다.
- 필터로 숨겨진 source와 target은 모두 제외합니다.
- 양수 고유 백링크 값에 dense rank를 적용합니다.
- 작은 정수 차이가 많은 분포에서도 크기와 티어가 구분됩니다.
- Graph 탭이 여러 개면 각 탭의 보이는 노드 집합을 독립적으로 계산합니다.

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

## 필터와 자체 프리셋

PaperGraph Dynamic Graph는 Graph renderer가 필터를 적용해 만든 노드 목록을 기준으로 유도 부분 그래프를 계산합니다. 자체 프리셋을 바꾸면 표시된 논문의 범위에 맞춰 reference 크기와 티어 색상이 다시 정해집니다.

프리셋에는 다음 설정이 함께 저장됩니다.

- 기본 Graph 필터
- 태그·첨부·고아 노드 등 표시 옵션
- 색상 그룹
- 링크 거리·반발력 등 force 옵션
- PaperGraph 시각화 프로필
- 동적 크기·색상 적용 여부

| 작업 | 방법 |
|---|---|
| 프리셋 전환 | 리본의 네트워크 아이콘 또는 `그래프 프리셋 적용` 명령 |
| 새 프리셋 | Graph 설정 조정 후 `현재 Graph View를 새 프리셋으로 저장` |
| 기존 프리셋 수정 | Graph 설정 조정 후 `활성 그래프 프리셋 업데이트` |
| 프리셋 삭제 | `활성 그래프 프리셋 삭제` |
| 지표 강제 갱신 | `현재 Graph View 지표 다시 계산` |

PaperGraph 논문의 색상은 Obsidian Graph 색상 그룹보다 우선하며, 논문이 아닌 노드는 기존 색상을 유지합니다.

## 대규모 Vault 최적화

- Graph View가 정지한 동안 전체 노드와 frontmatter를 반복 검사하지 않습니다.
- renderer의 연속 `setData()` 호출은 한 animation frame으로 병합합니다.
- 표시 노드 집합과 metadata revision이 같으면 이전 계산 결과를 재사용합니다.
- 최근 프리셋의 결과만 메모리 LRU 캐시에 보관합니다. 기본값은 8개이며 설정에서 1~20개로 조정할 수 있습니다.
- 문서가 바뀌면 모든 프리셋을 즉시 계산하지 않고 캐시를 만료한 뒤 현재 Graph View만 갱신합니다.
- 실제 크기나 색상이 달라진 노드가 없으면 renderer redraw를 호출하지 않습니다.

전체 Vault 문서 수보다 **현재 프리셋에 표시되는 노드와 edge 수**가 native Graph View 성능에 더 큰 영향을 줍니다. 대규모 그래프에서는 하나의 전체 프리셋보다 분야별 프리셋과 Local Graph를 함께 사용하는 것이 안정적입니다.

## Obsidian 설정 주의사항

- 자체 프리셋을 저장하면 현재 링크 거리, 반발력 등 Graph 옵션도 함께 저장됩니다.
- 기존 사용자 색상 그룹은 PaperGraph 관리 query와 충돌하지 않으면 유지합니다.
- Custom Node Size를 함께 활성화하면 `node.weight`를 계속 덮어써 동적 크기와 충돌합니다.
- 외부 Graph Presets를 함께 활성화하면 두 플러그인이 Graph 옵션을 중복 적용할 수 있습니다.
- 다른 노드 색상 변경 플러그인과 함께 사용하면 마지막으로 적용된 색상이 표시될 수 있습니다.
- Graph renderer는 Obsidian의 공개 Plugin API가 아니므로 Obsidian 업데이트 후 크기나 색상이 적용되지 않으면 플러그인 호환성 점검이 필요합니다.
- `Papers.md`와 `.papergraph`는 기본 Graph 검색에서 제외합니다.
- Obsidian이 실행 중이면 메모리의 이전 `graph.json` 설정을 다시 저장할 수 있습니다.
- 최초 적용이나 색상 규칙 변경 시 Obsidian을 종료하고 `render --all`을 실행한 뒤 다시 여는 것이 안전합니다.
- PaperGraph 관리 색상 그룹을 직접 수정하면 다음 렌더링에서 기본값으로 돌아갑니다.

## 사용 팁

- 전체 흐름은 Global Graph, 직접 관계는 Local Graph가 보기 편합니다.
- references가 많으면 논문 몇 편만으로도 그래프가 빠르게 커질 수 있습니다.
- 제목 없는 노드는 ID로 표시되며 이후 메타데이터가 확보되면 같은 노드가 갱신됩니다.
- 필터와 사용자 태그를 함께 사용해 분야, 논문 유형, 프로젝트 그룹별 보기를 구성할 수 있습니다.
