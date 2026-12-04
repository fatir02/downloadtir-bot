import { useEffect, useRef, useState } from "react"
import { Capacitor } from "@capacitor/core"
import { ArrowLeft, ArrowRight, AudioLines, Clock, Download, FileAudio, FileImage, FileVideo, Gauge, LockKeyhole, Play, Scissors, Volume2 } from "lucide-react"
import { Link, useParams } from "react-router-dom"
import { BaseLayout } from "@/components/layouts/base-layout"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { isNativeApp, nativeApp, type StatusMedia, type ToolMedia, type VaultMedia } from "@/lib/native-app"
import { mediaSize } from "@/lib/utils"

const toolGroups = [
  { label: "Video", tools: [
    { id: "trim-video", label: "Potong video", description: "Simpan bagian video sebagai MP4.", Icon: Scissors },
    { id: "compress", label: "Kompres & kualitas video", description: "Atur resolusi hingga 4K dan bandingkan hasilnya.", Icon: FileVideo },
  ] },
  { label: "Audio", tools: [
    { id: "extract", label: "Ekstrak audio", description: "Ambil suara dari video sebagai MP3 atau M4A.", Icon: AudioLines },
    { id: "trim-audio", label: "Potong audio", description: "Simpan bagian lagu atau rekaman.", Icon: Scissors },
    { id: "convert", label: "Konversi audio", description: "Ubah format ke MP3, M4A, WAV, atau FLAC.", Icon: FileAudio },
    { id: "volume", label: "Volume & normalisasi", description: "Atur volume atau samakan target kenyaringan.", Icon: Volume2 },
    { id: "speed", label: "Ubah kecepatan", description: "Ubah tempo tanpa mengubah nada.", Icon: Gauge },
  ] },
  { label: "Penyimpanan", tools: [
    { id: "status", label: "Simpan status WhatsApp", description: "Salin foto atau video status yang bisa diakses HP.", Icon: Clock },
    { id: "vault", label: "Brankas pribadi", description: "Simpan media terenkripsi dengan kunci layar HP.", Icon: LockKeyhole },
  ] },
] as const

type Tool = (typeof toolGroups)[number]["tools"][number]

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Tidak bisa menyelesaikan proses."
}

function mediaPreviewSrc(path: string) {
  const url = Capacitor.convertFileSrc(path)
  const marker = "/_capacitor_file_/"
  const start = url.indexOf(marker)
  if (start < 0) return url
  const prefix = url.slice(0, start + marker.length)
  return prefix + url.slice(start + marker.length).split("/").map(encodeURIComponent).join("/")
}

export default function ToolsPage() {
  const { tool: id } = useParams()
  const tool = toolGroups.flatMap(group => Array.from<Tool>(group.tools)).find(item => item.id === id)
  return (
    <BaseLayout publicMode title={tool?.label ?? "Alat"} description={tool?.description ?? "Edit media yang tersimpan di HP. File edit diproses di perangkat."}>
      {id && <Link to="/tools" className="flex min-h-11 w-fit items-center gap-2 font-bold"><ArrowLeft className="size-4" /> Semua alat</Link>}
      {!isNativeApp ? <p>Alat ini tersedia di aplikasi Android.</p> : tool ? (
        tool.id === "vault" ? <VaultPanel /> : tool.id === "status" ? <StatusPanel /> : <Editor key={tool.id} tool={tool} />
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          {toolGroups.map(group => (
            <section className="min-w-0 space-y-3" key={group.label}>
              <h2 className="text-xl font-bold">{group.label}</h2>
              <div className="grid gap-3">
                {group.tools.map(({ id: target, label, description, Icon }) => (
                  <Link key={target} className="arcade-tool-tile" to={"/tools/" + target}>
                    <span><Icon className="size-5" aria-hidden="true" /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block font-bold">{label}</span>
                      <span className="block text-sm leading-tight text-muted-foreground">{description}</span>
                    </span>
                    <ArrowRight className="size-4 shrink-0" aria-hidden="true" />
                  </Link>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </BaseLayout>
  )
}

function Editor({ tool }: { tool: Tool }) {
  const [file, setFile] = useState<ToolMedia>()
  const [format, setFormat] = useState("mp3")
  const [start, setStart] = useState("0")
  const [end, setEnd] = useState("")
  const [value, setValue] = useState(tool.id === "compress" ? "720" : tool.id === "speed" ? "1" : "3")
  const [normalize, setNormalize] = useState(false)
  const [working, setWorking] = useState(false)
  const [message, setMessage] = useState("")
  const [preview, setPreview] = useState<ToolMedia>()
  const [previewOptions, setPreviewOptions] = useState("")
  const [resultId, setResultId] = useState("")
  const active = useRef(true)
  const selection = useRef<string>("")
  const previewEnd = useRef<number | null>(null)
  const isTrim = tool.id === "trim-audio" || tool.id === "trim-video"
  const formats = tool.id === "extract" ? ["mp3", "m4a"] : tool.id === "convert" ? ["mp3", "m4a", "wav", "flac"] : []
  const currentOptions = JSON.stringify([tool.id, format, start, end, value, normalize])

  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
      if (selection.current) void nativeApp.clearToolMedia({ id: selection.current }).catch(() => {})
    }
  }, [])

  async function pick() {
    setWorking(true)
    previewEnd.current = null
    setMessage("Membuka pemilih file…")
    try {
      const media = await nativeApp.pickToolMedia({ videoOnly: ["trim-video", "compress", "extract"].includes(tool.id) })
      if (!active.current) {
        void nativeApp.clearToolMedia({ id: media.id }).catch(() => {})
        return
      }
      selection.current = media.id
      setFile(media)
      setStart("0")
      setEnd(media.duration > 0 ? String(media.duration) : "")
      setPreview(undefined)
      setPreviewOptions("")
      setResultId("")
      setMessage("")
    } catch (error) {
      setMessage(errorMessage(error))
    } finally {
      setWorking(false)
    }
  }

  async function process(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) return
    if (isTrim && (Number(end) <= Number(start) || (file.duration > 0 && Number(end) > file.duration + 0.02))) {
      setMessage("Masukkan waktu mulai dan selesai yang berada dalam durasi media.")
      return
    }
    setPreview(undefined)
    setPreviewOptions("")
    setResultId("")
    setWorking(true)
    setMessage("Memproses media di HP…")
    try {
      const result = await nativeApp.processToolMedia({
        id: file.id, operation: normalize ? "normalize" : tool.id, format,
        start: Number(start), end: Number(end), value: Number(value),
      })
      setPreview(result.preview)
      setPreviewOptions(currentOptions)
      setMessage(`Bandingkan dengan media asli. Ukuran awal ${mediaSize(result.sourceSize)}, hasil ${mediaSize(result.preview.size)}. Hasil belum disimpan.`)
    } catch (error) {
      setMessage(errorMessage(error))
    } finally {
      setWorking(false)
    }
  }

  async function savePreview() {
    if (!preview || previewOptions !== currentOptions) return
    setWorking(true)
    setMessage("Menyimpan hasil ke HP…")
    try {
      const result = await nativeApp.saveProcessedToolMedia({ id: preview.id })
      setResultId(result.item.id)
      setMessage(`Tersimpan di Koleksi HP: ${result.item.name}`)
    } catch (error) {
      setMessage(errorMessage(error))
    } finally {
      setWorking(false)
    }
  }

  async function discardPreview() {
    if (!preview) return
    setWorking(true)
    try {
      await nativeApp.discardProcessedToolMedia({ id: preview.id })
      setPreview(undefined)
      setPreviewOptions("")
      setMessage(resultId ? "Pratinjau ditutup. File yang disimpan tetap ada di Koleksi HP." : "Pratinjau dibuang. File asli tetap ada.")
    } catch (error) {
      setMessage(errorMessage(error))
    } finally {
      setWorking(false)
    }
  }

  function setTime(event: React.MouseEvent<HTMLButtonElement>, set: (value: string) => void) {
    const media = event.currentTarget.form?.querySelector<HTMLMediaElement>("video, audio")
    if (media) set(String(Math.round(media.currentTime * 100) / 100))
  }

  function playClip(event: React.MouseEvent<HTMLButtonElement>) {
    const media = event.currentTarget.form?.querySelector<HTMLMediaElement>("video, audio")
    if (!media || media.readyState === 0) {
      setMessage("Pratinjau tidak bisa diputar. Kamu masih bisa mengisi waktu secara manual.")
      return
    }
    if (start === "" || end === "" || Number(end) <= Number(start) || Number(end) > media.duration + 0.02) {
      setMessage("Pilih waktu awal dan akhir yang berada dalam durasi media.")
      return
    }
    media.currentTime = Number(start)
    previewEnd.current = Number(end)
    void media.play().catch(error => setMessage(errorMessage(error)))
  }

  function stopPreview(event: React.SyntheticEvent<HTMLMediaElement>) {
    const media = event.currentTarget
    if (previewEnd.current !== null && media.currentTime >= previewEnd.current) {
      previewEnd.current = null
      media.pause()
    }
  }

  return (
    <Card className="w-full max-w-2xl">
      <CardContent>
        <form className="space-y-5" onSubmit={event => void process(event)}>
          <Button type="button" variant="outline" disabled={working} onClick={() => void pick()}>Pilih file dari HP</Button>
          {file && <>
            <div className={preview ? "grid gap-4 md:grid-cols-2" : "space-y-2"}>
              <section className="min-w-0 space-y-2">
                <h2 className="font-bold">Media asli</h2>
                <p className="break-all text-sm">{file.name} · {mediaSize(file.size)}</p>
                {file.mime.startsWith("video/") ? (
                  <video key={file.id} className="max-h-72 w-full rounded-md bg-black" controls playsInline preload="metadata" onTimeUpdate={stopPreview} src={mediaPreviewSrc(file.path)} />
                ) : (
                  <audio key={file.id} className="w-full" controls preload="metadata" onTimeUpdate={stopPreview} src={mediaPreviewSrc(file.path)} />
                )}
              </section>
              {preview && <section className="min-w-0 space-y-2 rounded-lg border p-3">
                <h2 className="font-bold">Hasil pratinjau</h2>
                <p className="break-all text-sm">{preview.name} · {mediaSize(preview.size)}</p>
                {preview.mime.startsWith("video/") ? (
                  <video key={preview.id} className="max-h-72 w-full rounded-md bg-black" controls playsInline preload="metadata" src={mediaPreviewSrc(preview.path)} />
                ) : (
                  <audio key={preview.id} className="w-full" controls preload="metadata" src={mediaPreviewSrc(preview.path)} />
                )}
              </section>}
            </div>
            {isTrim && <div className="grid grid-cols-2 gap-3">
              <div className="space-y-2">
                <label htmlFor="clip-start">Mulai (detik)</label>
                <Input id="clip-start" type="number" step="any" min="0" required value={start} onChange={event => setStart(event.target.value)} />
                <Button type="button" variant="outline" size="sm" onClick={event => setTime(event, setStart)}>Pakai posisi putar</Button>
              </div>
              <div className="space-y-2">
                <label htmlFor="clip-end">Selesai (detik)</label>
                <Input id="clip-end" type="number" step="any" min="0" required value={end} onChange={event => setEnd(event.target.value)} />
                <Button type="button" variant="outline" size="sm" onClick={event => setTime(event, setEnd)}>Pakai posisi putar</Button>
              </div>
              <Button className="col-span-2 w-fit" type="button" variant="outline" disabled={working} onClick={playClip}>Putar potongan</Button>
            </div>}
            {formats.length > 0 && <label className="grid gap-2">Format hasil
              <select className="min-h-11 border px-3" value={format} onChange={event => setFormat(event.target.value)}>
                {formats.map(option => <option key={option} value={option}>{option.toUpperCase()}</option>)}
              </select>
            </label>}
            {tool.id === "compress" && <label className="grid gap-2">Resolusi hasil
              <select className="min-h-11 border px-3" value={value} onChange={event => setValue(event.target.value)}>
                {[480, 720, 1080, 1440, 2160].map(option => <option key={option} value={option}>{option === 2160 ? "4K kualitas tinggi (2160p)" : `${option}p`}</option>)}
              </select>
              {value === "2160" && <span className="text-sm text-muted-foreground">Mode 4K menaikkan resolusi dan kualitas. Ukuran file bisa bertambah, tetapi detail yang tidak ada pada video asli tidak dapat dipulihkan.</span>}
            </label>}
            {tool.id === "volume" && <div className="space-y-3">
              <label className="flex items-center gap-2"><input type="checkbox" checked={normalize} onChange={event => setNormalize(event.target.checked)} /> Normalisasi volume otomatis</label>
              {!normalize && <label className="grid gap-2">Perubahan volume (dB)
                <Input type="number" required min="-18" max="12" step="0.5" value={value} onChange={event => setValue(event.target.value)} />
              </label>}
            </div>}
            {tool.id === "speed" && <div className="space-y-2">
              <label className="grid gap-2">Kecepatan (0,2–5×)
                <Input type="number" required min="0.2" max="5" step="0.05" value={value} onChange={event => setValue(event.target.value)} />
              </label>
              <div className="flex flex-wrap gap-2" aria-label="Pilihan kecepatan">
                {[0.2, 0.5, 1, 1.5, 2, 3, 5].map(option => <Button key={option} type="button" size="sm" variant={value === String(option) ? "default" : "outline"} onClick={() => setValue(String(option))}>{String(option).replace(".", ",")}×</Button>)}
              </div>
            </div>}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={working}>{working ? "Memproses…" : preview ? "Proses ulang & lihat hasil" : "Proses & lihat hasil"}</Button>
              {preview && !resultId && <Button type="button" disabled={working || previewOptions !== currentOptions} onClick={() => void savePreview()}>Simpan hasil ke HP</Button>}
              {preview && <Button type="button" variant="outline" disabled={working} onClick={() => void discardPreview()}>{resultId ? "Tutup pratinjau" : "Buang hasil"}</Button>}
            </div>
            {preview && previewOptions !== currentOptions && <p className="text-sm">Pengaturan berubah. Proses ulang untuk menyimpan hasil baru.</p>}
          </>}
          {message && <p className="break-words" role="status">{message}</p>}
          {resultId && <Button variant="outline" type="button" onClick={() => void nativeApp.openMedia({ id: resultId }).catch(error => setMessage(errorMessage(error)))}>Buka hasil</Button>}
        </form>
      </CardContent>
    </Card>
  )
}

function StatusPanel() {
  const [items, setItems] = useState<StatusMedia[]>([])
  const [filter, setFilter] = useState<"image" | "video">("image")
  const [connected, setConnected] = useState(false)
  const [working, setWorking] = useState(false)
  const [message, setMessage] = useState("")

  useEffect(() => {
    let active = true
    void nativeApp.listStatusFiles().then(result => {
      if (active) {
        setConnected(result.connected)
        setItems(result.items)
      }
    }).catch(error => { if (active) setMessage(errorMessage(error)) })
    return () => { active = false }
  }, [])

  async function run(action: "folder" | "refresh" | "import" | "save", id = "") {
    setWorking(true)
    setMessage("")
    try {
      if (action === "folder" || action === "refresh") {
        const result = action === "folder" ? await nativeApp.chooseStatusFolder() : await nativeApp.listStatusFiles()
        setConnected(result.connected)
        setItems(result.items)
        if (!result.items.length) setMessage("Belum ada status di folder itu. Buka status di WhatsApp, lalu segarkan.")
      } else {
        const { item } = action === "import" ? await nativeApp.importStatus() : await nativeApp.saveStatusFile({ id })
        setMessage(`Tersimpan di Koleksi. ${item.name}`)
      }
    } catch (error) {
      setMessage(errorMessage(error))
    } finally {
      setWorking(false)
    }
  }

  const photos = items.filter(item => item.mime.startsWith("image/"))
  const videos = items.filter(item => item.mime.startsWith("video/"))
  const visible = filter === "image" ? photos : videos

  return (
    <Card>
      <CardContent className="space-y-4">
        <p>Pilih folder <strong>Android / media / com.whatsapp / WhatsApp / Media</strong> dan izinkan akses. Untuk WhatsApp Business, pilih <strong>com.whatsapp.w4b / WhatsApp Business / Media</strong>. Izin folder tersimpan di HP ini.</p>
        <div className="flex flex-wrap gap-3">
          <Button disabled={working} onClick={() => void run("folder")}>Pilih folder status</Button>
          {connected && <Button variant="outline" disabled={working} onClick={() => void run("refresh")}>Segarkan status</Button>}
          <Button variant="outline" disabled={working} onClick={() => void run("import")}>Pilih foto atau video</Button>
        </div>
        {message && <p role="status">{message}</p>}
        {connected && <>
          <div className="flex gap-2 border-b pb-2" aria-label="Jenis status">
            <Button variant={filter === "image" ? "default" : "ghost"} onClick={() => setFilter("image")}>Foto ({photos.length})</Button>
            <Button variant={filter === "video" ? "default" : "ghost"} onClick={() => setFilter("video")}>Video ({videos.length})</Button>
          </div>
          {visible.length ? <div className="grid grid-cols-3 gap-2 sm:grid-cols-4" aria-label={`Status ${filter === "image" ? "foto" : "video"}`}>
            {visible.map(item => (
              <div key={item.id} className="relative aspect-square overflow-hidden rounded-xl bg-muted">
                <button type="button" className="absolute inset-0 flex items-center justify-center" aria-label={`Buka ${item.name}`}
                  onClick={() => void nativeApp.openStatusFile({ id: item.id }).catch(error => setMessage(errorMessage(error)))}>
                  {item.preview ? <img src={item.preview} alt="" className="absolute inset-0 size-full object-cover" /> : <FileImage className="size-8 text-muted-foreground" />}
                  {item.mime.startsWith("video/") && <span className="relative rounded-full bg-black/60 p-2 text-white"><Play className="size-5 fill-current" /></span>}
                </button>
                <button type="button" disabled={working} className="absolute bottom-1 right-1 rounded-full bg-white p-1.5 text-slate-900 shadow disabled:opacity-50"
                  aria-label={`Simpan ${item.name}`} onClick={() => void run("save", item.id)}><Download className="size-4" /></button>
              </div>
            ))}
          </div> : <p>Belum ada status {filter === "image" ? "foto" : "video"} di folder ini.</p>}
        </>}
      </CardContent>
    </Card>
  )
}

function VaultPanel() {
  const [items, setItems] = useState<VaultMedia[] | null>(null)
  const [working, setWorking] = useState(false)
  const [message, setMessage] = useState("")
  const [move, setMove] = useState(false)
  const [moveConfirm, setMoveConfirm] = useState(false)
  const [deleteId, setDeleteId] = useState("")
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  useEffect(() => () => {
    clearTimeout(timer.current)
    void nativeApp.lockVault().catch(() => {})
  }, [])

  function lock() {
    clearTimeout(timer.current)
    setItems(null)
    setDeleteId("")
    setMoveConfirm(false)
    void nativeApp.lockVault().catch(() => {})
  }

  async function run(action: "unlock" | "add" | "export" | "delete", id = "") {
    setWorking(true)
    setMessage("")
    try {
      switch (action) {
        case "unlock": {
          const result = await nativeApp.unlockVault()
          setItems(result.items)
          clearTimeout(timer.current)
          timer.current = setTimeout(lock, result.seconds * 1000)
          break
        }
        case "add": {
          const result = await nativeApp.addVaultMedia({ move })
          setItems(result.items)
          setMessage(move ? (result.moved ? "File dipindahkan ke brankas." : "Salinan tersimpan di brankas. File asli masih ada.") : "Salinan tersimpan di brankas.")
          setMoveConfirm(false)
          break
        }
        case "export":
          await nativeApp.exportVaultMedia({ id })
          setMessage("Salinan diekspor ke lokasi yang dipilih.")
          break
        case "delete":
          setItems((await nativeApp.deleteVaultMedia({ id })).items)
          setDeleteId("")
          break
      }
    } catch (error) {
      setMessage(errorMessage(error))
    } finally {
      setWorking(false)
    }
  }

  return (
    <Card className="max-w-2xl">
      <CardContent className="space-y-4">
        {items === null ? (
          <>
            <p>Buka dengan autentikasi layar kunci HP. Ekspor file yang ingin kamu simpan di luar brankas sebelum menghapus aplikasi.</p>
            <Button disabled={working} onClick={() => void run("unlock")}>Buka brankas</Button>
          </>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3">
              <Button disabled={working} onClick={() => move ? setMoveConfirm(true) : void run("add")}>Masukkan media</Button>
              <Button variant="outline" disabled={working} onClick={lock}>Kunci</Button>
              <label className="flex items-center gap-2"><input type="checkbox" checked={move} disabled={working} onChange={event => { setMove(event.target.checked); setMoveConfirm(false) }} /> Pindahkan file asli</label>
            </div>
            {moveConfirm && <div className="space-y-2 rounded border p-3">
              <p>File asli akan dihapus dari lokasi awal setelah berhasil disimpan di brankas.</p>
              <div className="flex flex-wrap gap-2">
                <Button disabled={working} onClick={() => void run("add")}>Lanjut pilih file</Button>
                <Button variant="outline" disabled={working} onClick={() => setMoveConfirm(false)}>Batal</Button>
              </div>
            </div>}
            {items.length === 0 && <p>Brankas masih kosong.</p>}
            <ul className="space-y-2">
              {items.map(item => (
                <li key={item.id} className="space-y-2 rounded border p-3">
                  <p className="break-all font-bold">{item.name}</p>
                  {deleteId === item.id ? <div className="space-y-2">
                    <p>Hapus permanen file ini dari brankas?</p>
                    <div className="flex gap-2">
                      <Button variant="destructive" size="sm" disabled={working} onClick={() => void run("delete", item.id)}>Hapus permanen</Button>
                      <Button variant="outline" size="sm" disabled={working} onClick={() => setDeleteId("")}>Batal</Button>
                    </div>
                  </div> : <div className="flex gap-2">
                    <Button size="sm" variant="outline" disabled={working} onClick={() => void run("export", item.id)}>Ekspor</Button>
                    <Button size="sm" variant="ghost" disabled={working} onClick={() => setDeleteId(item.id)}>Hapus</Button>
                  </div>}
                </li>
              ))}
            </ul>
          </>
        )}
        {message && <p role="status">{message}</p>}
      </CardContent>
    </Card>
  )
}
