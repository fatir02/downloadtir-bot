import { CapacitorHttp } from "@capacitor/core"

async function listen(signal: AbortSignal) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
  try {
    signal.throwIfAborted()
    const recorder = new MediaRecorder(stream)
    const chunks: Blob[] = []
    return await new Promise<Blob>((resolve, reject) => {
      const stop = () => { if (recorder.state === "recording") recorder.stop() }
      const timer = window.setTimeout(stop, 7500)
      signal.addEventListener("abort", stop, { once: true })
      recorder.ondataavailable = e => chunks.push(e.data)
      recorder.onerror = () => reject(new Error("Mikrofon gagal membaca suara."))
      recorder.onstop = () => {
        clearTimeout(timer)
        signal.removeEventListener("abort", stop)
        if (signal.aborted) reject(signal.reason)
        else resolve(new Blob(chunks, { type: recorder.mimeType }))
      }
      recorder.start()
    })
  } finally {
    stream.getTracks().forEach(track => track.stop())
  }
}

export async function identifySong(signal: AbortSignal, matching: () => void) {
  const recording = await listen(signal)
  matching()
  const context = new AudioContext({ sampleRate: 16000 })
  let samples: Float32Array
  try {
    const audio = await context.decodeAudioData(await recording.arrayBuffer())
    samples = audio.getChannelData(0).slice()
  } finally { await context.close() }
  signal.throwIfAborted()
  const worker = new Worker(import.meta.env.BASE_URL + "music-id/fingerprint.js")
  const signature = await new Promise<{ uri: string; samplems: number }>((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error("Pengenal suara kehabisan waktu.")), 12000)
    worker.onmessage = ({ data }) => data.error ? reject(new Error(data.error)) : resolve(data)
    worker.onerror = () => reject(new Error("Pengenal suara gagal dimuat."))
    worker.postMessage({ pcm: samples.buffer, rate: 16000 }, [samples.buffer as ArrayBuffer])
    worker.addEventListener("message", () => clearTimeout(timeout), { once: true })
  }).finally(() => worker.terminate())
  signal.throwIfAborted()
  const now = Date.now()
  const response = await CapacitorHttp.post({
    url: "https://amp.shazam.com/discovery/v5/en/US/android/-/tag/" + crypto.randomUUID() + "/" + crypto.randomUUID() + "?sync=true&webv3=true&sampling=true&connected=&shazamapiversion=v3&sharehub=true&video=v3",
    headers: { "Content-Type": "application/json", "Content-Language": "en_US" },
    data: { signature: { ...signature, timestamp: now }, timestamp: now, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone },
    connectTimeout: 8000, readTimeout: 22000,
  })
  signal.throwIfAborted()
  if (response.status !== 200) throw new Error("Katalog pengenal lagu belum dapat dihubungi.")
  const result = typeof response.data === "string" ? JSON.parse(response.data) : response.data
  const track = result?.track
  if (!track?.title) throw new Error("Lagu belum dikenali. Coba bagian yang musiknya lebih jelas.")
  return [track.title, track.subtitle].filter(Boolean).join(" - ")
}
