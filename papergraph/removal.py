from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import json
from typing import Any

from .papers_source import PaperEntry
from .schema import (
    ROOT_STATUSES,
    identity_keys,
    paper_tags,
    reference_collection,
    reference_entry,
)


@dataclass
class RemovalPlan:
    target_id: str
    target_title: str
    target_name: str | None
    incoming_roots: list[str]
    removed_ids: list[str]
    demoted_ids: list[str]
    retained_reference_ids: list[str]
    removed_edge_count: int
    remaining_entries: list[PaperEntry] = field(repr=False)
    remaining_documents: list[dict[str, Any]] = field(repr=False)
    original_ids: set[str] = field(repr=False)
    original_fingerprint: str = field(repr=False, default="")

    @property
    def target_is_demoted(self) -> bool:
        return self.target_id in self.demoted_ids

    @property
    def orphan_ids(self) -> list[str]:
        return [value for value in self.removed_ids if value != self.target_id]


def _index_by_identity(
    documents: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = {}
    for document in documents:
        for identity in identity_keys(document):
            index.setdefault(identity, []).append(document)
    return index


def _find_by_identity(
    index: dict[str, list[dict[str, Any]]], identity: str
) -> dict[str, Any]:
    matches = index.get(identity, [])
    if not matches:
        raise ValueError(f"저장된 논문을 찾을 수 없습니다: {identity}")
    if len(matches) > 1:
        raise ValueError(f"동일 식별자를 가진 JSON이 여러 개입니다: {identity}")
    return matches[0]


def removal_state_fingerprint(
    documents: list[dict[str, Any]], entries: list[PaperEntry]
) -> str:
    payload = json.dumps(
        {"documents": documents, "entries": entries},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_removal_plan(
    documents: list[dict[str, Any]],
    entries: list[PaperEntry],
    target_identity: str,
) -> RemovalPlan:
    identity_index = _index_by_identity(documents)
    target = _find_by_identity(identity_index, target_identity)
    target_keys = identity_keys(target)
    listed_keys = {f"{entry.kind}:{entry.value}" for entry in entries}
    if target.get("status") not in ROOT_STATUSES or not target_keys & listed_keys:
        raise ValueError(
            "remove는 Papers.md에 등록된 루트 논문에만 사용할 수 있습니다: "
            f"{target['id']}"
        )

    remaining_entries = [
        entry
        for entry in entries
        if f"{entry.kind}:{entry.value}" not in target_keys
    ]
    remaining_root_statuses: dict[str, str] = {}
    by_id = {document["id"]: document for document in documents}
    for entry in remaining_entries:
        root = _find_by_identity(
            identity_index, f"{entry.kind}:{entry.value}"
        )
        remaining_root_statuses[root["id"]] = entry.status
    remaining_root_ids = set(remaining_root_statuses)

    referenced_ids = {
        reference["id"]
        for root_id in remaining_root_ids
        for reference in by_id[root_id]["references"]
    }
    missing = sorted(referenced_ids - by_id.keys())
    if missing:
        raise ValueError(f"reference JSON이 없습니다: {', '.join(missing)}")

    incoming_roots = sorted(
        by_id[root_id]["display_name"]
        for root_id in remaining_root_ids
        if any(
            reference["id"] == target["id"]
            for reference in by_id[root_id]["references"]
        )
    )
    keep_ids = remaining_root_ids | referenced_ids
    remaining_documents: list[dict[str, Any]] = []
    demoted_ids: list[str] = []
    for document in documents:
        if document["id"] not in keep_ids:
            continue
        updated = deepcopy(document)
        if document["id"] in remaining_root_ids:
            updated["status"] = remaining_root_statuses[document["id"]]
            updated["tags"] = paper_tags(
                updated["status"], updated.get("tags", [])
            )
            updated["references"] = [
                reference_entry(by_id[reference["id"]])
                for reference in document["references"]
            ]
        else:
            if document.get("status") in ROOT_STATUSES:
                demoted_ids.append(document["id"])
            updated["status"] = "reference"
            updated["tags"] = paper_tags(
                "reference", updated.get("tags", [])
            )
            updated["references"] = []
            updated["reference_collection"] = reference_collection()
        remaining_documents.append(updated)

    old_edges = sum(len(document["references"]) for document in documents)
    new_edges = sum(len(document["references"]) for document in remaining_documents)
    removed_ids = sorted(set(by_id) - keep_ids)
    retained_reference_ids = sorted(referenced_ids - remaining_root_ids)
    return RemovalPlan(
        target_id=target["id"],
        target_title=target.get("title") or target["id"],
        target_name=target.get("name"),
        incoming_roots=incoming_roots,
        removed_ids=removed_ids,
        demoted_ids=sorted(demoted_ids),
        retained_reference_ids=retained_reference_ids,
        removed_edge_count=old_edges - new_edges,
        remaining_entries=remaining_entries,
        remaining_documents=remaining_documents,
        original_ids=set(by_id),
        original_fingerprint=removal_state_fingerprint(documents, entries),
    )
