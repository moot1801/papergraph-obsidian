export interface PrivateGraphColor {
  a?: number;
  rgb?: number;
}

export interface PrivateGraphNode {
  id?: string;
  weight?: number;
  color?: PrivateGraphColor;
}

export interface PrivateGraphRenderer {
  nodes?: PrivateGraphNode[] | Record<string, PrivateGraphNode>;
  setData?: (...args: unknown[]) => unknown;
  changed?: () => void;
}

export type SetDataTransform = (args: unknown[]) => unknown[];

interface OriginalStyle {
  hadWeight: boolean;
  weight: number | undefined;
  hadColor: boolean;
  color: PrivateGraphColor | undefined;
}

function hexToInteger(hex: string): number {
  const parsed = Number.parseInt(hex.replace("#", ""), 16);
  return Number.isFinite(parsed) ? parsed : 0xffffff;
}

export class GraphRendererAdapter {
  private readonly originals = new Map<PrivateGraphNode, OriginalStyle>();
  private readonly originalSetData?: (...args: unknown[]) => unknown;
  private hooked = false;
  private rebuildGeneration = 0;

  constructor(
    readonly renderer: PrivateGraphRenderer,
    private readonly onRebuild: () => void,
    private readonly transformSetData?: SetDataTransform,
  ) {
    this.originalSetData = renderer.setData;
  }

  hook(): void {
    if (this.hooked || typeof this.originalSetData !== "function") {
      return;
    }

    const original = this.originalSetData;
    this.renderer.setData = (...args: unknown[]) => {
      let nextArgs = args;
      if (this.transformSetData) {
        try {
          nextArgs = this.transformSetData(args);
        } catch (error) {
          console.warn("PaperGraph: graph reduction failed; using native data", error);
        }
      }
      const result = original.apply(this.renderer, nextArgs);
      this.rebuildGeneration += 1;
      queueMicrotask(this.onRebuild);
      return result;
    };
    this.hooked = true;
  }

  nodes(): PrivateGraphNode[] {
    const raw = this.renderer.nodes;
    if (!raw) {
      return [];
    }
    return Array.isArray(raw) ? raw : Object.values(raw);
  }

  get generation(): number {
    return this.rebuildGeneration;
  }

  reconcile(nodes: ReadonlyArray<PrivateGraphNode>): void {
    const current = new Set(nodes);
    for (const node of this.originals.keys()) {
      if (!current.has(node)) {
        this.originals.delete(node);
      }
    }
  }

  apply(
    node: PrivateGraphNode,
    size: number,
    color: string,
    applySize: boolean,
    applyColor: boolean,
  ): boolean {
    if (!this.originals.has(node)) {
      this.originals.set(node, {
        hadWeight: Object.prototype.hasOwnProperty.call(node, "weight"),
        weight: node.weight,
        hadColor: Object.prototype.hasOwnProperty.call(node, "color"),
        color: node.color,
      });
    }

    let changed = false;
    if (applySize) {
      if (node.weight !== size) {
        node.weight = size;
        changed = true;
      }
    } else {
      changed = this.restoreWeight(node) || changed;
    }

    if (applyColor) {
      const alpha =
        node.color && typeof node.color.a === "number" ? node.color.a : 1;
      const rgb = hexToInteger(color);
      if (node.color?.a !== alpha || node.color?.rgb !== rgb) {
        node.color = { a: alpha, rgb };
        changed = true;
      }
    } else {
      changed = this.restoreColor(node) || changed;
    }
    return changed;
  }

  restoreNode(node: PrivateGraphNode): boolean {
    const weightChanged = this.restoreWeight(node);
    const colorChanged = this.restoreColor(node);
    this.originals.delete(node);
    return weightChanged || colorChanged;
  }

  restoreAll(): void {
    if (this.hooked && this.originalSetData) {
      this.renderer.setData = this.originalSetData;
      this.hooked = false;
    }
    for (const node of this.originals.keys()) {
      this.restoreNode(node);
    }
    this.changed();
  }

  changed(): void {
    this.renderer.changed?.();
  }

  private restoreWeight(node: PrivateGraphNode): boolean {
    const original = this.originals.get(node);
    if (!original) {
      return false;
    }
    if (original.hadWeight) {
      if (node.weight === original.weight) {
        return false;
      }
      node.weight = original.weight;
    } else {
      if (!Object.prototype.hasOwnProperty.call(node, "weight")) {
        return false;
      }
      delete node.weight;
    }
    return true;
  }

  private restoreColor(node: PrivateGraphNode): boolean {
    const original = this.originals.get(node);
    if (!original) {
      return false;
    }
    if (original.hadColor) {
      if (node.color === original.color) {
        return false;
      }
      node.color = original.color;
    } else {
      if (!Object.prototype.hasOwnProperty.call(node, "color")) {
        return false;
      }
      delete node.color;
    }
    return true;
  }
}
