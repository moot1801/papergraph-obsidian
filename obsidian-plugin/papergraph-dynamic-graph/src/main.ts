import {
  App,
  Menu,
  Modal,
  Notice,
  Plugin,
  PluginSettingTab,
  Setting,
  SuggestModal,
  TAbstractFile,
  TFile,
  WorkspaceLeaf,
} from "obsidian";

import {
  GraphRendererAdapter,
  type PrivateGraphRenderer,
} from "./graph-adapter";
import { LruCache } from "./lru-cache";
import { computeCitationGraph, computeVisibleGraph } from "./metrics";
import {
  cloneGraphOptions,
  DEFAULT_SETTINGS,
  importLegacyGraphPresets,
  normalizeReferenceFilter,
  normalizeSettings,
  visualizationFromSettings,
} from "./presets";
import {
  CITATION_COUNT_PROFILE,
  GRAPH_PROFILES,
  VISIBLE_BACKLINK_PROFILE,
} from "./profiles";
import {
  reduceGraphData,
  type GraphReductionStats,
  type NativeGraphData,
} from "./reference-filter";
import type {
  DynamicGraphSettings,
  GraphPreset,
  NativeGraphOptions,
  NodeStyle,
  PaperStatus,
  ReferenceFilter,
  ReferenceFilterMode,
  ResolvedLinks,
  VisiblePaper,
} from "./types";

const GRAPH_VIEW_TYPES = ["graph", "localgraph"];
const RENDERER_DISCOVERY_INTERVAL_MS = 3000;
const METADATA_DEBOUNCE_MS = 150;

interface PrivateGraphDataEngine {
  getOptions?: () => NativeGraphOptions;
  setOptions?: (options: NativeGraphOptions) => void;
  render?: () => number;
}

interface PrivateGraphView {
  renderer?: PrivateGraphRenderer;
  dataEngine?: PrivateGraphDataEngine;
  getViewType?: () => string;
}

interface PrivatePluginManager {
  enabledPlugins?: Set<string>;
}

interface GraphContext {
  leaf: WorkspaceLeaf;
  view: PrivateGraphView;
}

interface RendererState {
  adapter: GraphRendererAdapter;
  view: PrivateGraphView;
  viewType: string;
  animationFrame: number | null;
  forceRefresh: boolean;
  computationKey: string | null;
  styles: Map<string, NodeStyle> | null;
  appliedKey: string | null;
  appliedGeneration: number;
  reductionStats: GraphReductionStats | null;
}

export default class PaperGraphDynamicGraphPlugin extends Plugin {
  settings: DynamicGraphSettings = DEFAULT_SETTINGS;

  private readonly renderers = new Map<PrivateGraphRenderer, RendererState>();
  private readonly paperMetadata = new Map<string, VisiblePaper | null>();
  private styleCache = new LruCache<string, Map<string, NodeStyle>>(
    DEFAULT_SETTINGS.cacheLimit,
  );
  private metadataRevision = 0;
  private metadataTimer: number | null = null;
  private pendingPaperResolution = false;
  private presetDirty = false;
  private statusBarContainer: HTMLElement | null = null;
  private presetButton: HTMLButtonElement | null = null;
  private filterButton: HTMLButtonElement | null = null;
  private statsButton: HTMLButtonElement | null = null;

  async onload(): Promise<void> {
    const storedSettings = (await this.loadData()) as
      | { schemaVersion?: unknown }
      | null;
    this.settings = normalizeSettings(storedSettings);
    if (storedSettings?.schemaVersion !== 3) {
      await this.saveData(this.settings);
    }
    this.styleCache.resize(this.settings.cacheLimit);
    await this.importLegacyPresetsOnce();

    this.addSettingTab(new DynamicGraphSettingTab(this.app, this));
    this.addCommand({
      id: "apply-graph-preset",
      name: "Switch graph preset",
      callback: () => this.openPresetPicker(),
    });
    this.addCommand({
      id: "save-current-graph-preset",
      name: "Save current Graph View as preset",
      callback: () => new PresetNameModal(this.app, this).open(),
    });
    this.addCommand({
      id: "update-active-graph-preset",
      name: "Update active graph preset",
      callback: () => void this.updateActivePreset(),
    });
    this.addCommand({
      id: "delete-active-graph-preset",
      name: "Delete active graph preset",
      callback: () => this.confirmDeleteActivePreset(),
    });
    this.addCommand({
      id: "refresh-visible-papergraph",
      name: "Refresh current graph metrics",
      callback: () => this.refreshAll(true),
    });

    this.addRibbonIcon("network", "PaperGraph presets", () =>
      this.openPresetPicker(),
    );
    this.createStatusBarButton();

    this.app.workspace.onLayoutReady(() => {
      this.discoverRenderers();
      this.warnAboutConflictingPlugins();
      if (
        this.settings.restorePresetOnStartup &&
        this.settings.activePresetId !== null
      ) {
        void this.applyPreset(this.settings.activePresetId, false);
      } else {
        this.refreshAll(true);
      }
    });
    this.registerEvent(
      this.app.workspace.on("layout-change", () => {
        this.discoverRenderers();
      }),
    );
    this.registerEvent(
      this.app.metadataCache.on("changed", (file) => {
        this.handleMetadataChanged(file);
      }),
    );
    this.registerEvent(
      this.app.metadataCache.on("resolved", () => {
        if (this.pendingPaperResolution) {
          this.pendingPaperResolution = false;
          this.invalidateGraphMetrics();
        }
      }),
    );
    this.registerEvent(
      this.app.vault.on("rename", (file, oldPath) => {
        this.handleRename(file, oldPath);
      }),
    );
    this.registerEvent(
      this.app.vault.on("delete", (file) => {
        this.handleDelete(file);
      }),
    );
    this.registerInterval(
      window.setInterval(
        () => this.discoverRenderers(),
        RENDERER_DISCOVERY_INTERVAL_MS,
      ),
    );
    this.register(() => this.restoreAll());
  }

  onunload(): void {
    this.restoreAll();
  }

  async updateSettings(settings: DynamicGraphSettings): Promise<void> {
    const previousEnabled = this.settings.enabled;
    const visualizationChanged =
      this.settings.profileId !== settings.profileId ||
      this.settings.applySize !== settings.applySize ||
      this.settings.applyColor !== settings.applyColor;
    this.settings = normalizeSettings(settings);
    if (visualizationChanged) {
      this.presetDirty = this.settings.activePresetId !== null;
    }
    this.styleCache.resize(this.settings.cacheLimit);
    if (visualizationChanged) {
      this.styleCache.clear();
    }
    await this.saveData(this.settings);
    this.updateStatusBar();

    if (this.settings.enabled) {
      this.rebuildGlobalGraphs();
      this.refreshAll(true);
    } else if (previousEnabled) {
      this.restoreStyles();
      this.rebuildGlobalGraphs();
    }
    this.updateStatusBar();
  }

  openPresetPicker(): void {
    if (this.settings.presets.length === 0) {
      new Notice("No saved PaperGraph presets.");
      return;
    }
    new PresetPickerModal(this.app, this).open();
  }

  async saveCurrentPreset(name: string): Promise<void> {
    const options = this.captureCurrentGraphOptions();
    if (!options) {
      return;
    }
    const now = new Date().toISOString();
    const preset: GraphPreset = {
      id: crypto.randomUUID(),
      name: name.trim(),
      options,
      visualization: visualizationFromSettings(this.settings),
      createdAt: now,
      updatedAt: now,
    };
    this.settings.presets.push(preset);
    this.settings.activePresetId = preset.id;
    this.presetDirty = false;
    await this.saveData(this.settings);
    this.updateStatusBar();
    new Notice(`Graph preset saved: ${preset.name}`);
  }

  async updateActivePreset(): Promise<void> {
    const preset = this.activePreset();
    if (!preset) {
      new Notice("No active PaperGraph preset to update.");
      return;
    }
    const options = this.captureCurrentGraphOptions();
    if (!options) {
      return;
    }
    preset.options = options;
    preset.visualization = visualizationFromSettings(this.settings);
    preset.updatedAt = new Date().toISOString();
    this.presetDirty = false;
    this.invalidatePresetCache(preset.id);
    await this.saveData(this.settings);
    this.updateStatusBar();
    new Notice(`Graph preset updated: ${preset.name}`);
  }

  confirmDeleteActivePreset(): void {
    const preset = this.activePreset();
    if (!preset) {
      new Notice("No active PaperGraph preset to delete.");
      return;
    }
    new DeletePresetModal(this.app, preset.name, () => {
      void this.deletePreset(preset.id);
    }).open();
  }

  async applyPreset(id: string, notify = true): Promise<void> {
    const preset = this.settings.presets.find((candidate) => candidate.id === id);
    if (!preset) {
      new Notice("PaperGraph preset not found.");
      return;
    }
    const context = this.findGraphContext();
    if (!context?.view.dataEngine?.setOptions) {
      new Notice("Open Global Graph View first.");
      return;
    }

    this.settings.activePresetId = preset.id;
    this.settings.profileId = preset.visualization.profileId;
    this.settings.applySize = preset.visualization.applySize;
    this.settings.applyColor = preset.visualization.applyColor;
    this.settings.referenceFilter = {
      ...preset.visualization.referenceFilter,
    };
    this.presetDirty = false;
    this.updateStatusBar();

    context.view.dataEngine.setOptions(cloneGraphOptions(preset.options));
    const renderer = context.view.renderer;
    if (renderer) {
      const state = this.renderers.get(renderer);
      if (state) {
        this.scheduleRenderer(state, false);
      }
    }
    if (notify) {
      new Notice(`Graph preset applied: ${preset.name}`);
    }
    await this.saveData(this.settings);
  }

  refreshAll(force: boolean): void {
    if (!this.settings.enabled) {
      return;
    }
    for (const state of this.renderers.values()) {
      this.scheduleRenderer(state, force);
    }
  }

  private async importLegacyPresetsOnce(): Promise<void> {
    if (this.settings.legacyPresetsImported) {
      return;
    }
    this.settings.legacyPresetsImported = true;
    if (this.settings.presets.length > 0) {
      await this.saveData(this.settings);
      return;
    }

    const path = `${this.app.vault.configDir}/plugins/graph-presets/data.json`;
    try {
      if (!(await this.app.vault.adapter.exists(path))) {
        await this.saveData(this.settings);
        return;
      }
      const raw = JSON.parse(await this.app.vault.adapter.read(path)) as unknown;
      const imported = importLegacyGraphPresets(
        raw,
        visualizationFromSettings(this.settings),
      );
      this.settings.presets = imported.presets;
      this.settings.activePresetId = imported.activePresetId;
      this.settings.restorePresetOnStartup =
        imported.restorePresetOnStartup;
      await this.saveData(this.settings);
      if (imported.presets.length > 0) {
        new Notice(
          `Imported ${imported.presets.length} Graph Presets preset(s). Node positions were excluded.`,
          10000,
        );
      }
    } catch (error) {
      console.warn("PaperGraph: failed to import Graph Presets", error);
      await this.saveData(this.settings);
    }
  }

  private discoverRenderers(): void {
    const activeRenderers = new Set<PrivateGraphRenderer>();

    for (const type of GRAPH_VIEW_TYPES) {
      for (const leaf of this.app.workspace.getLeavesOfType(type)) {
        const view = (leaf as WorkspaceLeaf & { view: PrivateGraphView }).view;
        const renderer = view.renderer;
        if (!renderer) {
          continue;
        }
        activeRenderers.add(renderer);
        if (this.renderers.has(renderer)) {
          continue;
        }

        let state: RendererState;
        const adapter = new GraphRendererAdapter(
          renderer,
          () => {
            this.scheduleRenderer(state, false);
          },
          type === "graph"
            ? (args) => this.reduceRendererData(state, args)
            : undefined,
        );
        state = {
          adapter,
          view,
          viewType: type,
          animationFrame: null,
          forceRefresh: true,
          computationKey: null,
          styles: null,
          appliedKey: null,
          appliedGeneration: -1,
          reductionStats: null,
        };
        adapter.hook();
        this.renderers.set(renderer, state);
        this.scheduleRenderer(state, true);
      }
    }

    for (const [renderer, state] of this.renderers) {
      if (activeRenderers.has(renderer)) {
        continue;
      }
      this.cancelRendererFrame(state);
      state.adapter.restoreAll();
      this.renderers.delete(renderer);
    }
  }

  private scheduleRenderer(state: RendererState, force: boolean): void {
    if (!this.settings.enabled) {
      return;
    }
    state.forceRefresh = state.forceRefresh || force;
    if (state.animationFrame !== null) {
      return;
    }
    state.animationFrame = window.requestAnimationFrame(() => {
      const requestedForce = state.forceRefresh;
      state.animationFrame = null;
      state.forceRefresh = false;
      this.refreshRenderer(state, requestedForce);
    });
  }

  private refreshRenderer(state: RendererState, force: boolean): void {
    const nodes = state.adapter.nodes();
    state.adapter.reconcile(nodes);
    const nodeByPath = new Map(
      nodes
        .filter((node) => typeof node.id === "string")
        .map((node) => [node.id as string, node]),
    );
    const papers = this.visiblePapers(nodeByPath.keys());
    const visibleSignature = papers
      .map(
        (paper) =>
          `${paper.path}:${paper.status}:${paper.citationCount ?? "unknown"}`,
      )
      .sort()
      .join("|");
    const configuredProfile =
      GRAPH_PROFILES.get(this.settings.profileId) ?? VISIBLE_BACKLINK_PROFILE;
    const profile =
      this.settings.referenceFilter.mode === "global"
        ? CITATION_COUNT_PROFILE
        : configuredProfile.metric === "visible-backlinks"
          ? configuredProfile
          : VISIBLE_BACKLINK_PROFILE;
    const visualizationKey = [
      profile.id,
      this.settings.applySize ? "size" : "no-size",
      this.settings.applyColor ? "color" : "no-color",
    ].join(":");
    const computationKey = [
      this.metadataRevision,
      visualizationKey,
      visibleSignature,
    ].join("\u0000");
    const presetNamespace = this.settings.activePresetId ?? "ad-hoc";
    const cacheKey = `${presetNamespace}\u0000${computationKey}`;

    let styles: Map<string, NodeStyle> | undefined = state.styles ?? undefined;
    if (force || state.computationKey !== computationKey || styles === null) {
      styles = force ? undefined : this.styleCache.get(cacheKey);
      if (!styles) {
        styles =
          profile.metric === "citation-count"
            ? computeCitationGraph(papers, profile).styles
            : computeVisibleGraph(
                papers,
                this.app.metadataCache.resolvedLinks as ResolvedLinks,
                profile,
              ).styles;
        this.styleCache.set(cacheKey, styles);
      }
      state.computationKey = computationKey;
      state.styles = styles;
    }
    if (!styles) {
      return;
    }

    if (
      !force &&
      state.appliedKey === computationKey &&
      state.appliedGeneration === state.adapter.generation
    ) {
      return;
    }

    let changed = false;
    const styledNodes = new Set<string>();
    for (const [path, style] of styles) {
      const node = nodeByPath.get(path);
      if (!node) {
        continue;
      }
      changed =
        state.adapter.apply(
          node,
          style.size,
          style.color,
          this.settings.applySize,
          this.settings.applyColor,
        ) || changed;
      styledNodes.add(path);
    }

    for (const [path, node] of nodeByPath) {
      if (!styledNodes.has(path)) {
        changed = state.adapter.restoreNode(node) || changed;
      }
    }
    if (changed) {
      state.adapter.changed();
    }
    state.appliedKey = computationKey;
    state.appliedGeneration = state.adapter.generation;
  }

  private reduceRendererData(
    state: RendererState,
    args: unknown[],
  ): unknown[] {
    if (!this.settings.enabled || state.viewType !== "graph") {
      state.reductionStats = null;
      return args;
    }
    const data = args[0];
    if (!this.isNativeGraphData(data)) {
      return args;
    }
    const paperMap = new Map<string, VisiblePaper>();
    for (const path of Object.keys(data.nodes ?? {})) {
      const paper = this.paperForPath(path);
      if (paper) {
        paperMap.set(path, paper);
      }
    }
    const result = reduceGraphData(
      data,
      paperMap,
      this.settings.referenceFilter,
    );
    state.reductionStats = result.stats;
    queueMicrotask(() => this.updateStatusBar());
    return [result.data, ...args.slice(1)];
  }

  private isNativeGraphData(value: unknown): value is NativeGraphData {
    if (typeof value !== "object" || value === null || Array.isArray(value)) {
      return false;
    }
    const nodes = (value as NativeGraphData).nodes;
    return (
      nodes === undefined ||
      (typeof nodes === "object" && nodes !== null && !Array.isArray(nodes))
    );
  }

  private visiblePapers(paths: Iterable<string>): VisiblePaper[] {
    const papers: VisiblePaper[] = [];
    for (const path of paths) {
      const paper = this.paperForPath(path);
      if (paper !== null) {
        papers.push(paper);
      }
    }
    return papers;
  }

  private paperForPath(path: string): VisiblePaper | null {
    if (this.paperMetadata.has(path)) {
      return this.paperMetadata.get(path) ?? null;
    }
    const file = this.app.vault.getAbstractFileByPath(path);
    if (!(file instanceof TFile)) {
      this.paperMetadata.set(path, null);
      return null;
    }
    const frontmatter = this.app.metadataCache.getFileCache(file)?.frontmatter;
    const status =
      frontmatter?.type === "paper" && this.isPaperStatus(frontmatter.status)
        ? frontmatter.status
        : null;
    if (status === null) {
      this.paperMetadata.set(path, null);
      return null;
    }
    const rawCitationCount = frontmatter?.citation_count;
    const citationCount =
      typeof rawCitationCount === "number" &&
      Number.isFinite(rawCitationCount) &&
      rawCitationCount >= 0
        ? Math.floor(rawCitationCount)
        : null;
    const paper = { path, status, citationCount };
    this.paperMetadata.set(path, paper);
    return paper;
  }

  private isPaperStatus(value: unknown): value is PaperStatus {
    return value === "read" || value === "interest" || value === "reference";
  }

  private handleMetadataChanged(file: TFile): void {
    const previous = this.paperMetadata.get(file.path);
    this.paperMetadata.delete(file.path);
    const current = this.paperForPath(file.path);
    if ((previous !== undefined && previous !== null) || current !== null) {
      this.pendingPaperResolution = true;
      this.invalidateGraphMetrics();
    }
  }

  private handleRename(file: TAbstractFile, oldPath: string): void {
    const previous = this.paperMetadata.get(oldPath);
    this.paperMetadata.delete(oldPath);
    this.paperMetadata.delete(file.path);
    if (
      (previous !== undefined && previous !== null) ||
      this.paperForPath(file.path) !== null
    ) {
      this.pendingPaperResolution = true;
      this.invalidateGraphMetrics();
    }
  }

  private handleDelete(file: TAbstractFile): void {
    const previous = this.paperMetadata.get(file.path);
    this.paperMetadata.delete(file.path);
    if (previous !== undefined && previous !== null) {
      this.pendingPaperResolution = true;
      this.invalidateGraphMetrics();
    }
  }

  private invalidateGraphMetrics(): void {
    this.metadataRevision += 1;
    this.styleCache.clear();
    if (this.metadataTimer !== null) {
      window.clearTimeout(this.metadataTimer);
    }
    this.metadataTimer = window.setTimeout(() => {
      this.metadataTimer = null;
      this.rebuildGlobalGraphs();
      this.refreshAll(false);
    }, METADATA_DEBOUNCE_MS);
  }

  private rebuildGlobalGraphs(): void {
    for (const state of this.renderers.values()) {
      if (state.viewType === "graph") {
        state.view.dataEngine?.render?.();
      }
    }
  }

  private captureCurrentGraphOptions(): NativeGraphOptions | null {
    const context = this.findGraphContext();
    const options = context?.view.dataEngine?.getOptions?.();
    if (!options) {
      new Notice("Open Global Graph View first.");
      return null;
    }
    return cloneGraphOptions(options);
  }

  private findGraphContext(): GraphContext | null {
    const active = this.app.workspace.activeLeaf;
    if (active) {
      const view = active.view as PrivateGraphView;
      if (view.getViewType?.() === "graph") {
        return { leaf: active, view };
      }
    }
    const leaf = this.app.workspace.getLeavesOfType("graph")[0];
    if (!leaf) {
      return null;
    }
    return { leaf, view: leaf.view as PrivateGraphView };
  }

  private activePreset(): GraphPreset | null {
    return (
      this.settings.presets.find(
        (preset) => preset.id === this.settings.activePresetId,
      ) ?? null
    );
  }

  private async deletePreset(id: string): Promise<void> {
    const preset = this.settings.presets.find((candidate) => candidate.id === id);
    if (!preset) {
      return;
    }
    this.settings.presets = this.settings.presets.filter(
      (candidate) => candidate.id !== id,
    );
    if (this.settings.activePresetId === id) {
      this.settings.activePresetId = null;
      this.presetDirty = false;
    }
    this.invalidatePresetCache(id);
    await this.saveData(this.settings);
    this.updateStatusBar();
    new Notice(`Graph preset deleted: ${preset.name}`);
  }

  private invalidatePresetCache(_id: string): void {
    // The cache is intentionally small, so a full derived-cache reset is cheaper.
    this.styleCache.clear();
    for (const state of this.renderers.values()) {
      state.computationKey = null;
      state.styles = null;
      state.appliedKey = null;
    }
  }

  private createStatusBarButton(): void {
    this.statusBarContainer = this.addStatusBarItem();
    this.statusBarContainer.addClass("papergraph-toolbar");
    this.statusBarContainer.empty();
    this.presetButton = this.statusBarContainer.createEl("button", {
      cls: "papergraph-toolbar-button",
      attr: { type: "button" },
    });
    this.filterButton = this.statusBarContainer.createEl("button", {
      cls: "papergraph-toolbar-button",
      attr: { type: "button" },
    });
    this.statsButton = this.statusBarContainer.createEl("button", {
      cls: "papergraph-toolbar-button",
      attr: { type: "button" },
    });
    this.presetButton.onClickEvent((event) => this.showPresetMenu(event));
    this.filterButton.onClickEvent((event) =>
      this.showReferenceFilterMenu(event),
    );
    this.statsButton.onClickEvent(() => this.openStats());
    this.updateStatusBar();
  }

  private updateStatusBar(): void {
    if (!this.presetButton || !this.filterButton || !this.statsButton) {
      return;
    }
    const name = this.activePreset()?.name ?? "No preset";
    this.presetButton.setText(`📚 ${name}${this.presetDirty ? " *" : ""} ▾`);
    this.presetButton.setAttr("aria-label", "Switch or manage graph presets");

    this.filterButton.setText(
      `🔎 ${this.referenceFilterLabel(this.settings.referenceFilter)} ▾`,
    );
    this.filterButton.setAttr("aria-label", "Change reference filter");

    const stats = this.currentReductionStats();
    this.statsButton.setText(
      stats
        ? `📊 ${stats.visibleNodes.toLocaleString()} / ${stats.totalNodes.toLocaleString()} · ${stats.hiddenReferences.toLocaleString()} hidden`
        : "📊 Open Global Graph",
    );
    this.statsButton.setAttr("aria-label", "Show current graph statistics");
  }

  private showPresetMenu(event: MouseEvent): void {
    const menu = new Menu();
    if (this.settings.presets.length === 0) {
      menu.addItem((item) =>
        item.setTitle("No saved presets").setDisabled(true),
      );
    } else {
      for (const preset of this.settings.presets) {
        menu.addItem((item) =>
          item
            .setTitle(preset.name)
            .setChecked(preset.id === this.settings.activePresetId)
            .onClick(() => void this.applyPreset(preset.id)),
        );
      }
    }

    menu.addSeparator();
    menu.addItem((item) =>
      item
        .setTitle("Save current as new…")
        .setIcon("plus")
        .onClick(() => new PresetNameModal(this.app, this, "save").open()),
    );
    const active = this.activePreset();
    menu.addItem((item) =>
      item
        .setTitle("Update active preset")
        .setIcon("save")
        .setDisabled(active === null)
        .onClick(() => void this.updateActivePreset()),
    );
    menu.addItem((item) =>
      item
        .setTitle("Restore active preset")
        .setIcon("rotate-ccw")
        .setDisabled(active === null)
        .onClick(() => {
          if (active) {
            void this.applyPreset(active.id);
          }
        }),
    );
    menu.addItem((item) =>
      item
        .setTitle("Rename active…")
        .setIcon("pencil")
        .setDisabled(active === null)
        .onClick(() => new PresetNameModal(this.app, this, "rename").open()),
    );
    menu.addItem((item) =>
      item
        .setTitle("Duplicate active…")
        .setIcon("copy")
        .setDisabled(active === null)
        .onClick(() =>
          new PresetNameModal(this.app, this, "duplicate").open(),
        ),
    );
    menu.addItem((item) =>
      item
        .setTitle("Delete active…")
        .setIcon("trash")
        .setDisabled(active === null)
        .onClick(() => this.confirmDeleteActivePreset()),
    );
    menu.showAtMouseEvent(event);
  }

  private showReferenceFilterMenu(event: MouseEvent): void {
    const menu = new Menu();
    const choices: Array<{
      mode: ReferenceFilterMode;
      title: string;
    }> = [
      { mode: "all", title: "All references" },
      { mode: "library", title: "Shared in library" },
      { mode: "global", title: "Global citations" },
    ];
    for (const choice of choices) {
      menu.addItem((item) =>
        item
          .setTitle(choice.title)
          .setChecked(this.settings.referenceFilter.mode === choice.mode)
          .onClick(() => {
            void this.updateReferenceFilter({
              ...this.settings.referenceFilter,
              mode: choice.mode,
            });
          }),
      );
    }
    menu.addSeparator();
    menu.addItem((item) =>
      item
        .setTitle("Details…")
        .setIcon("sliders-horizontal")
        .onClick(() => new ReferenceFilterModal(this.app, this).open()),
    );
    menu.showAtMouseEvent(event);
  }

  private referenceFilterLabel(filter: ReferenceFilter): string {
    if (filter.mode === "library") {
      return `Shared · ${filter.libraryMinimum}+`;
    }
    if (filter.mode === "global") {
      return `Global cites · ${filter.globalMinimum}+`;
    }
    return "All references";
  }

  async updateReferenceFilter(filter: ReferenceFilter): Promise<void> {
    this.settings.referenceFilter = normalizeReferenceFilter(
      filter,
      this.settings.referenceFilter,
    );
    this.presetDirty = this.settings.activePresetId !== null;
    this.invalidatePresetCache(this.settings.activePresetId ?? "ad-hoc");
    await this.saveData(this.settings);
    this.updateStatusBar();
    this.rebuildGlobalGraphs();
    this.refreshAll(true);
  }

  async renameActivePreset(name: string): Promise<void> {
    const preset = this.activePreset();
    if (!preset) {
      new Notice("No active PaperGraph preset to rename.");
      return;
    }
    preset.name = name.trim();
    preset.updatedAt = new Date().toISOString();
    await this.saveData(this.settings);
    this.updateStatusBar();
    new Notice(`Graph preset renamed: ${preset.name}`);
  }

  async duplicateActivePreset(name: string): Promise<void> {
    const preset = this.activePreset();
    if (!preset) {
      new Notice("No active PaperGraph preset to duplicate.");
      return;
    }
    const now = new Date().toISOString();
    const duplicate: GraphPreset = {
      id: crypto.randomUUID(),
      name: name.trim(),
      options: cloneGraphOptions(preset.options),
      visualization: {
        ...preset.visualization,
        referenceFilter: { ...preset.visualization.referenceFilter },
      },
      createdAt: now,
      updatedAt: now,
    };
    this.settings.presets.push(duplicate);
    await this.saveData(this.settings);
    await this.applyPreset(duplicate.id, false);
    new Notice(`Graph preset duplicated: ${duplicate.name}`);
  }

  private currentReductionStats(): GraphReductionStats | null {
    const renderer = this.findGraphContext()?.view.renderer;
    if (renderer) {
      return this.renderers.get(renderer)?.reductionStats ?? null;
    }
    for (const state of this.renderers.values()) {
      if (state.viewType === "graph" && state.reductionStats) {
        return state.reductionStats;
      }
    }
    return null;
  }

  private openStats(): void {
    const stats = this.currentReductionStats();
    if (!stats) {
      new Notice("Open Global Graph View to calculate statistics.");
      return;
    }
    new GraphStatsModal(
      this.app,
      stats,
      this.settings.referenceFilter,
    ).open();
  }

  private warnAboutConflictingPlugins(): void {
    const manager = (this.app as App & { plugins?: PrivatePluginManager })
      .plugins;
    if (
      this.settings.applySize &&
      manager?.enabledPlugins?.has("custom-node-size")
    ) {
      new Notice(
        "PaperGraph Dynamic Graph: disable Custom Node Size to apply PaperGraph node sizes.",
        10000,
      );
    }
    if (manager?.enabledPlugins?.has("graph-presets")) {
      new Notice(
        "PaperGraph imported Graph Presets settings. Disable Graph Presets to avoid duplicate preset handling.",
        10000,
      );
    }
  }

  private restoreStyles(): void {
    for (const state of this.renderers.values()) {
      this.cancelRendererFrame(state);
      let changed = false;
      for (const node of state.adapter.nodes()) {
        changed = state.adapter.restoreNode(node) || changed;
      }
      if (changed) {
        state.adapter.changed();
      }
      state.appliedKey = null;
      state.appliedGeneration = -1;
    }
  }

  private cancelRendererFrame(state: RendererState): void {
    if (state.animationFrame !== null) {
      window.cancelAnimationFrame(state.animationFrame);
      state.animationFrame = null;
    }
  }

  private restoreAll(): void {
    if (this.metadataTimer !== null) {
      window.clearTimeout(this.metadataTimer);
      this.metadataTimer = null;
    }
    const states = [...this.renderers.values()];
    for (const state of states) {
      this.cancelRendererFrame(state);
      state.adapter.restoreAll();
    }
    for (const state of states) {
      if (state.viewType === "graph") {
        state.view.dataEngine?.render?.();
      }
    }
    this.renderers.clear();
    this.styleCache.clear();
  }
}

class PresetPickerModal extends SuggestModal<GraphPreset> {
  constructor(
    app: App,
    private readonly plugin: PaperGraphDynamicGraphPlugin,
  ) {
    super(app);
    this.setPlaceholder("Switch PaperGraph preset");
  }

  getSuggestions(query: string): GraphPreset[] {
    const normalized = query.trim().toLocaleLowerCase();
    return this.plugin.settings.presets.filter((preset) =>
      preset.name.toLocaleLowerCase().includes(normalized),
    );
  }

  renderSuggestion(preset: GraphPreset, element: HTMLElement): void {
    element.setText(preset.name);
  }

  onChooseSuggestion(preset: GraphPreset): void {
    void this.plugin.applyPreset(preset.id);
  }
}

type PresetNameAction = "save" | "rename" | "duplicate";

class PresetNameModal extends Modal {
  private name = "";

  constructor(
    app: App,
    private readonly plugin: PaperGraphDynamicGraphPlugin,
    private readonly action: PresetNameAction = "save",
  ) {
    super(app);
  }

  onOpen(): void {
    const active = this.plugin.settings.presets.find(
      (preset) => preset.id === this.plugin.settings.activePresetId,
    );
    this.name =
      this.action === "rename"
        ? (active?.name ?? "")
        : this.action === "duplicate"
          ? `${active?.name ?? "Preset"} copy`
          : "";
    this.setTitle(
      this.action === "save"
        ? "Save Graph View as preset"
        : this.action === "rename"
          ? "Rename active preset"
          : "Duplicate active preset",
    );
    new Setting(this.contentEl)
      .setName("Preset name")
      .addText((text) =>
        text
          .setPlaceholder("e.g. Gaussian Splatting")
          .setValue(this.name)
          .onChange((value) => {
            this.name = value;
          }),
      );
    new Setting(this.contentEl).addButton((button) =>
      button
        .setCta()
        .setButtonText(
          this.action === "save"
            ? "Save"
            : this.action === "rename"
              ? "Rename"
              : "Duplicate",
        )
        .onClick(() => {
          const name = this.name.trim();
          if (!name) {
            new Notice("Enter a preset name.");
            return;
          }
          this.close();
          if (this.action === "rename") {
            void this.plugin.renameActivePreset(name);
          } else if (this.action === "duplicate") {
            void this.plugin.duplicateActivePreset(name);
          } else {
            void this.plugin.saveCurrentPreset(name);
          }
        }),
    );
  }

  onClose(): void {
    this.contentEl.empty();
  }
}

class DeletePresetModal extends Modal {
  constructor(
    app: App,
    private readonly presetName: string,
    private readonly onConfirm: () => void,
  ) {
    super(app);
  }

  onOpen(): void {
    this.setTitle("Delete graph preset");
    this.contentEl.createEl("p", {
      text: `Delete the "${this.presetName}" preset?`,
    });
    new Setting(this.contentEl)
      .addButton((button) =>
        button.setButtonText("Cancel").onClick(() => this.close()),
      )
      .addButton((button) =>
        button
          .setWarning()
          .setButtonText("Delete")
          .onClick(() => {
            this.close();
            this.onConfirm();
          }),
      );
  }

  onClose(): void {
    this.contentEl.empty();
  }
}

class ReferenceFilterModal extends Modal {
  private filter: ReferenceFilter;
  private readonly radioName = `papergraph-reference-${crypto.randomUUID()}`;

  constructor(
    app: App,
    private readonly plugin: PaperGraphDynamicGraphPlugin,
  ) {
    super(app);
    this.filter = { ...plugin.settings.referenceFilter };
  }

  onOpen(): void {
    this.render();
  }

  private render(): void {
    this.contentEl.empty();
    this.setTitle("Reference filter details");
    this.contentEl.createEl("p", {
      text: "Read and interest papers are always shown. The filter only removes reference papers.",
    });

    const modes: Array<{
      mode: ReferenceFilterMode;
      label: string;
      description: string;
    }> = [
      {
        mode: "all",
        label: "All references",
        description: "Show every reference in the current native Graph filter.",
      },
      {
        mode: "library",
        label: "Shared in library",
        description:
          "Count citations from currently filtered read and interest papers.",
      },
      {
        mode: "global",
        label: "Global citations",
        description: "Use the paper's citation_count frontmatter value.",
      },
    ];
    const modeGroup = this.contentEl.createDiv("papergraph-radio-group");
    for (const choice of modes) {
      const label = modeGroup.createEl("label");
      const input = label.createEl("input", {
        attr: {
          type: "radio",
          name: this.radioName,
          value: choice.mode,
        },
      });
      input.checked = this.filter.mode === choice.mode;
      input.addEventListener("change", () => {
        this.filter.mode = choice.mode;
        this.render();
      });
      const text = label.createSpan();
      text.createEl("strong", { text: choice.label });
      text.createEl("small", { text: choice.description });
    }

    if (this.filter.mode === "library") {
      new Setting(this.contentEl)
        .setName("Minimum library papers")
        .setDesc("Keep references cited by at least this many read or interest papers.")
        .addText((text) => {
          text.inputEl.type = "number";
          text.inputEl.min = "0";
          text
            .setValue(String(this.filter.libraryMinimum))
            .onChange((value) => {
              const parsed = Number(value);
              if (Number.isFinite(parsed)) {
                this.filter.libraryMinimum = parsed;
              }
            });
        });
    } else if (this.filter.mode === "global") {
      new Setting(this.contentEl)
        .setName("Minimum global citations")
        .setDesc("Keep papers with at least this citation_count value.")
        .addText((text) => {
          text.inputEl.type = "number";
          text.inputEl.min = "0";
          text
            .setValue(String(this.filter.globalMinimum))
            .onChange((value) => {
              const parsed = Number(value);
              if (Number.isFinite(parsed)) {
                this.filter.globalMinimum = parsed;
              }
            });
        });
      new Setting(this.contentEl)
        .setName("Keep unknown citation counts")
        .setDesc("Keep references whose citation_count is null or missing.")
        .addToggle((toggle) =>
          toggle
            .setValue(this.filter.keepUnknownGlobalCitations)
            .onChange((value) => {
              this.filter.keepUnknownGlobalCitations = value;
            }),
        );
    }

    new Setting(this.contentEl)
      .addButton((button) =>
        button.setButtonText("Cancel").onClick(() => this.close()),
      )
      .addButton((button) =>
        button
          .setCta()
          .setButtonText("Save")
          .onClick(() => {
            this.close();
            void this.plugin.updateReferenceFilter(this.filter);
          }),
      );
  }

  onClose(): void {
    this.contentEl.empty();
  }
}

class GraphStatsModal extends Modal {
  constructor(
    app: App,
    private readonly stats: GraphReductionStats,
    private readonly filter: ReferenceFilter,
  ) {
    super(app);
  }

  onOpen(): void {
    this.setTitle("Current Graph statistics");
    const rows: Array<[string, string]> = [
      ["Reference mode", this.filter.mode],
      ["Visible nodes", this.stats.visibleNodes.toLocaleString()],
      ["Native filtered nodes", this.stats.totalNodes.toLocaleString()],
      ["Hidden references", this.stats.hiddenReferences.toLocaleString()],
      ["Visible edges", this.stats.visibleEdges.toLocaleString()],
      ["Read papers", this.stats.readPapers.toLocaleString()],
      ["Interest papers", this.stats.interestPapers.toLocaleString()],
      ["Reference papers", this.stats.referencePapers.toLocaleString()],
      [
        "Unknown global citations",
        this.stats.unknownGlobalCitationReferences.toLocaleString(),
      ],
    ];
    const table = this.contentEl.createEl("table", {
      cls: "papergraph-stats-table",
    });
    const body = table.createEl("tbody");
    for (const [label, value] of rows) {
      const row = body.createEl("tr");
      row.createEl("th", { text: label });
      row.createEl("td", { text: value });
    }

    this.contentEl.createEl("h3", {
      text: "Shared-in-library distribution",
    });
    const distribution = Object.entries(
      this.stats.libraryCountDistribution,
    ).sort(([left], [right]) => Number(left) - Number(right));
    this.contentEl.createEl("p", {
      text:
        distribution.length === 0
          ? "No reference papers in the current native Graph filter."
          : distribution
              .map(
                ([count, papers]) =>
                  `${count} source${count === "1" ? "" : "s"}: ${papers.toLocaleString()}`,
              )
              .join(" · "),
    });
  }

  onClose(): void {
    this.contentEl.empty();
  }
}

class DynamicGraphSettingTab extends PluginSettingTab {
  constructor(
    app: App,
    private readonly plugin: PaperGraphDynamicGraphPlugin,
  ) {
    super(app, plugin);
  }

  display(): void {
    const { containerEl } = this;
    containerEl.empty();

    new Setting(containerEl)
      .setName("Dynamic visible-graph metrics")
      .setDesc("Calculate PaperGraph size and color from the current Graph result.")
      .addToggle((toggle) =>
        toggle
          .setValue(this.plugin.settings.enabled)
          .onChange((enabled) =>
            this.plugin.updateSettings({
              ...this.plugin.settings,
              enabled,
            }),
          ),
      );

    new Setting(containerEl)
      .setName("Active graph preset")
      .setDesc("Switch native filter, display, force, and PaperGraph settings.")
      .addDropdown((dropdown) => {
        dropdown.addOption("", "No preset");
        for (const preset of this.plugin.settings.presets) {
          dropdown.addOption(preset.id, preset.name);
        }
        dropdown
          .setValue(this.plugin.settings.activePresetId ?? "")
          .onChange((id) => {
            if (id) {
              void this.plugin.applyPreset(id);
            }
          });
      });

    new Setting(containerEl)
      .setName("Restore active preset on startup")
      .addToggle((toggle) =>
        toggle
          .setValue(this.plugin.settings.restorePresetOnStartup)
          .onChange((restorePresetOnStartup) =>
            this.plugin.updateSettings({
              ...this.plugin.settings,
              restorePresetOnStartup,
            }),
          ),
      );

    new Setting(containerEl)
      .setName("Apply node size")
      .setDesc(
        "All/Shared use visible library rank; Global uses citation_count for every paper.",
      )
      .addToggle((toggle) =>
        toggle
          .setValue(this.plugin.settings.applySize)
          .onChange((applySize) =>
            this.plugin.updateSettings({
              ...this.plugin.settings,
              applySize,
            }),
          ),
      );

    new Setting(containerEl)
      .setName("Apply node color")
      .setDesc("PaperGraph colors override native Graph groups for paper nodes.")
      .addToggle((toggle) =>
        toggle
          .setValue(this.plugin.settings.applyColor)
          .onChange((applyColor) =>
            this.plugin.updateSettings({
              ...this.plugin.settings,
              applyColor,
            }),
          ),
      );

    new Setting(containerEl)
      .setName("Preset metric cache")
      .setDesc("Keep only the most recent calculated preset results in memory.")
      .addSlider((slider) =>
        slider
          .setLimits(1, 20, 1)
          .setDynamicTooltip()
          .setValue(this.plugin.settings.cacheLimit)
          .onChange((cacheLimit) =>
            this.plugin.updateSettings({
              ...this.plugin.settings,
              cacheLimit,
            }),
          ),
      );

    new Setting(containerEl)
      .setName("Reference filter")
      .setDesc("Read and interest papers are always kept.")
      .addDropdown((dropdown) =>
        dropdown
          .addOption("all", "All references")
          .addOption("library", "Shared in library")
          .addOption("global", "Global citations")
          .setValue(this.plugin.settings.referenceFilter.mode)
          .onChange((mode) =>
            this.plugin.updateReferenceFilter({
              ...this.plugin.settings.referenceFilter,
              mode: mode as ReferenceFilterMode,
            }),
          ),
      )
      .addButton((button) =>
        button.setButtonText("Details…").onClick(() => {
          new ReferenceFilterModal(this.app, this.plugin).open();
        }),
      );

    new Setting(containerEl)
      .setName("Save current Graph View")
      .setDesc("Save filter, display, force, and PaperGraph settings without positions.")
      .addButton((button) =>
        button.setButtonText("New preset").onClick(() => {
          new PresetNameModal(this.app, this.plugin).open();
        }),
      )
      .addButton((button) =>
        button.setButtonText("Update active").onClick(() => {
          void this.plugin.updateActivePreset();
        }),
      );
  }
}
