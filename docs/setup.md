# 설정 가이드

## Conda 환경

처음 설치할 때 환경을 생성합니다.

```bash
conda env create -f environment.yml
conda activate papergraph
```

기존 환경은 다음과 같이 갱신합니다.

```bash
conda env update -n papergraph -f environment.yml --prune
conda activate papergraph
```

## API 설정

OpenAlex API 키는 필수입니다. 키 값이 셸 기록에 남지 않도록 숨겨진 프롬프트를 사용하는 프로필 명령으로 등록합니다.

```bash
python -m papergraph keys add openalex default
```

Semantic Scholar 키와 Crossref 연락처는 선택 사항이지만 누락 보완과 요청 제한 완화에 도움이 됩니다.

```bash
python -m papergraph keys add semantic-scholar default
conda env config vars set -n papergraph CROSSREF_MAILTO='이메일_주소'
conda deactivate
conda activate papergraph
```

## 키 프로필 관리

| 목적 | 명령 |
|---|---|
| 프로필 등록 | `python -m papergraph keys add openalex personal` |
| 프로필 목록 | `python -m papergraph keys list` |
| 현재 프로필 | `python -m papergraph keys current openalex` |
| 활성 프로필 변경 | `python -m papergraph keys use openalex personal` |
| 키 일부 마스킹 확인 | `python -m papergraph keys show openalex` |
| 프로필 삭제 | `python -m papergraph keys remove openalex personal` |

- 첫 번째로 등록한 프로필은 자동으로 활성화됩니다.
- 키는 `$CONDA_PREFIX/etc/papergraph/credentials.json`에 소유자 전용 권한으로 저장됩니다.
- 실제 키는 목록과 오류 메시지에 출력되지 않습니다.
- 6자리보다 짧은 키는 일부도 표시하지 않습니다.
- 활성 프로필이 없을 때만 `OPENALEX_API_KEY`와 `SEMANTIC_SCHOLAR_API_KEY` 환경변수를 사용합니다.

## 네트워크 승인과 오프라인 모드

`add`, `fetch`, `migrate`는 실행 전에 사용할 공급자와 예상 영향을 표시하고 네트워크 승인을 요청합니다. 자동화에서는 `--yes-network`를 사용할 수 있습니다.

```bash
python -m papergraph add '10.1145/3592433' --yes-network
```

`--offline`은 네트워크를 차단하고 기존 공급자 캐시만 사용합니다. 필요한 응답이 캐시에 없으면 작업이 실패합니다.

```bash
python -m papergraph add '10.1145/3592433' --offline
```

응답 캐시는 `.papergraph/cache/providers/`에 저장됩니다.

## 호출 제한 정책

- Semantic Scholar 요청은 초당 1회 이하로 조절됩니다.
- HTTP 429에서는 `Retry-After`를 우선 사용합니다.
- `Retry-After`가 없으면 2초, 4초, 8초 간격으로 재시도합니다.
- 서버가 60초를 넘는 대기를 요구하거나 재시도가 소진되면 중단합니다.
- 한 공급자의 여러 키를 자동 순환해 제한을 우회하지 않습니다.
- OpenAlex references 상세 조회는 최대 100개 단위로 묶습니다.
- 오류 URL에 포함된 키와 토큰은 마스킹합니다.
