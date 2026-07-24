from __future__ import annotations

import re
from pathlib import Path
from typing import Any, NamedTuple

from .identifiers import normalize_arxiv, normalize_doi
from .repository import atomic_text


class PaperEntry(NamedTuple):
    alias: str
    kind: str
    value: str
    status: str = "read"
    tags: tuple[str, ...] = ()


PAPER_LINE_RE = re.compile(
    r"^-\s+(?P<alias>.+?)\s+:\s+(?P<kind>DOI|ARXIV)\s*:\s*"
    r"(?P<value>[^\s|]+)"
    r"(?:\s*\|\s*TAGS\s*:\s*(?P<tags>.*?))?\s*$",
    re.IGNORECASE,
)
PAPERS_HEADER = (
    "# Papers\n\n"
    "<!-- 형식: - 별칭 : DOI:10.xxxx/xxxx [| TAGS:tag1, tag2] 또는 "
    "- 별칭 : ARXIV:2401.00001 [| TAGS:tag1, tag2] -->\n"
)
PAPER_SECTIONS = {"read": "Read", "interest": "Interest"}


def parse_papers_list(path: Path) -> list[PaperEntry]:
    entries: list[PaperEntry] = []
    seen: dict[tuple[str, str], int] = {}
    current_status = "read"
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        text = line.strip()
        if not text or (text.startswith("<!--") and text.endswith("-->")):
            continue
        if text.startswith("#"):
            heading = text.lstrip("#").strip().casefold()
            if heading == "papers":
                continue
            if heading in PAPER_SECTIONS:
                current_status = heading
                continue
            raise ValueError(
                f"{path}:{line_number}: 지원하지 않는 섹션입니다: {text}"
            )
        if re.match(r"^-\s*\[[ xX]\]", text):
            raise ValueError(
                f"{path}:{line_number}: 체크박스 형식은 허용하지 않습니다. "
                "'- 별칭 : DOI:값' 또는 '- 별칭 : ARXIV:값'을 사용하세요."
            )
        match = PAPER_LINE_RE.match(text)
        if not match:
            raise ValueError(
                f"{path}:{line_number}: 잘못된 형식입니다. "
                "'- 별칭 : DOI:값' 또는 '- 별칭 : ARXIV:값'을 사용하세요."
            )
        alias = match.group("alias").strip()
        kind = match.group("kind").lower()
        raw_value = match.group("value").strip()
        value = (
            normalize_doi(raw_value)
            if kind == "doi"
            else normalize_arxiv(raw_value)
        )
        if not alias:
            raise ValueError(f"{path}:{line_number}: 별칭 또는 제목이 비어 있습니다.")
        raw_tags = match.group("tags")
        tags: list[str] = []
        seen_tags: set[str] = set()
        if raw_tags is not None:
            if not raw_tags.strip():
                raise ValueError(f"{path}:{line_number}: TAGS 값이 비어 있습니다.")
            for raw_tag in raw_tags.split(","):
                tag = raw_tag.strip().removeprefix("#")
                if not tag or any(character.isspace() for character in tag):
                    raise ValueError(
                        f"{path}:{line_number}: 유효하지 않은 태그입니다: {raw_tag}"
                    )
                key_tag = tag.casefold()
                if key_tag in {"read", "interest", "reference"}:
                    continue
                if key_tag not in seen_tags:
                    tags.append(tag)
                    seen_tags.add(key_tag)
        key = (kind, value)
        if key in seen:
            raise ValueError(
                f"{path}:{line_number}: {kind.upper()}:{value}가 "
                f"{seen[key]}행과 중복됩니다."
            )
        seen[key] = line_number
        entries.append(
            PaperEntry(alias, kind, value, current_status, tuple(tags))
        )
    return entries


def _paper_entry(value: PaperEntry | tuple[str, str, str]) -> PaperEntry:
    if isinstance(value, PaperEntry):
        return value
    alias, kind, identifier = value
    return PaperEntry(alias, kind, identifier, "read")


def format_papers_list(
    entries: list[PaperEntry | tuple[str, str, str]],
) -> str:
    normalized = [_paper_entry(entry) for entry in entries]
    lines = [PAPERS_HEADER.rstrip(), ""]
    for status, heading in PAPER_SECTIONS.items():
        lines.extend([f"## {heading}", ""])
        for entry in normalized:
            if entry.status != status:
                continue
            line = (
                f"- {' '.join(entry.alias.split())} : "
                f"{entry.kind.upper()}:{entry.value}"
            )
            if entry.tags:
                line += f" | TAGS:{', '.join(entry.tags)}"
            lines.append(line)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def upsert_papers_list(path: Path, document: dict[str, Any]) -> bool:
    entries = parse_papers_list(path) if path.exists() else []
    ids = document.get("ids") or {}
    identities = {
        (kind, value)
        for kind in ("doi", "arxiv")
        if (value := ids.get(kind))
    }
    if not identities:
        raise ValueError("Papers.md에 기록할 DOI 또는 arXiv ID가 없습니다.")

    preferred_kind = "doi" if ids.get("doi") else "arxiv"
    preferred_value = str(ids[preferred_kind])
    alias = document.get("name") or document.get("title") or document["id"]
    status = str(document.get("status") or "")
    if status not in PAPER_SECTIONS:
        raise ValueError("Papers.md에는 read 또는 interest 논문만 기록할 수 있습니다.")
    document_tags = tuple(
        str(tag)
        for tag in document.get("tags", [])
        if str(tag).casefold() not in {"read", "interest", "reference"}
    )
    matched_tags = next(
        (
            entry.tags
            for entry in entries
            if (entry.kind, entry.value) in identities
        ),
        (),
    )
    replacement = PaperEntry(
        str(alias),
        preferred_kind,
        preferred_value,
        status,
        document_tags or matched_tags,
    )
    updated: list[PaperEntry] = []
    replaced = False
    for entry in entries:
        if (entry.kind, entry.value) in identities:
            if not replaced:
                updated.append(replacement)
                replaced = True
            continue
        updated.append(entry)
    if not replaced:
        updated.append(replacement)
    atomic_text(path, format_papers_list(updated))
    return not replaced
