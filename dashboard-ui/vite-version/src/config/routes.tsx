import type { ComponentType } from "react"
import { Navigate, type RouteObject } from "react-router-dom"
import { AdminGate } from "@/components/admin-gate"

function page(load: () => Promise<{ default: ComponentType }>) {
  return async () => ({ Component: (await load()).default })
}

export const routes: RouteObject[] = [
  // The public app opens on the download form; the admin workspace is a separate gated route group.
  { path: "/", element: <Navigate to="/downloads" replace /> },
  { path: "/downloads", lazy: page(() => import("@/app/downloadtir/pages").then((module) => ({ default: module.DownloadsPage }))) },
  { path: "/tools", lazy: page(() => import("@/app/downloadtir/tools-page")) },
  { path: "/tools/:tool", lazy: page(() => import("@/app/downloadtir/tools-page")) },
  { path: "/collection", lazy: page(() => import("@/app/downloadtir/local-collection").then((module) => ({ default: module.LocalCollectionPage }))) },
  { path: "*", element: <Navigate to="/downloads" replace /> },
  {
    element: <AdminGate />,
    children: [
      { path: "/dashboard", lazy: page(() => import("@/app/dashboard/page")) },
      { path: "/library", lazy: page(() => import("@/app/downloadtir/pages").then((module) => ({ default: module.LibraryPage }))) },
      { path: "/users", lazy: page(() => import("@/app/downloadtir/pages").then((module) => ({ default: module.UsersPage }))) },
      { path: "/device", lazy: page(() => import("@/app/downloadtir/pages").then((module) => ({ default: module.DevicePage }))) },
      { path: "/settings", lazy: page(() => import("@/app/downloadtir/pages").then((module) => ({ default: module.SettingsPage }))) },
    ],
  },
]
