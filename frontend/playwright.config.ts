import { defineConfig } from "@playwright/test";
import path from "path";

// Starts an isolated backend (own SQLite file, freshly seeded demo data) and the Next dev server on separate ports.
const backend = path.resolve(__dirname, "../backend");
const py = path.join(backend, ".venv", "Scripts", "python.exe");
const db = path.join(backend, "e2e.db").replace(/\\/g, "/");

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 20_000 }, // first visit to a route compiles it in next dev
  workers: 1,
  fullyParallel: false,
  reporter: [["list"]],
  use: { baseURL: "http://localhost:3100", trace: "retain-on-failure", acceptDownloads: true },
  webServer: [
    {
      command: `"${py}" -m app.seed --reset && "${py}" -m uvicorn app.main:app --port 8100`,
      cwd: backend,
      url: "http://localhost:8100/health",
      reuseExistingServer: false,
      timeout: 120_000,
      env: { DATABASE_URL: `sqlite:///${db}`, FRONTEND_URL: "http://localhost:3100", DEMO_MODE: "true", LOCAL_STORAGE_PATH: path.join(backend, "e2e_uploads") },
    },
    {
      command: "npx next dev -p 3100",
      url: "http://localhost:3100/login",
      reuseExistingServer: false,
      timeout: 120_000,
      env: { NEXT_PUBLIC_API_URL: "http://localhost:8100" },
    },
  ],
});
