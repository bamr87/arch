import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

const api = process.env.ARCH_API ?? 'http://127.0.0.1:8121';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: Number(process.env.ARCH_WEB_PORT ?? 5116),
    // The API refuses a changing request whose Origin is not its own, so the proxy drops it.
    proxy: Object.fromEntries(
      ['/api', '/healthz', '/readyz', '/version'].map((path) => [
        path,
        {
          target: api,
          changeOrigin: true,
          configure: (proxy) => proxy.on('proxyReq', (req) => req.removeHeader('origin')),
        },
      ]),
    ),
  },
  build: { chunkSizeWarningLimit: 900 },
  test: { environment: 'jsdom', include: ['src/**/*.test.{ts,tsx}'] },
});
