from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .schema import identity_keys, validate_document


def atomic_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_json(path: Path, value: Any) -> None:
    atomic_text(
        path,
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )


class PaperRepository:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.data_dir = self.root / "data" / "papers"
        self.paper_dir = self.root / "papers"
        self.state_dir = self.root / ".papergraph"
        self.cache_dir = self.state_dir / "cache" / "providers"
        self.registry_path = self.state_dir / "registry.json"
        self.edges_path = self.state_dir / "edges.json"

    def load_document_path(self, path: Path) -> dict[str, Any]:
        with path.open(encoding="utf-8") as handle:
            value = json.load(handle)
        errors = validate_document(value)
        if errors:
            raise ValueError(f"{path}: {'; '.join(errors)}")
        return value

    def documents(self) -> list[dict[str, Any]]:
        if not self.data_dir.exists():
            return []
        return [
            self.load_document_path(path)
            for path in sorted(self.data_dir.glob("*.json"))
        ]

    def get(self, paper_id: str) -> dict[str, Any] | None:
        for document in self.documents():
            if document["id"] == paper_id:
                return document
        return None

    def find_by_identity(self, value: dict[str, Any]) -> dict[str, Any] | None:
        keys = identity_keys(value)
        for document in self.documents():
            if keys & identity_keys(document):
                return document
        return None

    def preserve_name(self, value: dict[str, Any]) -> dict[str, Any]:
        existing = self.find_by_identity(value)
        if existing and existing.get("name") and not value.get("name"):
            value["name"] = existing["name"]
            value["display_name"] = existing["display_name"]
            value["note_path"] = existing["note_path"]
            value["note_path_without_extension"] = existing[
                "note_path_without_extension"
            ]
        return value

    def save(self, value: dict[str, Any]) -> Path:
        errors = validate_document(value)
        if errors:
            raise ValueError("; ".join(errors))
        path = self.root / value["data_path"]
        atomic_json(path, value)
        return path

    def save_all(self, values: Iterable[dict[str, Any]]) -> None:
        for value in values:
            self.save(value)

    def replace_all(self, values: Iterable[dict[str, Any]]) -> None:
        documents = list(values)
        desired = {self.root / document["data_path"] for document in documents}
        self.save_all(documents)
        if self.data_dir.exists():
            for stale in self.data_dir.glob("*.json"):
                if stale not in desired:
                    stale.unlink()

    def write_indexes(self, documents: list[dict[str, Any]]) -> None:
        identifiers: dict[str, str] = {}
        papers: dict[str, Any] = {}
        for document in documents:
            for key in identity_keys(document):
                identifiers[key] = document["id"]
            papers[document["id"]] = {
                "id": document["id"],
                "ids": document["ids"],
                "title": document["title"],
                "name": document["name"],
                "display_name": document["display_name"],
                "status": document["status"],
                "data_path": document["data_path"],
                "note_path": document["note_path"],
            }
        edges = [
            {"source": document["id"], "target": reference["id"]}
            for document in documents
            for reference in document["references"]
        ]
        atomic_json(
            self.registry_path,
            {"version": 2, "identifiers": identifiers, "papers": papers},
        )
        atomic_json(self.edges_path, edges)

    def backup_generated_state(self, source_path: Path | None = None) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = self.state_dir / "migrations" / stamp
        backup.mkdir(parents=True, exist_ok=False)
        if self.paper_dir.exists():
            shutil.copytree(self.paper_dir, backup / "papers")
        if self.data_dir.exists():
            shutil.copytree(self.data_dir, backup / "data" / "papers")
        for path in (
            self.registry_path,
            self.edges_path,
            self.state_dir / "papers.json",
        ):
            if path.exists():
                destination = backup / path.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, destination)
        if source_path is not None and source_path.exists():
            shutil.copy2(source_path, backup / "Papers.md")
        return backup

    def restore_backup(self, backup: Path, source_path: Path | None = None) -> None:
        if self.paper_dir.exists():
            shutil.rmtree(self.paper_dir)
        if self.data_dir.exists():
            shutil.rmtree(self.data_dir)
        if (backup / "papers").exists():
            shutil.copytree(backup / "papers", self.paper_dir)
        if (backup / "data" / "papers").exists():
            shutil.copytree(backup / "data" / "papers", self.data_dir)
        for filename, destination in (
            ("registry.json", self.registry_path),
            ("edges.json", self.edges_path),
            ("papers.json", self.state_dir / "papers.json"),
        ):
            backup_file = backup / filename
            if backup_file.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup_file, destination)
            elif destination.exists():
                destination.unlink()
        if source_path is not None:
            backed_up_source = backup / "Papers.md"
            if backed_up_source.exists():
                source_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backed_up_source, source_path)
            elif source_path.exists():
                source_path.unlink()

    def validate(self, require_notes: bool = True) -> list[str]:
        errors: list[str] = []
        documents = self.documents()
        ids = {document["id"] for document in documents}
        for document in documents:
            path = self.root / document["note_path"]
            if require_notes and not path.exists():
                errors.append(f"노드 파일 없음: {document['id']} -> {path}")
            for reference in document["references"]:
                if reference["id"] not in ids:
                    errors.append(
                        f"reference JSON 없음: {document['id']} -> {reference['id']}"
                    )
                target = self.root / reference["note_path"]
                if require_notes and not target.exists():
                    errors.append(
                        f"reference 노드 없음: {document['id']} -> {target}"
                    )
        return errors
