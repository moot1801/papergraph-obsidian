import assert from "node:assert/strict";
import test from "node:test";

import { computeCitationGraph, computeVisibleGraph } from "../src/metrics";
import {
  CITATION_COUNT_PROFILE,
  VISIBLE_BACKLINK_PROFILE,
} from "../src/profiles";
import type { ResolvedLinks, VisiblePaper } from "../src/types";

const papers: VisiblePaper[] = [
  { path: "read.md", status: "read", citationCount: 10 },
  { path: "interest.md", status: "interest", citationCount: 20 },
  { path: "ref-a.md", status: "reference", citationCount: 30 },
  { path: "ref-b.md", status: "reference", citationCount: 40 },
  { path: "ref-c.md", status: "reference", citationCount: null },
];

test("현재 보이는 논문의 유도 부분 그래프만 계산한다", () => {
  const links: ResolvedLinks = {
    "read.md": { "ref-a.md": 1, "hidden.md": 1 },
    "interest.md": { "ref-a.md": 1, "ref-b.md": 1 },
    "hidden.md": { "ref-b.md": 1 },
    "ref-a.md": { "ref-c.md": 1 },
  };

  const result = computeVisibleGraph(
    papers,
    links,
    VISIBLE_BACKLINK_PROFILE,
  );

  assert.equal(result.edgeCount, 3);
  assert.equal(result.styles.get("ref-a.md")?.backlinkCount, 2);
  assert.equal(result.styles.get("ref-b.md")?.backlinkCount, 1);
  assert.equal(result.styles.get("ref-c.md")?.backlinkCount, 0);
});

test("read와 interest가 만든 양수 고유 백링크 값을 dense-rank 비율로 펼친다", () => {
  const links: ResolvedLinks = {
    "read.md": { "ref-a.md": 1, "ref-b.md": 1, "ref-c.md": 1 },
    "interest.md": { "ref-a.md": 1, "ref-c.md": 1 },
    "ref-b.md": { "ref-a.md": 1 },
  };

  const result = computeVisibleGraph(
    papers,
    links,
    VISIBLE_BACKLINK_PROFILE,
  );

  assert.equal(result.styles.get("ref-b.md")?.rankRatio, 0);
  assert.equal(result.styles.get("ref-c.md")?.rankRatio, 1);
  assert.equal(result.styles.get("ref-a.md")?.rankRatio, 1);
  assert.equal(result.styles.get("ref-b.md")?.size, 12);
  assert.equal(result.styles.get("ref-c.md")?.size, 72);
  assert.equal(result.styles.get("ref-a.md")?.size, 72);
  assert.equal(result.styles.get("ref-a.md")?.tier, "hub");
});

test("read와 interest는 부분 그래프의 백링크 수와 무관하게 고정한다", () => {
  const links: ResolvedLinks = {
    "ref-a.md": { "read.md": 1, "interest.md": 1 },
    "ref-b.md": { "read.md": 1 },
  };

  const result = computeVisibleGraph(
    papers,
    links,
    VISIBLE_BACKLINK_PROFILE,
  );

  assert.equal(result.styles.get("read.md")?.size, 36);
  assert.equal(result.styles.get("read.md")?.color, "#4CAF50");
  assert.equal(result.styles.get("interest.md")?.size, 36);
  assert.equal(result.styles.get("interest.md")?.color, "#2196F3");
  assert.equal(result.styles.get("ref-c.md")?.size, 6);
  assert.equal(result.styles.get("ref-c.md")?.tier, "none");
});

test("citation metric은 모든 status의 크기와 색상을 자체 인용 수로 계산한다", () => {
  const result = computeCitationGraph(papers, CITATION_COUNT_PROFILE);

  assert.equal(result.styles.get("read.md")?.metric, "citation-count");
  assert.equal(result.styles.get("read.md")?.metricValue, 10);
  assert.equal(result.styles.get("read.md")?.size, 12);
  assert.equal(result.styles.get("read.md")?.color, "#C8E6C9");
  assert.equal(result.styles.get("interest.md")?.color, "#BBDEFB");
  assert.equal(result.styles.get("ref-a.md")?.tier, "low");
  assert.equal(result.styles.get("ref-b.md")?.tier, "hub");
  assert.equal(result.styles.get("ref-b.md")?.size, 72);
  assert.equal(result.styles.get("ref-b.md")?.color, "#BF360C");
});

test("citation metric은 0과 미상 값을 서로 다른 티어로 구분한다", () => {
  const result = computeCitationGraph(
    [
      { path: "zero.md", status: "reference", citationCount: 0 },
      { path: "unknown.md", status: "reference", citationCount: null },
    ],
    CITATION_COUNT_PROFILE,
  );

  assert.equal(result.styles.get("zero.md")?.tier, "none");
  assert.equal(result.styles.get("zero.md")?.size, 6);
  assert.equal(result.styles.get("unknown.md")?.tier, "unknown");
  assert.equal(result.styles.get("unknown.md")?.size, 8);
  assert.notEqual(
    result.styles.get("zero.md")?.color,
    result.styles.get("unknown.md")?.color,
  );
});

test("citation metric은 동일한 인용 수에 동일한 순위와 티어를 적용한다", () => {
  const result = computeCitationGraph(
    [
      { path: "left.md", status: "read", citationCount: 25 },
      { path: "right.md", status: "reference", citationCount: 25 },
      { path: "higher.md", status: "interest", citationCount: 100 },
    ],
    CITATION_COUNT_PROFILE,
  );

  assert.equal(
    result.styles.get("left.md")?.rankRatio,
    result.styles.get("right.md")?.rankRatio,
  );
  assert.equal(result.styles.get("left.md")?.tier, "base");
  assert.equal(result.styles.get("right.md")?.tier, "base");
  assert.equal(result.styles.get("higher.md")?.tier, "hub");
});

test("5천 노드와 10만 edge의 표시 그래프를 계산한다", () => {
  const nodeCount = 5000;
  const edgesPerNode = 20;
  const largePapers: VisiblePaper[] = Array.from(
    { length: nodeCount },
    (_, index) => ({
      path: `paper-${index}.md`,
      status: index < 1000 ? "read" : "reference",
      citationCount: null,
    }),
  );
  const links: ResolvedLinks = {};
  for (let source = 0; source < nodeCount; source += 1) {
    links[`paper-${source}.md`] = {};
    for (let offset = 1; offset <= edgesPerNode; offset += 1) {
      const target = (source + offset) % nodeCount;
      links[`paper-${source}.md`][`paper-${target}.md`] = 1;
    }
  }

  const result = computeVisibleGraph(
    largePapers,
    links,
    VISIBLE_BACKLINK_PROFILE,
  );

  assert.equal(result.styles.size, nodeCount);
  assert.equal(result.edgeCount, 1000 * edgesPerNode);
  assert.equal(result.styles.get("paper-1000.md")?.backlinkCount, 20);
});
