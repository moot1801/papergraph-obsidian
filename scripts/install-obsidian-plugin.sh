#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE="$ROOT/obsidian-plugin/papergraph-dynamic-graph"
TARGET="$ROOT/.obsidian/plugins/papergraph-dynamic-graph"

conda run -n papergraph npm run build --prefix "$SOURCE"
mkdir -p "$TARGET"
cp "$SOURCE/dist/main.js" "$SOURCE/manifest.json" "$SOURCE/styles.css" "$TARGET/"

echo "설치 완료: $TARGET"
echo "Obsidian에서 PaperGraph Dynamic Graph를 활성화하세요."
