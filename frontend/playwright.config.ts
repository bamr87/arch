import { defineConfig, devices } from '@playwright/test';

const port = Number(process.env.ARCH_E2E_PORT ?? 18121);

/** Runs the built studio on the real server, over a throwaway copy of the models. */
export default defineConfig({
  testDir: 'e2e',
  outputDir: process.env.ARCH_E2E_OUT ?? 'test-results',
  fullyParallel: true,
  workers: 3,
  timeout: 30_000,
  retries: 0,
  reporter: process.env.CI ? [['list'], ['github']] : 'list',
  expect: { timeout: 6_000 },
  use: {
    ...devices['Desktop Chrome'],
    actionTimeout: 6_000,
    baseURL: `http://127.0.0.1:${port}`,
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: 'bash e2e/serve.sh',
    env: { ARCH_PORT: String(port) },
    url: `http://127.0.0.1:${port}/readyz`,
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
