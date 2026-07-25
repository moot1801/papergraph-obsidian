import assert from "node:assert/strict";
import test from "node:test";

import { LruCache } from "../src/lru-cache";
import {
  DEFAULT_SETTINGS,
  importLegacyGraphPresets,
  normalizeSettings,
} from "../src/presets";

test("이전 동적 그래프 설정을 v2 설정으로 정규화한다", () => {
  const settings = normalizeSettings({
    enabled: false,
    applySize: false,
    applyColor: true,
    profileId: "visible-backlinks",
  });

  assert.equal(settings.schemaVersion, 2);
  assert.equal(settings.enabled, false);
  assert.equal(settings.applySize, false);
  assert.equal(settings.applyColor, true);
  assert.deepEqual(settings.presets, []);
  assert.equal(settings.cacheLimit, DEFAULT_SETTINGS.cacheLimit);
});

test("Graph Presets에서 options만 가져오고 nodePositions는 제외한다", () => {
  const imported = importLegacyGraphPresets(
    {
      presets: [
        {
          id: "preset-1",
          name: "GS",
          options: { search: "tag:#gaussian_splatting", showArrow: true },
          nodePositions: [{ id: "paper.md", x: 1, y: 2 }],
          createdAt: "2026-01-01T00:00:00.000Z",
          updatedAt: "2026-01-02T00:00:00.000Z",
        },
      ],
      activePresetId: "preset-1",
      restoreOnStartup: false,
    },
    {
      profileId: "visible-backlinks",
      applySize: true,
      applyColor: true,
    },
  );

  assert.equal(imported.presets.length, 1);
  assert.deepEqual(imported.presets[0].options, {
    search: "tag:#gaussian_splatting",
    showArrow: true,
  });
  assert.equal("nodePositions" in imported.presets[0], false);
  assert.equal(imported.activePresetId, "preset-1");
  assert.equal(imported.restorePresetOnStartup, false);
});

test("LRU 캐시는 최근 사용 항목만 보관한다", () => {
  const cache = new LruCache<string, number>(2);
  cache.set("a", 1);
  cache.set("b", 2);
  assert.equal(cache.get("a"), 1);
  cache.set("c", 3);

  assert.equal(cache.get("b"), undefined);
  assert.equal(cache.get("a"), 1);
  assert.equal(cache.get("c"), 3);
  assert.equal(cache.size, 2);
});
