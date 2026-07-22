from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class CitationGraphMetrics:
    """로컬 논문 노드 사이의 방향성 인용 통계."""

    backlink_counts: dict[str, int]
    local_reference_counts: dict[str, int]


def calculate_citation_graph_metrics(
    documents: Iterable[dict[str, Any]],
) -> CitationGraphMetrics:
    values = list(documents)
    paper_ids = {str(document["id"]) for document in values}
    backlinks = {paper_id: 0 for paper_id in paper_ids}
    local_references: dict[str, int] = {}

    for document in values:
        source = str(document["id"])
        targets = {
            str(reference["id"])
            for reference in document.get("references", [])
            if str(reference.get("id") or "") in paper_ids
            and str(reference.get("id")) != source
        }
        local_references[source] = len(targets)
        for target in targets:
            backlinks[target] += 1

    return CitationGraphMetrics(
        backlink_counts=backlinks,
        local_reference_counts=local_references,
    )


def dense_rank_ratios(values: dict[str, int]) -> dict[str, float | None]:
    """양수 고유값의 dense rank를 0~1 범위로 정규화한다."""

    positive_values = sorted({value for value in values.values() if value > 0})
    if not positive_values:
        return {key: None for key in values}

    denominator = len(positive_values) - 1
    ratios = {
        value: (index / denominator if denominator else 0.0)
        for index, value in enumerate(positive_values)
    }
    return {
        key: ratios.get(value) if value > 0 else None
        for key, value in values.items()
    }
