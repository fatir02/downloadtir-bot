import { CapacitorHttp } from "@capacitor/core"

const sampleRate = 16000

function waitUntil(target: number, signal: AbortSignal) {
  signal.throwIfAborted()
  return new Promise<void>((resolve, reject) => {
    const done = () => {
      signal.removeEventListener("abort", abort)
      resolve()
    }
    const abort = () => {
      clearTimeout(timer)
      reject(signal.reason)
    }
    const timer = window.setTimeout(done, Math.max(0, target - performance.now()))
    signal.addEventListener("abort", abort, { once: true })
  })
}

function capture(recorder: MediaRecorder, signal: AbortSignal) {
  signal.throwIfAborted()
  if (recorder.state !== "recording") throw new Error("Mikrofon berhenti merekam.")
  return new Promise<void>((resolve, reject) => {
    const cleanup = () => {
      recorder.removeEventListener("dataavailable", complete)
      recorder.removeEventListener("error", failed)
      signal.removeEventListener("abort", abort)
    }
    const complete = () => { cleanup(); resolve() }
    const failed = () => { cleanup(); reject(new Error("Mikrofon gagal membaca suara.")) }
    const abort = () => { cleanup(); reject(signal.reason) }
    recorder.addEventListener("dataavailable", complete, { once: true })
    recorder.addEventListener("error", failed, { once: true })
    signal.addEventListener("abort", abort, { once: true })
    recorder.requestData()
  })
}

async function fingerprint(worker: Worker, segment: Float32Array, signal: AbortSignal) {
  signal.throwIfAborted()
  return new Promise<{ uri: string; samplems: number }>((resolve, reject) => {
    const cleanup = () => {
      clearTimeout(timeout)
      signal.removeEventListener("abort", abort)
      worker.onmessage = null
      worker.onerror = null
    }
    const abort = () => { cleanup(); reject(signal.reason) }
    const timeout = window.setTimeout(() => {
      cleanup()
      reject(new Error("Pengenal suara kehabisan waktu."))
    }, 20000)
    signal.addEventListener("abort", abort, { once: true })
    worker.onmessage = ({ data }) => {
      cleanup()
      if (data.error) reject(new Error(data.error))
      else resolve(data)
    }
    worker.onerror = () => {
      cleanup()
      reject(new Error("Pengenal suara gagal dimuat."))
    }
    worker.postMessage({ pcm: segment.buffer, rate: sampleRate }, [segment.buffer as ArrayBuffer])
  })
}

async function identifySample(samples: Float32Array, signal: AbortSignal) {
  const worker = new Worker(import.meta.env.BASE_URL + "music-id/fingerprint.js")
  const segment = samples.slice(-sampleRate * 12)
  const signature = await fingerprint(worker, segment, signal).finally(() => worker.terminate())
  signal.throwIfAborted()
  const now = Date.now()
  const response = await CapacitorHttp.post({
    url: "https://amp.shazam.com/discovery/v5/en/US/android/-/tag/" + crypto.randomUUID() + "/" + crypto.randomUUID() + "?sync=true&webv3=true&sampling=true&connected=&shazamapiversion=v3&sharehub=true&video=v3",
    headers: { "Content-Type": "application/json", "Content-Language": "en_US" },
    data: { signature: { ...signature, timestamp: now }, timestamp: now, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone },
    connectTimeout: 8000, readTimeout: 12000,
  })
  signal.throwIfAborted()
  if (response.status !== 200) throw new Error("Katalog pengenal lagu belum dapat dihubungi.")
  const result = typeof response.data === "string" ? JSON.parse(response.data) : response.data
  const track = result?.track
  return track?.title ? [track.title, track.subtitle].filter(Boolean).join(" - ") : null
}

export async function identifySong(signal: AbortSignal, matching: () => void) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
  })
  const recorder = new MediaRecorder(stream)
  const context = new AudioContext({ sampleRate })
  const chunks: Blob[] = []
  recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
  let heardSound = false
  let startedMatching = false
  let hadResponse = false
  let lastError: unknown
  let resolveMatch!: (title: string) => void
  const matched = new Promise<string>(resolve => { resolveMatch = resolve })
  const pending = new Set<Promise<void>>()
  let rejectAbort!: (reason: unknown) => void
  const abort = new Promise<never>((_, reject) => { rejectAbort = reject })
  const onAbort = () => rejectAbort(signal.reason)
  signal.addEventListener("abort", onAbort, { once: true })
  try {
    signal.throwIfAborted()
    recorder.start()
    const start = performance.now()
    for (const second of [4, 6, 8, 10, 12]) {
      const found = await Promise.race([matched, waitUntil(start + second * 1000, signal).then(() => null), abort])
      if (found) return found
      await capture(recorder, signal)
      if (!chunks.length) continue
      const recording = new Blob(chunks, { type: recorder.mimeType })
      const audio = await context.decodeAudioData(await recording.arrayBuffer())
      signal.throwIfAborted()
      if (audio.length < sampleRate * 3) continue
      const samples = audio.getChannelData(0).slice()
      const level = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length)
      if (level < 0.002) continue
      heardSound = true
      if (!startedMatching) { matching(); startedMatching = true }
      if (pending.size >= 2 && second !== 12) continue
      if (second === 12 && pending.size >= 2) {
        const found = await Promise.race([matched, Promise.race(pending).then(() => null), abort])
        if (found) return found
      }
      const request = identifySample(samples, signal)
        .then(title => {
          hadResponse = true
          if (title) resolveMatch(title)
        })
        .catch(error => { lastError = error })
        .finally(() => pending.delete(request))
      pending.add(request)
    }
    const found = await Promise.race([matched, Promise.allSettled([...pending]).then(() => null), abort])
    if (found) return found
    if (!hadResponse && lastError) throw lastError
    throw new Error(heardSound ? "Lagu belum dikenali. Coba bagian yang musiknya lebih jelas." : "Suara terlalu pelan. Dekatkan HP ke speaker lalu coba lagi.")
  } finally {
    signal.removeEventListener("abort", onAbort)
    if (recorder.state === "recording") recorder.stop()
    stream.getTracks().forEach(track => track.stop())
    await context.close()
  }
}
