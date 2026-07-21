from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .identifiers import extract_identifiers


def pdf_text(path: Path, first_pages_only: bool = False) -> str:
    command = ["pdftotext"]
    if first_pages_only:
        command.extend(["-f", "1", "-l", "3"])
    command.extend([str(path), "-"])
    result = subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout


def identify_pdf(path: Path) -> tuple[str | None, str | None]:
    return extract_identifiers(pdf_text(path, first_pages_only=True))


def reference_queries(path: Path, limit: int = 200) -> list[str]:
    text = pdf_text(path)
    match = re.search(
        r"\n\s*(?:references|bibliography)\s*\n(?P<body>.+)$",
        text,
        flags=re.I | re.S,
    )
    if not match:
        return []
    body = match.group("body")
    chunks = re.split(r"\n\s*(?=(?:\[\d+\]|\d+[.)])\s+)", body)
    if len(chunks) == 1:
        chunks = re.split(r"\n{2,}", body)
    result: list[str] = []
    for chunk in chunks:
        cleaned = re.sub(r"\s+", " ", chunk).strip()
        cleaned = re.sub(r"^(?:\[\d+\]|\d+[.)])\s*", "", cleaned)
        if len(cleaned) >= 20:
            result.append(cleaned[:500])
        if len(result) >= limit:
            break
    return result
