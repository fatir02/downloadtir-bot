import { useRef, useState } from "react"
import { Pause, Play } from "lucide-react"

const clock = (seconds: number) => Math.floor(seconds / 60) + ":" + String(Math.floor(seconds % 60)).padStart(2, "0")

export function SongPlayer({ src, autoPlay, onError }: { src: string; autoPlay?: boolean; onError?: () => void }) {
  const ref = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [position, setPosition] = useState(0)
  const [duration, setDuration] = useState(0)
  const [failed, setFailed] = useState(false)
  return <div className="flex min-w-0 items-center gap-3 rounded-xl border border-primary/40 bg-primary/10 p-3 text-foreground">
    <audio ref={ref} src={src} autoPlay={autoPlay} preload="none"
      onPlay={e => { document.querySelectorAll("audio").forEach(a => { if (a !== e.currentTarget) a.pause() }); setPlaying(true) }}
      onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)}
      onDurationChange={e => setDuration(Number.isFinite(e.currentTarget.duration) ? e.currentTarget.duration : 0)}
      onTimeUpdate={e => setPosition(e.currentTarget.currentTime)} onError={() => { setFailed(true); onError?.() }} />
    <button type="button" aria-label={playing ? "Jeda lagu" : "Putar lagu"} className="grid size-11 shrink-0 place-items-center rounded-lg bg-primary text-primary-foreground"
      onClick={() => { if (playing) ref.current?.pause(); else void ref.current?.play().catch(() => setFailed(true)) }}>{playing ? <Pause/> : <Play/>}</button>
    <div className="min-w-0 flex-1"><span className="text-sm">{failed ? "Audio gagal diputar" : clock(position) + (duration ? " / " + clock(duration) : "")}</span>
      <input aria-label="Posisi lagu" className="block w-full accent-primary" type="range" min={0} max={duration || 1} step="0.1" value={position} disabled={!duration} onChange={e => { if (ref.current) ref.current.currentTime = Number(e.target.value) }}/></div>
  </div>
}
