import path from "path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// https://vite.dev/config/
export default defineConfig({
  base: process.env.CAPACITOR_BUILD === "1" ? "./" : "/app/",
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      "/api/dashboard": "http://127.0.0.1:8090",
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  define: {
    'import.meta.env.VITE_BASENAME': JSON.stringify(process.env.CAPACITOR_BUILD === "1" ? "" : "/app"),
  }
})
