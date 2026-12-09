import { defineConfig, devices } from '@playwright/test';

// The round trip (e2e-roundtrip/) against real stations, started outside Playwright: `agent_walk.py t1`
// stands up real appliance-cores built from phoenix_nest_mars (its pair and its controller stands, only
// the air faked) and runs this against each; `agent_walk.py t3` runs it on the kiosks through their
// relays. Each station's gale-web is served by its own core (GALE_A_URL, GALE_B_URL), so no web server here.
// GALE_CHROME: a chrome binary to use instead of Playwright's own (a machine without its download).
// GALE_RT_JSON: where the JSON report goes (agent_walk reads it).
export default defineConfig({
  testDir: 'e2e-roundtrip',
  fullyParallel: false,
  workers: 1,
  timeout: 180_000,
  reporter: [['list'], ['json', { outputFile: process.env.GALE_RT_JSON ?? 'test-results/roundtrip/report.json' }]],
  outputDir: 'test-results/roundtrip/playwright',
  use: {
    viewport: { width: 1280, height: 720 },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    ...(process.env.GALE_CHROME ? { launchOptions: { executablePath: process.env.GALE_CHROME } } : {}),
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 720 } } }],
});
