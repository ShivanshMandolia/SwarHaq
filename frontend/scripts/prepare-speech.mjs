import { copyFileSync, mkdirSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const source = dirname(require.resolve("@spelling-creator/spellophone/package.json"));
const output = new URL("../public/speech-assets/", import.meta.url);
mkdirSync(output, { recursive: true });
mkdirSync(new URL("dist/", output), { recursive: true });
mkdirSync(new URL("wasm/", output), { recursive: true });
for (const file of ["manifest.json", "core.bin.gz", "en_dict.gz", "hi_dict.gz"]) {
  copyFileSync(join(source, "espeak-ng-data", file), new URL(file, output));
}
// Keep the upstream browser module statically served. Its Node-only branches stay
// outside the Next.js client bundle, while its relative WASM URL stays intact.
const browserFiles = ["browser.js", ...readdirSync(join(source, "dist")).filter((file) => /^core-.*\.js$/.test(file))];
for (const file of browserFiles.map((file) => `dist/${file}`).concat(["wasm/espeak-ng.js", "wasm/espeak-ng.wasm", "LICENSE"])) {
  copyFileSync(join(source, file), new URL(file, output));
}
