const { existsSync } = require("node:fs");
const { defineConfig, devices } = require("@playwright/test");

const localPython = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";
const python = process.env.WATCHTOGETHER_TEST_PYTHON || (existsSync(localPython) ? localPython : "python");
const port = process.env.WATCHTOGETHER_TEST_PORT || "8769";
const baseURL = `http://127.0.0.1:${port}`;

module.exports = defineConfig({
  testDir: "./tests/browser",
  use: {
    baseURL,
    channel: process.env.WATCHTOGETHER_TEST_BROWSER || undefined,
    timezoneId: "UTC",
    reducedMotion: "reduce",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
  webServer: {
    command: `"${python}" tests/browser/serve.py`,
    env: { WATCHTOGETHER_TEST_PORT: port },
    url: `${baseURL}/api/health`,
    reuseExistingServer: false,
  },
});
