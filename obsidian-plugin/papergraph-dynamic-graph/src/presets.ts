import type {
  DynamicGraphSettings,
  GraphPreset,
  LegacyGraphPresetsData,
  NativeGraphOptions,
  PresetVisualization,
} from "./types";

export const DEFAULT_PROFILE_ID = "visible-backlinks";

export const DEFAULT_VISUALIZATION: PresetVisualization = {
  profileId: DEFAULT_PROFILE_ID,
  applySize: true,
  applyColor: true,
};

export const DEFAULT_SETTINGS: DynamicGraphSettings = {
  schemaVersion: 2,
  enabled: true,
  applySize: true,
  applyColor: true,
  profileId: DEFAULT_PROFILE_ID,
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

function normalizeVisualization(
  value: unknown,
  fallback: PresetVisualization,
): PresetVisualization {
  const raw = isRecord(value) ? value : {};
  return {
    profileId: asString(raw.profileId, fallback.profileId),
    applySize: asBoolean(raw.applySize, fallback.applySize),
    applyColor: asBoolean(raw.applyColor, fallback.applyColor),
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
  const visualization = normalizeVisualization(raw, DEFAULT_VISUALIZATION);
  const presets = Array.isArray(raw.presets)
    ? raw.presets
        .map((preset) => normalizePreset(preset, visualization))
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
    schemaVersion: 2,
    enabled: asBoolean(raw.enabled, DEFAULT_SETTINGS.enabled),
    applySize: visualization.applySize,
    applyColor: visualization.applyColor,
    profileId: visualization.profileId,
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
            visualization: { ...visualization },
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
  };
}
