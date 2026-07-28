import esbuild from "esbuild";
import { copyFile, mkdir } from "node:fs/promises";

const production = process.argv[2] === "production";
const deploy = process.argv.includes("--deploy");

const context = await esbuild.context({
  entryPoints: ["src/main.ts"],
  bundle: true,
  external: ["obsidian", "electron", "@codemirror/*", "@lezer/*"],
  format: "cjs",
  target: "es2022",
  logLevel: "info",
  sourcemap: production ? false : "inline",
  treeShaking: true,
  outfile: "dist/main.js",
});

if (production) {
  await context.rebuild();
  await context.dispose();

  if (deploy) {
    const pluginDirectory = new URL(
      "../../.obsidian/plugins/papergraph-dynamic-graph/",
      import.meta.url,
    );
    await mkdir(pluginDirectory, { recursive: true });
    await Promise.all([
      copyFile(
        new URL("dist/main.js", import.meta.url),
        new URL("main.js", pluginDirectory),
      ),
      copyFile(
        new URL("manifest.json", import.meta.url),
        new URL("manifest.json", pluginDirectory),
      ),
      copyFile(
        new URL("styles.css", import.meta.url),
        new URL("styles.css", pluginDirectory),
      ),
    ]);
    console.log(`Deployed PaperGraph plugin to ${pluginDirectory.pathname}`);
  }
} else {
  await context.watch();
}
