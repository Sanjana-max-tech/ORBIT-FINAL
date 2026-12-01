import { defineConfig, loadEnv } from "vite";
import { createReadStream, cpSync, existsSync, statSync } from "node:fs";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath } from "node:url";
import { extname, resolve, sep } from "node:path";

const monacoVsDirectory = fileURLToPath(new URL("./node_modules/monaco-editor/min/vs", import.meta.url));

const monacoMimeTypes: Record<string, string> = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".ttf": "font/ttf",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
};

function monacoAssetMiddleware(request: import("node:http").IncomingMessage, response: import("node:http").ServerResponse, next: (error?: Error) => void) {
  if (request.method !== "GET" && request.method !== "HEAD") return next();

  let relativePath: string;
  try {
    relativePath = decodeURIComponent((request.url || "/").split("?", 1)[0]);
  } catch {
    response.statusCode = 400;
    return response.end("Invalid asset path");
  }

  const assetPath = resolve(monacoVsDirectory, `.${relativePath}`);
  if (!assetPath.toLowerCase().startsWith(`${monacoVsDirectory.toLowerCase()}${sep}`.toLowerCase())) return next();

  try {
    if (!statSync(assetPath).isFile()) return next();
  } catch {
    return next();
  }

  response.statusCode = 200;
  response.setHeader("Content-Type", monacoMimeTypes[extname(assetPath).toLowerCase()] || "application/octet-stream");
  response.setHeader("Cache-Control", "public, max-age=3600");
  if (request.method === "HEAD") return response.end();

  const stream = createReadStream(assetPath);
  stream.on("error", next);
  stream.pipe(response);
}

function monacoLocalAssetsPlugin() {
  let buildOutputDirectory = "";
  return {
    name: "orbit-monaco-local-assets",
    configResolved(config: { command: string; build: { outDir: string } }) {
      if (config.command === "build") buildOutputDirectory = config.build.outDir;
    },
    configureServer(server: { middlewares: { use: (path: string, handler: typeof monacoAssetMiddleware) => void } }) {
      server.middlewares.use("/monaco/vs", monacoAssetMiddleware);
    },
    closeBundle() {
      if (!buildOutputDirectory || !existsSync(monacoVsDirectory)) return;
      cpSync(monacoVsDirectory, resolve(buildOutputDirectory, "monaco", "vs"), { recursive: true });
    },
  };
}

export default defineConfig(({ mode }) => {
  // These values are used only by Vite's Node-side proxy configuration. Keep
  // them outside the VITE_ namespace so they are never bundled into the app.
  const localEnvironment = loadEnv(mode, process.cwd(), "");
  const developmentApiKey = process.env.ORBIT_DEV_API_KEY || localEnvironment.ORBIT_DEV_API_KEY;
  const apiTarget = process.env.ORBIT_API_TARGET || localEnvironment.ORBIT_API_TARGET || "http://127.0.0.1:8000";

  return {
    plugins: [react(), tailwindcss(), monacoLocalAssetsPlugin()],
    resolve: {
      dedupe: ["react", "react-dom"],
      alias: {
        "@": fileURLToPath(new URL("./src", import.meta.url)),
      },
    },
    optimizeDeps: {
      include: ["@xyflow/react", "recharts"],
    },
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: apiTarget,
          changeOrigin: false,
          configure(proxy) {
            proxy.on("proxyReq", (proxyRequest) => {
              // A browser must never supply ORBIT's development service key.
              // Remove any untrusted client header, then add the process-local
              // proxy credential only when the developer explicitly configured it.
              proxyRequest.removeHeader("x-orbit-api-key");
              if (developmentApiKey) {
                proxyRequest.setHeader("x-orbit-api-key", developmentApiKey);
              }
            });
          },
        },
      },
    },
    build: {
      rollupOptions: {
        output: {
          manualChunks(id) {
            const normalizedId = id.replaceAll("\\", "/");
            if (
              normalizedId.includes("/node_modules/react/") ||
              normalizedId.includes("/node_modules/react-dom/") ||
              normalizedId.includes("/node_modules/react-router/") ||
              normalizedId.includes("/node_modules/react-router-dom/") ||
              normalizedId.includes("/node_modules/scheduler/")
            ) {
              return "vendor-react";
            }
          }
        },
      },
    },
  };
});
