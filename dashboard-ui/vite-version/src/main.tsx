import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "./index.css"
import App from "./App.tsx"
import { isNativeApp } from "@/lib/native-app"

if (isNativeApp) {
  const nativeFetch = window.fetch.bind(window)
  window.fetch = (input, init) => {
    if (typeof input === "string" && input.startsWith("/api/dashboard/")) {
      const configured = window.localStorage.getItem("downloadtir:laptop-api")
      if (configured) {
        const base = configured.replace(/\/+$/, "")
        return nativeFetch(`${base}${input}`, { ...init, credentials: "include" })
      }
    }
    return nativeFetch(input, init)
  }
}

if ("serviceWorker" in navigator && import.meta.env.PROD && !isNativeApp) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("./sw.js").catch((error) => {
      console.error("PWA offline shell registration failed", error)
    })
  })
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
)
