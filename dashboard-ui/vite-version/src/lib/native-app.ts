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
  storage?: string
}

type ToolMedia = { id: string; name: string; mime: string; path: string; size: number; duration: number }
type VaultMedia = { id: string; name: string }
type StatusMedia = { id: string; name: string; mime: string; modified: number; preview: string }

type DownloadTIRBridge = {
  pickToolMedia(options: { videoOnly: boolean }): Promise<ToolMedia>
  clearToolMedia(options: { id: string }): Promise<void>
  processToolMedia(options: { id: string; operation: string; format: string; start: number; end: number; value: number }): Promise<{ preview: ToolMedia; sourceSize: number }>
  saveProcessedToolMedia(options: { id: string }): Promise<{ item: NativeMedia }>
  discardProcessedToolMedia(options: { id: string }): Promise<void>
  chooseStatusFolder(): Promise<{ connected: boolean; items: StatusMedia[] }>
  listStatusFiles(): Promise<{ connected: boolean; items: StatusMedia[] }>
  openStatusFile(options: { id: string }): Promise<void>
  importStatus(): Promise<{ item: NativeMedia }>
  saveStatusFile(options: { id: string }): Promise<{ item: NativeMedia }>
  unlockVault(): Promise<{ items: VaultMedia[]; seconds: number }>
  lockVault(): Promise<void>
  addVaultMedia(options: { move: boolean }): Promise<{ items: VaultMedia[]; moved: boolean }>
  exportVaultMedia(options: { id: string }): Promise<void>
  deleteVaultMedia(options: { id: string }): Promise<{ items: VaultMedia[] }>

  prepareAudio(options: { url: string }): Promise<{ path: string }>
  findRecording(options: { query: string }): Promise<{ title: string; url: string }>
  preview(options: { url: string }): Promise<{ title: string; previewUrl: string; thumbnailUrl: string; sourceUrl: string; platform: string; mediaType?: string }>
  download(options: { url: string; mode: string; platform?: string; saveToDrive?: boolean; mediaUrl?: string; title?: string }): Promise<{ items: NativeMedia[]; count: number }>
  importRemoteMedia(options: { url: string; filename: string; platform: string; saveToDrive?: boolean }): Promise<{ item: NativeMedia }>
  listMedia(): Promise<{ items: NativeMedia[]; history: NativeMedia[] }>
  appStatus(): Promise<{ downloads: number; size_mb: number; free_gb: number; battery: string; network: string; storage: Record<string, { count: number; size_mb: number }> }>
  deleteMedia(options: { id: string }): Promise<void>
  getCollectionThumbnail(options: { id: string }): Promise<{ thumbnail?: string }>
  saveCollectionCopy(options: { id: string }): Promise<{ name: string }>
  openMedia(options: { id: string }): Promise<void>
  adminState(): Promise<{ configured: boolean; authenticated: boolean; driveFolderConfigured: boolean }>
  chooseDriveFolder(): Promise<{ uri: string; name: string }>
  setupAdmin(options: { password: string }): Promise<void>
  loginAdmin(options: { password: string }): Promise<void>
  logoutAdmin(): Promise<void>
}

export const nativeApp = registerPlugin<DownloadTIRBridge>("DownloadTIR")
export const isNativeApp = Capacitor.isNativePlatform()
export type { NativeMedia, ToolMedia, VaultMedia, StatusMedia }
