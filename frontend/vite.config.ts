/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// ADR-013 / ADR-017: the dev server binds to localhost only and proxies to the backend on
// 127.0.0.1:8000 without rewriting Host/Origin (changeOrigin: false), so the backend sees
// Host localhost:5173 and Origin http://localhost:5173, which are allowed only when FC_ENV=dev.
// FC_BACKEND_PORT lets the dev server proxy to a backend on another port (8000 may be taken by QA runs).
const backendPort = process.env['FC_BACKEND_PORT'] ?? '8000';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: 'localhost',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: `http://127.0.0.1:${backendPort}`, changeOrigin: false },
      '/media': { target: `http://127.0.0.1:${backendPort}`, changeOrigin: false },
      '/ws': { target: `ws://127.0.0.1:${backendPort}`, ws: true, changeOrigin: false },
    },
  },
  build: {
    outDir: 'dist',
    // CSP (ADR-028): no data: fonts/scripts; every asset is a same-origin file.
    assetsInlineLimit: 0,
    sourcemap: false,
  },
  test: {
    environment: 'jsdom',
    // Worker threads instead of forked node processes: process start-up is very slow on dev PCs with
    // Windows Application Control / Defender scanning (ADR-028 D10).
    pool: 'threads',
    // Start-up of several workers at once exceeds Vitest's fixed 60 s start timeout on the slow dev PC.
    maxWorkers: 2,
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
  },
});
