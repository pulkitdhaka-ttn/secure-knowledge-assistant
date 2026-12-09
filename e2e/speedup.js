// Speed up a recorded demo video (default 4x) using the ffmpeg binary that Playwright already downloads.
// Usage: node speedup.js [input.webm] [output.webm] [factor]
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawnSync } = require("child_process");

function findVideo(dir) {
  if (!fs.existsSync(dir)) return null;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      const found = findVideo(full);
      if (found) return found;
    } else if (entry.name.endsWith(".webm")) {
      return full;
    }
  }
  return null;
}

function findFfmpeg() {
  const roots = [
    process.env.PLAYWRIGHT_BROWSERS_PATH,
    path.join(process.env.LOCALAPPDATA || "", "ms-playwright"),
    path.join(os.homedir(), ".cache", "ms-playwright"),
    path.join(os.homedir(), "Library", "Caches", "ms-playwright"),
  ].filter(Boolean);
  for (const root of roots) {
    if (!fs.existsSync(root)) continue;
    for (const entry of fs.readdirSync(root)) {
      if (!entry.startsWith("ffmpeg")) continue;
      for (const name of ["ffmpeg-win64.exe", "ffmpeg-linux", "ffmpeg-mac"]) {
        const candidate = path.join(root, entry, name);
        if (fs.existsSync(candidate)) return candidate;
      }
    }
  }
  return null;
}

const input = process.argv[2] || findVideo(path.join(__dirname, "test-results"));
const output = process.argv[3] || path.join(__dirname, "demo-4x.webm");
const factor = Number(process.argv[4] || 4);

if (!input || !fs.existsSync(input)) {
  console.error("No input video found. Run `npm test` first or pass the path to a .webm file.");
  process.exit(1);
}
const ffmpeg = findFfmpeg();
if (!ffmpeg) {
  console.error("ffmpeg not found. Run `npx playwright install chromium` first.");
  process.exit(1);
}

console.log(`Speeding up ${input} by ${factor}x -> ${output}`);
const result = spawnSync(
  ffmpeg,
  // -itsscale rescales input timestamps; Playwright's bundled ffmpeg has no setpts filter.
  ["-y", "-itsscale", String(1 / factor), "-i", input, "-an", "-c:v", "libvpx-vp9", "-b:v", "2M", "-deadline", "realtime", "-cpu-used", "8", output],
  { stdio: "inherit" }
);
process.exit(result.status ?? 1);
