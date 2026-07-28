# Graph View 가이드

## 준비

저장소에 포함된 자체 플러그인을 설치합니다.

```bash
conda run -n papergraph npm ci --prefix obsidian-plugin/papergraph-dynamic-graph
bash scripts/install-obsidian-plugin.sh
```

Obsidian의 `Settings → Community plugins`에서 `PaperGraph Dynamic Graph`를 활성화하고 Obsidian을 다시 로드합니다. Graph Presets나 Custom Node Size 같은 외부 플러그인은 필요하지 않습니다.

기존 Graph Presets 데이터가 있고 PaperGraph 프리셋이 비어 있다면 최초 실행 시 이름과 Graph 옵션만 한 번 가져옵니다. 원본 `data.json`은 변경하지 않으며 용량이 큰 `nodePositions`는 가져오지 않습니다.

## 한 줄 제어 막대

Global Graph를 열면 상태바에 다음 형식의 제어 막대가 나타납니다.

```text
📚 GS ▾ │ 🔎 Shared · 2+ ▾ │ 📊 212 / 1,003 · 791 hidden
```

| 영역 | 기능 |
|---|---|
| `📚 Preset ▾` | 프리셋 즉시 전환, 저장, 업데이트, 복원, 이름 변경, 복제, 삭제 |
| `🔎 Reference ▾` | reference 포함 기준 선택과 상세 임계값 설정 |
| `📊 Statistics` | 현재 표시/전체 노드, 숨긴 reference, edge, 상태별 논문과 공유 수 분포 확인 |

프리셋 이름 뒤의 `*`는 현재 PaperGraph 설정이 아직 활성 프리셋에 저장되지 않았음을 뜻합니다.

## 프리셋

프리셋에는 다음 값이 함께 저장됩니다.

- Obsidian 기본 Graph 검색 필터
- 태그·첨부·고아 노드·방향 화살표 등의 표시 옵션
- 색상 그룹
- 링크 거리·반발력 등의 force 옵션
- PaperGraph 크기·색상 적용 여부
- reference 필터 방식과 임계값

노드 위치는 저장하지 않습니다.

| 작업 | 상태바 메뉴 |
|---|---|
| 전환 | `📚` 목록에서 선택하면 즉시 적용 |
| 신규 저장 | `Save current as new…` |
| 변경 저장 | `Update active preset` |
| 저장 상태 복원 | `Restore active preset` |
| 이름 변경·복제·삭제 | `Rename`, `Duplicate`, `Delete active` |

## Reference 필터

Obsidian 기본 검색 필터가 먼저 적용되고, PaperGraph는 그 결과 안에서 reference 조건을 적용합니다. `status: read`와 `status: interest`는 항상 유지하며 `status: reference`만 포함하거나 제거합니다.

| 모드 | 동작 |
|---|---|
| `All references` | 기본 Graph 필터가 찾은 모든 reference 표시 |
| `Shared in library` | 현재 기본 필터에 포함된 `read`·`interest` 논문 중 minimum 이상이 인용한 reference만 표시 |
| `Global citations` | YAML `citation_count`가 minimum 이상인 reference만 표시 |

`Details…`에서 minimum을 조정할 수 있습니다. `Global citations`는 `citation_count: null` 또는 속성이 없는 논문을 기본적으로 유지하며, `Keep unknown citation counts`에서 변경할 수 있습니다.

`All references`와 `Shared in library`에서는 현재 표시된 `read`·`interest` 논문의 백링크 순위로 reference 스타일을 계산합니다. `Global citations`에서는 현재 표시된 모든 논문의 `citation_count` 순위로 티어와 색상 강도를, 로그 스케일 값으로 크기를 계산합니다. 상태별 색상 계열은 `read` 초록, `interest` 파랑, `reference` 주황으로 유지됩니다. 인용 수 0은 `none`, 수집되지 않은 값은 `unknown` 티어입니다.

기존 v2 프리셋은 업그레이드 시 `All references`로 변환되어 기존 표시 결과를 보존합니다. 새 설치의 기본 reference 조건은 `Shared in library · 2+`입니다.

reference 축소는 Global Graph에서만 수행합니다. Local Graph는 관계 탐색 용도로 노드를 제거하지 않습니다.

## 노드 크기와 색상

| 상태 | 크기 | 색상 |
|---|---:|---|
| `read` | 36 고정 | 녹색 |
| `interest` | 36 고정 | 파란색 |
| `reference` | 사용자 문헌 백링크 순위에 따라 6~72 | `none`부터 `hub`까지 7단계 |

사용자 문헌 백링크는 현재 기본 필터에 포함되고 reference 조건을 통과한 그래프에서 **`read`와 `interest`가 reference를 인용한 edge만** 계산합니다.

- `reference → reference`는 사용자 문헌 공유 수에 포함하지 않습니다.
- 자기 참조, 숨겨진 source·target, 로컬에 없는 대상은 제외합니다.
- 양수 고유 백링크 값에 dense rank를 적용해 작은 정수 범위도 구분합니다.
- PaperGraph 논문 색상은 Obsidian Graph 색상 그룹보다 우선합니다.
- 논문이 아닌 노드는 기존 크기와 색상을 유지합니다.

## 검색 필터 예시

```text
[status:read] OR [status:reference]
[tags:gaussian-splatting]
[tags:survey] ([status:read] OR [status:interest] OR [status:reference])
```

상태는 노드 역할, 사용자 태그는 분야·유형·프로젝트 그룹을 나타냅니다. 기본 Graph 검색 필터를 바꾸면 reference 조건과 통계도 새 결과만으로 다시 계산됩니다.

## 대규모 Vault 동작

- reference 노드와 해당 edge를 네이티브 레이아웃 계산 전에 제거합니다.
- frontmatter의 `status`와 `citation_count`는 파일 변경 전까지 메모리에서 재사용합니다.
- 연속 `setData()` 호출은 renderer별 한 animation frame으로 병합합니다.
- 표시 노드 집합과 metadata revision이 같으면 이전 스타일 계산을 재사용합니다.
- 최근 프리셋의 계산 결과만 LRU 캐시에 보관합니다. 기본값은 8개입니다.
- 실제 크기나 색상이 달라진 노드가 없으면 redraw를 요청하지 않습니다.

전체 Vault 크기보다 **현재 기본 필터와 reference 조건을 통과한 노드·edge 수**가 네이티브 Graph 성능에 더 큰 영향을 줍니다.

## 주의사항

- `Global citations`는 로컬 YAML의 `citation_count`를 사용하므로 API 데이터 수집 시점보다 최신 인용 수를 보장하지 않습니다.
- Custom Node Size처럼 `node.weight`를 수정하는 플러그인은 크기 적용과 충돌할 수 있습니다.
- Graph Presets를 함께 활성화하면 두 플러그인이 Graph 옵션을 중복 적용할 수 있습니다.
- Obsidian Graph renderer는 공개 Plugin API가 아닙니다. Obsidian 업데이트 후 노드 축소·크기·색상이 적용되지 않으면 플러그인 호환성을 점검해야 합니다.
- `Papers.md`와 `.papergraph`는 기본 Graph 검색에서 제외합니다.
