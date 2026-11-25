// Serves a built frontend on port 5174 for the browser checks (walkthrough.mjs, journeys.mjs), in place of the dev
// server: files from the build, then frontend/public/ for files the build lacks, and index.html for every screen's path.
//
// For a machine that cannot build the frontend itself: on 16 November 2026 Windows blocked the build tool's native
// file (Code Integrity), so neither `vite build` nor the dev server started. CI keeps each build for a week:
//
//   gh run download <run id> -n frontend-dist -D .work/frontend-dist
//   node frontend/e2e/serve-dist.mjs .work/frontend-dist
//
// It answers on this machine only (127.0.0.1 and ::1), never the network. Stop it with Ctrl+C.
import { createReadStream, existsSync, readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize, resolve } from "node:path";

if (!process.argv[2]) {
  console.error("Give the folder of the built frontend, e.g. node frontend/e2e/serve-dist.mjs .work/frontend-dist");
  process.exit(2);
}
const DIST = resolve(process.argv[2]);
const PUBLIC = resolve(import.meta.dirname, "..", "public");
const TYPES = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
  ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg", ".webp": "image/webp", ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff",
  ".txt": "text/plain; charset=utf-8", ".map": "application/json",
};

// SEC-16 (DEC-153): the pages are checked under production's own rule, with this machine's API in place of the domain's.
const API = `http://localhost:${process.env.OVULITE_E2E_API_PORT ?? "8000"}`;
const CSP = readFileSync(resolve(import.meta.dirname, "..", "..", "deploy", "Caddyfile"), "utf8").match(/Content-Security-Policy "([^"]*)"/)[1]
  .replace(/https:\/\/\{\$API_DOMAIN[^}]*\}/, `${API} ${API.replace("localhost", "127.0.0.1")} http://localhost:8010 http://127.0.0.1:8010`);

// A file under root, or null: a path that climbs out of root ("..") is refused.
function inside(root, path) {
  const file = normalize(join(root, path));
  return file.startsWith(root) && existsSync(file) && statSync(file).isFile() ? file : null;
}

function serve(request, response) {
  const path = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
  // A screen's path (no file extension) is the app itself; React Router draws the screen.
  const file = inside(DIST, path) ?? inside(PUBLIC, path) ?? (extname(path) ? null : join(DIST, "index.html"));
  if (!file) {
    response.writeHead(404).end("Not found");
    return;
  }
  response.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream", "Content-Security-Policy": CSP });
  createReadStream(file).pipe(response);
}

// OVULITE_DIST_PORT serves on another port (one the API's CORS allows: 5175 or 5176), so the checks can run beside
// the demo stack, which holds 5174 and 8000 (build with VITE_API_URL naming the QA backend's port).
const PORT = Number(process.env.OVULITE_DIST_PORT ?? 5174);
for (const host of ["127.0.0.1", "::1"]) {
  createServer(serve).listen(PORT, host, () => console.log(`serving ${DIST} on http://localhost:${PORT} (${host})`));
}
