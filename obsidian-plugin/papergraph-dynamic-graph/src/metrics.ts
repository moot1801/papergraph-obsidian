import type {
  CitationCountGraphProfile,
  NodeStyle,
  ResolvedLinks,
  VisiblePaper,
  VisibleBacklinkGraphProfile,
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
  profile: VisibleBacklinkGraphProfile,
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
        metric: profile.metric,
        metricValue: backlinkCount,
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
        metric: profile.metric,
        metricValue: backlinkCount,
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
      metric: profile.metric,
      metricValue: backlinkCount,
      backlinkCount,
      rankRatio,
      tier: tier.name,
      size,
      color: tier.color,
    });
  }

  return { styles, edgeCount };
}

const CITATION_TIER_THRESHOLDS = [0, 0.5, 0.75, 0.9, 0.97, 0.99];

function citationRankRatios(
  papers: ReadonlyArray<VisiblePaper>,
): Map<number, number> {
  const values = papers
    .map((paper) => paper.citationCount)
    .filter((value): value is number => value !== null && value > 0)
    .sort((left, right) => left - right);
  const ratios = new Map<number, number>();
  for (let index = 0; index < values.length; index += 1) {
    const value = values[index];
    if (!ratios.has(value)) {
      ratios.set(value, values.length <= 1 ? 0 : index / (values.length - 1));
    }
  }
  return ratios;
}

function citationTierIndex(rankRatio: number, tierCount: number): number {
  let index = 0;
  for (let current = 0; current < CITATION_TIER_THRESHOLDS.length; current += 1) {
    if (rankRatio >= CITATION_TIER_THRESHOLDS[current]) {
      index = current;
    }
  }
  return clamp(index, 0, tierCount - 1);
}

export function computeCitationGraph(
  papers: ReadonlyArray<VisiblePaper>,
  profile: CitationCountGraphProfile,
): VisibleGraphResult {
  const rankByCount = citationRankRatios(papers);
  const positiveLogs = papers
    .map((paper) => paper.citationCount)
    .filter((value): value is number => value !== null && value > 0)
    .map((value) => Math.log1p(value));
  let minimumLog = Number.POSITIVE_INFINITY;
  let maximumLog = Number.NEGATIVE_INFINITY;
  for (const value of positiveLogs) {
    minimumLog = Math.min(minimumLog, value);
    maximumLog = Math.max(maximumLog, value);
  }
  if (positiveLogs.length === 0) {
    minimumLog = 0;
    maximumLog = 0;
  }
  const styles = new Map<string, NodeStyle>();

  for (const paper of papers) {
    const count = paper.citationCount;
    const statusStyle = profile.statuses[paper.status];

    if (count === null) {
      styles.set(paper.path, {
        metric: profile.metric,
        metricValue: null,
        backlinkCount: 0,
        rankRatio: 0,
        tier: "unknown",
        size: profile.unknownSize,
        color: statusStyle.unknownColor,
      });
      continue;
    }

    if (count === 0) {
      styles.set(paper.path, {
        metric: profile.metric,
        metricValue: count,
        backlinkCount: 0,
        rankRatio: 0,
        tier: statusStyle.tiers[0].name,
        size: profile.zeroSize,
        color: statusStyle.tiers[0].color,
      });
      continue;
    }

    const rankRatio = rankByCount.get(count) ?? 0;
    const positiveTiers = statusStyle.tiers.slice(1);
    const tier = positiveTiers[
      citationTierIndex(rankRatio, positiveTiers.length)
    ];
    const logarithmic = Math.log1p(count);
    const sizeRatio =
      maximumLog === minimumLog
        ? 0
        : (logarithmic - minimumLog) / (maximumLog - minimumLog);
    const size = Math.floor(
      profile.minimumSize +
        (profile.maximumSize - profile.minimumSize) * sizeRatio +
        0.5,
    );

    styles.set(paper.path, {
      metric: profile.metric,
      metricValue: count,
      backlinkCount: 0,
      rankRatio,
      tier: tier.name,
      size,
      color: tier.color,
    });
  }

  return { styles, edgeCount: 0 };
}
