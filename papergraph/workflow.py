from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Callable

from .graph_sync import GraphSynchronizer
from .identifiers import classify_input
from .pipeline import format_papers_list, parse_papers_list, upsert_papers_list
from .providers import CitationProviders, merge_document_list
from .removal import RemovalPlan, build_removal_plan, removal_state_fingerprint
from .renderer import PaperRenderer
from .repository import PaperRepository, atomic_text
from .schema import (
    identity_keys,
    note_path,
    reference_collection,
    reference_entry,
    validate_document,
)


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
        self.graph_sync = GraphSynchronizer(self.repository, self.renderer)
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
        return self.graph_sync.sync()

    def add(
        self,
        identifier: str,
        name: str | None = None,
        confirm: Callable[[dict[str, Any]], bool] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[Path]] | None:
        root, references = self.prepare(identifier, name=name)
        if confirm is not None and not confirm(root):
            return None
        source = self.repository.root / "Papers.md"
        if source.exists():
            parse_papers_list(source)
        self.repository.save_all([*references, root])
        paths = self.render_all()
        upsert_papers_list(source, root)
        return root, references, paths

    def validate(self, require_notes: bool = True) -> list[str]:
        errors = self.repository.validate(require_notes=require_notes)
        source = self.repository.root / "Papers.md"
        if not source.exists():
            return [*errors, f"기준 목록 없음: {source}"]
        try:
            entries = parse_papers_list(source)
        except ValueError as error:
            return [*errors, str(error)]

        entry_ids = {f"{kind}:{value}" for _, kind, value in entries}
        roots = [
            document
            for document in self.repository.documents()
            if document["status"] == "read"
        ]
        root_keys = [identity_keys(document) for document in roots]
        for alias, kind, value in entries:
            paper_id = f"{kind}:{value}"
            if not any(paper_id in keys for keys in root_keys):
                errors.append(f"기준 목록의 루트 JSON 없음: {alias} -> {paper_id}")
        for document, keys in zip(roots, root_keys):
            if not entry_ids & keys:
                errors.append(f"Papers.md 루트 누락: {document['id']}")
        return errors

    def plan_remove(self, identifier: str) -> RemovalPlan:
        kind, normalized = self.parse_identifier(identifier)
        errors = self.validate(require_notes=False)
        if errors:
            raise ValueError("제거 전 검증 실패: " + "; ".join(errors))
        source = self.repository.root / "Papers.md"
        return build_removal_plan(
            self.repository.documents(),
            parse_papers_list(source),
            f"{kind}:{normalized}",
        )

    def apply_removal(self, plan: RemovalPlan) -> Path:
        source = self.repository.root / "Papers.md"
        current_documents = self.repository.documents()
        current_entries = parse_papers_list(source)
        current_ids = {document["id"] for document in current_documents}
        if current_ids != plan.original_ids:
            raise RuntimeError("제거 계획 생성 후 로컬 논문 데이터가 변경되었습니다.")
        if plan.original_fingerprint != removal_state_fingerprint(
            current_documents, current_entries
        ):
            raise RuntimeError("제거 계획 생성 후 로컬 논문 데이터가 변경되었습니다.")
        backup = self.repository.backup_generated_state(source)
        try:
            atomic_text(source, format_papers_list(plan.remaining_entries))
            self.repository.replace_all(plan.remaining_documents)
            self.render_all()
            errors = self.validate(require_notes=True)
            if errors:
                raise RuntimeError("제거 후 검증 실패: " + "; ".join(errors))
        except Exception:
            self.repository.restore_backup(backup, source)
            raise
        return backup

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
        for document in merged_references:
            document["status"] = "reference"
            document["references"] = []
            document["reference_collection"] = reference_collection()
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
            atomic_text(source, format_papers_list(entries))
        except Exception:
            self.repository.restore_backup(backup)
            raise
        return backup, len(roots), len(merged_references)
