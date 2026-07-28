export type PaperStatus = "read" | "interest" | "reference";
export type GraphMetric = "visible-backlinks" | "citation-count";

export interface VisiblePaper {
  path: string;
  status: PaperStatus;
  citationCount: number | null;
}

export interface NodeStyle {
  metric: GraphMetric;
  metricValue: number | null;
  backlinkCount: number;
  rankRatio: number;
  tier: string;
  size: number;
  color: string;
}

export interface VisibleBacklinkGraphProfile {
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

export interface CitationStatusStyle {
  unknownColor: string;
  tiers: ReadonlyArray<{ name: string; color: string }>;
}

export interface CitationCountGraphProfile {
  id: string;
  metric: "citation-count";
  unknownSize: number;
  zeroSize: number;
  minimumSize: number;
  maximumSize: number;
  statuses: Record<PaperStatus, CitationStatusStyle>;
}

export type GraphProfile =
  | VisibleBacklinkGraphProfile
  | CitationCountGraphProfile;

export type ResolvedLinks = Record<string, Record<string, number>>;

export type NativeGraphOptions = Record<string, unknown>;

export type ReferenceFilterMode = "all" | "library" | "global";

export interface ReferenceFilter {
  mode: ReferenceFilterMode;
  libraryMinimum: number;
  globalMinimum: number;
  keepUnknownGlobalCitations: boolean;
}

export interface PresetVisualization {
  profileId: string;
  applySize: boolean;
  applyColor: boolean;
  referenceFilter: ReferenceFilter;
}

export interface GraphPreset {
  id: string;
  name: string;
  options: NativeGraphOptions;
  visualization: PresetVisualization;
  createdAt: string;
  updatedAt: string;
}

export interface DynamicGraphSettings {
  schemaVersion: 3;
  enabled: boolean;
  applySize: boolean;
  applyColor: boolean;
  profileId: string;
  referenceFilter: ReferenceFilter;
  presets: GraphPreset[];
  activePresetId: string | null;
  restorePresetOnStartup: boolean;
  legacyPresetsImported: boolean;
  cacheLimit: number;
}

export interface LegacyGraphPresetsData {
  presets?: Array<{
    id?: unknown;
    name?: unknown;
    options?: unknown;
    createdAt?: unknown;
    updatedAt?: unknown;
  }>;
  activePresetId?: unknown;
  restoreOnStartup?: unknown;
}
