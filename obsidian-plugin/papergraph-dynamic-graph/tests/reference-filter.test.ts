import assert from "node:assert/strict";
import test from "node:test";

import { reduceGraphData } from "../src/reference-filter";
import type {
  ReferenceFilter,
  VisiblePaper,
} from "../src/types";

const papers = new Map<string, VisiblePaper>([
  [
    "read.md",
    { path: "read.md", status: "read", citationCount: 100 },
  ],
  [
    "interest.md",
    { path: "interest.md", status: "interest", citationCount: 50 },
  ],
  [
    "shared.md",
    { path: "shared.md", status: "reference", citationCount: 20 },
  ],
  [
    "single.md",
    { path: "single.md", status: "reference", citationCount: 5 },
  ],
  [
    "unknown.md",
    { path: "unknown.md", status: "reference", citationCount: null },
  ],
]);

const data = {
  nodes: {
    "read.md": {
      links: { "shared.md": true, "single.md": true, "non-paper.md": true },
    },
    "interest.md": { links: { "shared.md": true } },
    "shared.md": { links: { "unknown.md": true } },
    "single.md": { links: {} },
    "unknown.md": { links: {} },
    "non-paper.md": { links: {} },
  },
};

const baseFilter: ReferenceFilter = {
  mode: "library",
  libraryMinimum: 2,
  globalMinimum: 10,
  keepUnknownGlobalCitations: true,
};

test("library 기준은 read와 interest의 공통 reference만 유지한다", () => {
  const result = reduceGraphData(data, papers, baseFilter);

  assert.deepEqual(Object.keys(result.data.nodes ?? {}).sort(), [
    "interest.md",
    "non-paper.md",
    "read.md",
    "shared.md",
  ]);
  assert.deepEqual(result.data.nodes?.["read.md"].links, {
    "shared.md": true,
    "non-paper.md": true,
  });
  assert.equal(result.stats.hiddenReferences, 2);
  assert.deepEqual(result.stats.libraryCountDistribution, {
    "0": 1,
    "1": 1,
    "2": 1,
  });
});

test("reference가 만든 링크는 library 공유 수에 포함하지 않는다", () => {
  const result = reduceGraphData(
    data,
    papers,
    { ...baseFilter, libraryMinimum: 1 },
  );

  assert.equal("unknown.md" in (result.data.nodes ?? {}), false);
  assert.equal("single.md" in (result.data.nodes ?? {}), true);
});

test("global citation 기준은 미상 값 유지 정책을 적용한다", () => {
  const keepUnknown = reduceGraphData(data, papers, {
    ...baseFilter,
    mode: "global",
    globalMinimum: 10,
  });
  assert.equal("shared.md" in (keepUnknown.data.nodes ?? {}), true);
  assert.equal("single.md" in (keepUnknown.data.nodes ?? {}), false);
  assert.equal("unknown.md" in (keepUnknown.data.nodes ?? {}), true);

  const hideUnknown = reduceGraphData(data, papers, {
    ...baseFilter,
    mode: "global",
    globalMinimum: 10,
    keepUnknownGlobalCitations: false,
  });
  assert.equal("unknown.md" in (hideUnknown.data.nodes ?? {}), false);
});

test("all references는 원본 data 객체를 그대로 사용한다", () => {
  const result = reduceGraphData(data, papers, {
    ...baseFilter,
    mode: "all",
  });

  assert.equal(result.data, data);
  assert.equal(result.changed, false);
  assert.equal(result.stats.visibleNodes, 6);
});
