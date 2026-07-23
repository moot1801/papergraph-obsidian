from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from .identifiers import canonical_key, identifier_keys, safe_title
from .model import Paper
from .schema import STATUS_PRIORITY


REFERENCE_START = "<!-- papergraph:references:start -->"
REFERENCE_END = "<!-- papergraph:references:end -->"


def _atomic_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, value: Any) -> None:
    _atomic_text(
        path,
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )


class Vault:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.paper_dir = self.root / "papers"
        self.state_dir = self.root / ".papergraph"
        self.cache_dir = self.state_dir / "cache"
        self.registry_path = self.state_dir / "registry.json"
        self.papers_index_path = self.state_dir / "papers.json"
        self.edges_index_path = self.state_dir / "edges.json"
        self.registry: dict[str, Any] = load_json(
            self.registry_path, {"version": 1, "identifiers": {}, "papers": {}}
        )
        self.pending_moves: list[tuple[Path, Path]] = []

    def find_canonical(self, paper: Paper | dict[str, object]) -> str | None:
        value = paper.to_dict() if isinstance(paper, Paper) else paper
        for key in identifier_keys(value):
            found = self.registry["identifiers"].get(key)
            if found:
                return found
        canonical = str(value.get("canonical_id") or "")
        return canonical if canonical in self.registry["papers"] else None

    def get(self, canonical: str) -> Paper | None:
        record = self.registry["papers"].get(canonical)
        return Paper.from_dict(record) if record else None

    def merge(self, incoming: Paper) -> Paper:
        existing_id = self.find_canonical(incoming)
        if not existing_id:
            return incoming
        existing = self.get(existing_id)
        assert existing is not None
        priority = {"doi": 0, "arxiv": 1, "s2": 2}
        existing_kind = existing.canonical_id.partition(":")[0]
        incoming_kind = incoming.canonical_id.partition(":")[0]
        if priority.get(incoming_kind, 99) < priority.get(existing_kind, 99):
            existing.canonical_id = incoming.canonical_id
        existing.title = incoming.title or existing.title
        existing.authors = incoming.authors or existing.authors
        existing.year = incoming.year or existing.year
        existing.doi = incoming.doi or existing.doi
        existing.arxiv = incoming.arxiv or existing.arxiv
        existing.semantic_scholar_id = (
            incoming.semantic_scholar_id or existing.semantic_scholar_id
        )
        existing.aliases = sorted(
            {alias for alias in existing.aliases + incoming.aliases if alias}
        )
        if STATUS_PRIORITY.get(incoming.status, -1) > STATUS_PRIORITY.get(
            existing.status, -1
        ):
            existing.status = incoming.status
        existing.topics = sorted(set(existing.topics + incoming.topics))
        existing.references = list(
            dict.fromkeys(existing.references + incoming.references)
        )
        existing.metadata_sources = sorted(
            set(existing.metadata_sources + incoming.metadata_sources)
        )
        return existing

    def _path_for(self, paper: Paper) -> Path:
        existing = self.registry["papers"].get(paper.canonical_id, {})
        if existing.get("path"):
            current = self.root / existing["path"]
            desired_stem = safe_title(paper.title)
            if current.stem == desired_stem:
                return current
            candidate = current.with_name(f"{desired_stem}.md")
            used_paths = {
                value.get("path")
                for key, value in self.registry["papers"].items()
                if key != paper.canonical_id
            }
            if candidate.relative_to(self.root).as_posix() in used_paths:
                suffix = paper.year or canonical_key(paper.canonical_id)[-10:]
                candidate = current.with_name(f"{desired_stem} ({suffix}).md")
            return candidate
        filename = safe_title(paper.title)
        used = {
            Path(value["path"]).stem
            for key, value in self.registry["papers"].items()
            if key != paper.canonical_id and value.get("path")
        }
        if filename in used:
            filename = f"{filename} ({paper.year})" if paper.year else filename
        if filename in used:
            filename = f"{filename} [{canonical_key(paper.canonical_id)[-10:]}]"
        return self.paper_dir / canonical_key(paper.canonical_id) / f"{filename}.md"

    def _frontmatter(self, paper: Paper) -> str:
        def scalar(value: object) -> str:
            if value is None:
                return "null"
            if isinstance(value, int):
                return str(value)
            return json.dumps(str(value), ensure_ascii=False)

        lines = [
            "---",
            "type: paper",
            f"canonical_id: {scalar(paper.canonical_id)}",
            f"title: {scalar(paper.title)}",
            "authors:",
        ]
        lines.extend(f"  - {scalar(value)}" for value in paper.authors)
        lines.extend(
            [
                f"year: {scalar(paper.year)}",
                f"doi: {scalar(paper.doi)}",
                f"arxiv: {scalar(paper.arxiv)}",
                f"semantic_scholar_id: {scalar(paper.semantic_scholar_id)}",
                "aliases:",
            ]
        )
        lines.extend(f"  - {scalar(value)}" for value in paper.aliases)
        lines.extend([f"status: {scalar(paper.status)}", "topics:"])
        lines.extend(f"  - {scalar(value)}" for value in paper.topics)
        lines.extend(["---", ""])
        return "\n".join(lines)

    def _reference_block(self, paper: Paper) -> str:
        links: list[str] = []
        for target_id in paper.references:
            target = self.registry["papers"].get(target_id)
            if not target or not target.get("path"):
                continue
            link_path = str(Path(target["path"]).with_suffix(""))
            links.append(f"- [[{link_path}|{target['title']}]]")
        body = "\n".join(links) if links else "_선택된 reference 없음_"
        return f"## References\n\n{REFERENCE_START}\n{body}\n{REFERENCE_END}\n"

    def _render(self, paper: Paper, path: Path) -> str:
        preserved = ""
        if path.exists():
            text = path.read_text(encoding="utf-8")
            if text.startswith("---\n"):
                end = text.find("\n---\n", 4)
                preserved = text[end + 5 :] if end >= 0 else text
            else:
                preserved = text
            start = preserved.find("## References")
            marker_end = preserved.find(REFERENCE_END)
            if start >= 0 and marker_end >= 0:
                preserved = (
                    preserved[:start].rstrip()
                    + "\n\n"
                    + preserved[marker_end + len(REFERENCE_END) :].lstrip()
                )
            preserved = re.sub(
                r"\A\s*# [^\n]*\n",
                f"# {paper.title}\n",
                preserved,
                count=1,
            )
        if not preserved.strip():
            preserved = f"# {paper.title}\n"
        return (
            self._frontmatter(paper)
            + preserved.rstrip()
            + "\n\n"
            + self._reference_block(paper)
        )

    def stage(self, paper: Paper) -> None:
        paper = self.merge(paper)
        old_id = self.find_canonical(paper)
        old_record = self.registry["papers"].get(old_id or "", {})
        old_path = (
            self.root / old_record["path"] if old_record.get("path") else None
        )
        if old_id and old_id != paper.canonical_id:
            old = self.registry["papers"].pop(old_id, None)
            if old and old.get("path"):
                paper_path = self.root / old["path"]
            else:
                paper_path = self._path_for(paper)
            for record in self.registry["papers"].values():
                record["references"] = [
                    paper.canonical_id if item == old_id else item
                    for item in record.get("references", [])
                ]
            for key, mapped_id in list(self.registry["identifiers"].items()):
                if mapped_id == old_id:
                    self.registry["identifiers"][key] = paper.canonical_id
        else:
            paper_path = self._path_for(paper)
        if old_path and old_path != paper_path:
            self.pending_moves.append((old_path, paper_path))
        relative = paper_path.relative_to(self.root).as_posix()
        record = paper.to_dict() | {"path": relative}
        self.registry["papers"][paper.canonical_id] = record
        for key in identifier_keys(record):
            self.registry["identifiers"][key] = paper.canonical_id

    def commit(self) -> None:
        for source, destination in dict.fromkeys(self.pending_moves):
            if source.exists() and source != destination:
                destination.parent.mkdir(parents=True, exist_ok=True)
                os.replace(source, destination)
        self.pending_moves.clear()
        save_json(self.registry_path, self.registry)
        for canonical, record in self.registry["papers"].items():
            paper = Paper.from_dict(record | {"canonical_id": canonical})
            path = self.root / record["path"]
            _atomic_text(path, self._render(paper, path))
        self.rebuild_indexes()

    def rebuild_indexes(self) -> None:
        papers = list(self.registry["papers"].values())
        edges = [
            {"source": canonical, "target": target}
            for canonical, record in self.registry["papers"].items()
            for target in record.get("references", [])
        ]
        save_json(self.papers_index_path, papers)
        save_json(self.edges_index_path, edges)

    def validate(self) -> list[str]:
        errors: list[str] = []
        seen_paths: dict[str, str] = {}
        for canonical, record in self.registry["papers"].items():
            path = record.get("path")
            if not path or not (self.root / path).exists():
                errors.append(f"노드 파일 없음: {canonical} -> {path}")
            elif path in seen_paths:
                errors.append(
                    f"중복 노드 경로: {path} ({seen_paths[path]}, {canonical})"
                )
            else:
                seen_paths[path] = canonical
            for target in record.get("references", []):
                if target not in self.registry["papers"]:
                    errors.append(f"고아 edge: {canonical} -> {target}")
            for key in identifier_keys(record):
                if self.registry["identifiers"].get(key) != canonical:
                    errors.append(f"식별자 매핑 불일치: {key} -> {canonical}")
        return errors
