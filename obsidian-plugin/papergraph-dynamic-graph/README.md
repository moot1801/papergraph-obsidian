# PaperGraph Dynamic Graph

Obsidian Global Graph의 기본 설정과 PaperGraph 시각화 설정을 하나의 프리셋으로 저장하고, 중요도가 낮은 reference 노드를 렌더링 전에 줄이는 로컬 플러그인입니다. 별도의 Graph Presets 또는 Custom Node Size 플러그인이 필요하지 않습니다.

## 설치

```bash
conda env update -n papergraph -f environment.yml
conda run -n papergraph npm ci --prefix obsidian-plugin/papergraph-dynamic-graph
bash scripts/install-obsidian-plugin.sh
```

설치 후 Obsidian의 `Settings → Community plugins`에서 `PaperGraph Dynamic Graph`를 활성화하고 Obsidian을 다시 로드합니다.

## 한 줄 제어 막대

Global Graph를 열면 상태바에 다음 형식의 제어 막대가 표시됩니다.

```text
📚 GS ▾ │ 🔎 Shared · 2+ ▾ │ 📊 212 / 1,003 · 791 hidden
```

| 영역 | 기능 |
|---|---|
| `📚 Preset ▾` | 프리셋 즉시 전환, 저장, 업데이트, 복원, 이름 변경, 복제, 삭제 |
| `🔎 Reference ▾` | reference 포함 기준 전환 및 상세 임계값 설정 |
| `📊 Statistics` | 표시/전체 노드, 숨긴 reference, edge, 상태별 논문 수와 분포 확인 |

프리셋 이름 뒤의 `*`는 reference 조건처럼 현재 변경한 PaperGraph 설정이 아직 활성 프리셋에 저장되지 않았다는 뜻입니다. `Update active preset`으로 저장하거나 `Restore active preset`으로 되돌릴 수 있습니다.

## 프리셋 사용

1. Global Graph의 기본 검색 필터, 표시 옵션, force 옵션을 조정합니다.
2. `📚 → Save current as new…`를 선택합니다.
3. 저장된 프리셋은 `📚` 목록에서 선택하는 즉시 적용됩니다.
4. 설정을 바꾼 뒤 기존 프리셋에 반영하려면 `Update active preset`을 선택합니다.

프리셋에는 다음 정보가 함께 저장됩니다.

- Obsidian Global Graph의 검색·표시·force 옵션
- PaperGraph 노드 크기·색상 적용 여부
- reference 필터 방식과 임계값

노드 위치는 저장하지 않습니다.

## Reference 조건

`read`와 `interest` 논문은 항상 표시하며, 아래 조건은 `status: reference`에만 적용합니다.

| 모드 | 기준 |
|---|---|
| `All references` | 현재 Obsidian 기본 필터에 포함된 모든 reference 표시 |
| `Shared in library` | 현재 기본 필터에 포함된 `read`·`interest` 논문 중 지정한 수 이상이 인용한 reference만 표시 |
| `Global citations` | 페이지의 `citation_count`가 지정한 값 이상인 reference만 표시 |

`Details…`에서 임계값을 변경할 수 있습니다. `Global citations`에서 `citation_count`가 `null`이거나 없을 때는 `Keep unknown citation counts`가 기본적으로 활성화되어 해당 노드를 유지합니다.

`All references`와 `Shared in library`는 현재 표시된 `read`·`interest` 논문의 백링크를 기준으로 노드 크기와 색상을 계산합니다. `Global citations`는 현재 표시된 모든 논문의 `citation_count` 순위와 로그 스케일 값을 사용합니다. `read`, `interest`, `reference`는 각각 초록, 파랑, 주황 계열을 유지하며 인용 수가 높을수록 색이 진해집니다. `citation_count: 0`은 `none`, 값이 없으면 `unknown`으로 구분합니다.

기존 v2 프리셋은 결과가 갑자기 사라지지 않도록 최초 업그레이드 시 `All references`로 변환됩니다. 새 설치의 기본값은 `Shared in library · 2+`입니다.

## 동작 범위와 주의사항

- reference 축소는 **Global Graph에만** 적용합니다. Local Graph는 노드를 제거하지 않습니다.
- Obsidian 기본 검색 필터가 먼저 적용되고, 그 결과 안에서 reference 조건과 통계를 계산합니다.
- reference 노드와 해당 노드로 향하는 edge를 네이티브 레이아웃 계산 전에 제거합니다.
- 노드 크기와 색상 계산에서 사용자 문헌 수는 `read`와 `interest`만 source로 사용합니다.
- `Global citations`는 각 페이지의 YAML `citation_count` 속성을 사용합니다. API 데이터가 갱신되지 않았다면 값이 오래되었을 수 있습니다.
- 필터·frontmatter·링크가 바뀌면 현재 Global Graph를 자동으로 다시 계산합니다.

## 개발 및 Vault 적용

`build`는 배포용 번들을 `dist/main.js`에 생성합니다. 현재 Vault에서 변경 내용을 바로 확인하려면 `deploy`를 사용해야 합니다.

```bash
conda run -n papergraph npm run build
conda run -n papergraph npm run deploy
```

`deploy`는 빌드 후 `main.js`, `manifest.json`, `styles.css`를 현재 Vault의 `.obsidian/plugins/papergraph-dynamic-graph/`에 복사합니다. 적용 후 Obsidian에서 플러그인을 다시 활성화하거나 Obsidian을 재시작하세요.

## 문제 확인

| 증상 | 확인할 항목 |
|---|---|
| 제어 막대에 `Open Global Graph` 표시 | Global Graph View가 열려 있는지 확인 |
| `Shared in library`에서 노드가 너무 적음 | `Details…`의 minimum 값을 낮추거나 기본 Graph 검색 필터 확인 |
| `Global citations`에서 예상 노드가 없음 | 해당 페이지의 `citation_count`와 unknown 유지 옵션 확인 |
| 크기·색상이 겹쳐 보임 | `Custom Node Size` 등 같은 속성을 수정하는 외부 플러그인이 비활성화되어 있는지 확인 |
| 기존 프리셋을 찾을 수 없음 | 설정 탭의 active preset과 상태바 `📚` 목록 확인 |
