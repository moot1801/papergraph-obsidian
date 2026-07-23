from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .repository import PaperRepository, atomic_text
from .schema import paper_tags, validate_document


class PaperRenderer:
    OPTIONAL_METADATA = {
        "citation_count": None,
        "citation_count_source": None,
        "citation_count_updated_at": None,
        "reference_count": None,
        "primary_topic": None,
        "field": None,
        "publication_type": None,
        "venue": None,
        "is_open_access": None,
        "pdf_url": None,
        "is_retracted": None,
        "backlink_count": 0,
        "backlink_rank_percentile": None,
        "backlink_tier": None,
        "graph_view": None,
        "graph_metric": None,
        "graph_metric_value": None,
        "graph_rank_percentile": None,
        "graph_tier": None,
        "node_size": None,
    }

    def __init__(self, repository: PaperRepository):
        self.repository = repository
        self.template_dir = repository.root / "templates"
        self.environment = Environment(
            loader=FileSystemLoader(self.template_dir),
            undefined=StrictUndefined,
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )
        self.environment.filters["yaml_quote"] = lambda value: json.dumps(
            value, ensure_ascii=False
        )

    def render_document(
        self,
        value: dict[str, Any],
        derived_metadata: dict[str, Any] | None = None,
    ) -> str:
        errors = validate_document(value)
        if errors:
            raise ValueError("; ".join(errors))
        template = self.environment.get_template("paper.md.j2")
        context = (
            self.OPTIONAL_METADATA
            | value
            | {"tags": paper_tags(str(value["status"]), value.get("tags", []))}
            | (derived_metadata or {})
        )
        rendered = template.render(**context)
        return rendered.rstrip() + "\n"

    def render_all(
        self,
        *,
        documents: list[dict[str, Any]] | None = None,
        derived_metadata: dict[str, dict[str, Any]] | None = None,
    ) -> list[Path]:
        documents = documents if documents is not None else self.repository.documents()
        derived_metadata = derived_metadata or {}
        rendered: dict[Path, str] = {}
        for document in documents:
            path = self.repository.root / document["note_path"]
            rendered[path] = self.render_document(
                document,
                derived_metadata.get(str(document["id"])),
            )

        previous_paths: set[Path] = set()
        if self.repository.registry_path.exists():
            registry = json.loads(
                self.repository.registry_path.read_text(encoding="utf-8")
            )
            previous_paths = {
                self.repository.root / record["note_path"]
                for record in registry.get("papers", {}).values()
                if record.get("note_path")
            }

        for path, content in rendered.items():
            atomic_text(path, content)
        for stale in previous_paths - rendered.keys():
            if stale.exists() and self.repository.paper_dir in stale.parents:
                stale.unlink()
                try:
                    stale.parent.rmdir()
                except OSError:
                    pass
        self.repository.write_indexes(documents)
        return sorted(rendered)
