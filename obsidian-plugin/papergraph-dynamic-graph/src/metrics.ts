import type {
  GraphProfile,
  NodeStyle,
  ResolvedLinks,
  VisiblePaper,
} from "./types";

export interface VisibleGraphResult {
  styles: Map<string, NodeStyle>;
  edgeCount: number;
}

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

function roundedTierIndex(ratio: number, tierCount: number): number {
  return clamp(Math.floor(ratio * (tierCount - 1) + 0.5), 0, tierCount - 1);
}

export function computeVisibleGraph(
  papers: ReadonlyArray<VisiblePaper>,
  resolvedLinks: ResolvedLinks,
  profile: GraphProfile,
): VisibleGraphResult {
  const visiblePaths = new Set(papers.map((paper) => paper.path));
  const backlinkCounts = new Map<string, number>(
    papers.map((paper) => [paper.path, 0]),
  );
  let edgeCount = 0;

  for (const paper of papers) {
    if (paper.status !== "read" && paper.status !== "interest") {
      continue;
    }
    for (const target of Object.keys(resolvedLinks[paper.path] ?? {})) {
      if (paper.path === target || !visiblePaths.has(target)) {
        continue;
      }
      backlinkCounts.set(target, (backlinkCounts.get(target) ?? 0) + 1);
      edgeCount += 1;
    }
  }

  const positiveRanks = [
    ...new Set(
      papers
        .filter((paper) => paper.status === "reference")
        .map((paper) => backlinkCounts.get(paper.path) ?? 0)
        .filter((count) => count > 0),
    ),
  ].sort((left, right) => left - right);

  const rankByCount = new Map(
    positiveRanks.map((count, index) => [
      count,
      positiveRanks.length <= 1 ? 0 : index / (positiveRanks.length - 1),
    ]),
  );

  const styles = new Map<string, NodeStyle>();
  for (const paper of papers) {
    const backlinkCount = backlinkCounts.get(paper.path) ?? 0;

    if (paper.status === "read" || paper.status === "interest") {
      const fixed = profile[paper.status];
      styles.set(paper.path, {
        backlinkCount,
        rankRatio: 0,
        tier: paper.status,
        size: fixed.size,
        color: fixed.color,
      });
      continue;
    }

    if (backlinkCount === 0) {
      styles.set(paper.path, {
        backlinkCount,
        rankRatio: 0,
        tier: profile.reference.tiers[0].name,
        size: profile.reference.zeroSize,
        color: profile.reference.tiers[0].color,
      });
      continue;
    }

    const rankRatio = rankByCount.get(backlinkCount) ?? 0;
    const tierOffset = roundedTierIndex(
      rankRatio,
      profile.reference.tiers.length - 1,
    );
    const tier = profile.reference.tiers[tierOffset + 1];
    const size = Math.floor(
      profile.reference.minimumSize +
        (profile.reference.maximumSize - profile.reference.minimumSize) *
          rankRatio +
        0.5,
    );

    styles.set(paper.path, {
      backlinkCount,
      rankRatio,
      tier: tier.name,
      size,
      color: tier.color,
    });
  }

  return { styles, edgeCount };
}
