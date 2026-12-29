import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const proxyMap = {
  "/api/producer": "http://127.0.0.1:8001",
  "/api/broker": "http://127.0.0.1:8002",
  "/api/consumer": "http://127.0.0.1:8003",
  "/api/validator": "http://127.0.0.1:8004",
  "/api/processor": "http://127.0.0.1:8005",
  "/api/telemetry": "http://127.0.0.1:8006",
  "/api/faults": "http://127.0.0.1:8007",
  "/api/diagnosis": "http://127.0.0.1:8014",
  "/api/abstention": "http://127.0.0.1:8015",
  "/api/investigation": "http://127.0.0.1:8016",
  "/api/evidence": "http://127.0.0.1:8017",
  "/api/counterfactual": "http://127.0.0.1:8018",
  "/api/agents": "http://127.0.0.1:8019",
  "/api/remediation": "http://127.0.0.1:8020",
};

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: Object.fromEntries(
      Object.entries(proxyMap).map(([prefix, target]) => [
        prefix,
        {
          target,
          changeOrigin: true,
          rewrite: (path: string) => {
            if (prefix === "/api/investigation" && path === "/api/investigation/health") {
              return "/health";
            }
            if (
              prefix === "/api/investigation" ||
              prefix === "/api/evidence" ||
              prefix === "/api/counterfactual" ||
              prefix === "/api/agents" ||
              prefix === "/api/remediation"
            ) {
              return path.replace(/^\/api/, "");
            }
            return path.replace(new RegExp(`^${prefix}`), "");
          },
        },
      ])
    ),
  },
});
