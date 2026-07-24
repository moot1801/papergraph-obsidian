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

  constructor(
    readonly renderer: PrivateGraphRenderer,
    private readonly onRebuild: () => void,
  ) {
    this.originalSetData = renderer.setData;
  }

  hook(): void {
    if (this.hooked || typeof this.originalSetData !== "function") {
      return;
    }

    const original = this.originalSetData;
    this.renderer.setData = (...args: unknown[]) => {
      const result = original.apply(this.renderer, args);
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

  apply(
    node: PrivateGraphNode,
    size: number,
    color: string,
    applySize: boolean,
    applyColor: boolean,
  ): void {
    if (!this.originals.has(node)) {
      this.originals.set(node, {
        hadWeight: Object.prototype.hasOwnProperty.call(node, "weight"),
        weight: node.weight,
        hadColor: Object.prototype.hasOwnProperty.call(node, "color"),
        color: node.color,
      });
    }

    if (applySize) {
      node.weight = size;
    } else {
      this.restoreWeight(node);
    }

    if (applyColor) {
      const alpha =
        node.color && typeof node.color.a === "number" ? node.color.a : 1;
      node.color = { a: alpha, rgb: hexToInteger(color) };
    } else {
      this.restoreColor(node);
    }
  }

  restoreNode(node: PrivateGraphNode): void {
    this.restoreWeight(node);
    this.restoreColor(node);
    this.originals.delete(node);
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

  private restoreWeight(node: PrivateGraphNode): void {
    const original = this.originals.get(node);
    if (!original) {
      return;
    }
    if (original.hadWeight) {
      node.weight = original.weight;
    } else {
      delete node.weight;
    }
  }

  private restoreColor(node: PrivateGraphNode): void {
    const original = this.originals.get(node);
    if (!original) {
      return;
    }
    if (original.hadColor) {
      node.color = original.color;
    } else {
      delete node.color;
    }
  }
}
