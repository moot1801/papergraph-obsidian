from __future__ import annotations

import json
from pathlib import Path

from .graph_profiles import BACKLINK_GRAPH_PROFILE, GraphProfile
from .repository import atomic_text


def configure_graph(
    vault_root: Path,
    *,
    profile: GraphProfile = BACKLINK_GRAPH_PROFILE,
) -> None:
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
    groups = settings.get("colorGroups")
    if not isinstance(groups, list):
        groups = []
    managed_queries = profile.managed_color_queries()
    groups = [
        group
        for group in groups
        if isinstance(group, dict) and group.get("query") not in managed_queries
    ]
    groups.extend(group.as_obsidian() for group in profile.color_groups())
    settings["colorGroups"] = groups
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(
        path,
        json.dumps(settings, ensure_ascii=False, indent=2) + "\n",
    )
