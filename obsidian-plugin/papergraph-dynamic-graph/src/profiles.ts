import type {
  CitationCountGraphProfile,
  GraphProfile,
  VisibleBacklinkGraphProfile,
} from "./types";

export const VISIBLE_BACKLINK_PROFILE: VisibleBacklinkGraphProfile = {
  id: "visible-backlinks",
  metric: "visible-backlinks",
  read: { size: 36, color: "#4CAF50" },
  interest: { size: 36, color: "#2196F3" },
  reference: {
    zeroSize: 6,
    minimumSize: 12,
    maximumSize: 72,
    tiers: [
      { name: "none", color: "#FFF8E1" },
      { name: "base", color: "#FFE0B2" },
      { name: "low", color: "#FFCC80" },
      { name: "medium", color: "#FFB74D" },
      { name: "high", color: "#FB8C00" },
      { name: "very_high", color: "#EF6C00" },
      { name: "hub", color: "#BF360C" },
    ],
  },
};

export const CITATION_COUNT_PROFILE: CitationCountGraphProfile = {
  id: "citation-count",
  metric: "citation-count",
  unknownSize: 8,
  zeroSize: 6,
  minimumSize: 12,
  maximumSize: 72,
  statuses: {
    read: {
      unknownColor: "#C8E6C9",
      tiers: [
        { name: "none", color: "#E8F5E9" },
        { name: "base", color: "#C8E6C9" },
        { name: "low", color: "#A5D6A7" },
        { name: "medium", color: "#81C784" },
        { name: "high", color: "#4CAF50" },
        { name: "very_high", color: "#2E7D32" },
        { name: "hub", color: "#1B5E20" },
      ],
    },
    interest: {
      unknownColor: "#BBDEFB",
      tiers: [
        { name: "none", color: "#E3F2FD" },
        { name: "base", color: "#BBDEFB" },
        { name: "low", color: "#90CAF9" },
        { name: "medium", color: "#64B5F6" },
        { name: "high", color: "#2196F3" },
        { name: "very_high", color: "#1565C0" },
        { name: "hub", color: "#0D47A1" },
      ],
    },
    reference: {
      unknownColor: "#CFD8DC",
      tiers: [
        { name: "none", color: "#FFF8E1" },
        { name: "base", color: "#FFE0B2" },
        { name: "low", color: "#FFCC80" },
        { name: "medium", color: "#FFB74D" },
        { name: "high", color: "#FB8C00" },
        { name: "very_high", color: "#EF6C00" },
        { name: "hub", color: "#BF360C" },
      ],
    },
  },
};

export const GRAPH_PROFILES: ReadonlyMap<string, GraphProfile> = new Map<
  string,
  GraphProfile
>([
  [VISIBLE_BACKLINK_PROFILE.id, VISIBLE_BACKLINK_PROFILE],
  [CITATION_COUNT_PROFILE.id, CITATION_COUNT_PROFILE],
]);
