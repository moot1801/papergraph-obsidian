from __future__ import annotations

import json
from pathlib import Path


READ_GROUP = {
    "query": "[status:read]",
    "color": {"a": 1, "rgb": 5025616},
}
REFERENCE_GROUP = {
    "query": "[status:reference]",
    "color": {"a": 1, "rgb": 16753920},
}


def configure_graph(vault_root: Path) -> None:
    path = vault_root / ".obsidian" / "graph.json"
    if path.exists():
        settings = json.loads(path.read_text(encoding="utf-8"))
    else:
        settings = {}
    settings["showArrow"] = True
    settings["hideUnresolved"] = True
    exclusions = ["-path:Papers.md", "-path:.papergraph"]
    search = str(settings.get("search") or "").strip()
    for exclusion in exclusions:
        if exclusion not in search:
            search = f"{search} {exclusion}".strip()
    settings["search"] = search
    groups = settings.setdefault("colorGroups", [])
    queries = {group.get("query") for group in groups}
    if READ_GROUP["query"] not in queries:
        groups.append(READ_GROUP)
    if REFERENCE_GROUP["query"] not in queries:
        groups.append(REFERENCE_GROUP)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
