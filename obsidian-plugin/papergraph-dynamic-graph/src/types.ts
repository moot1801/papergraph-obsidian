export type PaperStatus = "read" | "interest" | "reference";

export interface VisiblePaper {
  path: string;
  status: PaperStatus;
}

export interface NodeStyle {
  backlinkCount: number;
  rankRatio: number;
  tier: string;
  size: number;
  color: string;
}

export interface GraphProfile {
  id: string;
  metric: "visible-backlinks";
  read: { size: number; color: string };
  interest: { size: number; color: string };
  reference: {
    zeroSize: number;
    minimumSize: number;
    maximumSize: number;
    tiers: ReadonlyArray<{ name: string; color: string }>;
  };
}

export type ResolvedLinks = Record<string, Record<string, number>>;
