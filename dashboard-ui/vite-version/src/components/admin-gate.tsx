import { useEffect, useState } from "react"
import { Eye, EyeOff, LockKeyhole, LoaderCircle } from "lucide-react"
import { Outlet } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { isNativeApp, nativeApp } from "@/lib/native-app"

type Phase = "checking" | "setup" | "login" | "error" | "ready"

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
        if (isNativeApp) {
          const state = await nativeApp.adminState()
          if (!cancelled) setPhase(state.authenticated ? "ready" : state.configured ? "login" : "setup")
          return
        }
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
      if (isNativeApp) {
        const state = await nativeApp.adminState()
        setPhase(state.authenticated ? "ready" : state.configured ? "login" : "setup")
        return
      }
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
      if (isNativeApp) {
        await nativeApp.loginAdmin({ password })
        setPassword("")
        setPhase("ready")
        return
      }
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

  async function setup(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setMessage("")
    try {
      await nativeApp.setupAdmin({ password })
      setPassword("")
      setPhase("ready")
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Gagal mengatur kata sandi admin.")
    } finally {
      setBusy(false)
    }
  }

  if (phase === "ready") return <Outlet />
  return <div className="flex min-h-svh items-center justify-center bg-background p-4"><Card className="w-full max-w-md"><CardHeader><CardTitle className="flex items-center gap-2"><LockKeyhole className="size-5 text-primary" /> Panel admin</CardTitle><CardDescription>Masuk untuk membuka dashboard, Koleksi, riwayat, dan kontrol perangkat.</CardDescription></CardHeader><CardContent>
    {phase === "checking" ? <p className="text-sm text-muted-foreground">Memeriksa sesi admin…</p> : null}
    {phase === "setup" || phase === "login" ? <form onSubmit={phase === "setup" ? setup : login} className="space-y-3"><p className="text-sm text-muted-foreground">{phase === "setup" ? "Buat kata sandi admin lokal untuk aplikasi ini. Kata sandi disimpan di HP ini." : "Masukkan kata sandi admin aplikasi."}</p><div className="relative"><Input type={visible ? "text" : "password"} value={password} onChange={(event) => setPassword(event.target.value)} placeholder={phase === "setup" ? "Buat kata sandi (min. 8 karakter)" : "Kata sandi admin"} autoComplete="current-password" minLength={phase === "setup" ? 8 : undefined} required className="pr-12"/><Button type="button" variant="ghost" size="icon" className="absolute right-1 top-1/2 size-9 -translate-y-1/2" onClick={() => setVisible((value) => !value)} aria-label={visible ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}>{visible ? <EyeOff className="size-4"/> : <Eye className="size-4"/>}</Button></div><Button type="submit" disabled={busy} className="w-full">{busy ? <><LoaderCircle className="mr-2 size-4 animate-spin"/> Memeriksa…</> : phase === "setup" ? "Simpan kata sandi admin" : "Masuk"}</Button>{message ? <p className="text-sm text-destructive" role="alert">{message}</p> : null}</form> : null}
    {phase === "error" ? <div className="space-y-3"><p className="text-sm text-muted-foreground">{message}</p><Button variant="outline" onClick={() => { void checkSession() }}>Coba lagi</Button></div> : null}
  </CardContent></Card></div>
}
