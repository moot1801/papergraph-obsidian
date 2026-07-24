import {
  App,
  Notice,
  Plugin,
  PluginSettingTab,
  Setting,
  TFile,
  WorkspaceLeaf,
} from "obsidian";

import {
  GraphRendererAdapter,
  type PrivateGraphRenderer,
} from "./graph-adapter";
import { computeVisibleGraph } from "./metrics";
import { GRAPH_PROFILES, VISIBLE_BACKLINK_PROFILE } from "./profiles";
import type { PaperStatus, ResolvedLinks, VisiblePaper } from "./types";

const GRAPH_VIEW_TYPES = ["graph", "localgraph"];
const REFRESH_INTERVAL_MS = 350;

interface DynamicGraphSettings {
  enabled: boolean;
  applySize: boolean;
  applyColor: boolean;
  profileId: string;
}

const DEFAULT_SETTINGS: DynamicGraphSettings = {
  enabled: true,
  applySize: true,
  applyColor: true,
  profileId: VISIBLE_BACKLINK_PROFILE.id,
};

interface PrivateGraphView {
  renderer?: PrivateGraphRenderer;
}

interface PrivatePluginManager {
  enabledPlugins?: Set<string>;
}

export default class PaperGraphDynamicGraphPlugin extends Plugin {
  settings: DynamicGraphSettings = DEFAULT_SETTINGS;

  private readonly adapters = new Map<
    PrivateGraphRenderer,
    GraphRendererAdapter
  >();
  private readonly signatures = new Map<PrivateGraphRenderer, string>();
  private metadataRevision = 0;
  private refreshQueued = false;

  async onload(): Promise<void> {
    this.settings = { ...DEFAULT_SETTINGS, ...(await this.loadData()) };
    this.addSettingTab(new DynamicGraphSettingTab(this.app, this));
    this.addCommand({
      id: "refresh-visible-papergraph",
      name: "현재 Graph View 지표 다시 계산",
      callback: () => this.refreshAll(true),
    });

    this.app.workspace.onLayoutReady(() => {
      this.discoverRenderers();
      this.warnAboutConflictingPlugin();
      this.refreshAll(true);
    });
    this.registerEvent(
      this.app.workspace.on("layout-change", () => {
        this.discoverRenderers();
        this.scheduleRefresh(true);
      }),
    );
    this.registerEvent(
      this.app.metadataCache.on("resolved", () => {
        this.metadataRevision += 1;
        this.scheduleRefresh(true);
      }),
    );
    this.registerEvent(
      this.app.metadataCache.on("changed", () => {
        this.metadataRevision += 1;
        this.scheduleRefresh(true);
      }),
    );
    this.registerEvent(
      this.app.vault.on("rename", () => {
        this.metadataRevision += 1;
        this.scheduleRefresh(true);
      }),
    );
    this.registerEvent(
      this.app.vault.on("delete", () => {
        this.metadataRevision += 1;
        this.scheduleRefresh(true);
      }),
    );
    this.registerInterval(
      window.setInterval(() => {
        this.discoverRenderers();
        this.refreshAll(false);
      }, REFRESH_INTERVAL_MS),
    );
    this.register(() => this.restoreAll());
  }

  onunload(): void {
    this.restoreAll();
  }

  async updateSettings(settings: DynamicGraphSettings): Promise<void> {
    this.settings = settings;
    await this.saveData(settings);
    if (settings.enabled) {
      this.refreshAll(true);
    } else {
      this.restoreStyles();
    }
  }

  refreshAll(force: boolean): void {
    if (!this.settings.enabled) {
      return;
    }
    for (const adapter of this.adapters.values()) {
      this.refreshRenderer(adapter, force);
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
        if (this.adapters.has(renderer)) {
          continue;
        }

        const adapter = new GraphRendererAdapter(renderer, () =>
          this.scheduleRefresh(true),
        );
        adapter.hook();
        this.adapters.set(renderer, adapter);
      }
    }

    for (const [renderer, adapter] of this.adapters) {
      if (activeRenderers.has(renderer)) {
        continue;
      }
      adapter.restoreAll();
      this.adapters.delete(renderer);
      this.signatures.delete(renderer);
    }
  }

  private refreshRenderer(
    adapter: GraphRendererAdapter,
    force: boolean,
  ): void {
    const nodeByPath = new Map(
      adapter
        .nodes()
        .filter((node) => typeof node.id === "string")
        .map((node) => [node.id as string, node]),
    );
    const papers = this.visiblePapers(nodeByPath.keys());
    const signature = `${this.metadataRevision}:${papers
      .map((paper) => `${paper.path}:${paper.status}`)
      .sort()
      .join("|")}`;

    if (!force && this.signatures.get(adapter.renderer) === signature) {
      return;
    }
    this.signatures.set(adapter.renderer, signature);

    const profile =
      GRAPH_PROFILES.get(this.settings.profileId) ?? VISIBLE_BACKLINK_PROFILE;
    const result = computeVisibleGraph(
      papers,
      this.app.metadataCache.resolvedLinks as ResolvedLinks,
      profile,
    );
    const styledNodes = new Set<string>();

    for (const [path, style] of result.styles) {
      const node = nodeByPath.get(path);
      if (!node) {
        continue;
      }
      adapter.apply(
        node,
        style.size,
        style.color,
        this.settings.applySize,
        this.settings.applyColor,
      );
      styledNodes.add(path);
    }

    for (const [path, node] of nodeByPath) {
      if (!styledNodes.has(path)) {
        adapter.restoreNode(node);
      }
    }
    adapter.changed();
  }

  private visiblePapers(paths: Iterable<string>): VisiblePaper[] {
    const papers: VisiblePaper[] = [];
    for (const path of paths) {
      const file = this.app.vault.getAbstractFileByPath(path);
      if (!(file instanceof TFile)) {
        continue;
      }
      const frontmatter = this.app.metadataCache.getFileCache(file)?.frontmatter;
      const status = frontmatter?.status;
      if (
        frontmatter?.type !== "paper" ||
        !this.isPaperStatus(status)
      ) {
        continue;
      }
      papers.push({ path, status });
    }
    return papers;
  }

  private isPaperStatus(value: unknown): value is PaperStatus {
    return value === "read" || value === "interest" || value === "reference";
  }

  private scheduleRefresh(force: boolean): void {
    if (this.refreshQueued) {
      return;
    }
    this.refreshQueued = true;
    window.setTimeout(() => {
      this.refreshQueued = false;
      this.discoverRenderers();
      this.refreshAll(force);
    }, 0);
  }

  private warnAboutConflictingPlugin(): void {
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
  }

  private restoreStyles(): void {
    for (const adapter of this.adapters.values()) {
      for (const node of adapter.nodes()) {
        adapter.restoreNode(node);
      }
      adapter.changed();
    }
    this.signatures.clear();
  }

  private restoreAll(): void {
    for (const adapter of this.adapters.values()) {
      adapter.restoreAll();
    }
    this.adapters.clear();
    this.signatures.clear();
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
  }
}
