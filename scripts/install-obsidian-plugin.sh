#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE="$ROOT/obsidian-plugin/papergraph-dynamic-graph"
TARGET="$ROOT/.obsidian/plugins/papergraph-dynamic-graph"

conda run -n papergraph npm run build --prefix "$SOURCE"
mkdir -p "$TARGET"
cp "$SOURCE/dist/main.js" "$SOURCE/manifest.json" "$TARGET/"

echo "설치 완료: $TARGET"
echo "Obsidian에서 Custom Node Size를 끄고 PaperGraph Dynamic Graph를 활성화하세요."
echo "기존 Graph Presets는 프리셋 가져오기 확인 후 비활성화하세요."
