from __future__ import annotations

from pathlib import Path

from .graph_config import configure_graph
from .graph_metrics import calculate_citation_graph_metrics
from .graph_profiles import BACKLINK_GRAPH_PROFILE, GraphProfile
from .renderer import PaperRenderer
from .repository import PaperRepository


class GraphSynchronizer:
    """논문 노트와 Obsidian Graph View의 파생 상태를 동기화한다."""

    def __init__(
        self,
        repository: PaperRepository,
        renderer: PaperRenderer,
        profile: GraphProfile = BACKLINK_GRAPH_PROFILE,
    ):
        self.repository = repository
        self.renderer = renderer
        self.profile = profile

    def sync(self) -> list[Path]:
        documents = self.repository.documents()
        metrics = calculate_citation_graph_metrics(documents)
        node_properties = self.profile.node_properties(documents, metrics)
        paths = self.renderer.render_all(
            documents=documents,
            derived_metadata=node_properties,
        )
        configure_graph(self.repository.root, profile=self.profile)
        return paths
