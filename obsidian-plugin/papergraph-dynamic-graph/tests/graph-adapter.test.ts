import assert from "node:assert/strict";
import test from "node:test";

import {
  GraphRendererAdapter,
  type PrivateGraphNode,
  type PrivateGraphRenderer,
} from "../src/graph-adapter";

test("동일한 스타일은 다시 적용하지 않는다", () => {
  const node: PrivateGraphNode = { id: "paper.md", weight: 4 };
  let changedCount = 0;
  const renderer: PrivateGraphRenderer = {
    nodes: [node],
    changed: () => {
      changedCount += 1;
    },
  };
  const adapter = new GraphRendererAdapter(renderer, () => undefined);

  assert.equal(adapter.apply(node, 36, "#4CAF50", true, true), true);
  adapter.changed();
  assert.equal(adapter.apply(node, 36, "#4CAF50", true, true), false);
  assert.equal(changedCount, 1);
});

test("노드 원본 크기와 색상을 함께 복원한다", () => {
  const originalColor = { a: 0.5, rgb: 0x123456 };
  const node: PrivateGraphNode = {
    id: "paper.md",
    weight: 4,
    color: originalColor,
  };
  const adapter = new GraphRendererAdapter({ nodes: [node] }, () => undefined);

  adapter.apply(node, 72, "#BF360C", true, true);
  assert.equal(adapter.restoreNode(node), true);
  assert.equal(node.weight, 4);
  assert.equal(node.color, originalColor);
});

test("setData 재구성 세대를 기록하고 제거된 노드 캐시를 정리한다", async () => {
  const oldNode: PrivateGraphNode = { id: "old.md" };
  const newNode: PrivateGraphNode = { id: "new.md" };
  let rebuilt = 0;
  const renderer: PrivateGraphRenderer = {
    nodes: [oldNode],
    setData: () => {
      renderer.nodes = [newNode];
    },
  };
  const adapter = new GraphRendererAdapter(renderer, () => {
    rebuilt += 1;
  });
  adapter.apply(oldNode, 12, "#FFE0B2", true, true);
  adapter.hook();

  renderer.setData?.();
  await Promise.resolve();
  adapter.reconcile(adapter.nodes());

  assert.equal(adapter.generation, 1);
  assert.equal(rebuilt, 1);
  assert.equal(adapter.restoreNode(oldNode), false);
});

test("setData 변환을 native renderer 호출 전에 적용한다", () => {
  let received: unknown[] = [];
  const renderer: PrivateGraphRenderer = {
    setData: (...args) => {
      received = args;
    },
  };
  const adapter = new GraphRendererAdapter(
    renderer,
    () => undefined,
    (args) => [{ transformed: true }, ...args.slice(1)],
  );
  adapter.hook();

  renderer.setData?.({ original: true }, "tail");

  assert.deepEqual(received, [{ transformed: true }, "tail"]);
});
