import {
  App,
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
import { computeVisibleGraph } from "./metrics";
import {
  cloneGraphOptions,
  DEFAULT_SETTINGS,
  importLegacyGraphPresets,
  normalizeSettings,
  visualizationFromSettings,
} from "./presets";
import { GRAPH_PROFILES, VISIBLE_BACKLINK_PROFILE } from "./profiles";
import type {
  DynamicGraphSettings,
  GraphPreset,
  NativeGraphOptions,
  NodeStyle,
  PaperStatus,
  ResolvedLinks,
  VisiblePaper,
} from "./types";

const GRAPH_VIEW_TYPES = ["graph", "localgraph"];
const RENDERER_DISCOVERY_INTERVAL_MS = 3000;
const METADATA_DEBOUNCE_MS = 150;

interface PrivateGraphDataEngine {
  getOptions?: () => NativeGraphOptions;
  setOptions?: (options: NativeGraphOptions) => void;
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
  animationFrame: number | null;
  forceRefresh: boolean;
  computationKey: string | null;
  styles: Map<string, NodeStyle> | null;
  appliedKey: string | null;
  appliedGeneration: number;
}

export default class PaperGraphDynamicGraphPlugin extends Plugin {
  settings: DynamicGraphSettings = DEFAULT_SETTINGS;

  private readonly renderers = new Map<PrivateGraphRenderer, RendererState>();
  private readonly paperStatuses = new Map<string, PaperStatus | null>();
  private styleCache = new LruCache<string, Map<string, NodeStyle>>(
    DEFAULT_SETTINGS.cacheLimit,
  );
  private metadataRevision = 0;
  private metadataTimer: number | null = null;
  private pendingPaperResolution = false;
  private statusBarButton: HTMLElement | null = null;

  async onload(): Promise<void> {
    this.settings = normalizeSettings(await this.loadData());
    this.styleCache.resize(this.settings.cacheLimit);
    await this.importLegacyPresetsOnce();

    this.addSettingTab(new DynamicGraphSettingTab(this.app, this));
    this.addCommand({
      id: "apply-graph-preset",
      name: "그래프 프리셋 적용",
      callback: () => this.openPresetPicker(),
    });
    this.addCommand({
      id: "save-current-graph-preset",
      name: "현재 Graph View를 새 프리셋으로 저장",
      callback: () => new PresetNameModal(this.app, this).open(),
    });
    this.addCommand({
      id: "update-active-graph-preset",
      name: "활성 그래프 프리셋 업데이트",
      callback: () => void this.updateActivePreset(),
    });
    this.addCommand({
      id: "delete-active-graph-preset",
      name: "활성 그래프 프리셋 삭제",
      callback: () => this.confirmDeleteActivePreset(),
    });
    this.addCommand({
      id: "refresh-visible-papergraph",
      name: "현재 Graph View 지표 다시 계산",
      callback: () => this.refreshAll(true),
    });

    this.addRibbonIcon("network", "PaperGraph 프리셋", () =>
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
      this.updateActivePresetVisualization();
    }
    this.styleCache.resize(this.settings.cacheLimit);
    if (visualizationChanged) {
      this.styleCache.clear();
    }
    await this.saveData(this.settings);
    this.updateStatusBar();

    if (this.settings.enabled) {
      this.refreshAll(true);
    } else if (previousEnabled) {
      this.restoreStyles();
    }
  }

  openPresetPicker(): void {
    if (this.settings.presets.length === 0) {
      new Notice("저장된 PaperGraph 프리셋이 없습니다.");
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
    await this.saveData(this.settings);
    this.updateStatusBar();
    new Notice(`그래프 프리셋 저장: ${preset.name}`);
  }

  async updateActivePreset(): Promise<void> {
    const preset = this.activePreset();
    if (!preset) {
      new Notice("업데이트할 활성 PaperGraph 프리셋이 없습니다.");
      return;
    }
    const options = this.captureCurrentGraphOptions();
    if (!options) {
      return;
    }
    preset.options = options;
    preset.visualization = visualizationFromSettings(this.settings);
    preset.updatedAt = new Date().toISOString();
    this.invalidatePresetCache(preset.id);
    await this.saveData(this.settings);
    new Notice(`그래프 프리셋 업데이트: ${preset.name}`);
  }

  confirmDeleteActivePreset(): void {
    const preset = this.activePreset();
    if (!preset) {
      new Notice("삭제할 활성 PaperGraph 프리셋이 없습니다.");
      return;
    }
    new DeletePresetModal(this.app, preset.name, () => {
      void this.deletePreset(preset.id);
    }).open();
  }

  async applyPreset(id: string, notify = true): Promise<void> {
    const preset = this.settings.presets.find((candidate) => candidate.id === id);
    if (!preset) {
      new Notice("PaperGraph 프리셋을 찾을 수 없습니다.");
      return;
    }
    const context = this.findGraphContext();
    if (!context?.view.dataEngine?.setOptions) {
      new Notice("Global Graph View를 먼저 열어주세요.");
      return;
    }

    this.settings.activePresetId = preset.id;
    this.settings.profileId = preset.visualization.profileId;
    this.settings.applySize = preset.visualization.applySize;
    this.settings.applyColor = preset.visualization.applyColor;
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
      new Notice(`그래프 프리셋 적용: ${preset.name}`);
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
          `Graph Presets에서 프리셋 ${imported.presets.length}개를 가져왔습니다. 노드 위치는 가져오지 않았습니다.`,
          10000,
        );
      }
    } catch (error) {
      console.warn("PaperGraph: Graph Presets 가져오기 실패", error);
      await this.saveData(this.settings);
    }
  }

  private discoverRenderers(): void {
    const activeRenderers = new Set<PrivateGraphRenderer>();

    for (const type of GRAPH_VIEW_TYPES) {
      for (const leaf of this.app.workspace.getLeavesOfType(type)) {
        const renderer = (leaf as WorkspaceLeaf & { view: PrivateGraphView })
          .view.renderer;
        if (!renderer) {
          continue;
        }
        activeRenderers.add(renderer);
        if (this.renderers.has(renderer)) {
          continue;
        }

        let state: RendererState;
        const adapter = new GraphRendererAdapter(renderer, () => {
          this.scheduleRenderer(state, false);
        });
        state = {
          adapter,
          animationFrame: null,
          forceRefresh: true,
          computationKey: null,
          styles: null,
          appliedKey: null,
          appliedGeneration: -1,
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
      .map((paper) => `${paper.path}:${paper.status}`)
      .sort()
      .join("|");
    const profile =
      GRAPH_PROFILES.get(this.settings.profileId) ?? VISIBLE_BACKLINK_PROFILE;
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
        styles = computeVisibleGraph(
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

  private visiblePapers(paths: Iterable<string>): VisiblePaper[] {
    const papers: VisiblePaper[] = [];
    for (const path of paths) {
      const status = this.paperStatus(path);
      if (status !== null) {
        papers.push({ path, status });
      }
    }
    return papers;
  }

  private paperStatus(path: string): PaperStatus | null {
    if (this.paperStatuses.has(path)) {
      return this.paperStatuses.get(path) ?? null;
    }
    const file = this.app.vault.getAbstractFileByPath(path);
    if (!(file instanceof TFile)) {
      this.paperStatuses.set(path, null);
      return null;
    }
    const frontmatter = this.app.metadataCache.getFileCache(file)?.frontmatter;
    const status =
      frontmatter?.type === "paper" && this.isPaperStatus(frontmatter.status)
        ? frontmatter.status
        : null;
    this.paperStatuses.set(path, status);
    return status;
  }

  private isPaperStatus(value: unknown): value is PaperStatus {
    return value === "read" || value === "interest" || value === "reference";
  }

  private handleMetadataChanged(file: TFile): void {
    const previous = this.paperStatuses.get(file.path);
    this.paperStatuses.delete(file.path);
    const current = this.paperStatus(file.path);
    if ((previous !== undefined && previous !== null) || current !== null) {
      this.pendingPaperResolution = true;
      this.invalidateGraphMetrics();
    }
  }

  private handleRename(file: TAbstractFile, oldPath: string): void {
    const previous = this.paperStatuses.get(oldPath);
    this.paperStatuses.delete(oldPath);
    this.paperStatuses.delete(file.path);
    if (
      (previous !== undefined && previous !== null) ||
      this.paperStatus(file.path) !== null
    ) {
      this.pendingPaperResolution = true;
      this.invalidateGraphMetrics();
    }
  }

  private handleDelete(file: TAbstractFile): void {
    const previous = this.paperStatuses.get(file.path);
    this.paperStatuses.delete(file.path);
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
      this.refreshAll(false);
    }, METADATA_DEBOUNCE_MS);
  }

  private captureCurrentGraphOptions(): NativeGraphOptions | null {
    const context = this.findGraphContext();
    const options = context?.view.dataEngine?.getOptions?.();
    if (!options) {
      new Notice("Global Graph View를 먼저 열어주세요.");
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
    }
    this.invalidatePresetCache(id);
    await this.saveData(this.settings);
    this.updateStatusBar();
    new Notice(`그래프 프리셋 삭제: ${preset.name}`);
  }

  private updateActivePresetVisualization(): void {
    const preset = this.activePreset();
    if (!preset) {
      return;
    }
    preset.visualization = visualizationFromSettings(this.settings);
    preset.updatedAt = new Date().toISOString();
    this.invalidatePresetCache(preset.id);
  }

  private invalidatePresetCache(_id: string): void {
    // 캐시 수가 작으므로 prefix 탐색 대신 전체 파생 캐시를 비운다.
    this.styleCache.clear();
    for (const state of this.renderers.values()) {
      state.computationKey = null;
      state.styles = null;
      state.appliedKey = null;
    }
  }

  private createStatusBarButton(): void {
    this.statusBarButton = this.addStatusBarItem();
    this.statusBarButton.addClass("papergraph-preset-status");
    this.statusBarButton.onClickEvent(() => this.openPresetPicker());
    this.updateStatusBar();
  }

  private updateStatusBar(): void {
    if (!this.statusBarButton) {
      return;
    }
    const name = this.activePreset()?.name ?? "프리셋 없음";
    this.statusBarButton.setText(`PaperGraph: ${name}`);
    this.statusBarButton.setAttr("aria-label", "PaperGraph 그래프 프리셋 전환");
  }

  private warnAboutConflictingPlugins(): void {
    const manager = (this.app as App & { plugins?: PrivatePluginManager })
      .plugins;
    if (
      this.settings.applySize &&
      manager?.enabledPlugins?.has("custom-node-size")
    ) {
      new Notice(
        "PaperGraph Dynamic Graph: Custom Node Size를 비활성화해야 필터 기준 크기가 적용됩니다.",
        10000,
      );
    }
    if (manager?.enabledPlugins?.has("graph-presets")) {
      new Notice(
        "PaperGraph가 Graph Presets 설정을 가져왔습니다. 중복 적용을 막으려면 Graph Presets를 비활성화하세요.",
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
    for (const state of this.renderers.values()) {
      this.cancelRendererFrame(state);
      state.adapter.restoreAll();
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
    this.setPlaceholder("PaperGraph 프리셋 선택");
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

class PresetNameModal extends Modal {
  private name = "";

  constructor(
    app: App,
    private readonly plugin: PaperGraphDynamicGraphPlugin,
  ) {
    super(app);
  }

  onOpen(): void {
    this.setTitle("현재 Graph View를 프리셋으로 저장");
    new Setting(this.contentEl)
      .setName("프리셋 이름")
      .addText((text) =>
        text
          .setPlaceholder("예: Gaussian Splatting")
          .onChange((value) => {
            this.name = value;
          }),
      );
    new Setting(this.contentEl).addButton((button) =>
      button
        .setCta()
        .setButtonText("저장")
        .onClick(() => {
          const name = this.name.trim();
          if (!name) {
            new Notice("프리셋 이름을 입력하세요.");
            return;
          }
          this.close();
          void this.plugin.saveCurrentPreset(name);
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
    this.setTitle("그래프 프리셋 삭제");
    this.contentEl.createEl("p", {
      text: `"${this.presetName}" 프리셋을 삭제하시겠습니까?`,
    });
    new Setting(this.contentEl)
      .addButton((button) =>
        button.setButtonText("취소").onClick(() => this.close()),
      )
      .addButton((button) =>
        button
          .setWarning()
          .setButtonText("삭제")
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
      .setName("동적 부분 그래프 지표")
      .setDesc("현재 Graph View에 표시된 논문만으로 크기와 색상을 계산합니다.")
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
      .setName("활성 그래프 프리셋")
      .setDesc("필터·표시·force 옵션과 PaperGraph 시각화 설정을 함께 적용합니다.")
      .addDropdown((dropdown) => {
        dropdown.addOption("", "선택 안 함");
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
      .setName("시작 시 활성 프리셋 복원")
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
      .setName("노드 크기 적용")
      .setDesc("reference는 보이는 백링크 순위, read와 interest는 고정 크기를 사용합니다.")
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
      .setName("노드 색상 적용")
      .setDesc("PaperGraph 논문 노드에서는 Obsidian Graph 색상 그룹보다 우선합니다.")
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
      .setName("프리셋 계산 캐시 수")
      .setDesc("최근 사용한 프리셋의 계산 결과만 메모리에 보관합니다.")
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
      .setName("현재 Graph View 저장")
      .setDesc("노드 위치를 제외한 필터·표시·force 옵션을 저장합니다.")
      .addButton((button) =>
        button.setButtonText("새 프리셋").onClick(() => {
          new PresetNameModal(this.app, this.plugin).open();
        }),
      )
      .addButton((button) =>
        button.setButtonText("활성 프리셋 업데이트").onClick(() => {
          void this.plugin.updateActivePreset();
        }),
      );
  }
}
