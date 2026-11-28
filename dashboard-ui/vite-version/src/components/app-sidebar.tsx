"use client"

import { Download, FolderHeart, House, LaptopMinimal, Settings2, UsersRound } from "lucide-react"
import { Link } from "react-router-dom"
import { Logo } from "@/components/logo"
import { NavMain } from "@/components/nav-main"
import { NavUser } from "@/components/nav-user"
import { Sidebar, SidebarContent, SidebarFooter, SidebarHeader, SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar"

const navGroups = [{
  label: "DownloadTIR",
  items: [
    { title: "Beranda", url: "/dashboard", icon: House },
    { title: "Unduh", url: "/downloads", icon: Download },
    { title: "Koleksi", url: "/library", icon: FolderHeart },
    { title: "Riwayat pengguna", url: "/users", icon: UsersRound },
    { title: "Perangkat", url: "/device", icon: LaptopMinimal },
    { title: "Pengaturan", url: "/settings", icon: Settings2 },
  ],
}]

export function AppSidebar({ ...props }: React.ComponentProps<typeof Sidebar>) {
  return (
    <Sidebar {...props}>
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" render={<Link to="/dashboard" />}>
              <div className="flex aspect-square size-9 items-center justify-center rounded-xl bg-primary text-primary-foreground"><Logo size={24} className="text-current" /></div>
              <div className="grid flex-1 text-left text-sm leading-tight">
                <span className="truncate font-semibold">DownloadTIR</span>
                <span className="truncate text-xs text-muted-foreground">Media dashboard</span>
              </div>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>{navGroups.map((group) => <NavMain key={group.label} label={group.label} items={group.items} />)}</SidebarContent>
      <SidebarFooter><NavUser user={{ name: "Admin", email: "Panel lokal", avatar: "" }} /></SidebarFooter>
    </Sidebar>
  )
}
