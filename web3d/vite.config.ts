import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// three.js comes from npm and is bundled with the rest; the screens, the model data and the fonts in public/ are
// served as they are.
export default defineConfig({
  base: './',
  plugins: [react()],
  // public/assets holds the model data, so the bundle goes to dist/app; three.js is most of the bundle (~860 kB)
  // the bundle is published inside the main static site, at /3d/
  build: { target: 'es2022', assetsDir: 'app', chunkSizeWarningLimit: 1000, outDir: '../site/3d', emptyOutDir: true },
  server: { port: 5512 },
});
