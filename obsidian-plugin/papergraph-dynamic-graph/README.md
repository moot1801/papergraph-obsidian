# PaperGraph Dynamic Graph

Obsidian 기본 Graph View의 필터 프리셋과 PaperGraph 시각화 설정을 함께 관리하고, 현재 표시된 논문만으로 백링크 기반 크기와 색상을 계산하는 로컬 플러그인입니다.

## 주요 기능

- native Global Graph 필터·표시·force 옵션 프리셋 저장 및 전환
- 프리셋별 PaperGraph 크기·색상 설정 저장
- 현재 표시된 논문만 이용한 백링크 티어 계산
- 최근 프리셋 결과의 메모리 LRU 캐시
- renderer별 animation-frame 갱신 병합
- 동일 스타일 재적용 및 불필요한 redraw 방지
- Graph Presets 0.7 형식의 기존 프리셋 자동 가져오기

Graph Presets의 `nodePositions`는 가져오지 않습니다. 노드 위치 데이터는 프리셋마다 크기가 크게 증가하고, 필터 결과가 바뀌면 쉽게 오래된 상태가 되기 때문입니다. 기존 Graph Presets의 `data.json`은 변경하거나 삭제하지 않습니다.

## 개발 및 설치

```bash
conda env update -n papergraph -f environment.yml
conda run -n papergraph npm ci --prefix obsidian-plugin/papergraph-dynamic-graph
bash scripts/install-obsidian-plugin.sh
```

설치 후 Obsidian에서 다음과 같이 설정합니다.

1. `Custom Node Size`를 비활성화합니다.
2. `PaperGraph Dynamic Graph`를 활성화합니다.
3. 기존 Graph Presets를 사용했다면 최초 가져오기 완료 알림을 확인합니다.
4. 가져온 프리셋을 확인한 뒤 `Graph Presets`를 비활성화합니다.
5. Obsidian을 다시 로드합니다.

## 사용

- 왼쪽 리본의 네트워크 아이콘 또는 명령 팔레트의 `그래프 프리셋 적용`으로 프리셋을 전환합니다.
- Global Graph의 필터와 force 설정을 조정한 뒤 `현재 Graph View를 새 프리셋으로 저장`을 실행합니다.
- 기존 프리셋을 수정할 때는 설정 변경 후 `활성 그래프 프리셋 업데이트`를 실행합니다.
- 프리셋에는 노드 위치를 제외한 native Graph 옵션과 PaperGraph 시각화 설정이 저장됩니다.

## 성능 동작

- 필터가 바뀌지 않았을 때 전체 노드와 frontmatter를 반복해서 검사하지 않습니다.
- `setData()`가 여러 번 호출되면 renderer별 한 animation frame으로 병합합니다.
- 필터 결과와 metadata revision이 같으면 이전 계산 결과를 재사용합니다.
- 문서 변경 시 모든 프리셋을 즉시 재계산하지 않고 캐시만 만료한 뒤, 현재 보이는 그래프만 갱신합니다.
