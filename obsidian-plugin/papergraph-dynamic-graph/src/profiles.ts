import type { GraphProfile } from "./types";

export const VISIBLE_BACKLINK_PROFILE: GraphProfile = {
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

export const GRAPH_PROFILES = new Map([
  [VISIBLE_BACKLINK_PROFILE.id, VISIBLE_BACKLINK_PROFILE],
]);
