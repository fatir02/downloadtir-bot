import { useEffect, useRef, useState } from "react"
import { Capacitor } from "@capacitor/core"
import { ArrowLeft, ArrowRight, AudioLines, Clock, FileAudio, FileImage, FileVideo, Gauge, LockKeyhole, Scissors, Volume2 } from "lucide-react"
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
    { id: "compress", label: "Kompres video", description: "Kurangi ukuran file dengan memilih resolusi.", Icon: FileVideo },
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
  const [resultId, setResultId] = useState("")
  const active = useRef(true)
  const selection = useRef<string>("")
  const previewEnd = useRef<number | null>(null)
  const isTrim = tool.id === "trim-audio" || tool.id === "trim-video"
  const formats = tool.id === "extract" ? ["mp3", "m4a"] : tool.id === "convert" ? ["mp3", "m4a", "wav", "flac"] : []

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
    setResultId("")
    setWorking(true)
    setMessage("Memproses media di HP…")
    try {
      const result = await nativeApp.processToolMedia({
        id: file.id, operation: normalize ? "normalize" : tool.id, format,
        start: Number(start), end: Number(end), value: Number(value),
      })
      setResultId(result.item.id)
      setMessage(tool.id === "compress"
        ? `Ukuran awal ${mediaSize(result.sourceSize)}. Hasil ${mediaSize(result.item.size)}.`
        : `Tersimpan di Koleksi. ${result.item.name}`)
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
            <p className="break-all font-bold">{file.name} <span className="text-muted-foreground">· {mediaSize(file.size)}</span></p>
            {file.mime.startsWith("video/") ? (
              <video key={file.id} className="max-h-72 w-full rounded-md bg-black" controls playsInline preload="metadata" onTimeUpdate={stopPreview} src={Capacitor.convertFileSrc(file.path)} />
            ) : (
              <audio key={file.id} className="w-full" controls preload="metadata" onTimeUpdate={stopPreview} src={Capacitor.convertFileSrc(file.path)} />
            )}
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
            {tool.id === "compress" && <label className="grid gap-2">Tinggi video maksimum
              <select className="min-h-11 border px-3" value={value} onChange={event => setValue(event.target.value)}>
                {[480, 720, 1080].map(option => <option key={option} value={option}>{option} piksel</option>)}
              </select>
            </label>}
            {tool.id === "volume" && <div className="space-y-3">
              <label className="flex items-center gap-2"><input type="checkbox" checked={normalize} onChange={event => setNormalize(event.target.checked)} /> Normalisasi volume otomatis</label>
              {!normalize && <label className="grid gap-2">Perubahan volume (dB)
                <Input type="number" required min="-18" max="12" step="0.5" value={value} onChange={event => setValue(event.target.value)} />
              </label>}
            </div>}
            {tool.id === "speed" && <label className="grid gap-2">Kecepatan (0,5–2×)
              <Input type="number" required min="0.5" max="2" step="0.05" value={value} onChange={event => setValue(event.target.value)} />
            </label>}
            <Button type="submit" disabled={working}>{working ? "Memproses…" : "Proses & simpan"}</Button>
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
  const [working, setWorking] = useState(false)
  const [message, setMessage] = useState("")

  async function run(action: "folder" | "import" | "save", id = "") {
    setWorking(true)
    setMessage("")
    try {
      if (action === "folder") {
        const result = await nativeApp.chooseStatusFolder()
        setItems(result.items)
        if (!result.items.length) setMessage("Belum ada status yang bisa dibaca dari folder itu.")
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

  return (
    <Card className="max-w-2xl">
      <CardContent className="space-y-4">
        <p>Pilih folder Media atau .Statuses WhatsApp dari penyimpanan HP. Kalau folder status disembunyikan Android, kamu bisa memilih foto atau video yang sudah tersedia di HP.</p>
        <div className="flex flex-wrap gap-3">
          <Button disabled={working} onClick={() => void run("folder")}>Pilih folder status</Button>
          <Button variant="outline" disabled={working} onClick={() => void run("import")}>Pilih foto atau video</Button>
        </div>
        {message && <p role="status">{message}</p>}
        <ul className="space-y-2">
          {items.map(item => (
            <li key={item.id} className="flex items-center gap-2 rounded border p-2">
              <FileImage className="size-5 shrink-0" aria-hidden="true" />
              <span className="min-w-0 flex-1 truncate">{item.name}</span>
              <Button size="sm" disabled={working} onClick={() => void run("save", item.id)}>Simpan</Button>
            </li>
          ))}
        </ul>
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
