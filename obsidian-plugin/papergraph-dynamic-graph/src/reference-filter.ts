import type { ReferenceFilter, VisiblePaper } from "./types";

export interface NativeGraphDataNode {
  links?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface NativeGraphData {
  nodes?: Record<string, NativeGraphDataNode>;
  weights?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface GraphReductionStats {
  totalNodes: number;
  visibleNodes: number;
  totalPapers: number;
  visiblePapers: number;
  readPapers: number;
  interestPapers: number;
  referencePapers: number;
  hiddenReferences: number;
  visibleEdges: number;
  unknownGlobalCitationReferences: number;
  libraryCountDistribution: Record<string, number>;
}

export interface GraphReductionResult {
  data: NativeGraphData;
  stats: GraphReductionStats;
  changed: boolean;
}

function countEdges(nodes: Record<string, NativeGraphDataNode>): number {
  let count = 0;
  for (const node of Object.values(nodes)) {
    count += Object.keys(node.links ?? {}).length;
  }
  return count;
}

function libraryReferenceCounts(
  nodes: Record<string, NativeGraphDataNode>,
  papers: ReadonlyMap<string, VisiblePaper>,
): Map<string, number> {
  const counts = new Map<string, number>();
  for (const paper of papers.values()) {
    if (paper.status === "reference") {
      counts.set(paper.path, 0);
    }
  }

  for (const paper of papers.values()) {
    if (paper.status !== "read" && paper.status !== "interest") {
      continue;
    }
    for (const target of Object.keys(nodes[paper.path]?.links ?? {})) {
      if (papers.get(target)?.status === "reference") {
        counts.set(target, (counts.get(target) ?? 0) + 1);
      }
    }
  }
  return counts;
}

function shouldKeepReference(
  paper: VisiblePaper,
  libraryCount: number,
  filter: ReferenceFilter,
): boolean {
  if (filter.mode === "all") {
    return true;
  }
  if (filter.mode === "library") {
    return libraryCount >= filter.libraryMinimum;
  }
  if (paper.citationCount === null) {
    return filter.keepUnknownGlobalCitations;
  }
  return paper.citationCount >= filter.globalMinimum;
}

export function reduceGraphData(
  data: NativeGraphData,
  papers: ReadonlyMap<string, VisiblePaper>,
  filter: ReferenceFilter,
): GraphReductionResult {
  const nodes = data.nodes ?? {};
  const libraryCounts = libraryReferenceCounts(nodes, papers);
  const hidden = new Set<string>();
  const distribution: Record<string, number> = {};
  let unknownGlobalCitationReferences = 0;

  for (const paper of papers.values()) {
    if (paper.status !== "reference") {
      continue;
    }
    const count = libraryCounts.get(paper.path) ?? 0;
    const bucket = String(count);
    distribution[bucket] = (distribution[bucket] ?? 0) + 1;
    if (paper.citationCount === null) {
      unknownGlobalCitationReferences += 1;
    }
    if (!shouldKeepReference(paper, count, filter)) {
      hidden.add(paper.path);
    }
  }

  let visibleNodes = nodes;
  let visibleWeights = data.weights;
  let visibleEdges: number;
  if (hidden.size > 0) {
    visibleNodes = {};
    visibleEdges = 0;
    for (const [path, node] of Object.entries(nodes)) {
      if (hidden.has(path)) {
        continue;
      }
      const links = node.links ?? {};
      let filteredLinks: Record<string, unknown> | null = null;
      for (const target of Object.keys(links)) {
        if (hidden.has(target)) {
          filteredLinks ??= { ...links };
          delete filteredLinks[target];
        } else {
          visibleEdges += 1;
        }
      }
      visibleNodes[path] = filteredLinks
        ? { ...node, links: filteredLinks }
        : node;
    }
    if (data.weights) {
      visibleWeights = Object.fromEntries(
        Object.entries(data.weights).filter(([path]) => !hidden.has(path)),
      );
    }
  } else {
    visibleEdges = countEdges(nodes);
  }

  const visiblePaperList = [...papers.values()].filter(
    (paper) => !hidden.has(paper.path),
  );
  const stats: GraphReductionStats = {
    totalNodes: Object.keys(nodes).length,
    visibleNodes: Object.keys(visibleNodes).length,
    totalPapers: papers.size,
    visiblePapers: visiblePaperList.length,
    readPapers: visiblePaperList.filter((paper) => paper.status === "read")
      .length,
    interestPapers: visiblePaperList.filter(
      (paper) => paper.status === "interest",
    ).length,
    referencePapers: visiblePaperList.filter(
      (paper) => paper.status === "reference",
    ).length,
    hiddenReferences: hidden.size,
    visibleEdges,
    unknownGlobalCitationReferences,
    libraryCountDistribution: distribution,
  };

  return {
    data:
      hidden.size === 0
        ? data
        : data.weights
          ? { ...data, nodes: visibleNodes, weights: visibleWeights }
          : { ...data, nodes: visibleNodes },
    stats,
    changed: hidden.size > 0,
  };
}
