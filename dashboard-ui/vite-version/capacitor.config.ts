import type { CapacitorConfig } from "@capacitor/cli"

const config: CapacitorConfig = {
  appId: "id.downloadtir.app",
  appName: "DownloadTIR",
  webDir: "dist",
  bundledWebRuntime: false,
  android: {
    allowMixedContent: false,
  },
  plugins: {
    CapacitorHttp: { enabled: true },
  },
}

export default config
