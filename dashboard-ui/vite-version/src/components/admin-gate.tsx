import { useEffect, useState } from "react"
import { Eye, EyeOff, LockKeyhole, LoaderCircle } from "lucide-react"
import { Outlet } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"

type Phase = "checking" | "login" | "error" | "ready"

export function AdminGate() {
  const [phase, setPhase] = useState<Phase>("checking")
  const [password, setPassword] = useState("")
  const [visible, setVisible] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")

  useEffect(() => {
    let cancelled = false
    async function loadSession() {
      try {
        const response = await fetch("/api/dashboard/session", { credentials: "same-origin", cache: "no-store" })
        if (cancelled) return
        if (response.ok) setPhase("ready")
        else if (response.status === 401) setPhase("login")
        else {
          const result = await response.json().catch(() => ({}))
          if (cancelled) return
          setMessage(result.error || "Server admin belum siap.")
          setPhase("error")
        }
      } catch {
        if (cancelled) return
        setMessage("Bot laptop belum tersambung. Nyalakan bot, lalu coba lagi.")
        setPhase("error")
      }
    }
    void loadSession()
    return () => { cancelled = true }
  }, [])

  async function checkSession() {
    setPhase("checking")
    try {
      const response = await fetch("/api/dashboard/session", { credentials: "same-origin", cache: "no-store" })
      if (response.ok) setPhase("ready")
      else if (response.status === 401) setPhase("login")
      else setPhase("error")
    } catch {
      setMessage("Bot laptop belum tersambung. Nyalakan bot, lalu coba lagi.")
      setPhase("error")
    }
  }

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setMessage("")
    try {
      const response = await fetch("/api/dashboard/login", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }) })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.error || "Kata sandi tidak cocok.")
      setPassword("")
      setPhase("ready")
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Gagal masuk ke panel admin.")
    } finally {
      setBusy(false)
    }
  }

  if (phase === "ready") return <Outlet />
  return <div className="flex min-h-svh items-center justify-center bg-background p-4"><Card className="w-full max-w-md"><CardHeader><CardTitle className="flex items-center gap-2"><LockKeyhole className="size-5 text-primary" /> Panel admin</CardTitle><CardDescription>Masuk untuk membuka dashboard, Koleksi, riwayat, dan kontrol perangkat.</CardDescription></CardHeader><CardContent>
    {phase === "checking" ? <p className="text-sm text-muted-foreground">Memeriksa sesi admin…</p> : null}
    {phase === "login" ? <form onSubmit={login} className="space-y-3"><div className="relative"><Input type={visible ? "text" : "password"} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Kata sandi admin" autoComplete="current-password" required className="pr-12"/><Button type="button" variant="ghost" size="icon" className="absolute right-1 top-1/2 size-9 -translate-y-1/2" onClick={() => setVisible((value) => !value)} aria-label={visible ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}>{visible ? <EyeOff className="size-4"/> : <Eye className="size-4"/>}</Button></div><Button type="submit" disabled={busy} className="w-full">{busy ? <><LoaderCircle className="mr-2 size-4 animate-spin"/> Memeriksa…</> : "Masuk"}</Button>{message ? <p className="text-sm text-destructive" role="alert">{message}</p> : null}</form> : null}
    {phase === "error" ? <div className="space-y-3"><p className="text-sm text-muted-foreground">{message}</p><Button variant="outline" onClick={() => { void checkSession() }}>Coba lagi</Button></div> : null}
  </CardContent></Card></div>
}
