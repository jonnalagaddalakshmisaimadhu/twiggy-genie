import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig(({ mode, command }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const raw = (env.VITE_API_ORIGIN || "").trim();
  const vercel = process.env.VERCEL === "1" || mode === "vercel";
  if (vercel && command === "build" && !raw)
    throw Error("VITE_API_ORIGIN must be configured on Vercel");
  let api = "";
  if (raw) {
    const url = new URL(raw);
    const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (
      (url.protocol !== "https:" &&
        !(local && !vercel && url.protocol === "http:")) ||
      (local && vercel) ||
      url.username ||
      url.password ||
      url.pathname !== "/" ||
      url.search ||
      url.hash ||
      !/^([a-z0-9.-]+|\[::1\])$/i.test(url.hostname)
    )
      throw Error(
        "VITE_API_ORIGIN must be a bare HTTPS origin without credentials or paths",
      );
    api = url.origin;
  }
  return {
    define: { "import.meta.env.VITE_API_ORIGIN": JSON.stringify(api) },
    plugins: [
      react(),
      {
        name: "production-content-policy",
        apply: "build",
        transformIndexHtml() {
          return [
            {
              tag: "meta",
              attrs: {
                "http-equiv": "Content-Security-Policy",
                content: `default-src 'self'; connect-src 'self' ${api}; object-src 'none'; base-uri 'none'; form-action 'self'`,
              },
              injectTo: "head-prepend" as const,
            },
          ];
        },
      },
    ],
    build: { assetsInlineLimit: 0 },
    server: {
      host: "127.0.0.1",
      proxy: {
        "/api": {
          target: process.env.GENIE_API || "http://127.0.0.1:8000",
          changeOrigin: true,
        },
      },
    },
  };
});
