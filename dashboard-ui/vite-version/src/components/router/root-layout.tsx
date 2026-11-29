import { Link, Outlet, isRouteErrorResponse, useNavigation, useRouteError } from "react-router-dom"

import { LoadingSpinner } from "@/components/ui/loading-spinner"

/** Thin top bar shown while the next route's code is loading. */
function RouteProgress() {
  return (
    <div
      role="progressbar"
      aria-label="Loading page"
      className="route-progress fixed inset-x-0 top-0 z-50 h-0.5 overflow-hidden bg-primary/15"
    >
      <div className="route-progress-bar h-full w-1/3 bg-primary" />
    </div>
  )
}

export function RootLayout() {
  const navigation = useNavigation()
  return (
    <>
      {navigation.state === "loading" && <RouteProgress />}
      <Outlet />
    </>
  )
}

/** Shown on the very first load, before any route has rendered. */
export function RootFallback() {
  return (
    <div className="flex min-h-svh items-center justify-center">
      <LoadingSpinner />
    </div>
  )
}

/** Keep a route rendering failure inside the app instead of leaving a blank WebView. */
export function RouteErrorPage() {
  const error = useRouteError()
  const message = isRouteErrorResponse(error)
    ? `${error.status} ${error.statusText}`
    : error instanceof Error ? error.message : "Terjadi kesalahan saat membuka halaman."
  return (
    <main className="flex min-h-svh items-center justify-center bg-background p-4 text-foreground">
      <section className="w-full max-w-md space-y-3 rounded-2xl border bg-card p-6">
        <h1 className="text-xl font-bold">Halaman tidak bisa dibuka</h1>
        <p className="break-words text-sm text-muted-foreground">{message}</p>
        <Link className="inline-flex min-h-10 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground" to="/downloads">Kembali ke Unduh</Link>
      </section>
    </main>
  )
}
