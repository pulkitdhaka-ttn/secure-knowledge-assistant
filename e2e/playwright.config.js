const { defineConfig } = require("@playwright/test");

module.exports = defineConfig({
  testDir: ".",
  testMatch: "*.spec.js",
  // One browser session so the whole run ends up in a single video.
  workers: 1,
  fullyParallel: false,
  // Local LLM answers can take a while.
  timeout: 90 * 60 * 1000,
  // Answers are already rendered when assertions run, so failures should be quick.
  expect: { timeout: 5 * 1000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.UI_URL || "http://localhost:3000",
    viewport: { width: 1280, height: 720 },
    video: { mode: "on", size: { width: 1280, height: 720 } },
  },
  outputDir: "test-results",
});
