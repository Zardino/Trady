"use client";

import { Bell, CalendarDays, MessageSquare, RefreshCw, Search, UserRound } from "lucide-react";
import { Button } from "@/components/ui/button";

export function DashboardHeader() {
  return (
    <header className="grid gap-3 border-b border-white/[0.07] bg-[#060b12]/72 px-4 py-3 backdrop-blur-xl lg:grid-cols-[minmax(280px,1fr)_auto] lg:px-5">
      <div className="relative min-w-0">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
        <input
          className="h-10 w-full rounded-md border border-white/[0.08] bg-white/[0.035] pl-10 pr-4 text-sm text-slate-200 outline-none transition placeholder:text-slate-600 focus:border-blue-400/50 focus:bg-white/[0.055]"
          placeholder="Search stocks, portfolios, strategies..."
        />
        <span className="pointer-events-none absolute right-3 top-1/2 hidden -translate-y-1/2 rounded border border-white/[0.08] px-1.5 py-0.5 text-[10px] text-slate-500 md:block">
          ⌘ K
        </span>
      </div>

      <div className="flex items-center justify-between gap-2 lg:justify-end">
        <Button variant="outline" className="hidden h-10 border-white/[0.08] bg-white/[0.035] text-slate-300 md:inline-flex">
          <CalendarDays className="h-4 w-4" />
          May 12 - May 18, 2026
        </Button>
        <Button variant="outline" size="icon" aria-label="Refresh dashboard" className="border-white/[0.08] bg-white/[0.035]">
          <RefreshCw className="h-4 w-4" />
        </Button>
        <Button variant="outline" size="icon" aria-label="Notifications" className="relative border-white/[0.08] bg-white/[0.035]">
          <Bell className="h-4 w-4" />
          <span className="absolute -right-1 -top-1 grid h-4 w-4 place-items-center rounded-full bg-blue-500 text-[10px] font-bold text-white">
            6
          </span>
        </Button>
        <Button variant="outline" size="icon" aria-label="Messages" className="hidden border-white/[0.08] bg-white/[0.035] sm:inline-flex">
          <MessageSquare className="h-4 w-4" />
        </Button>
        <button className="flex h-10 items-center gap-3 rounded-md border border-white/[0.08] bg-white/[0.035] px-2.5 text-left transition hover:bg-white/[0.06]">
          <span className="relative grid h-7 w-7 place-items-center rounded-full bg-gradient-to-br from-blue-400 to-violet-500 text-xs font-bold text-white">
            <UserRound className="h-4 w-4" />
            <span className="absolute bottom-0 right-0 h-2.5 w-2.5 rounded-full border-2 border-[#08111c] bg-emerald-400" />
          </span>
          <span className="hidden leading-tight md:block">
            <span className="block text-xs font-semibold text-slate-100">Alex Morgan</span>
            <span className="block text-[11px] text-slate-500">Trady Operator</span>
          </span>
        </button>
      </div>
    </header>
  );
}