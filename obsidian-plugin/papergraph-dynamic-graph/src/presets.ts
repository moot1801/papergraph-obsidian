import type {
  DynamicGraphSettings,
  GraphPreset,
  LegacyGraphPresetsData,
  NativeGraphOptions,
  PresetVisualization,
  ReferenceFilter,
  ReferenceFilterMode,
} from "./types";

export const DEFAULT_PROFILE_ID = "visible-backlinks";

export const DEFAULT_REFERENCE_FILTER: ReferenceFilter = {
  mode: "library",
  libraryMinimum: 2,
  globalMinimum: 10,
  keepUnknownGlobalCitations: true,
};

export const LEGACY_REFERENCE_FILTER: ReferenceFilter = {
  ...DEFAULT_REFERENCE_FILTER,
  mode: "all",
};

export const DEFAULT_VISUALIZATION: PresetVisualization = {
  profileId: DEFAULT_PROFILE_ID,
  applySize: true,
  applyColor: true,
  referenceFilter: { ...DEFAULT_REFERENCE_FILTER },
};

export const DEFAULT_SETTINGS: DynamicGraphSettings = {
  schemaVersion: 3,
  enabled: true,
  applySize: true,
  applyColor: true,
  profileId: DEFAULT_PROFILE_ID,
  referenceFilter: { ...DEFAULT_REFERENCE_FILTER },
  presets: [],
  activePresetId: null,
  restorePresetOnStartup: true,
  legacyPresetsImported: false,
  cacheLimit: 8,
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asBoolean(value: unknown, fallback: boolean): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function asString(value: unknown, fallback: string): string {
  return typeof value === "string" && value.length > 0 ? value : fallback;
}

function asMinimum(value: unknown, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value)
    ? Math.max(0, Math.floor(value))
    : fallback;
}

function isReferenceFilterMode(value: unknown): value is ReferenceFilterMode {
  return value === "all" || value === "library" || value === "global";
}

export function normalizeReferenceFilter(
  value: unknown,
  fallback: ReferenceFilter,
): ReferenceFilter {
  const raw = isRecord(value) ? value : {};
  return {
    mode: isReferenceFilterMode(raw.mode) ? raw.mode : fallback.mode,
    libraryMinimum: asMinimum(
      raw.libraryMinimum,
      fallback.libraryMinimum,
    ),
    globalMinimum: asMinimum(raw.globalMinimum, fallback.globalMinimum),
    keepUnknownGlobalCitations: asBoolean(
      raw.keepUnknownGlobalCitations,
      fallback.keepUnknownGlobalCitations,
    ),
  };
}

function normalizeVisualization(
  value: unknown,
  fallback: PresetVisualization,
): PresetVisualization {
  const raw = isRecord(value) ? value : {};
  return {
    profileId: asString(raw.profileId, fallback.profileId),
    applySize: asBoolean(raw.applySize, fallback.applySize),
    applyColor: asBoolean(raw.applyColor, fallback.applyColor),
    referenceFilter: normalizeReferenceFilter(
      raw.referenceFilter,
      fallback.referenceFilter,
    ),
  };
}

function normalizePreset(
  value: unknown,
  fallbackVisualization: PresetVisualization,
): GraphPreset | null {
  if (!isRecord(value) || !isRecord(value.options)) {
    return null;
  }
  const id = asString(value.id, "");
  const name = asString(value.name, "");
  if (!id || !name) {
    return null;
  }
  const now = new Date().toISOString();
  return {
    id,
    name,
    options: { ...value.options },
    visualization: normalizeVisualization(
      value.visualization,
      fallbackVisualization,
    ),
    createdAt: asString(value.createdAt, now),
    updatedAt: asString(value.updatedAt, now),
  };
}

export function normalizeSettings(value: unknown): DynamicGraphSettings {
  const raw = isRecord(value) ? value : {};
  const isExistingSettings = Object.keys(raw).length > 0;
  const settingsFallback: PresetVisualization = {
    ...DEFAULT_VISUALIZATION,
    referenceFilter: isExistingSettings
      ? { ...LEGACY_REFERENCE_FILTER }
      : { ...DEFAULT_REFERENCE_FILTER },
  };
  const visualization = normalizeVisualization(raw, settingsFallback);
  const legacyPresetFallback: PresetVisualization = {
    ...visualization,
    referenceFilter: { ...LEGACY_REFERENCE_FILTER },
  };
  const presets = Array.isArray(raw.presets)
    ? raw.presets
        .map((preset) => normalizePreset(preset, legacyPresetFallback))
        .filter((preset): preset is GraphPreset => preset !== null)
    : [];
  const activePresetId =
    typeof raw.activePresetId === "string" &&
    presets.some((preset) => preset.id === raw.activePresetId)
      ? raw.activePresetId
      : null;
  const cacheLimit =
    typeof raw.cacheLimit === "number" && Number.isFinite(raw.cacheLimit)
      ? Math.max(1, Math.min(20, Math.floor(raw.cacheLimit)))
      : DEFAULT_SETTINGS.cacheLimit;

  return {
    schemaVersion: 3,
    enabled: asBoolean(raw.enabled, DEFAULT_SETTINGS.enabled),
    applySize: visualization.applySize,
    applyColor: visualization.applyColor,
    profileId: visualization.profileId,
    referenceFilter: visualization.referenceFilter,
    presets,
    activePresetId,
    restorePresetOnStartup: asBoolean(
      raw.restorePresetOnStartup,
      DEFAULT_SETTINGS.restorePresetOnStartup,
    ),
    legacyPresetsImported: asBoolean(raw.legacyPresetsImported, false),
    cacheLimit,
  };
}

export function importLegacyGraphPresets(
  value: unknown,
  visualization: PresetVisualization,
): {
  presets: GraphPreset[];
  activePresetId: string | null;
  restorePresetOnStartup: boolean;
} {
  const raw = isRecord(value) ? (value as LegacyGraphPresetsData) : {};
  const presets = Array.isArray(raw.presets)
    ? raw.presets.flatMap((legacy) => {
        if (
          typeof legacy.id !== "string" ||
          typeof legacy.name !== "string" ||
          !isRecord(legacy.options)
        ) {
          return [];
        }
        const now = new Date().toISOString();
        return [
          {
            id: legacy.id,
            name: legacy.name,
            options: { ...(legacy.options as NativeGraphOptions) },
            visualization: {
              ...visualization,
              referenceFilter: { ...visualization.referenceFilter },
            },
            createdAt:
              typeof legacy.createdAt === "string" ? legacy.createdAt : now,
            updatedAt:
              typeof legacy.updatedAt === "string" ? legacy.updatedAt : now,
          },
        ];
      })
    : [];
  const activePresetId =
    typeof raw.activePresetId === "string" &&
    presets.some((preset) => preset.id === raw.activePresetId)
      ? raw.activePresetId
      : null;

  return {
    presets,
    activePresetId,
    restorePresetOnStartup: asBoolean(raw.restoreOnStartup, true),
  };
}

export function cloneGraphOptions(
  options: NativeGraphOptions,
): NativeGraphOptions {
  return JSON.parse(JSON.stringify(options)) as NativeGraphOptions;
}

export function visualizationFromSettings(
  settings: DynamicGraphSettings,
): PresetVisualization {
  return {
    profileId: settings.profileId,
    applySize: settings.applySize,
    applyColor: settings.applyColor,
    referenceFilter: { ...settings.referenceFilter },
  };
}
