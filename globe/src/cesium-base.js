// Imported before "cesium" in main.js, so the global is set before Cesium
// first resolves a worker or asset URL. See vite.config.js.
window.CESIUM_BASE_URL = import.meta.env.DEV
  ? `${import.meta.env.BASE_URL}node_modules/cesium/Build/Cesium/`
  : `${import.meta.env.BASE_URL}cesium/`;
