# PaperGraph Benchmarks

외부 API를 호출하지 않고 결정적인 합성 citation graph로 로컬 workflow를 측정합니다.

## 실행

```bash
conda run -n papergraph python -m benchmarks.workflow_benchmark \
  --papers 1000 \
  --edges 10000 \
  --seed 20260725 \
  --output /tmp/papergraph-benchmark.json
```

benchmark는 임시 Vault를 만들고 다음 작업을 순서대로 실행한 뒤 자동으로 삭제합니다.

1. 최초 `render_all`
2. 변경 없는 `render_all`
3. `validate`
4. `plan_remove`
5. `apply_removal`

측정값:

- 단계별 실행 시간
- Python peak allocation
- process peak RSS
- JSON 로드 횟수와 바이트
- 실제 atomic replace 횟수와 바이트
- 최초 render와 remove 이후 디스크 사용량
- 논문·root·edge 수
- Python·플랫폼·seed

## 표준 규모

| 구분 | Papers | Edges |
|---|---:|---:|
| 소규모 | 100 | 1,000 이하 |
| 중규모 | 1,000 | 10,000 |
| 대규모 | 10,000 | 100,000 |
| 초대규모 | 100,000 | 1,000,000 |

초대규모 실행은 메모리와 임시 디스크 여유를 먼저 확인합니다. 실행 환경과 seed가 다른 결과를 직접 비교하지 않습니다.

## 해석 주의사항

- 합성 데이터에는 API 요청과 provider cache가 없으므로 관련 수치는 0입니다.
- process peak RSS는 프로세스 누적 최댓값이므로 단계별 독립 peak가 아닙니다.
- benchmark 시간에는 임시 fixture 초기 생성 시간은 포함하지 않습니다.
- `apply_removal` 시간에는 backup 복사가 포함됩니다.
- native Obsidian indexing, file watching, WebGL, force layout 비용은 포함하지 않습니다.
