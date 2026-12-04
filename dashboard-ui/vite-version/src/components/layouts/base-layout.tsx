"use client"

import * as React from "react"
import { Link, NavLink } from "react-router-dom"
import { Download, FolderOpen, LockKeyhole, Wrench } from "lucide-react"
import { AppSidebar } from "@/components/app-sidebar"
import { SiteHeader } from "@/components/site-header"
import { isNativeApp } from "@/lib/native-app"
import { Logo } from "@/components/logo"
import { ModeToggle } from "@/components/mode-toggle"
import { useSidebarConfig } from "@/hooks/use-sidebar-config"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"

interface BaseLayoutProps {
  children: React.ReactNode
  title?: string
  description?: string
  publicMode?: boolean
}

export function BaseLayout({ children, title, description, publicMode = false }: BaseLayoutProps) {
  const { config } = useSidebarConfig()

  React.useEffect(() => {
    const playButtonSound = (event: MouseEvent) => {
      if (window.localStorage.getItem("downloadtir:sound") !== "on") return
      const target = event.target instanceof Element ? event.target.closest("button, a, [role='button']") : null
      if (!target || target.getAttribute("aria-disabled") === "true" || target.hasAttribute("disabled")) return
      try {
        const AudioContextClass = window.AudioContext
        if (!AudioContextClass) return
        const context = new AudioContextClass()
        const oscillator = context.createOscillator()
        const gain = context.createGain()
        oscillator.type = "square"
        oscillator.frequency.setValueAtTime(660, context.currentTime)
        gain.gain.setValueAtTime(0.025, context.currentTime)
        gain.gain.exponentialRampToValueAtTime(0.001, context.currentTime + 0.055)
        oscillator.connect(gain)
        gain.connect(context.destination)
        oscillator.start()
        oscillator.stop(context.currentTime + 0.055)
        window.setTimeout(() => void context.close(), 100)
      } catch { /* Sound may be unavailable or blocked by the browser. */ }
    }
    document.addEventListener("click", playButtonSound, true)
    return () => document.removeEventListener("click", playButtonSound, true)
  }, [])

  if (publicMode) {
    return (
      <div className={isNativeApp ? "arcade-native-layout bg-background text-foreground" : "min-h-screen bg-background text-foreground"}>
        <header className="border-b-2 border-foreground bg-card">
          <div className="mx-auto flex min-w-0 max-w-6xl items-center gap-3 px-4 py-3 lg:px-6">
            <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary text-primary-foreground"><Logo size={27} /></div>
            <div className="min-w-0"><p className="truncate font-bold">DownloadTIR</p><p className="text-xs text-muted-foreground">Unduh media</p></div>
            <div className="ml-auto flex shrink-0 items-center gap-2">
              <ModeToggle variant="ghost" />
              <Link to="/dashboard" aria-label="Masuk admin" title="Masuk admin" className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[11px] text-muted-foreground/60 transition-colors hover:bg-muted hover:text-foreground">
                <LockKeyhole className="size-3" /><span>Admin</span>
              </Link>
            </div>
          </div>
        </header>
        <main className={isNativeApp ? "arcade-native-content" : undefined}>
          <div className="mx-auto flex w-full min-w-0 max-w-6xl flex-col gap-5 px-4 py-6 lg:px-6 lg:py-10">
            {title && <div>
              <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
              {description && <p className="mt-1 text-muted-foreground">{description}</p>}
            </div>}
            {children}
          </div>
        </main>
        {isNativeApp && <PublicNavigation />}
      </div>
    )
  }

  return (
    <SidebarProvider
      style={
        {
          "--sidebar-width": "16rem",
          "--sidebar-width-icon": "3rem",
          "--header-height": "calc(var(--spacing) * 14)",
        } as React.CSSProperties
      }
      className={config.collapsible === "none" ? "sidebar-none-mode" : ""}
    >
      {config.side === "left" ? (
        <>
          <AppSidebar
            variant={config.variant}
            collapsible={config.collapsible}
            side={config.side}
          />
          <SidebarInset>
            <SiteHeader />
            <div className="flex flex-1 flex-col">
              <div className="@container/main flex flex-1 flex-col gap-2">
                <div className="arcade-screen flex flex-col gap-4 py-4 md:gap-6 md:py-6">
                  {title && (
                    <div className="px-4 lg:px-6">
                      <div className="flex flex-col gap-2">
                        <h1 className="text-2xl font-bold tracking-tight">
                          {title}
                        </h1>
                        {description && (
                          <p className="text-muted-foreground">{description}</p>
                        )}
                      </div>
                    </div>
                  )}
                  {children}
                </div>
              </div>
            </div>
          </SidebarInset>
        </>
      ) : (
        <>
          <SidebarInset>
            <SiteHeader />
            <div className="flex flex-1 flex-col">
              <div className="@container/main flex flex-1 flex-col gap-2">
                <div className="arcade-screen flex flex-col gap-4 py-4 md:gap-6 md:py-6">
                  {title && (
                    <div className="px-4 lg:px-6">
                      <div className="flex flex-col gap-2">
                        <h1 className="text-2xl font-bold tracking-tight">
                          {title}
                        </h1>
                        {description && (
                          <p className="text-muted-foreground">{description}</p>
                        )}
                      </div>
                    </div>
                  )}
                  {children}
                </div>
              </div>
            </div>
          </SidebarInset>
          <AppSidebar
            variant={config.variant}
            collapsible={config.collapsible}
            side={config.side}
          />
        </>
      )}

    </SidebarProvider>
  )
}

const publicPages = [
  { title: "Unduh", href: "/downloads", Icon: Download },
  { title: "Alat", href: "/tools", Icon: Wrench },
  { title: "Koleksi", href: "/collection", Icon: FolderOpen },
]

function PublicNavigation() {
  return (
    <nav aria-label="Navigasi utama" className="arcade-public-nav">
      <div>
        {publicPages.map(({ title, href, Icon }) => (
          <NavLink key={href} to={href}>
            <Icon aria-hidden="true" className="size-5" />
            {title}
          </NavLink>
        ))}
      </div>
    </nav>
  )
}
