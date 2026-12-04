import { useEffect, useRef, useState } from "react"
import { Capacitor } from "@capacitor/core"
import { Download, ExternalLink, FileAudio, FileVideo, Image, Play, RefreshCw } from "lucide-react"
import { Link } from "react-router-dom"
import { BaseLayout } from "@/components/layouts/base-layout"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { isNativeApp, nativeApp, type NativeMedia } from "@/lib/native-app"
import { mediaSize } from "@/lib/utils"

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
  const [selected, setSelected] = useState<string>()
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

  const visible = items.filter(item => filter === "all" || item.mediaType === filter)

  return (
    <BaseLayout publicMode title="Koleksi" description="Lihat pratinjau unduhan dan hasil edit yang tersimpan di HP.">
      {!isNativeApp ? <p>Halaman ini tersedia di aplikasi Android.</p> : <>
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          {filters.map(option => (
            <Button key={option.value} size="sm" variant={filter === option.value ? "default" : "outline"}
              aria-pressed={filter === option.value} onClick={() => { setFilter(option.value); setSelected(undefined) }}>
              {option.label}
            </Button>
          ))}
          <Button className="ml-auto" size="icon" variant="ghost" aria-label="Segarkan koleksi" disabled={loading} onClick={() => void refresh()}>
            <RefreshCw aria-hidden="true" />
          </Button>
        </div>
        {message && <p role="status">{message}</p>}
        {loading ? <p role="status">Membuka koleksi…</p> : visible.length ? (
          <ul className="grid min-w-0 grid-cols-1 items-start gap-4 sm:grid-cols-2">
            {visible.map(item => (
              <li className="min-w-0" key={item.id}>
                <Card className="gap-0 overflow-hidden py-0">
                  <button type="button" className="flex w-full min-w-0 items-center gap-3 p-3 text-left"
                    aria-expanded={selected === item.id} onClick={() => setSelected(current => current === item.id ? undefined : item.id)}>
                    <CollectionThumbnail item={item} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-bold" title={item.name}>{item.name}</span>
                      <span className="block truncate text-sm text-muted-foreground">{item.category} · {mediaSize(item.size)}</span>
                    </span>
                    <Play aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                  </button>
                  {selected === item.id && <CollectionPreview item={item} />}
                </Card>
              </li>
            ))}
          </ul>
        ) : <Card><CardContent>Belum ada file untuk filter ini.</CardContent></Card>}
      </>}
    </BaseLayout>
  )
}

function CollectionThumbnail({ item }: { item: NativeMedia }) {
  const host = useRef<HTMLSpanElement>(null)
  const [videoThumbnail, setVideoThumbnail] = useState<string>()
  const [broken, setBroken] = useState(false)

  useEffect(() => {
    if (item.mediaType !== "Video" || !host.current) return
    let canceled = false
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return
      observer.disconnect()
      void nativeApp.getCollectionThumbnail({ id: item.id }).then(result => {
        if (!canceled) setVideoThumbnail(result.thumbnail)
      }).catch(() => {})
    })
    observer.observe(host.current)
    return () => { canceled = true; observer.disconnect() }
  }, [item.id, item.mediaType])

  const thumbnail = item.mediaType === "Pictures" ? Capacitor.convertFileSrc(item.uri) : videoThumbnail
  const Icon = item.mediaType === "Audio" ? FileAudio : item.mediaType === "Pictures" ? Image : FileVideo

  return (
    <span ref={host} className="grid size-16 shrink-0 place-items-center overflow-hidden rounded border bg-secondary text-secondary-foreground">
      {thumbnail && !broken
        ? <img alt="" loading="lazy" src={thumbnail} onError={() => setBroken(true)} className="size-full object-cover" />
        : <Icon aria-hidden="true" className="size-6" />}
    </span>
  )
}

function CollectionPreview({ item }: { item: NativeMedia }) {
  const [previewError, setPreviewError] = useState(false)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState("")
  const path = Capacitor.convertFileSrc(item.uri)
  const hasSource = /^https?:\/\//i.test(item.sourceUrl || "")

  async function saveCopy() {
    setSaving(true)
    setMessage("")
    try {
      await nativeApp.saveCollectionCopy({ id: item.id })
      setMessage("Salinan tersimpan di lokasi yang kamu pilih.")
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Salinan gagal disimpan.")
    } finally {
      setSaving(false)
    }
  }

  async function open() {
    try {
      await nativeApp.openMedia({ id: item.id })
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "File tidak bisa dibuka.")
    }
  }

  return (
    <div className="min-w-0 space-y-3 border-t px-3 py-4">
      {previewError ? <p className="text-sm text-muted-foreground">Pratinjau tidak tersedia. Coba buka file dengan pemutar HP.</p>
        : item.mediaType === "Pictures" ? (
          <img src={path} alt={item.name} onError={() => setPreviewError(true)} className="mx-auto max-h-80 max-w-full object-contain" />
        ) : item.mediaType === "Audio" ? (
          <audio src={path} controls preload="metadata" onError={() => setPreviewError(true)} className="w-full" />
        ) : (
          <video src={path} controls playsInline preload="metadata" onError={() => setPreviewError(true)} className="max-h-80 w-full bg-black" />
        )}
      <div className="flex flex-wrap gap-2">
        {hasSource && <Button variant="default" render={<Link to="/downloads" state={{ sourceUrl: item.sourceUrl, mode: item.mediaType === "Audio" ? "audio" : "video" }} />}>
          <Download aria-hidden="true" className="size-4" /> Unduh lagi
        </Button>}
        <Button type="button" variant={hasSource ? "outline" : "default"} disabled={saving} onClick={() => void saveCopy()}>
          {saving ? "Menyimpan…" : "Simpan salinan"}
        </Button>
        <Button type="button" variant="ghost" onClick={() => void open()}>
          <ExternalLink aria-hidden="true" className="size-4" /> Buka file
        </Button>
      </div>
      {message && <p className="text-sm" role="status">{message}</p>}
    </div>
  )
}
