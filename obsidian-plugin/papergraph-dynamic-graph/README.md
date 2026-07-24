# PaperGraph Dynamic Graph

Obsidian 기본 Graph View에 현재 표시된 PaperGraph 논문만으로 백링크를 다시 계산해 노드 크기와 색상을 적용하는 로컬 플러그인입니다.

## 개발 및 설치

```bash
conda env update -n papergraph -f environment.yml
conda run -n papergraph npm ci --prefix obsidian-plugin/papergraph-dynamic-graph
bash scripts/install-obsidian-plugin.sh
```

설치 후 Obsidian에서 다음과 같이 설정합니다.

1. `Custom Node Size`를 비활성화합니다.
2. `PaperGraph Dynamic Graph`를 활성화합니다.
3. Obsidian을 다시 로드합니다.

Graph Presets와 기본 Graph 필터는 그대로 사용합니다.
