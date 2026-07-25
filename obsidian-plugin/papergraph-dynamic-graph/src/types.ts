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

export type NativeGraphOptions = Record<string, unknown>;

export interface PresetVisualization {
  profileId: string;
  applySize: boolean;
  applyColor: boolean;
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
  schemaVersion: 2;
  enabled: boolean;
  applySize: boolean;
  applyColor: boolean;
  profileId: string;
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
