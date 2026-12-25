import { cpSync } from "node:fs";
import { defineConfig } from "vite";

// Cesium loads its workers, widgets and assets at run time from
// CESIUM_BASE_URL (set in src/cesium-base.js). In dev, Vite serves them
// straight from node_modules; a build copies them to dist/cesium/.
const cesiumBuild = "node_modules/cesium/Build/Cesium";

function cesiumAssets() {
  let outDir;
  return {
    name: "cesium-assets",
    apply: "build",
    configResolved(config) {
      outDir = config.build.outDir;
    },
    writeBundle() {
      for (const dir of ["Assets", "ThirdParty", "Workers", "Widgets"]) {
        cpSync(`${cesiumBuild}/${dir}`, `${outDir}/cesium/${dir}`, { recursive: true });
      }
    },
  };
}

// Deployed at a `/globe/` path alongside `web/`'s own root (see README.md's
// "Deployment" section) -- `base` matches that so built asset URLs resolve
// correctly wherever the reverse proxy mounts this app.
export default defineConfig({
  base: "/globe/",
  plugins: [cesiumAssets()],
  server: {
    port: 4173,
  },
  build: {
    outDir: "dist",
    // Cesium itself is about 4 MB minified; it is one cacheable chunk.
    chunkSizeWarningLimit: 6000,
  },
  // satellite.js 7's WebAssembly build starts workers that use top-level await,
  // which only ES-module workers support.
  worker: {
    format: "es",
  },
});
