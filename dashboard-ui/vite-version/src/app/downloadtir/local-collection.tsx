import { useEffect, useState } from "react"
import { FileAudio, FileVideo, Image, RefreshCw } from "lucide-react"
import { BaseLayout } from "@/components/layouts/base-layout"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { mediaSize } from "@/lib/utils"
import { isNativeApp, nativeApp, type NativeMedia } from "@/lib/native-app"

const filters = [
  { label: "Semua", value: "all" },
  { label: "Video", value: "Video" },
  { label: "Foto", value: "Pictures" },
  { label: "Audio", value: "Audio" },
] as const

async function readStoredMedia() {
  const { items } = await nativeApp.listMedia()
  return items.filter(item => item.storage !== "Google Drive").sort((a, b) => b.modified - a.modified)
}

export function LocalCollectionPage() {
  const [items, setItems] = useState<NativeMedia[]>([])
  const [filter, setFilter] = useState<(typeof filters)[number]["value"]>("all")
  const [loading, setLoading] = useState(isNativeApp)
  const [message, setMessage] = useState("")

  useEffect(() => {
    if (!isNativeApp) return
    let canceled = false
    void readStoredMedia().then(result => {
      if (!canceled) setItems(result)
    }).catch(() => {
      if (!canceled) setMessage("Koleksi HP belum bisa dibuka.")
    }).finally(() => {
      if (!canceled) setLoading(false)
    })
    return () => { canceled = true }
  }, [])

  async function refresh() {
    setLoading(true)
    setMessage("")
    try {
      setItems(await readStoredMedia())
    } catch {
      setMessage("Koleksi HP belum bisa dibuka.")
    } finally {
      setLoading(false)
    }
  }

  async function open(id: string) {
    try {
      setMessage("")
      await nativeApp.openMedia({ id })
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "File tidak bisa dibuka.")
    }
  }

  const visible = items.filter(item => filter === "all" || item.mediaType === filter)

  return (
    <BaseLayout publicMode title="Koleksi" description="Unduhan dan hasil edit di HP, diurutkan dari yang terbaru.">
      {!isNativeApp ? <p>Halaman ini tersedia di aplikasi Android.</p> : <>
        <div className="flex flex-wrap items-center gap-2">
          {filters.map(option => (
            <Button key={option.value} size="sm" variant={filter === option.value ? "default" : "outline"}
              aria-pressed={filter === option.value} onClick={() => setFilter(option.value)}>
              {option.label}
            </Button>
          ))}
          <Button className="ml-auto" size="icon" variant="ghost" aria-label="Segarkan koleksi" disabled={loading} onClick={() => void refresh()}>
            <RefreshCw aria-hidden="true" />
          </Button>
        </div>
        {message && <p role="status">{message}</p>}
        {loading ? <p role="status">Membuka koleksi…</p> : visible.length ? (
          <ul className="grid gap-3 sm:grid-cols-2">
            {visible.map(item => {
              const Icon = item.mediaType === "Audio" ? FileAudio : item.mediaType === "Pictures" ? Image : FileVideo
              return (
                <li key={item.id}>
                  <button type="button" className="arcade-tool-tile w-full text-left" onClick={() => void open(item.id)}>
                    <span><Icon aria-hidden="true" className="size-5" /></span>
                    <span className="min-w-0">
                      <span className="block truncate font-bold">{item.name}</span>
                      <span className="block text-sm text-muted-foreground">{item.category} · {mediaSize(item.size)}</span>
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        ) : <Card><CardContent>Belum ada file untuk filter ini.</CardContent></Card>}
      </>}
    </BaseLayout>
  )
}
