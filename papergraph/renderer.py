from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .repository import PaperRepository, atomic_text
from .schema import validate_document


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

    def render_document(self, value: dict[str, Any]) -> str:
        errors = validate_document(value)
        if errors:
            raise ValueError("; ".join(errors))
        template = self.environment.get_template("paper.md.j2")
        context = self.OPTIONAL_METADATA | value
        rendered = template.render(**context)
        return rendered.rstrip() + "\n"

    def render_all(self) -> list[Path]:
        documents = self.repository.documents()
        rendered: dict[Path, str] = {}
        for document in documents:
            path = self.repository.root / document["note_path"]
            rendered[path] = self.render_document(document)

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
