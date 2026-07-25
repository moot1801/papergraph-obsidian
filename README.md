# PaperGraph for Obsidian

DOI 또는 arXiv ID로 논문 메타데이터와 1단계 참고문헌을 수집하고, Obsidian 내부 링크로 연결된 인용 그래프를 생성합니다. 논문 요약보다 **논문 간 인용 관계를 Graph View로 탐색하는 것**에 초점을 둡니다.

## 주요 기능

- DOI와 arXiv ID 기반 논문 수집
- OpenAlex 중심 메타데이터와 1단계 references 병합
- `read`, `interest`, `reference` 상태 관리
- `Papers.md` 기준 목록을 통한 환경 재구성
- 상태 태그와 사용자 태그를 이용한 Graph View 필터링
- 백링크 기반 reference 노드 크기·색상 계산
- 안전 제거, 백업·복구, 로컬 무결성 검사

## 빠른 시작

### 1. 환경 구성

```bash
conda env create -f environment.yml
conda activate papergraph
python -m papergraph keys add openalex default
```

OpenAlex API 키는 필수입니다. Semantic Scholar 키와 Crossref 연락처 설정은 선택 사항입니다. 자세한 설정과 키 관리 방법은 [설정 가이드](docs/setup.md)를 참고하세요.

### 2. 논문 추가

```bash
python -m papergraph add '10.1145/3592433' --name '3DGS'
python -m papergraph add 'arxiv:2003.08934' --name 'NeRF'
python -m papergraph add '10.1000/example' --name '관심 논문' --status interest
```

신규 논문의 기본 상태는 `read`입니다. `interest`도 references를 수집하는 루트 논문이며, API로 수집된 1단계 참고문헌은 `reference`가 됩니다.

### 3. 태그와 기준 목록

`Papers.md`에는 루트 논문과 사용자 태그를 기록합니다.

```markdown
## Read

- 3DGS : DOI:10.1145/3592433 | TAGS:gaussian-splatting, survey

## Interest

- 관심 논문 : ARXIV:2401.00001 | TAGS:slam, group1
```

생성 페이지에는 현재 상태 태그와 사용자 태그가 함께 기록됩니다.

```yaml
status: read
tags:
  - read
  - gaussian-splatting
  - survey
```

`read`, `interest`, `reference`는 PaperGraph가 관리하는 태그입니다. 사용자 태그는 공백 없이 `gaussian-splatting` 또는 `gaussian_splatting`처럼 작성하세요.

## 자주 쓰는 명령

| 목적 | 명령 |
|---|---|
| 논문과 references 추가 | `python -m papergraph add '<DOI 또는 arXiv ID>' --name '<별칭>'` |
| interest 논문 추가 | `python -m papergraph add '<ID>' --name '<별칭>' --status interest` |
| 제거 계획 확인 | `python -m papergraph remove '<ID>' --dry-run` |
| 루트 논문 안전 제거 | `python -m papergraph remove '<ID>'` |
| `Papers.md` 태그 반영 및 노트·그래프 다시 생성 | `python -m papergraph render --all` |
| `Papers.md`에서 전체 환경 재구축 | `python -m papergraph migrate --all` |
| 기준 목록·JSON·노트·링크 검사 | `python -m papergraph validate` |

`render --all`은 네트워크 없이 `Papers.md`의 사용자 태그를 기존 루트 JSON에 반영한 뒤 노트와 그래프를 다시 생성합니다. 논문 metadata와 references는 기존 JSON을 사용합니다. `migrate --all`은 `Papers.md`를 기준으로 API에서 다시 수집하고 JSON과 노트를 재구축합니다.

## Graph View 준비

필터 결과에 맞춰 노드 크기와 색상을 다시 계산하려면 저장소에 포함된 **PaperGraph Dynamic Graph** 플러그인을 설치합니다.

```bash
conda run -n papergraph npm ci --prefix obsidian-plugin/papergraph-dynamic-graph
bash scripts/install-obsidian-plugin.sh
```

Obsidian에서 **PaperGraph Dynamic Graph**를 활성화하세요. 이 자체 플러그인이 프리셋, reference 축소, 동적 노드 크기·색상을 모두 관리하므로 외부 Graph 플러그인은 필요하지 않습니다. 같은 노드 속성을 변경하는 `Custom Node Size`나 `Graph Presets`를 함께 사용하면 충돌할 수 있습니다. 상태바 제어 막대와 계산 기준은 [Graph View 가이드](docs/graph-view.md)를 참고하세요.

## 문서

| 문서 | 내용 |
|---|---|
| [설정 가이드](docs/setup.md) | Conda 환경, API 키, 네트워크·호출 제한 |
| [사용 가이드](docs/usage.md) | 추가, 상태·태그, 렌더링, 마이그레이션, 제거 |
| [Graph View 가이드](docs/graph-view.md) | 크기·색상 계산, 필터, Obsidian 설정 |
| [데이터 및 문제 해결](docs/data-and-troubleshooting.md) | 파일 구조, 수정 정책, 오류, 백업·복구 |
| [유지보수 현황](docs/maintenance.md) | 데이터 흐름, 규모별 벤치마크, 위험 및 개선 우선순위 |

## 안전 원칙

- `Papers.md`와 `templates/paper.md.j2`만 지정된 형식 안에서 직접 수정합니다.
- `papers/*.md`, `data/papers/*.json`, registry, edges는 명령으로 관리합니다.
- 논문 제거에는 파일 직접 삭제 대신 `remove`를 사용합니다.
- API 키를 Markdown, JSON, Git 기록에 저장하지 않습니다.
