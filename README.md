# PaperGraph for Obsidian

DOI 또는 arXiv ID를 입력하면 논문 메타데이터와 1단계 참고문헌을 수집하고, Obsidian 내부 링크로 연결된 논문 노트를 생성합니다. 논문 내용이나 요약이 아니라 **논문 간 인용 관계를 Graph View로 보는 것**이 목적입니다.

## 1. 처음 한 번만 설정하기

### Conda 환경 생성

```bash
conda env create -f environment.yml
conda activate papergraph
```

이미 환경이 있으면 다음 명령으로 갱신합니다.

```bash
conda env update -n papergraph -f environment.yml --prune
conda activate papergraph
```

### API 설정

OpenAlex API 키는 필수입니다. 키 값이 셸 기록에 남지 않도록 프로필 명령으로 등록합니다.

```bash
python -m papergraph keys add openalex default
```

Semantic Scholar 키와 Crossref 연락처는 선택 사항이지만 누락 보완과 요청 제한 완화를 위해 권장합니다.

```bash
python -m papergraph keys add semantic-scholar default
conda env config vars set -n papergraph CROSSREF_MAILTO='이메일_주소'
conda deactivate
conda activate papergraph
```

등록 및 활성 상태는 실제 키를 출력하지 않고 확인할 수 있습니다.

```bash
python -m papergraph keys list
python -m papergraph keys current openalex
```

기존 `OPENALEX_API_KEY`, `SEMANTIC_SCHOLAR_API_KEY` 환경변수도 활성 프로필이 없을 때만 호환용 fallback으로 사용됩니다. API 키를 Markdown, JSON, Git 기록에 직접 적거나 공유하지 마세요.

### API 호출 제한 대응

PaperGraph는 API 약관을 준수하기 위해 여러 키를 순환하여 호출 제한을 우회하지 않습니다. 공급자별로 현재 Conda 환경에 등록된 키 하나를 사용합니다.

- Semantic Scholar 요청은 초당 1회 이하로 자동 조절됩니다.
- `HTTP 429`에서는 서버의 `Retry-After`를 우선 적용합니다.
- `Retry-After`가 없으면 2초, 4초, 8초 간격으로 재시도합니다.
- 서버가 60초를 넘는 대기를 요구하거나 재시도가 모두 실패하면 실행을 중단하고 나중에 다시 실행하도록 안내합니다.
- OpenAlex references는 한 요청당 최대 100개씩 조회하여 요청 수를 줄입니다.
- 오류 메시지에는 API 키가 표시되지 않습니다.

여러 조직이나 프로젝트에 각각 발급된 키는 아래 프로필 기능으로 한 Conda 환경에 등록할 수 있습니다. 다만 동일 서비스의 여러 키를 `429` 발생 시 자동 순환시키는 방식은 호출 제한 우회로 판단될 수 있으므로 지원하지 않습니다.

### 한 Conda 환경에서 API 키 전환하기

하나의 Conda 환경에 여러 키를 이름별 프로필로 등록하고 활성 키를 직접 선택할 수 있습니다. 실제 키는 명령행 인자가 아니라 숨겨진 프롬프트로 두 번 입력합니다.

```bash
python -m papergraph keys add openalex personal
python -m papergraph keys add openalex lab
python -m papergraph keys add semantic-scholar personal
```

등록된 프로필과 현재 활성 프로필을 확인하고 전환합니다.

```bash
python -m papergraph keys list
python -m papergraph keys current openalex
python -m papergraph keys use openalex lab
```

활성 프로필 또는 지정한 프로필의 키가 맞는지 앞 4자리와 마지막 1자리만 확인할 수 있습니다.

```bash
python -m papergraph keys show openalex
python -m papergraph keys show openalex lab
```

```text
openalex/lab: abcd…z
```

키가 6자리보다 짧으면 전체 값이 추론될 수 있으므로 표시하지 않습니다.

더 이상 사용하지 않는 프로필은 삭제합니다.

```bash
python -m papergraph keys remove openalex personal
```

- 첫 번째로 등록한 프로필은 자동으로 활성화됩니다.
- 활성 프로필은 환경변수 `OPENALEX_API_KEY` 또는 `SEMANTIC_SCHOLAR_API_KEY`보다 우선합니다.
- 등록된 활성 프로필이 없을 때만 기존 환경변수를 사용합니다.
- 키는 `$CONDA_PREFIX/etc/papergraph/credentials.json`에 저장되며 파일은 소유자만 읽고 쓸 수 있습니다.
- 목록과 오류 메시지에는 실제 키가 출력되지 않습니다.
- 실행 중 `HTTP 429`가 발생해도 다른 프로필로 자동 전환하지 않습니다. 필요한 경우 약관을 확인한 뒤 `keys use`로 직접 전환하세요.

네트워크를 사용하는 `add`, `fetch`, `migrate`, `sync` 명령은 요청 전에 실제 선택된 키 출처를 출력합니다. 키 값은 표시하지 않습니다.

```text
API 키 선택
- OpenAlex: profile/google
- Semantic Scholar: environment/SEMANTIC_SCHOLAR_API_KEY
```

## 2. 논문 추가하기

가장 일반적인 사용 방법입니다.

```bash
python -m papergraph add '10.1145/3592433' --name '3DGS'
python -m papergraph add 'arxiv:2003.08934' --name 'NeRF'
python -m papergraph add '10.1000/example' --name '관심 논문' --status interest
```

- `--name`은 Graph View에 표시할 별칭입니다. 생략할 수 있습니다.
- `--status interest`는 아직 읽지 않았지만 추적할 루트 논문으로 추가합니다.
- `--status`를 생략하면 신규 논문은 `read`, 기존 read/interest 논문은 현재 상태를 유지합니다.
- 기존 루트의 상태를 바꾸려면 `--status read` 또는 `--status interest`를 명시해 다시 추가합니다.
- 외부 API 요청 전 확인 질문이 표시됩니다.
- 조회 후 제목·ID·연도·저자·출처가 표시되며, 해당 논문이 맞는지 확인해야 저장됩니다.
- 자동화에서는 `--yes-paper`로 논문 확인 질문을 생략할 수 있습니다.
- 대상 논문의 메타데이터와 **모든 확인 가능한 1단계 references**를 저장합니다.
- reference의 reference까지 재귀 수집하지 않습니다. 해당 논문을 직접 `add`하면 그때 references가 확장됩니다.
- 같은 DOI 또는 arXiv ID는 기존 노드를 재사용하므로 중복 노드가 생기지 않습니다.

생성 후 Obsidian에서 Vault를 다시 열거나 파일 변경 감지를 기다린 뒤 Graph View를 확인합니다.

### 백링크 기반 Graph View 설정

노드별 크기를 적용하려면 Obsidian Community Plugins에서 **Custom Node Size**를
설치하고 활성화한 뒤, 플러그인이 읽을 YAML 속성을 `node_size`로 설정합니다.
PaperGraph는 `add`, `remove`, `migrate --all`, `render --all`을 실행할 때 전체
로컬 인용 그래프를 다시 계산하고 Graph View 설정도 자동으로 갱신합니다.

- `status: read` 노드는 백링크 수와 관계없이 크기 `36`을 유지합니다.
- `status: interest` 노드는 파란색과 크기 `36`을 사용합니다.
- `status: reference` 노드는 백링크 수에 따라 크기 `6~72`를 사용합니다.
- reference 색상은 `none`, `base`, `low`, `medium`, `high`, `very_high`,
  `hub` 단계로 진해집니다.
- 백링크가 1인 논문이 많아도 작은 정수 차이가 묻히지 않도록, 전체 논문 수
  백분위가 아니라 관측된 고유 백링크 값의 순위를 사용합니다.
- 백링크는 `Papers.md` 같은 일반 노트가 아니라 PaperGraph 논문 노드에서
  들어오는 고유 인용 링크만 셉니다.

생성되는 `backlink_*`, `graph_*`, `node_size` 속성은 시각화용 파생값입니다.
직접 수정해도 다음 동기화에서 다시 계산됩니다. 원본 API JSON에는 이 값을
저장하지 않습니다.

Obsidian을 실행한 상태에서 외부 명령으로 `graph.json`을 변경하면 Obsidian이
메모리에 있던 이전 설정으로 파일을 다시 저장할 수 있습니다. 최초 티어 색상
적용 또는 색상 규칙 변경 시에는 Obsidian을 완전히 종료하고 `render --all`을
실행한 다음 다시 여세요. 이후 논문 추가·제거에 따른 `graph_tier` 값은 노트
속성 변경 감지를 통해 갱신됩니다.

## 3. 표시 이름과 링크 규칙

노드의 표시 이름은 다음 우선순위를 사용합니다.

```text
name > title > ID
```

실제 파일명과 내부 링크 대상은 제목이 아니라 정규화된 ID를 사용합니다.

```text
doi:10.1145/3592433
arxiv:2003.08934
```

따라서 제목이나 별칭이 바뀌어도 인용 관계와 중복 판정은 유지됩니다. Obsidian에는 링크 별칭을 사용해 `name` 또는 `title`이 노드명으로 보이게 합니다.

새로 수집하거나 갱신한 논문에는 인용 수, reference 수, 연구 분야, 출판 유형·출판처, Open Access/PDF, 철회 여부가 YAML 속성으로 함께 저장됩니다. 인용 수는 OpenAlex를 우선하고 Semantic Scholar를 보조로 사용하며, 값의 출처와 조회 시점도 함께 기록됩니다. 기존 논문에 이 속성을 채우려면 해당 논문을 다시 수집해야 합니다.

## 4. `Papers.md` 기준 목록 관리

`Papers.md`는 현재 환경을 다시 구성할 수 있는 기준 목록입니다. read와
interest를 섹션으로 구분하고, 논문마다 아래 형식 중 하나만 사용합니다.
체크박스와 형식 없는 일반 텍스트는 허용하지 않습니다.

```markdown
## Read

- 3DGS : DOI:10.1145/3592433
- NeRF : ARXIV:2003.08934

## Interest

- 관심 논문 : DOI:10.1000/example
```

상태 섹션이 없는 기존 목록은 모두 read로 해석합니다. 다음 add, remove 또는
migrate 작업에서 상태별 섹션 형식으로 정규화됩니다. 같은 DOI/arXiv ID를 두
섹션에 동시에 작성할 수 없습니다.

`add`로 논문을 확정하면 이 목록에도 자동으로 추가됩니다. 같은 DOI 또는
arXiv ID가 이미 있으면 새 행을 만들지 않고 별칭을 갱신하며, DOI와 arXiv ID를
모두 확인한 논문은 DOI를 우선 기록합니다. API로 수집된 reference 노드는
목록에 추가하지 않습니다.

이 목록으로 JSON과 Obsidian 노트를 모두 다시 구성하려면 다음 명령을
실행합니다.

```bash
python -m papergraph migrate --all
```

마이그레이션 전 상태는 `.papergraph/migrations/`에 백업됩니다. `--all`은 많은 API 요청과 노드를 생성할 수 있으므로 목록을 먼저 확인하세요.

### 논문 안전하게 제거하기

제거 전에 변경 범위를 확인합니다. 이 명령은 파일을 수정하거나 외부 API를
호출하지 않습니다.

```bash
python -m papergraph remove '<DOI 또는 arXiv ID>' --dry-run
```

계획이 맞으면 실제 제거를 실행하고, 확인 질문에 `y`를 입력합니다. 기본값은
`N`이므로 Enter만 누르거나 `n`을 입력하면 아무 파일도 변경하지 않고
취소합니다.

```bash
python -m papergraph remove '<DOI 또는 arXiv ID>'
```

자동화할 때만 확인을 생략하는 `--yes`를 사용할 수 있습니다.

read와 interest 모두 같은 remove 명령으로 제거할 수 있습니다. 다른 루트가
인용하는 논문은 삭제하지 않고 `reference`로 강등하며, 더 이상
어떤 루트에서도 사용하지 않는 reference만 함께 정리합니다. 변경 전
`Papers.md`, JSON, Markdown, registry와 edges는 `.papergraph/migrations/`에
백업됩니다. `papers/*.md` 또는 `data/papers/*.json`을 직접 삭제하지 마세요.

## 5. 자주 쓰는 명령

| 목적 | 명령 |
|---|---|
| 논문 수집과 노트 생성을 한 번에 수행 | `python -m papergraph add '<DOI 또는 arXiv ID>' --name '<별칭>'` |
| 관심 논문과 references 추가 | `python -m papergraph add '<DOI 또는 arXiv ID>' --name '<별칭>' --status interest` |
| 제거 계획만 확인 | `python -m papergraph remove '<DOI 또는 arXiv ID>' --dry-run` |
| 루트 논문 안전하게 제거 | `python -m papergraph remove '<DOI 또는 arXiv ID>'` |
| 데이터만 다시 수집 | `python -m papergraph fetch '<DOI 또는 arXiv ID>'` |
| 모든 노트·백링크 속성·Graph View 설정 다시 생성 | `python -m papergraph render --all` |
| `Papers.md` 목록 전체 가져오기 | `python -m papergraph migrate --all` |
| 기준 목록·로컬 데이터·링크 검사 | `python -m papergraph validate` |

템플릿을 수정한 뒤에는 `render --all`을 실행해야 기존 노트에도 반영됩니다.

## 6. 수정할 파일과 수정하지 말아야 할 파일

| 경로 | 용도 | 직접 수정 |
|---|---|---|
| `templates/paper.md.j2` | Obsidian 논문 노트 템플릿 | 가능 |
| `Papers.md` | 현재 환경을 재구성하는 기준 논문 목록 | 가능: 지정 형식만 사용 |
| `papers/*.md` | Obsidian에 표시되는 생성 노트 | 비권장: 다시 렌더링하면 덮어씀 |
| `data/papers/*.json` | 수집·정규화된 기준 데이터 | 비권장 |
| `data/edges.json` | 논문 간 reference 관계 | 비권장 |
| `.papergraph/` | 캐시, 레지스트리, 마이그레이션 백업 | 비권장 |

노트 형식을 바꾸려면 생성된 Markdown이 아니라 `templates/paper.md.j2`를 수정하세요.

## 7. 누락 항목과 오류 이해하기

API 데이터는 실제 PDF 참고문헌과 완전히 같다고 보장되지 않습니다. `reference_status: partial`은 일부 메타데이터가 부족하다는 뜻이며, 생성된 링크 전체가 잘못됐다는 뜻은 아닙니다.

| 표시 또는 오류 | 원인 | 대응 |
|---|---|---|
| `semantic-scholar: HTTP 429` | 자동 속도 조절과 재시도 후에도 Semantic Scholar 요청 한도 초과 | 잠시 후 다시 수집하거나 API 제공자에게 정식 한도 상향 요청 |
| `semantic-scholar: HTTP 404` | 해당 DOI/논문이 Semantic Scholar에 없거나 매칭되지 않음 | OpenAlex·Crossref 결과를 사용하고, 필요하면 ID 확인 |
| 제목 없는 `openalex:<ID>` | 상위 논문의 reference 목록에는 ID가 있지만 OpenAlex 상세 레코드가 현재 `404`로 제공되지 않음 | 링크는 보존되며, 다른 영구 ID를 확인할 수 있을 때 보완 |
| `unresolved:<hash>` | Crossref reference에 DOI·arXiv·OpenAlex ID가 없고 서지 문자열만 존재 | 원문에서 DOI/arXiv ID를 확인하기 전에는 안전한 자동 병합 불가 |
| 제목·연도·저자 일부 누락 | 원본 API가 해당 필드를 제공하지 않음 | ID 기반 링크는 유지되며, 다음 수집 때 보완될 수 있음 |

수집 후 다음 명령으로 로컬 파일, 중복 ID, 끊어진 링크를 확인합니다.

```bash
python -m papergraph validate
```

`validate`는 `Papers.md`와 루트 JSON의 양방향 누락 및 로컬 그래프 구조를
검사합니다. 외부 API 메타데이터의 완전성까지 보장하지는 않습니다.

## 8. Graph View 사용 시 주의사항

- 모든 references를 노드로 만들기 때문에 논문 몇 편만 추가해도 그래프가 빠르게 커질 수 있습니다.
- 전체 흐름은 Global Graph, 한 논문의 직접 관계는 Local Graph가 보기 편합니다.
- 미수집 reference도 링크 보존을 위해 노드로 생성됩니다.
- 제목이 없는 노드는 ID로 표시되지만, 나중에 같은 ID의 메타데이터가 보완되면 동일 노드가 갱신됩니다.
- Obsidian의 링크 거리·반발력 같은 사용자 설정과 PaperGraph가 관리하지 않는 색상 그룹은 그래프 갱신 후에도 유지됩니다.
- `.obsidian/graph.json`의 PaperGraph 티어 그룹을 직접 수정하면 다음 렌더링 때 기본 색상으로 돌아갑니다.
