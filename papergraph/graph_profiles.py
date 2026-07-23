from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .graph_metrics import CitationGraphMetrics, dense_rank_ratios


@dataclass(frozen=True)
class GraphColorGroup:
    query: str
    color: str

    def as_obsidian(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "color": {"a": 1, "rgb": int(self.color.removeprefix("#"), 16)},
        }


class GraphProfile(Protocol):
    name: str

    def node_properties(
        self,
        documents: list[dict[str, Any]],
        metrics: CitationGraphMetrics,
    ) -> dict[str, dict[str, Any]]: ...

    def color_groups(self) -> list[GraphColorGroup]: ...

    def managed_color_queries(self) -> set[str]: ...


@dataclass(frozen=True)
class BacklinkGraphProfile:
    name: str = "backlinks"
    read_size: int = 36
    interest_size: int = 36
    zero_size: int = 6
    minimum_size: int = 12
    maximum_size: int = 72

    TIER_COLORS = (
        ("none", "#FFF8E1"),
        ("base", "#FFE0B2"),
        ("low", "#FFCC80"),
        ("medium", "#FFB74D"),
        ("high", "#FB8C00"),
        ("very_high", "#EF6C00"),
        ("hub", "#BF360C"),
    )
    POSITIVE_TIERS = ("base", "low", "medium", "high", "very_high", "hub")
    READ_COLOR = "#4CAF50"
    INTEREST_COLOR = "#2196F3"
    LEGACY_REFERENCE_QUERY = "[status:reference]"

    def node_properties(
        self,
        documents: list[dict[str, Any]],
        metrics: CitationGraphMetrics,
    ) -> dict[str, dict[str, Any]]:
        reference_counts = {
            str(document["id"]): metrics.backlink_counts[str(document["id"])]
            for document in documents
            if document.get("status") == "reference"
        }
        rank_ratios = dense_rank_ratios(reference_counts)
        properties: dict[str, dict[str, Any]] = {}

        for document in documents:
            paper_id = str(document["id"])
            count = metrics.backlink_counts[paper_id]
            status = document.get("status")
            ratio = rank_ratios.get(paper_id)

            if status == "read":
                tier = "read"
                node_size = self.read_size
                percentile = None
            elif status == "interest":
                tier = "interest"
                node_size = self.interest_size
                percentile = None
            elif count == 0 or ratio is None:
                tier = "none"
                node_size = self.zero_size
                percentile = None
            else:
                tier_index = int(ratio * (len(self.POSITIVE_TIERS) - 1) + 0.5)
                tier = self.POSITIVE_TIERS[tier_index]
                node_size = int(
                    self.minimum_size
                    + (self.maximum_size - self.minimum_size) * ratio
                    + 0.5
                )
                percentile = round(ratio * 100, 1)

            properties[paper_id] = {
                "backlink_count": count,
                "backlink_rank_percentile": percentile,
                "backlink_tier": tier,
                "graph_view": self.name,
                "graph_metric": "backlink_count",
                "graph_metric_value": count,
                "graph_rank_percentile": percentile,
                "graph_tier": tier,
                "node_size": node_size,
            }

        return properties

    def color_groups(self) -> list[GraphColorGroup]:
        groups = [
            GraphColorGroup("[status:read]", self.READ_COLOR),
            GraphColorGroup("[status:interest]", self.INTEREST_COLOR),
        ]
        groups.extend(
            GraphColorGroup(
                f"[graph_tier:{tier}]",
                color,
            )
            for tier, color in self.TIER_COLORS
        )
        return groups

    def managed_color_queries(self) -> set[str]:
        current_queries = {group.query for group in self.color_groups()}
        legacy_queries = {
            self.LEGACY_REFERENCE_QUERY,
            *(
                f"[status:reference] [graph_tier:{tier}]"
                for tier, _ in self.TIER_COLORS
            ),
        }
        return current_queries | legacy_queries


BACKLINK_GRAPH_PROFILE = BacklinkGraphProfile()
