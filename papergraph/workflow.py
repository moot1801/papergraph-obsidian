from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Callable

from .graph_config import configure_graph
from .identifiers import classify_input
from .pipeline import parse_papers_list
from .providers import CitationProviders, merge_document_list
from .renderer import PaperRenderer
from .repository import PaperRepository
from .schema import note_path, reference_entry, validate_document


class PaperGraph:
    def __init__(
        self,
        root: Path,
        *,
        offline: bool = False,
        with_providers: bool = True,
    ):
        self.repository = PaperRepository(root)
        self.renderer = PaperRenderer(self.repository)
        self.providers = (
            CitationProviders(self.repository.cache_dir, offline=offline)
            if with_providers
            else None
        )

    @staticmethod
    def parse_identifier(value: str) -> tuple[str, str]:
        kind, normalized = classify_input(value)
        if kind not in {"doi", "arxiv"}:
            raise ValueError("입력은 DOI 또는 arXiv ID여야 합니다.")
        return kind, normalized

    def _preserve_existing(self, document: dict[str, Any]) -> dict[str, Any]:
        existing = self.repository.find_by_identity(document)
        if not existing:
            return document
        if existing.get("name") and not document.get("name"):
            document["name"] = existing["name"]
            document["display_name"] = existing["display_name"]
        if existing.get("status") == "read" and document.get("status") == "reference":
            document["status"] = "read"
            document["references"] = existing.get("references", [])
            document["reference_collection"] = existing.get(
                "reference_collection", document["reference_collection"]
            )
        document["note_path"] = note_path(
            document["id"], document["display_name"]
        )
        document["note_path_without_extension"] = str(
            Path(document["note_path"]).with_suffix("")
        )
        return document

    def prepare(
        self, identifier: str, name: str | None = None
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if self.providers is None:
            raise RuntimeError("이 작업에는 학술 API 공급자가 필요합니다.")
        kind, normalized = self.parse_identifier(identifier)
        root, references = self.providers.fetch(kind, normalized, name=name)
        root = self._preserve_existing(root)
        prepared_references = [
            self._preserve_existing(reference) for reference in references
        ]
        root["references"] = [
            reference_entry(reference) for reference in prepared_references
        ]
        errors = validate_document(root)
        if errors:
            raise ValueError("; ".join(errors))
        return root, prepared_references

    def fetch(
        self, identifier: str, name: str | None = None
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        root, references = self.prepare(identifier, name=name)
        self.repository.save_all([*references, root])
        return root, references

    def render_all(self) -> list[Path]:
        paths = self.renderer.render_all()
        configure_graph(self.repository.root)
        return paths

    def add(
        self,
        identifier: str,
        name: str | None = None,
        confirm: Callable[[dict[str, Any]], bool] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[Path]] | None:
        root, references = self.prepare(identifier, name=name)
        if confirm is not None and not confirm(root):
            return None
        self.repository.save_all([*references, root])
        paths = self.render_all()
        return root, references, paths

    def migrate_all(self, source: Path) -> tuple[Path, int, int]:
        entries = parse_papers_list(source)
        if not entries:
            raise ValueError(f"마이그레이션할 DOI/arXiv 항목이 없습니다: {source}")

        prepared: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
        for name, kind, value in entries:
            identifier = f"{kind}:{value}"
            prepared.append(self.prepare(identifier, name=name))

        backup = self.repository.backup_generated_state()
        if self.repository.data_dir.exists():
            shutil.rmtree(self.repository.data_dir)
        if self.repository.paper_dir.exists():
            shutil.rmtree(self.repository.paper_dir)

        all_documents: list[dict[str, Any]] = []
        roots: list[dict[str, Any]] = []
        for root, references in prepared:
            all_documents.extend(references)
            roots.append(root)
        merged_references = merge_document_list(all_documents)
        by_id = {document["id"]: document for document in merged_references}
        by_id.update({document["id"]: document for document in roots})
        for root in roots:
            for reference in root["references"]:
                target = by_id.get(reference["id"])
                if target:
                    reference.update(reference_entry(target))
        root_ids = {root["id"] for root in roots}
        reference_only = [
            document
            for document in merged_references
            if document["id"] not in root_ids
        ]
        try:
            self.repository.save_all([*reference_only, *roots])
            self.render_all()
        except Exception:
            self.repository.restore_backup(backup)
            raise
        return backup, len(roots), len(merged_references)
