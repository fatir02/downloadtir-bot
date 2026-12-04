import { identifySong } from "@/lib/identify-song"
import { SongPlayer } from "./song-player"
import { Capacitor, CapacitorHttp } from "@capacitor/core"
import { useEffect, useRef, useState } from "react"
import { useLocation } from "react-router-dom"

import { Activity, Battery, Camera, CloudDownload, Clock3, Download, Eye, EyeOff, FileAudio, FileVideo, FolderOpen, HardDrive, History, LaptopMinimal, Link2, LoaderCircle, LockKeyhole, Monitor, Music2, Play, RefreshCw, Search, Smartphone, Trash2, UsersRound, Video, Volume2, VolumeX, Wifi } from "lucide-react"

import { BaseLayout } from "@/components/layouts/base-layout"

import { Button } from "@/components/ui/button"

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

import { Input } from "@/components/ui/input"

import { Badge } from "@/components/ui/badge"
import { motion } from "framer-motion"
import { isNativeApp, nativeApp } from "@/lib/native-app"



type Status = { online: boolean; bot: boolean; downloads: number; free_gb?: number; battery?: string; network?: string; drive_online?: boolean; storage?: Record<string, { count: number; size_mb: number }> }

const categories = ["Spotify", "YouTube", "TikTok", "Instagram", "WhatsApp", "Threads", "X"]

type PasswordFieldProps = {
  value: string
  onChange: (event: React.ChangeEvent<HTMLInputElement>) => void
  placeholder: string
  autoComplete?: string
  required?: boolean
}

function PasswordField({ value, onChange, placeholder, autoComplete = "current-password", required = true }: PasswordFieldProps) {
  const [visible, setVisible] = useState(false)
  return <div className="relative">
    <Input type={visible ? "text" : "password"} autoComplete={autoComplete} value={value} onChange={onChange} placeholder={placeholder} required={required} className="pr-12" />
    <Button type="button" size="icon" variant="ghost" className="absolute right-1 top-1/2 size-9 -translate-y-1/2" onClick={() => setVisible((current) => !current)} aria-label={visible ? "Sembunyikan password" : "Tampilkan password"} aria-pressed={visible}>
      {visible ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
    </Button>
  </div>
}



function useStatus() {

  const [status, setStatus] = useState<Status | null>(null)

  const [checked, setChecked] = useState(false)

  const refresh = async (): Promise<Status | null> => {

    try {

      const response = await fetch("/api/dashboard/status", { credentials: "same-origin", cache: "no-store" })

      if (!response.ok) throw new Error("offline")

      const nextStatus = await response.json() as Status
      setStatus(nextStatus)
      return nextStatus

    } catch { setStatus(null); return null } finally { setChecked(true) }

  }

  useEffect(() => { const initial = window.setTimeout(() => void refresh(), 0); const timer = window.setInterval(refresh, 10000); return () => { window.clearTimeout(initial); window.clearInterval(timer) } }, [])

  return { status, checked, refresh }

}



function StatusPill({ online, native = false }: { online: boolean; native?: boolean }) {

  return <Badge variant={online || native ? "default" : "secondary"} className="gap-1.5 rounded-full px-3 py-1"> <span className={`size-1.5 rounded-full ${online || native ? "bg-emerald-400" : "bg-muted-foreground"}`} />{native ? "HP aktif" : online ? "Laptop aktif" : "Laptop offline"}</Badge>

}



export function DashboardPage() {

  const { status, checked, refresh } = useStatus()
  const [phoneStatus, setPhoneStatus] = useState<Awaited<ReturnType<typeof nativeApp.appStatus>> | null>(null)

  useEffect(() => {
    if (!isNativeApp) return
    let active = true
    const update = () => void nativeApp.appStatus().then((value) => { if (active) setPhoneStatus(value) }).catch(() => {})
    update()
    const timer = window.setInterval(update, 30000)
    return () => { active = false; window.clearInterval(timer) }
  }, [])

  const dashboardData = isNativeApp ? phoneStatus : status
  const storage = dashboardData?.storage ?? {}

  const summaryCards = [

    { icon: Activity, title: "Total unduhan", value: dashboardData?.downloads ?? "—", detail: isNativeApp ? "Tersimpan di HP ini" : "Semua platform" },

    { icon: HardDrive, title: "Ruang tersisa", value: dashboardData?.free_gb != null ? `${dashboardData.free_gb} GB` : "—", detail: isNativeApp ? "Penyimpanan HP" : "Drive penyimpanan" },

    { icon: Battery, title: isNativeApp ? "Baterai HP" : "Baterai laptop", value: dashboardData?.battery ?? "—", detail: isNativeApp ? "Perangkat ini" : "Diperbarui saat online" },

    { icon: Wifi, title: "Jaringan", value: dashboardData?.network ?? "—", detail: isNativeApp ? "Koneksi HP" : "Koneksi laptop" },

  ]

  return <BaseLayout title="Beranda" description="Ringkasan bot dan unduhan media kamu.">

    <div className="flex flex-col gap-5 px-4 lg:px-6">

      <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: "easeOut" }}>
      <Card className="arcade-hero overflow-hidden border-4">

        <div className="arcade-cloud" aria-hidden="true"/><div className="arcade-coin" aria-hidden="true">$</div><CardContent className="relative z-10 flex flex-col justify-between gap-6 p-6 sm:flex-row sm:items-center sm:p-8">

          <div className="arcade-copy relative max-w-2xl space-y-3"><div className="flex items-center gap-2"><StatusPill online={!!status?.online} native={isNativeApp} /><span className="text-sm text-white/75">{isNativeApp ? "Unduhan berjalan di HP" : status?.bot ? "Bot Telegram aktif" : checked ? "Menunggu koneksi bot" : "Memeriksa koneksi…"}</span></div><div className="arcade-world-label">WORLD 1-1 // DOWNLOAD BASE</div><h2 className="font-bold">Petualangan media dimulai!</h2><p className="max-w-xl text-sm text-white/75">{isNativeApp ? "Unduhan dan koleksi tersimpan di HP. Fitur Perangkat terhubung ke laptop saat laptop online." : "Kirim tautan untuk mulai mengunduh. Bot berjalan di laptop; aplikasi ini tetap bisa dibuka saat laptop offline."}</p></div>

          <Button variant="secondary" className="shrink-0 gap-2 rounded-xl" onClick={() => isNativeApp ? void nativeApp.appStatus().then(setPhoneStatus) : void refresh()}><RefreshCw className="size-4"/> {isNativeApp ? "Periksa HP" : "Periksa koneksi"}</Button>

        </CardContent>

      </Card>
      </motion.div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

        {summaryCards.map(({icon:Icon,title,value,detail}) => <Card key={title} className="arcade-stat"><CardContent className="flex items-center gap-4 p-5"><div className="rounded-xl bg-primary/10 p-3 text-primary"><Icon className="size-5"/></div><div className="min-w-0"><p className="text-sm text-muted-foreground">{title}</p><p className="truncate text-xl font-semibold">{value}</p><p className="text-xs text-muted-foreground">{detail}</p></div></CardContent></Card>)}

      </div>

      <div><div className="mb-3 flex items-center justify-between"><div><h3 className="font-semibold">Penyimpanan media</h3><p className="text-sm text-muted-foreground">{isNativeApp ? "File baru tersimpan langsung di HP." : status?.drive_online ? "Google Drive tersambung lewat Drive for desktop." : "File tetap tersimpan di laptop sampai Drive for desktop dikonfigurasi."}</p></div><Button variant="ghost" size="sm" onClick={() => isNativeApp ? void nativeApp.appStatus().then(setPhoneStatus) : void refresh()}>Segarkan</Button></div><div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{categories.map((name) => { const Icon = ({ Spotify: Music2, YouTube: Video, TikTok: Play, Instagram: Camera, WhatsApp: Smartphone, Threads: Video, X: Activity } as Record<string, typeof Music2>)[name] ?? Video; const item = storage[name]; return <Card key={name}><CardContent className="p-4"><div className="mb-3 flex items-center justify-between"><span className="text-sm font-medium">{name}</span><Icon className="size-4 text-muted-foreground"/></div><p className="text-2xl font-semibold">{item?.count ?? (isNativeApp ? 0 : "—")}</p><p className="text-xs text-muted-foreground">{item ? `${item.size_mb.toFixed(1)} MB` : isNativeApp ? "Belum ada file" : "Perlu laptop online"}</p></CardContent></Card> })}</div></div>

    </div>

  </BaseLayout>

}



type SongHit = { trackName: string; artistName: string; collectionName?: string; previewUrl?: string }

function SongFinderCard({ match, disabled }: { match: (q:string)=>void; disabled:boolean }) {
  const listener = useRef<AbortController | null>(null)
  const [listening, setListening] = useState(false)
  useEffect(() => () => listener.current?.abort(), [])
  async function recognize() {
    if (listener.current) { listener.current.abort(); return }
    const session = new AbortController()
    listener.current = session
    setListening(true)
    setMessage("Mendengarkan musik selama 8 detik...")
    try {
      const title = await identifySong(session.signal, () => setMessage("Mencocokkan sidik audio..."))
      setMessage("Lagu dikenali: " + title)
      await match(title)
    } catch (error) {
      if (session.signal.aborted) setMessage("Pengenalan dibatalkan.")
      else setMessage(error instanceof Error && error.name === "NotAllowedError" ? "Izinkan mikrofon untuk mengenali lagu." : error instanceof Error ? error.message : "Lagu belum dikenali.")
    } finally { listener.current = null; setListening(false) }
  }
  const [query, setQuery] = useState("")
  const [hits, setHits] = useState<SongHit[]>([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")

  async function search(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const term = query.trim()
    if (!term) return
    setBusy(true)
    setMessage("")
    setHits([])
    try {
      const [lyricsResponse, catalogResponse] = await Promise.all([
        fetch(`https://lrclib.net/api/search?q=${encodeURIComponent(term)}`, { headers: { Accept: "application/json" } }),
        fetch(`https://itunes.apple.com/search?term=${encodeURIComponent(term)}&entity=song&limit=10`, { headers: { Accept: "application/json" } }),
      ])
      if (!lyricsResponse.ok && !catalogResponse.ok) throw new Error("Layanan pencarian lagu sedang tidak tersedia.")
      const lyrics: { trackName?: string; artistName?: string; albumName?: string }[] = lyricsResponse.ok ? await lyricsResponse.json() : []
      const catalog = catalogResponse.ok ? await catalogResponse.json() as { results?: SongHit[] } : { results: [] }
      const combined = new Map<string, SongHit>()
      for (const hit of [...lyrics.map((item) => ({ trackName: item.trackName || "", artistName: item.artistName || "", collectionName: item.albumName })), ...(catalog.results || [])]) {
        if (!hit.trackName || !hit.artistName) continue
        const key = `${hit.trackName.toLocaleLowerCase()}|${hit.artistName.toLocaleLowerCase()}`
        combined.set(key, { ...combined.get(key), ...hit })
      }
      const results = [...combined.values()].slice(0, 10)
      setHits(results)
      setMessage(results.length ? "Cocokkan judul dari katalog lagu dan lirik. Cuplikan tersedia bila ditampilkan." : "Belum ada kecocokan. Coba judul, nama artis, atau potongan lirik yang lebih pendek.")
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Pencarian gagal. Periksa koneksi internet HP.")
    } finally {
      setBusy(false)
    }
  }

  return <Card><CardHeader><CardTitle className="flex items-center gap-2"><Music2 className="size-5 text-primary"/> Cari lagu dari judul atau lirik</CardTitle><CardDescription>Ketik nama lagu, artis, atau beberapa kata lirik. Pencarian ini bisa dipakai publik dan admin tanpa laptop.</CardDescription></CardHeader><CardContent className="space-y-3"><form className="flex gap-2" onSubmit={search}><Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Judul, artis, atau potongan lirik…"/><Button type="submit" disabled={busy}>{busy ? <LoaderCircle className="size-4 animate-spin"/> : <Search className="size-4"/>}<span className="sr-only">Cari lagu</span></Button></form>{message ? <p className="text-sm text-muted-foreground" role="status">{message}</p> : null}{hits.length ? <div className="space-y-3">{hits.map((hit, index) => { const term = `${hit.trackName} ${hit.artistName}`; return <div className="space-y-2 rounded-xl border p-3" key={`${term}-${index}`}><div className="min-w-0"><p className="truncate font-semibold">{hit.trackName}</p><p className="truncate text-sm text-muted-foreground">{hit.artistName}{hit.collectionName ? ` · ${hit.collectionName}` : ""}</p></div>{hit.previewUrl ? <SongPlayer key={hit.previewUrl} src={hit.previewUrl}/> : <p>Cuplikan katalog belum tersedia.</p>}<div className="flex flex-wrap gap-2">{isNativeApp && <Button disabled={disabled} onClick={() => match(term)}>Cari rekaman MP3</Button>}<a className="inline-flex min-h-9 items-center rounded-lg border px-3 text-sm" href={`https://www.youtube.com/results?search_query=${encodeURIComponent(term)}`} target="_blank" rel="noreferrer">Cari di YouTube</a><a className="inline-flex min-h-9 items-center rounded-lg border px-3 text-sm" href={`https://open.spotify.com/search/${encodeURIComponent(term)}`} target="_blank" rel="noreferrer">Cari di Spotify</a></div></div> })}</div> : null}{isNativeApp && <Button variant="outline" disabled={disabled} onClick={() => void recognize()}>{listening ? "Batalkan" : "Kenali musik lewat mikrofon"}</Button>}</CardContent></Card>
}

export function DownloadsPage() {
  const { state } = useLocation()
  const [url, setUrl] = useState(() => typeof state?.sourceUrl === "string" ? state.sourceUrl : "")
  const [mode, setMode] = useState(() => state?.mode === "video" ? "video" : "audio")
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [adminAuthenticated, setAdminAuthenticated] = useState(false)
  const [driveFolderConfigured, setDriveFolderConfigured] = useState(false)
  const [saveToDrive, setSaveToDrive] = useState(false)
  const [preview, setPreview] = useState<{ filename: string; mode: string; media_type: string; preview_url: string; download_url: string; source_url?: string; platform?: string; thumbnail_url?: string; files?: { filename: string; size: number; preview_url: string; download_url: string; media_type: string }[] } | null>(null)

  useEffect(() => {
    if (!isNativeApp) return
    void nativeApp.adminState().then(state => {
      setAdminAuthenticated(state.authenticated)
      setDriveFolderConfigured(state.driveFolderConfigured)
    }).catch(() => { setAdminAuthenticated(false); setDriveFolderConfigured(false) })
  }, [])

  const [tracks, setTracks] = useState<string[]>([])
  const [clips, setClips] = useState<Record<string,string>>({})
  const [playing, setPlaying] = useState<number | null>(null)
  const [preparing, setPreparing] = useState("")
  const matches = useRef(new Map<string, { title: string; url: string }>())
  async function findMatch(query: string) {
    const cached = matches.current.get(query)
    if (cached) return cached
    const hit = await nativeApp.findRecording({query})
    matches.current.set(query, hit)
    return hit
  }
  async function savePlaylist() {
    setBusy(true)
    const remaining: string[] = []
    let saved = 0
    try {
      for (const [index, track] of tracks.entries()) {
        setMessage("Mencocokkan " + (index + 1) + "/" + tracks.length + " · " + track)
        try {
          const hit = await findMatch(track)
          const result = await nativeApp.download({ url: hit.url, mode: "audio", saveToDrive: adminAuthenticated && saveToDrive })
          saved += result.count
        } catch { remaining.push(track) }
      }
      setTracks(remaining)
      window.localStorage.setItem("downloadtir:library-refresh", String(Date.now()))
      setMessage(saved + " lagu tersimpan. " + (remaining.length ? remaining.length + " belum berhasil. Daftar menampilkan lagu untuk dicoba lagi." : "Playlist selesai."))
    } finally { setBusy(false) }
  }

  async function matchRecording(query: string) {
    setPreparing(query)
    setBusy(true)
    setPreview(null)
    setMessage("Mencari rekaman " + query)
    try {
      const hit = await findMatch(query)
      setMessage("Menyiapkan audio " + hit.title)
      const audio = await nativeApp.prepareAudio({ url: hit.url })
      setMode("audio")
      setPreview({ filename: hit.title, mode: "audio", platform: "YouTube", media_type: "audio", preview_url: Capacitor.convertFileSrc(audio.path), download_url: "", source_url: hit.url })
      setPlaying(null)
      setMessage("Rekaman siap diputar di Hasil pratinjau.")
      requestAnimationFrame(() => document.getElementById("recording-preview")?.scrollIntoView({block:"start"}))
    } catch (error) { setMessage(error instanceof Error ? error.message : "Rekaman belum ditemukan.") }
    finally { setBusy(false); setPreparing("") }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    setMessage("")
    setPreview(null)
    try {
      setTracks([])
      setPlaying(null)
      setClips({})
      const spotifyLink = /(?:open\.spotify\.com|spotify\.link)/i.test(url)
      const laptopApi = (window.localStorage.getItem("downloadtir:laptop-api") || "").replace(/\/+$/, "")
      if (isNativeApp && !spotifyLink) {
        if (mode === "audio" && /^(www\.|m\.|music\.)?youtube\.com$|^youtu\.be$/.test(new URL(url).hostname)) {
          const info = await nativeApp.preview({ url })
          const audio = await nativeApp.prepareAudio({ url })
          setPreview({ filename: info.title, mode, media_type: "audio", preview_url: Capacitor.convertFileSrc(audio.path), download_url: "", source_url: url, platform: info.platform })
          setMessage("Rekaman siap diputar.")
          return
        }
        const info = await nativeApp.preview({ url })
        setPreview({ filename: info.title, mode, media_type: info.mediaType === "video" ? "video" : "native", preview_url: info.previewUrl, thumbnail_url: info.thumbnailUrl, download_url: "", source_url: info.sourceUrl, platform: info.platform })
        setMessage("Pratinjau siap. Pilih Simpan untuk menyimpan ke HP.")
        return
      }
      if (isNativeApp && spotifyLink) {
        const path = new URL(url).pathname.match(/(?:^|\/)(track|playlist|album)\/([A-Za-z0-9]{22})\/?$/)
        if (!path) throw new Error("Gunakan tautan lengkap dari open.spotify.com.")
        const response = await CapacitorHttp.get({url: "https://open.spotify.com/embed/" + path[1] + "/" + path[2], responseType: "text", readTimeout: 15000})
        const doc = new DOMParser().parseFromString(String(response.data), "text/html")
        const entity = JSON.parse(doc.querySelector("#__NEXT_DATA__")?.textContent || "{}").props?.pageProps?.state?.data?.entity
        if (!entity) throw new Error("Spotify belum menampilkan data untuk tautan ini.")
        const songs: string[] = path[1] === "track" ? [[entity.title, entity.artists?.map((a: {name:string}) => a.name).join(", ")].filter(Boolean).join(" - ")] :
          (entity.trackList || []).slice(0,100).map((t: {title:string; subtitle:string}) => [t.title, t.subtitle].filter(Boolean).join(" - "))
        if (!songs.length) throw new Error("Daftar lagu publik belum tersedia.")
        const sources = path[1] === "track" ? [entity] : entity.trackList
        setClips(Object.fromEntries(songs.map((song,index) => [song, sources[index]?.audioPreview?.url || ""])))
        setTracks(songs.length > 1 || sources[0]?.audioPreview?.url ? songs : [])
        if (songs.length === 1 && !sources[0]?.audioPreview?.url) await matchRecording(songs[0])
        else setMessage("Pilih lagu untuk mencari rekaman MP3.")
        return
      }
      const response = await fetch("/api/dashboard/preview", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url, mode }) })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.error || "Permintaan gagal")
      setMessage("Menyiapkan hasil untuk pratinjau…")
      let prepared = false
      for (let attempt = 0; attempt < 450; attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 2000))
        const statusResponse = await fetch(`/api/dashboard/preview/status?id=${encodeURIComponent(result.id)}`, { credentials: "same-origin", cache: "no-store" })
        const status = await statusResponse.json().catch(() => ({}))
        if (!statusResponse.ok) throw new Error(status.error || "Gagal membaca status pratinjau.")
        if (status.status === "ready") {
          const toLaptopUrl = (value: string) => isNativeApp && laptopApi ? new URL(value, laptopApi).toString() : value
          const files = Array.isArray(status.files) ? status.files.map((file: { filename: string; size: number; preview_url: string; download_url: string; media_type: string }) => ({ ...file, preview_url: toLaptopUrl(file.preview_url), download_url: toLaptopUrl(file.download_url) })) : undefined
          setPreview({ ...status, preview_url: toLaptopUrl(status.preview_url || ""), download_url: toLaptopUrl(status.download_url || ""), source_url: url, platform: spotifyLink ? "Spotify" : undefined, files })
          setMessage("Pratinjau siap. Periksa hasilnya, lalu unduh ke perangkat ini.")
          prepared = true
          break
        }
        if (status.status === "error") throw new Error(status.error || "Gagal memproses tautan.")
        if (attempt % 5 === 4) setMessage("Sedang mengambil media… proses dapat memerlukan beberapa menit.")
      }
      if (!prepared) setMessage("Masih diproses lebih lama dari biasanya. Coba periksa lagi sebentar.")
    } catch (error) { setMessage(error instanceof Error ? error.message : "Laptop sedang offline.") } finally { setBusy(false) }
  }

  async function savePreview(event: React.MouseEvent<HTMLAnchorElement | HTMLButtonElement>) {
    if (!isNativeApp || !preview) return
    event.preventDefault()
    setBusy(true)
    setMessage(preview.platform === "Spotify" ? "Mengambil hasil SpotDL dari bot laptop…" : "Mengunduh dan menyimpan ke HP…")
    try {
      let count = 0
      const result = await nativeApp.download({ url: preview.source_url || url, mode, platform: preview.platform, saveToDrive: adminAuthenticated && saveToDrive, mediaUrl: preview.platform === "TikTok" ? preview.preview_url : undefined, title: preview.filename })
      count = result.count
      setMessage(`${count} file tersimpan di ${adminAuthenticated && saveToDrive ? "Google Drive" : "HP"}. Pilih Koleksi untuk melihat hasilnya.`)
      const stamp = String(Date.now())
      window.localStorage.setItem("downloadtir:library-refresh", stamp)
      if ("BroadcastChannel" in window) {
        const channel = new BroadcastChannel("downloadtir-library")
        channel.postMessage(stamp)
        channel.close()
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unduhan gagal. Coba tautan lain.")
    } finally {
      setBusy(false)
    }
  }

  return <BaseLayout publicMode title="Unduh" description="Unduh media publik tanpa login, lalu simpan langsung ke perangkat."><div className="grid min-w-0 grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]"><div className="min-w-0 space-y-5 [overflow-wrap:anywhere]"><SongFinderCard disabled={busy} match={matchRecording}/><Card><CardHeader><CardTitle className="flex items-center gap-2"><CloudDownload className="size-5 text-primary"/> Tautan baru</CardTitle><CardDescription>Spotify, YouTube, TikTok, Instagram, Threads, X, dan tautan video.</CardDescription></CardHeader><CardContent><form className="space-y-4" onSubmit={submit}>{adminAuthenticated && isNativeApp ? <div className="rounded-xl border p-3"><p className="mb-2 text-sm font-medium">Penyimpanan admin</p><div className="flex gap-2"><Button type="button" size="sm" variant={!saveToDrive?"default":"outline"} onClick={()=>setSaveToDrive(false)}>Perangkat HP</Button><Button type="button" size="sm" variant={saveToDrive?"default":"outline"} onClick={()=>setSaveToDrive(true)}>Google Drive</Button></div>{saveToDrive ? <div className="mt-3 space-y-2"><p className="text-xs text-muted-foreground">{driveFolderConfigured ? "Folder Drive sudah dipilih. File admin akan disimpan di sana." : "Pilih folder Google Drive. Pastikan aplikasi Drive sudah terpasang dan akun sudah masuk."}</p><Button type="button" size="sm" variant="outline" onClick={async()=>{try{await nativeApp.chooseDriveFolder();setDriveFolderConfigured(true);setMessage("Folder Google Drive tersambung untuk unduhan admin.")}catch(error){setMessage(error instanceof Error?error.message:"Gagal memilih folder Google Drive.")}}}>Pilih folder Drive</Button></div>:null}</div>:null}<Input value={url} onChange={e => setUrl(e.target.value)} placeholder="Tempel tautan di sini…" type="url" required className="h-12 rounded-xl"/><div className="flex flex-wrap gap-2">{[["audio","Audio MP3"],["video","Video"]].map(([id,label])=><Button key={id} type="button" variant={mode===id?"default":"outline"} onClick={()=>setMode(id)} className="rounded-xl">{label}</Button>)}</div><Button type="submit" disabled={busy} className="w-full rounded-xl" size="lg">{busy?<><LoaderCircle className="mr-2 size-4 animate-spin"/> Memproses…</>:<><Link2 className="mr-2 size-4"/> Cari pratinjau</>}</Button>{message&&<p className="text-sm text-muted-foreground" role="status">{message}</p>}</form></CardContent></Card>{tracks.length > 0 && <Card><CardHeader><CardTitle>Playlist ({tracks.length})</CardTitle></CardHeader><CardContent className="grid min-w-0 grid-cols-1 gap-2"><Button disabled={busy || (saveToDrive && !driveFolderConfigured)} onClick={() => void savePlaylist()}>Simpan daftar MP3 {saveToDrive ? "ke Drive" : "ke HP"}</Button>{tracks.map((track,index) => (
        <div key={index} className="min-w-0 space-y-2 rounded-lg border p-3">
          <p className="break-words font-medium">{track}</p>
          {playing === index && clips[track] && <SongPlayer key={track} autoPlay src={clips[track]} onError={() => setClips(current => ({...current,[track]:""}))}/>}
          <div className="flex flex-wrap gap-2">
            {clips[track] && <Button variant="outline" onClick={() => setPlaying(playing === index ? null : index)}>{playing === index ? "Tutup cuplikan" : "Putar cuplikan"}</Button>}
            <Button variant="outline" disabled={busy} onClick={() => { setPlaying(null); void matchRecording(track) }}>{preparing === track ? "Menyiapkan audio..." : "Dengarkan versi MP3"}</Button>
          </div>
        </div>
      ))}</CardContent></Card>}{preview&&<Card id="recording-preview"><CardHeader><CardTitle className="flex items-center gap-2"><Play className="size-5 text-primary"/> Hasil pratinjau {preview.files && preview.files.length > 1 ? `· ${preview.files.length} lagu` : ""}</CardTitle><CardDescription className="break-all">{preview.filename}</CardDescription></CardHeader><CardContent className="space-y-4">{preview.media_type === "native" ? <div className="space-y-3 rounded-xl border bg-card p-4">{preview.thumbnail_url ? <img className="max-h-64 w-full rounded-lg object-cover" alt={`Sampul ${preview.filename}`} src={preview.thumbnail_url} referrerPolicy="no-referrer"/> : null}<p className="text-sm font-medium">{preview.platform} · {mode === "audio" ? "Audio MP3" : "Video"}</p><p className="break-all text-xs text-muted-foreground">{preview.source_url}</p><p className="text-sm text-muted-foreground">Periksa judul dan gambar ini sebelum menyimpan.</p></div> : <div className="space-y-3">{preview.media_type === "audio" ? <SongPlayer key={preview.preview_url} src={preview.preview_url} autoPlay={isNativeApp}/> : preview.media_type === "image" ? <img className="max-h-[65vh] w-full object-contain" alt={preview.filename} src={preview.preview_url}/> : <video className="max-h-[65vh] w-full" controls playsInline preload="metadata" src={preview.preview_url}/>} {preview.files && preview.files.length > 1 ? <div className="max-h-56 overflow-auto rounded-xl border p-3 text-sm"><p className="mb-2 font-medium">Isi playlist · {preview.files.length} lagu</p>{preview.files.map((file,index)=><p key={`${file.filename}-${index}`} className="truncate py-1 text-muted-foreground">{index+1}. {file.filename}</p>)}</div> : null}</div>}{isNativeApp ? <Button type="button" disabled={busy || (preview.platform === "Spotify" && !preview.download_url) || (saveToDrive && adminAuthenticated && !driveFolderConfigured)} className="w-full" onClick={savePreview}><Download className="mr-2 size-4"/> Simpan {preview.platform === "Spotify" && preview.files?.length ? `${preview.files.length} lagu` : "hasil"} {adminAuthenticated && saveToDrive ? "ke Google Drive" : "ke HP"}</Button> : <a className="inline-flex min-h-11 w-full items-center justify-center rounded-xl bg-primary px-4 py-2 text-sm font-medium text-primary-foreground" href={preview.download_url} download={preview.filename}><Download className="mr-2 size-4"/> Unduh ke perangkat ini</a>}<p className="text-xs text-muted-foreground">{preview.platform === "Spotify" ? "Bot laptop memakai SpotDL untuk mencocokkan track. Hubungan laptop diperlukan selama proses." : isNativeApp ? adminAuthenticated && saveToDrive ? "File admin akan disimpan pada folder Drive yang dipilih." : "File publik disimpan di HP; video dan foto juga tampil di Galeri." : "Di HP, file masuk ke folder Unduhan browser. Hasil tersedia juga di Koleksi server."}</p></CardContent></Card>}</div><Card><CardHeader><CardTitle>Alur unduhan</CardTitle><CardDescription>{isNativeApp ? "Tautan media diproses di HP. Judul Spotify dicocokkan dengan rekaman YouTube." : "Laptop perlu online untuk menyiapkan media."}</CardDescription></CardHeader><CardContent className="space-y-4 text-sm"><div className="flex gap-3"><span className="grid size-7 shrink-0 place-items-center rounded-full bg-primary/10 text-primary">1</span><p>Tempel tautan dan pilih audio atau video.</p></div><div className="flex gap-3"><span className="grid size-7 shrink-0 place-items-center rounded-full bg-primary/10 text-primary">2</span><p>Pratinjau muncul di bawah form sebelum disimpan.</p></div><div className="flex gap-3"><span className="grid size-7 shrink-0 place-items-center rounded-full bg-primary/10 text-primary">3</span><p>{isNativeApp ? "Simpan file di HP; video dan foto terdaftar di Galeri." : "Unduh ke perangkat ini; hasilnya tercatat di koleksi server."}</p></div></CardContent></Card></div></BaseLayout>

}



type MediaItem = {
  name: string
  category: string
  storage_category: string
  relative_path: string
  media_type: "Audio" | "Video" | "Pictures"
  size: number
  modified: string
  download_url: string
}

function formatBytes(bytes: number) {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function LibraryPage() {
  const [items, setItems] = useState<MediaItem[]>([])
  const [history, setHistory] = useState<DownloadEvent[]>([])
  const [phase, setPhase] = useState<"checking" | "login" | "setup" | "ready" | "offline">("checking")
  const [password, setPassword] = useState("")
  const [message, setMessage] = useState("")
  const [category, setCategory] = useState("Semua")
  const [mediaType, setMediaType] = useState("Semua")
  const [driveOnline, setDriveOnline] = useState(false)
  const [query, setQuery] = useState("")
  const [busy, setBusy] = useState(false)

  async function refresh() {
    try {
      if (isNativeApp) {
        const result = await nativeApp.listMedia()
        const localItems: MediaItem[] = result.items.map((item) => ({
          name: item.name,
          category: item.category,
          storage_category: "HP",
          relative_path: item.id,
          media_type: item.mediaType,
          size: item.size,
          modified: new Date(item.modified).toISOString(),
          download_url: item.uri,
        }))
        setItems(localItems)
        setHistory(result.history.map((item) => ({ user_id: "HP", username: "Unduhan HP", action: `Tersimpan · ${item.name}`, detail: item.sourceUrl, time: new Date(item.modified).toLocaleString("id-ID") })))
        setDriveOnline(false)
        setPhase("ready")
        setMessage("")
        return
      }
      const response = await fetch("/api/dashboard/history", { credentials: "same-origin", cache: "no-store" })
      const result = await response.json().catch(() => ({}))
      if (response.status === 401) { setPhase("login"); setMessage(""); return }
      if (response.status === 503) { setPhase("setup"); setMessage(result.error || "Atur kata sandi panel di konfigurasi bot."); return }
      if (!response.ok) throw new Error(result.error || "Bot belum tersambung.")
      setItems(result.items || [])
      setHistory(result.history || [])
      setDriveOnline(Boolean(result.storage?.drive_online))
      setPhase("ready")
      setMessage("")
    } catch {
      setPhase("offline")
      setMessage("Bot atau server laptop belum aktif. Riwayat lokal akan muncul saat bot tersambung.")
    }
  }

  useEffect(() => {
    const initial = window.setTimeout(() => void refresh(), 0)
    const timer = window.setInterval(() => void refresh(), 15000)
    const onStorage = (event: StorageEvent) => { if (event.key === "downloadtir:library-refresh") void refresh() }
    window.addEventListener("storage", onStorage)
    const channel = "BroadcastChannel" in window ? new BroadcastChannel("downloadtir-library") : null
    if (channel) channel.onmessage = () => void refresh()
    return () => { window.clearTimeout(initial); window.clearInterval(timer); window.removeEventListener("storage", onStorage); channel?.close() }
  }, [])

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setMessage("")
    try {
      const response = await fetch("/api/dashboard/login", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.error || "Gagal masuk ke panel.")
      setPassword("")
      await refresh()
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Gagal masuk ke panel.")
    } finally {
      setBusy(false)
    }
  }

  async function deleteItem(item: MediaItem) {
    if (!window.confirm(`Hapus permanen “${item.name}” dari penyimpanan ${item.storage_category.startsWith("Legacy:") ? "lama laptop" : item.storage_category}?`)) return
    setBusy(true)
    setMessage("")
    try {
      if (isNativeApp) {
        await nativeApp.deleteMedia({ id: item.relative_path })
        setItems((current) => current.filter((candidate) => candidate.relative_path !== item.relative_path))
        setHistory((current) => current.filter((event) => !event.action.includes(item.name)))
        setMessage(`File “${item.name}” dihapus dari HP.`)
        return
      }
      const response = await fetch("/api/dashboard/delete", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ category: item.storage_category, name: item.relative_path }) })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.error || "File gagal dihapus.")
      setItems((current) => current.filter((candidate) => !(candidate.storage_category === item.storage_category && candidate.relative_path === item.relative_path)))
      setMessage(`File “${item.name}” sudah dihapus.`)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "File gagal dihapus.")
    } finally {
      setBusy(false)
    }
  }

  const visibleItems = items.filter((item) =>
    (category === "Semua" || item.category === category) && (mediaType === "Semua" || item.media_type === mediaType) && item.name.toLowerCase().includes(query.toLowerCase()),
  )
  const totalBytes = items.reduce((sum, item) => sum + item.size, 0)

  if (phase !== "ready") {
    return <BaseLayout title="Koleksi" description="Riwayat media yang pernah tersimpan oleh bot.">
      <div className="px-4 lg:px-6">
        <Card className="mx-auto max-w-xl">
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><LockKeyhole className="size-5 text-primary" /> Koleksi DownloadTIR</CardTitle>
            <CardDescription>File lama tetap tampil. File baru dapat tersinkron ke Google Drive for desktop agar bisa dibuka dari HP.</CardDescription>
          </CardHeader>
          <CardContent>
            {phase === "checking" ? <p className="text-muted-foreground">Memeriksa bot dan koleksi lokal...</p> : null}
            {phase === "offline" ? <div className="space-y-4"><p className="text-sm text-muted-foreground">{message}</p><Button variant="outline" onClick={() => void refresh()}><RefreshCw className="mr-2 size-4" /> Coba lagi</Button></div> : null}
            {phase === "setup" ? <div className="space-y-3"><p className="text-sm text-muted-foreground">{message}</p><p className="text-sm">Tambahkan <code>DASHBOARD_PASSWORD=kata_sandi_pilihanmu</code> ke <code>C:\Downloader\bot\.env</code>, lalu mulai ulang bot.</p></div> : null}
            {phase === "login" ? <form onSubmit={login} className="space-y-3"><label htmlFor="dashboard-password" className="text-sm font-medium">Kata sandi panel</label><PasswordField value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Masukkan kata sandi dari file .env" /><Button type="submit" disabled={busy} className="w-full">{busy ? <><LoaderCircle className="mr-2 size-4 animate-spin" /> Memeriksa...</> : "Masuk ke koleksi"}</Button>{message ? <p className="text-sm text-destructive" role="status">{message}</p> : null}</form> : null}
          </CardContent>
        </Card>
      </div>
    </BaseLayout>
  }

  return <BaseLayout title="Koleksi" description="Riwayat file yang pernah diunduh. Pilih Simpan untuk mengunduhnya ke HP.">
    <div className="space-y-5 px-4 lg:px-6">
      <div className="grid gap-3 sm:grid-cols-3">
        <Card><CardContent className="flex items-center gap-3 p-4"><FolderOpen className="size-5 text-primary" /><div><p className="text-xs text-muted-foreground">File tersimpan</p><p className="text-xl font-bold">{items.length}</p></div></CardContent></Card>
        <Card><CardContent className="flex items-center gap-3 p-4"><HardDrive className="size-5 text-primary" /><div><p className="text-xs text-muted-foreground">Total ukuran</p><p className="text-xl font-bold">{formatBytes(totalBytes)}</p></div></CardContent></Card>
        <Card><CardContent className="flex items-center gap-3 p-4"><Clock3 className="size-5 text-primary" /><div><p className="text-xs text-muted-foreground">Sumber riwayat</p><p className="text-base font-bold">{isNativeApp ? "Penyimpanan HP" : driveOnline ? "Google Drive tersambung" : "Folder laptop"}</p></div></CardContent></Card>
      </div>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-2">{["Semua", ...categories].map((name) => <Button key={name} size="sm" variant={category === name ? "default" : "outline"} onClick={() => setCategory(name)}>{name}</Button>)}</div>
        <div className="flex gap-2"><div className="relative min-w-0 flex-1 sm:w-64"><Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" /><Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Cari media..." className="pl-9" /></div><Button variant="outline" size="icon" aria-label="Segarkan riwayat" onClick={() => void refresh()}><RefreshCw className="size-4" /></Button></div>
      </div>
      <div className="flex flex-wrap gap-2">{["Semua", "Audio", "Video", "Pictures"].map((name) => <Button key={name} size="sm" variant={mediaType === name ? "default" : "outline"} onClick={() => setMediaType(name)}>{name === "Pictures" ? "Foto" : name}</Button>)}</div>
      <Card><CardHeader><CardTitle>Riwayat unduhan</CardTitle><CardDescription>File baru muncul di daftar Koleksi setelah proses unduh selesai.</CardDescription></CardHeader><CardContent className="space-y-3">{history.length ? history.map((event,index)=><div key={`${event.user_id}-${event.time}-${index}`} className="rounded-lg border p-3"><div className="flex flex-wrap items-center justify-between gap-2"><p className="font-bold">{event.username === "Pengguna web" || event.username === "Pengguna web (tanpa login)" ? event.username : event.username ? `@${event.username}` : `ID ${event.user_id}`}</p><span className="text-xs text-muted-foreground">{event.time}</span></div><p className="text-sm">{event.action}</p>{event.detail ? <p className="break-all text-xs text-muted-foreground">{event.detail}</p> : null}</div>) : <p className="text-sm text-muted-foreground">Belum ada riwayat. Unduhan publik akan tercatat di sini setelah tombol Unduh ditekan.</p>}</CardContent></Card>
      {message ? <p className="text-sm text-muted-foreground" role="status">{message}</p> : null}
      {visibleItems.length ? <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{visibleItems.map((item) => {
        const ext = item.name.split(".").pop()?.toLowerCase()
        const Icon = ["mp3", "m4a", "aac", "wav", "ogg"].includes(ext || "") ? FileAudio : ["jpg", "jpeg", "png", "webp"].includes(ext || "") ? Camera : FileVideo
        return <Card key={`${item.storage_category}-${item.relative_path}-${item.modified}`} className="transition-transform hover:-translate-y-1"><CardContent className="flex min-w-0 items-center gap-3 p-4"><div className="rounded-md bg-primary/15 p-3 text-primary"><Icon className="size-5" /></div><div className="min-w-0 flex-1"><p className="truncate font-bold" title={item.name}>{item.name}</p><p className="text-sm text-muted-foreground">{item.media_type === "Pictures" ? "Foto" : item.media_type} · {item.category} · {formatBytes(item.size)}</p><p className="text-xs text-muted-foreground">{new Date(item.modified).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" })}</p></div>{isNativeApp ? <Button type="button" variant="outline" size="icon" aria-label={`Buka ${item.name}`} title="Buka file" onClick={() => void nativeApp.openMedia({ id: item.relative_path })}><Eye className="size-4" /></Button> : <a href={item.download_url} download aria-label={`Simpan ${item.name} ke perangkat`} title="Unduh" className="grid size-10 shrink-0 place-items-center rounded-md border-2 border-foreground bg-primary text-primary-foreground shadow-[0_3px_0_var(--arcade-shadow)] hover:-translate-y-0.5"><Download className="size-4" /></a>}<Button type="button" variant="outline" size="icon" disabled={busy} aria-label={`Hapus ${item.name}`} title="Hapus file" onClick={() => void deleteItem(item)}><Trash2 className="size-4 text-destructive" /></Button></CardContent></Card>
      })}</div> : <Card><CardContent className="p-8 text-center"><FolderOpen className="mx-auto mb-3 size-8 text-muted-foreground" /><p className="font-bold">Belum ada file di kategori ini</p><p className="text-sm text-muted-foreground">File lama yang masih tersimpan di folder bot akan muncul otomatis.</p></CardContent></Card>}
    </div>
  </BaseLayout>
}

type AdminUser = { id: string; username: string; first_seen: string; last_seen: string; downloads: number }
type DownloadEvent = { user_id: string; username: string; action: string; detail: string; time: string }

export function UsersPage() {
  const [users, setUsers] = useState<AdminUser[]>([])
  const [events, setEvents] = useState<DownloadEvent[]>([])
  const [downloads, setDownloads] = useState(0)
  const [phase, setPhase] = useState<"checking" | "login" | "setup" | "ready" | "offline">("checking")
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")

  async function refresh() {
    try {
      if (isNativeApp) {
        const admin = await nativeApp.adminState()
        if (!admin.authenticated) { setPhase(admin.configured ? "login" : "setup"); return }
        const result = await nativeApp.listMedia()
        const ordered = [...result.history].sort((a, b) => a.modified - b.modified)
        setUsers(ordered.length ? [{ id: "local", username: "Admin HP", first_seen: new Date(ordered[0].modified).toLocaleString("id-ID"), last_seen: new Date(ordered[ordered.length - 1].modified).toLocaleString("id-ID"), downloads: ordered.length }] : [])
        setEvents(result.history.map((item) => ({ user_id: "HP", username: "Unduhan HP", action: `Tersimpan · ${item.name}`, detail: item.sourceUrl, time: new Date(item.modified).toLocaleString("id-ID") })))
        setDownloads(result.items.length)
        setPhase("ready")
        setMessage("")
        return
      }
      const response = await fetch("/api/dashboard/users", { credentials: "same-origin", cache: "no-store" })
      const result = await response.json().catch(() => ({}))
      if (response.status === 401) { setPhase("login"); return }
      if (response.status === 503) { setPhase("setup"); setMessage(result.error || "Atur kata sandi panel di .env."); return }
      if (!response.ok) throw new Error(response.status === 404 ? "Mulai ulang bot agar riwayat admin tersedia." : result.error || "Bot belum tersambung.")
      setUsers(result.users || [])
      setEvents(result.history || [])
      setDownloads(result.downloads || 0)
      setPhase("ready")
      setMessage("")
    } catch (error) {
      setPhase("offline")
      setMessage(error instanceof Error ? error.message : "Server bot belum aktif.")
    }
  }

  useEffect(() => { const timer = window.setTimeout(() => void refresh(), 0); return () => window.clearTimeout(timer) }, [])

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setMessage("")
    try {
      if (isNativeApp) {
        await nativeApp.loginAdmin({ password })
        setPassword("")
        await refresh()
        return
      }
      const response = await fetch("/api/dashboard/login", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }) })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.error || "Gagal masuk ke panel.")
      setPassword("")
      await refresh()
    } catch (error) { setMessage(error instanceof Error ? error.message : "Gagal masuk ke panel.") } finally { setBusy(false) }
  }

  if (phase !== "ready") return <BaseLayout title="Riwayat pengguna" description="Data penggunaan hanya dapat dilihat admin."><div className="px-4 lg:px-6"><Card className="mx-auto max-w-xl"><CardHeader><CardTitle className="flex items-center gap-2"><LockKeyhole className="size-5 text-primary" /> Riwayat admin</CardTitle><CardDescription>Hanya admin panel yang dapat membuka data unduhan.</CardDescription></CardHeader><CardContent>
    {phase === "checking" ? <p className="text-muted-foreground">Memeriksa sesi admin...</p> : null}
    {phase === "offline" || phase === "setup" ? <div className="space-y-3"><p className="text-sm text-muted-foreground">{message}</p>{phase === "offline" ? <Button variant="outline" onClick={() => void refresh()}><RefreshCw className="mr-2 size-4" /> Coba lagi</Button> : <p className="text-sm">Atur <code>DASHBOARD_PASSWORD</code> pada <code>C:\Downloader\bot\.env</code>, lalu mulai ulang bot.</p>}</div> : null}
    {phase === "login" ? <form onSubmit={login} className="space-y-3"><PasswordField value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Kata sandi admin" /><Button type="submit" disabled={busy} className="w-full">{busy ? "Memeriksa..." : "Masuk sebagai admin"}</Button>{message ? <p className="text-sm text-destructive" role="status">{message}</p> : null}</form> : null}
  </CardContent></Card></div></BaseLayout>

  return <BaseLayout title="Riwayat pengguna" description={isNativeApp ? "Aktivitas unduhan yang tersimpan di HP ini. Hanya terlihat oleh admin aplikasi." : "Ringkasan pengguna Telegram dan unduhan terbaru. Hanya terlihat oleh admin."}><div className="space-y-5 px-4 lg:px-6">
    <div className="grid gap-3 sm:grid-cols-3"><Card><CardContent className="flex items-center gap-3 p-4"><UsersRound className="size-5 text-primary" /><div><p className="text-xs text-muted-foreground">{isNativeApp ? "Perangkat tercatat" : "Pengguna Telegram"}</p><p className="text-xl font-bold">{users.length}</p></div></CardContent></Card><Card><CardContent className="flex items-center gap-3 p-4"><Download className="size-5 text-primary" /><div><p className="text-xs text-muted-foreground">Total unduhan</p><p className="text-xl font-bold">{downloads}</p></div></CardContent></Card><Card><CardContent className="flex items-center gap-3 p-4"><History className="size-5 text-primary" /><div><p className="text-xs text-muted-foreground">Detail tersimpan</p><p className="text-xl font-bold">{events.length}</p></div></CardContent></Card></div>
    <div className="flex items-center justify-between gap-3"><p className="text-sm text-muted-foreground">Rincian tiap unduhan mulai dicatat setelah fitur ini aktif; data lama tetap terlihat sebagai total pengguna dan hitungan unduhan.</p><Button variant="outline" size="icon" aria-label="Segarkan riwayat pengguna" onClick={() => void refresh()}><RefreshCw className="size-4" /></Button></div>
    <div className="grid gap-5 xl:grid-cols-2"><Card><CardHeader><CardTitle>{isNativeApp ? "Aktivitas di HP ini" : "Pengguna"}</CardTitle><CardDescription>{isNativeApp ? "Riwayat lokal tidak dikirim ke server." : "ID Telegram, jumlah unduhan, dan terakhir aktif."}</CardDescription></CardHeader><CardContent className="space-y-3">{users.length ? users.map((user) => <div key={user.id} className="flex min-w-0 items-center gap-3 rounded-lg border p-3"><div className="grid size-10 shrink-0 place-items-center rounded-full bg-primary/15 text-primary"><UsersRound className="size-5" /></div><div className="min-w-0 flex-1"><p className="truncate font-bold">{user.username ? `@${user.username}` : "Tanpa username"}</p><p className="truncate text-xs text-muted-foreground">{isNativeApp ? `${user.downloads} unduhan di perangkat ini` : `ID ${user.id} · ${user.downloads} unduhan`}</p><p className="text-xs text-muted-foreground">Aktif {user.last_seen || "—"}</p></div><Badge variant="secondary">{user.downloads}</Badge></div>) : <p className="py-6 text-center text-muted-foreground">Belum ada pengguna yang tercatat.</p>}</CardContent></Card>
      <Card><CardHeader><CardTitle>Unduhan terbaru</CardTitle><CardDescription>{isNativeApp ? "File dan riwayat tersimpan di HP ini." : "Riwayat lengkap tersimpan di laptop."}</CardDescription></CardHeader><CardContent className="space-y-3">{events.length ? events.map((item, index) => <div key={`${item.user_id}-${item.time}-${index}`} className="rounded-lg border p-3"><div className="flex flex-wrap items-center justify-between gap-2"><p className="font-bold">{item.username ? `@${item.username}` : `ID ${item.user_id}`}</p><span className="text-xs text-muted-foreground">{item.time}</span></div><p className="text-sm">{item.action}</p>{item.detail ? <p className="break-all text-xs text-muted-foreground">{item.detail}</p> : null}</div>) : <p className="py-6 text-center text-muted-foreground">Belum ada rincian unduhan baru.</p>}</CardContent></Card>
    </div>
  </div></BaseLayout>
}

export function DevicePage() {
  const {status,checked,refresh}=useStatus()
  const [result,setResult]=useState<{title:string;detail:string}|null>(null)
  const deviceActions = [
    {icon:Monitor,label:"Layar & live",kind:"screen"},
    {icon:Camera,label:"Kamera CCTV",kind:"camera"},
    {icon:Battery,label:"Daya",kind:"battery"},
    {icon:Wifi,label:"Jaringan",kind:"network"},
  ]
  async function runAction(kind:string,label:string) {
    if (kind === "screen" || kind === "camera") {
      const endpoint = `/api/dashboard/live?source=${kind === "screen" ? "screen" : "cam"}`
      const base = isNativeApp ? (window.localStorage.getItem("downloadtir:laptop-api") || "").replace(/\/+$/, "") : ""
      window.open(`${base}${endpoint}`, "_blank", "noopener,noreferrer")
      return
    }
    if (kind === "network") {
      try {
        const response = await fetch("/api/dashboard/network", { credentials: "same-origin", cache: "no-store" })
        const info = await response.json().catch(() => ({}))
        if (!response.ok) throw new Error(info.error || (response.status === 401 ? "Masuk sebagai admin dulu untuk melihat detail jaringan." : "Gagal membaca jaringan laptop."))
        const detail = [`Jenis: ${info.connection_type || "—"}`, `Jaringan: ${info.network_name || "—"}`, `IP lokal: ${info.local_ip || "—"}`, `Sinyal Wi-Fi: ${info.signal || "—"}`, `Kecepatan link terima/kirim: ${info.receive_mbps || info.adapter_speed || "—"} / ${info.transmit_mbps || info.adapter_speed || "—"}${info.adapter_speed && info.adapter_speed !== "-" ? "" : " Mbps"}`, info.speed_note || ""].filter(Boolean).join("\n")
        setResult({title:"Detail jaringan laptop",detail})
      } catch (error) {
        setResult({title:"Detail jaringan laptop",detail:error instanceof Error ? error.message : "Gagal membaca jaringan laptop."})
      }
      return
    }
    const latest = await refresh()
    setResult({title:`${label} laptop`,detail:latest?.battery || "Informasi baterai tidak tersedia."})
  }
  return <BaseLayout title="Perangkat" description="Pantau status laptop dan buka kontrol live saat bot aktif."><div className="space-y-4 px-4 lg:px-6"><Card><CardContent className="flex flex-wrap items-center justify-between gap-4 p-5"><div className="flex items-center gap-3"><div className="rounded-xl bg-primary/10 p-3 text-primary"><LaptopMinimal className="size-5"/></div><div><p className="font-medium">Laptop DownloadTIR</p><p className="text-sm text-muted-foreground">{status?.network??"Menunggu koneksi dari laptop"}</p></div></div><StatusPill online={!!status?.online}/></CardContent></Card><div className="grid gap-3 sm:grid-cols-2">{deviceActions.map(({icon:Icon,label,kind})=><Card key={label}><CardContent className="flex items-center justify-between gap-3 p-5"><div className="flex items-center gap-3"><Icon className="size-5 text-primary"/><span className="font-medium">{label}</span></div><Button size="sm" variant="outline" disabled={!status?.online} onClick={()=>runAction(kind,label)}>{kind === "screen" || kind === "camera" ? "Buka" : "Lihat hasil"}</Button></CardContent></Card>)}</div>{result&&<Card><CardHeader><CardTitle>{result.title}</CardTitle><CardDescription>Informasi terbaru dari laptop yang terhubung.</CardDescription></CardHeader><CardContent className="flex flex-wrap items-center justify-between gap-3"><p className="whitespace-pre-line text-sm">{result.detail}</p><Button size="sm" variant="outline" onClick={()=>void refresh()}><RefreshCw className="mr-2 size-4"/> Segarkan</Button></CardContent></Card>}{checked&&!status?.online&&<p className="text-sm text-muted-foreground">Aplikasi tetap terbuka saat laptop mati. Nyalakan laptop dan bot untuk mengaktifkan kontrol perangkat.</p>}</div></BaseLayout>
}



export function SettingsPage() {
  const [soundEnabled, setSoundEnabled] = useState(() => window.localStorage.getItem("downloadtir:sound") === "on")
  const [laptopApi, setLaptopApi] = useState(() => window.localStorage.getItem("downloadtir:laptop-api") || "")
  const [laptopPassword, setLaptopPassword] = useState("")
  const [apiSaved, setApiSaved] = useState(false)
  const [apiMessage, setApiMessage] = useState("")
  function toggleSound() {
    const next = !soundEnabled
    window.localStorage.setItem("downloadtir:sound", next ? "on" : "off")
    setSoundEnabled(next)
  }
  return <BaseLayout title="Pengaturan" description="Preferensi aplikasi DownloadTIR."><div className="space-y-4 px-4 lg:px-6">
    {!isNativeApp ? <Card><CardHeader><CardTitle>Aplikasi HP</CardTitle><CardDescription>Tambahkan DownloadTIR ke layar utama untuk membuka seperti aplikasi.</CardDescription></CardHeader><CardContent><p className="text-sm text-muted-foreground">Gunakan menu browser lalu pilih “Tambahkan ke layar utama”. Ikon DownloadTIR akan muncul di HP.</p></CardContent></Card> : <Card><CardHeader><CardTitle>Koneksi laptop</CardTitle><CardDescription>Opsional. Dipakai hanya untuk fitur Perangkat saat HP dan laptop di jaringan Wi-Fi yang sama.</CardDescription></CardHeader><CardContent className="space-y-3"><Input value={laptopApi} onChange={(event) => { setLaptopApi(event.target.value); setApiSaved(false) }} placeholder="http://alamat-ip-laptop:8090" inputMode="url"/><Input type="password" value={laptopPassword} onChange={(event) => setLaptopPassword(event.target.value)} placeholder="Kata sandi admin bot (untuk fitur Perangkat)" autoComplete="current-password"/><p className="text-sm text-muted-foreground">Masukkan alamat IPv4 laptop, misalnya <code>http://192.168.1.20:8090</code>, dan kata sandi admin bot. Kata sandi hanya dipakai untuk masuk dan tidak disimpan. Unduh, koleksi, dan riwayat di APK tetap tersimpan di HP.</p><Button variant="outline" onClick={async () => { const value = laptopApi.trim().replace(/\/+$/, ""); window.localStorage.setItem("downloadtir:laptop-api", value); setLaptopApi(value); if (!value || !laptopPassword) { setApiSaved(Boolean(value)); setApiMessage(value ? "Alamat tersimpan. Masukkan kata sandi admin bot untuk mengaktifkan kontrol Perangkat." : "Masukkan alamat laptop terlebih dahulu."); return } try { const response = await fetch("/api/dashboard/login", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: laptopPassword }) }); const result = await response.json().catch(() => ({})); if (!response.ok) throw new Error(result.error || "Login bot gagal."); setApiSaved(true); setApiMessage("Laptop terhubung untuk kontrol Perangkat."); setLaptopPassword("") } catch (error) { setApiSaved(false); setApiMessage(error instanceof Error ? error.message : "Laptop belum bisa dihubungi. Periksa Wi-Fi dan alamat IP.") } }}>{apiSaved ? "Koneksi tersimpan" : "Simpan dan hubungkan"}</Button>{apiMessage ? <p className="text-sm text-muted-foreground" role="status">{apiMessage}</p> : null}</CardContent></Card>}
    <Card><CardHeader><CardTitle>Efek suara</CardTitle><CardDescription>Suara pendek saat tombol aplikasi ditekan. Pengaturan ini tersimpan di perangkat ini.</CardDescription></CardHeader><CardContent><Button onClick={toggleSound} variant={soundEnabled ? "default" : "outline"}>{soundEnabled ? <><Volume2 className="mr-2 size-4" /> Suara aktif</> : <><VolumeX className="mr-2 size-4" /> Suara mati</>}</Button></CardContent></Card>
    {!isNativeApp ? <Card><CardHeader><CardTitle>Sinkron Google Drive</CardTitle><CardDescription>Memerlukan Google Drive for desktop di laptop.</CardDescription></CardHeader><CardContent className="space-y-2 text-sm text-muted-foreground"><p>Masuk ke Google Drive for desktop, lalu tambahkan <code>GOOGLE_DRIVE_ROOT</code> ke <code>C:\Downloader\bot\.env</code> dengan lokasi folder Drive yang tersambung, misalnya <code>G:\My Drive</code>.</p><p>File baru akan masuk ke <code>DownloadTIR/Audio</code>, <code>DownloadTIR/Video</code>, atau <code>DownloadTIR/Pictures</code> dan dipisah lagi berdasarkan platform. Setelah sinkron selesai, file di Google Drive bisa diunduh saat laptop mati.</p></CardContent></Card> : <Card><CardHeader><CardTitle>Penyimpanan HP</CardTitle><CardDescription>File APK disimpan langsung pada perangkat ini.</CardDescription></CardHeader><CardContent className="text-sm text-muted-foreground">Unduhan audio masuk ke folder Musik DownloadTIR. Video dan foto masuk ke media DownloadTIR di penyimpanan HP supaya bisa ditemukan dari pemutar media dan Galeri.</CardContent></Card>}</div></BaseLayout>
}
