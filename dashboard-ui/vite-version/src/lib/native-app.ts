import { Capacitor, registerPlugin } from "@capacitor/core"

type NativeMedia = {
  id: string
  name: string
  category: string
  mediaType: "Audio" | "Video" | "Pictures"
  mimeType: string
  uri: string
  size: number
  modified: number
  sourceUrl: string
}

type DownloadTIRBridge = {
  preview(options: { url: string }): Promise<{ title: string; previewUrl: string; sourceUrl: string; platform: string }>
  download(options: { url: string; mode: string; platform?: string }): Promise<{ items: NativeMedia[]; count: number }>
  listMedia(): Promise<{ items: NativeMedia[]; history: NativeMedia[] }>
  appStatus(): Promise<{ downloads: number; size_mb: number; free_gb: number; battery: string; network: string; storage: Record<string, { count: number; size_mb: number }> }>
  deleteMedia(options: { id: string }): Promise<void>
  openMedia(options: { id: string }): Promise<void>
  adminState(): Promise<{ configured: boolean; authenticated: boolean }>
  setupAdmin(options: { password: string }): Promise<void>
  loginAdmin(options: { password: string }): Promise<void>
  logoutAdmin(): Promise<void>
}

export const nativeApp = registerPlugin<DownloadTIRBridge>("DownloadTIR")
export const isNativeApp = Capacitor.isNativePlatform()
export type { NativeMedia }
