from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .identifiers import canonical_key, normalize_arxiv, normalize_doi, safe_title


SCHEMA_VERSION = 1
ID_FIELDS = ("doi", "arxiv", "openalex", "semantic_scholar")
ID_PRIORITY = ID_FIELDS + ("unresolved",)
REFERENCE_STATES = {"complete", "partial", "unavailable", "not_collected"}
PAPER_STATUSES = {"read", "interest", "reference"}
ROOT_STATUSES = {"read", "interest"}
STATUS_PRIORITY = {"reference": 0, "interest": 1, "read": 2}


def paper_tags(
    status: str,
    tags: list[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """현재 status 태그를 앞에 두고 사용자 태그를 정규화한다."""

    result = [status]
    seen = {value.casefold() for value in PAPER_STATUSES}
    for value in tags or []:
        tag = str(value).strip().removeprefix("#")
        if not tag or tag.casefold() in seen:
            continue
        if any(character.isspace() for character in tag) or "," in tag:
            raise ValueError(f"태그에는 공백이나 쉼표를 사용할 수 없습니다: {value}")
        seen.add(tag.casefold())
        result.append(tag)
    return result


def empty_ids() -> dict[str, str | None]:
    return {field: None for field in ID_FIELDS}


def normalize_openalex(value: str | None) -> str | None:
    if not value:
        return None
    return value.rstrip("/").rsplit("/", 1)[-1].upper()


def normalize_s2(value: str | None) -> str | None:
    return value.strip() if value else None


def normalize_ids(values: dict[str, Any] | None) -> dict[str, str | None]:
    values = values or {}
    doi = values.get("doi")
    arxiv = values.get("arxiv")
    return {
        "doi": normalize_doi(str(doi)) if doi else None,
        "arxiv": normalize_arxiv(str(arxiv)) if arxiv else None,
        "openalex": normalize_openalex(
            str(values["openalex"]) if values.get("openalex") else None
        ),
        "semantic_scholar": normalize_s2(
            str(values["semantic_scholar"])
            if values.get("semantic_scholar")
            else None
        ),
    }


def canonical_id(
    ids: dict[str, str | None],
    unresolved_seed: str | None = None,
) -> str:
    normalized = normalize_ids(ids)
    for field in ID_FIELDS:
        if normalized.get(field):
            prefix = "s2" if field == "semantic_scholar" else field
            return f"{prefix}:{normalized[field]}"
    if unresolved_seed:
        digest = hashlib.sha256(unresolved_seed.encode("utf-8")).hexdigest()[:20]
        return f"unresolved:{digest}"
    raise ValueError("논문을 식별할 DOI, arXiv, OpenAlex 또는 S2 ID가 없습니다.")


def identity_keys(value: dict[str, Any]) -> set[str]:
    ids = normalize_ids(value.get("ids"))
    result = {
        f"{field}:{identifier}"
        for field, identifier in ids.items()
        if identifier
    }
    paper_id = value.get("id")
    if paper_id:
        result.add(str(paper_id))
    return result


def display_name(name: str | None, title: str | None, paper_id: str) -> str:
    return (name or "").strip() or (title or "").strip() or paper_id


def note_path(paper_id: str, shown_name: str) -> str:
    return (
        Path("papers")
        .joinpath(canonical_key(paper_id), f"{safe_title(shown_name)}.md")
        .as_posix()
    )


def data_path(paper_id: str) -> str:
    return Path("data", "papers", f"{canonical_key(paper_id)}.json").as_posix()


def reference_collection(
    status: str = "not_collected",
    attempted: list[str] | None = None,
    succeeded: list[str] | None = None,
    unresolved_ids: list[str] | None = None,
    errors: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "sources_attempted": attempted or [],
        "sources_succeeded": succeeded or [],
        "unresolved_ids": unresolved_ids or [],
        "errors": errors or {},
    }


def make_document(
    *,
    ids: dict[str, Any],
    title: str | None,
    year: int | None,
    authors: list[str] | None,
    name: str | None = None,
    status: str = "reference",
    references: list[dict[str, Any]] | None = None,
    collection: dict[str, Any] | None = None,
    sources: list[str] | None = None,
    unresolved_seed: str | None = None,
    citation_count: int | None = None,
    citation_count_source: str | None = None,
    reference_count: int | None = None,
    primary_topic: str | None = None,
    field_name: str | None = None,
    publication_type: str | None = None,
    venue: str | None = None,
    is_open_access: bool | None = None,
    pdf_url: str | None = None,
    is_retracted: bool | None = None,
    tags: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    normalized_ids = normalize_ids(ids)
    paper_id = canonical_id(normalized_ids, unresolved_seed=unresolved_seed)
    shown_name = display_name(name, title, paper_id)
    fetched_at = datetime.now(timezone.utc).isoformat()
    return {
        "schema_version": SCHEMA_VERSION,
        "id": paper_id,
        "ids": normalized_ids,
        "title": (title or "").strip() or None,
        "name": (name or "").strip() or None,
        "display_name": shown_name,
        "year": int(year) if year is not None else None,
        "authors": list(dict.fromkeys(authors or [])),
        "citation_count": (
            int(citation_count) if citation_count is not None else None
        ),
        "citation_count_source": (
            citation_count_source if citation_count is not None else None
        ),
        "citation_count_updated_at": (
            fetched_at if citation_count is not None else None
        ),
        "reference_count": (
            int(reference_count) if reference_count is not None else None
        ),
        "primary_topic": primary_topic,
        "field": field_name,
        "publication_type": publication_type,
        "venue": venue,
        "is_open_access": is_open_access,
        "pdf_url": pdf_url,
        "is_retracted": is_retracted,
        "status": status,
        "tags": paper_tags(status, tags),
        "references": references or [],
        "reference_collection": collection or reference_collection(),
        "sources": sorted(set(sources or [])),
        "data_path": data_path(paper_id),
        "note_path": note_path(paper_id, shown_name),
        "note_path_without_extension": str(
            Path(note_path(paper_id, shown_name)).with_suffix("")
        ),
        "fetched_at": fetched_at,
    }


def reference_entry(document: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": document["id"],
        "ids": document["ids"],
        "title": document["title"],
        "name": document["name"],
        "display_name": document["display_name"],
        "year": document["year"],
        "authors": document["authors"],
        "note_path": document["note_path"],
        "note_path_without_extension": document["note_path_without_extension"],
    }


def validate_document(value: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = {
        "schema_version",
        "id",
        "ids",
        "title",
        "name",
        "display_name",
        "year",
        "authors",
        "status",
        "references",
        "reference_collection",
        "sources",
        "data_path",
        "note_path",
        "note_path_without_extension",
        "fetched_at",
    }
    missing = sorted(required - value.keys())
    if missing:
        errors.append(f"필수 필드 누락: {', '.join(missing)}")
        return errors
    if value["schema_version"] != SCHEMA_VERSION:
        errors.append(f"지원하지 않는 schema_version: {value['schema_version']}")
    if not isinstance(value["ids"], dict):
        errors.append("ids는 객체여야 합니다.")
    elif set(ID_FIELDS) - value["ids"].keys():
        errors.append("ids에 doi/arxiv/openalex/semantic_scholar가 필요합니다.")
    if not isinstance(value["authors"], list):
        errors.append("authors는 배열이어야 합니다.")
    if not isinstance(value["references"], list):
        errors.append("references는 배열이어야 합니다.")
    if value.get("status") not in PAPER_STATUSES:
        errors.append(
            "status는 read, interest 또는 reference 중 하나여야 합니다."
        )
    tags = value.get("tags")
    if tags is not None:
        if not isinstance(tags, list) or not all(
            isinstance(tag, str) for tag in tags
        ):
            errors.append("tags는 문자열 배열이어야 합니다.")
        else:
            try:
                if tags != paper_tags(str(value.get("status")), tags):
                    errors.append(
                        "tags는 현재 status 태그로 시작하고 중복이 없어야 합니다."
                    )
            except ValueError as error:
                errors.append(str(error))
    for field in ("citation_count", "reference_count"):
        metric = value.get(field)
        if metric is not None and (
            isinstance(metric, bool) or not isinstance(metric, int) or metric < 0
        ):
            errors.append(f"{field}는 0 이상의 정수 또는 null이어야 합니다.")
    for field in (
        "citation_count_source",
        "citation_count_updated_at",
        "primary_topic",
        "field",
        "publication_type",
        "venue",
        "pdf_url",
    ):
        if value.get(field) is not None and not isinstance(value[field], str):
            errors.append(f"{field}는 문자열 또는 null이어야 합니다.")
    for field in ("is_open_access", "is_retracted"):
        if value.get(field) is not None and not isinstance(value[field], bool):
            errors.append(f"{field}는 boolean 또는 null이어야 합니다.")
    collection = value.get("reference_collection")
    if not isinstance(collection, dict):
        errors.append("reference_collection은 객체여야 합니다.")
    elif collection.get("status") not in REFERENCE_STATES:
        errors.append("reference_collection.status가 유효하지 않습니다.")
    if value.get("display_name") != display_name(
        value.get("name"), value.get("title"), value.get("id", "")
    ):
        errors.append("display_name 우선순위가 name > title > ID와 다릅니다.")
    expected_note = note_path(value["id"], value["display_name"])
    if value.get("note_path") != expected_note:
        errors.append(f"note_path 불일치: {value.get('note_path')} != {expected_note}")
    for index, reference in enumerate(value["references"]):
        for field in ("id", "display_name", "note_path", "note_path_without_extension"):
            if field not in reference:
                errors.append(f"references[{index}].{field} 누락")
    return errors
