import { defineConfig } from 'vite';
import { resolve } from 'node:path';
export default defineConfig({
  base: './',
  server: { host: '0.0.0.0' },
  build: {
    outDir: 'dist',
    rollupOptions: {
      input: {
        space1: resolve(process.cwd(), 'index.html'),
        space2: resolve(process.cwd(), 'space2.html'),
        liveDashboard: resolve(process.cwd(), 'live-dashboard.html'),
        baselineDashboard: resolve(process.cwd(), 'baseline-dashboard.html'),
        mlDashboard: resolve(process.cwd(), 'ml-dashboard.html')
      }
    }
  }
});
