"use client";

import { motion } from "framer-motion";
import { Moon, Sparkles } from "lucide-react";
import { sidebarItems } from "@/lib/mock-data";
import { cn } from "@/lib/utils";

export function Sidebar() {
  return (
    <aside className="hidden w-[230px] shrink-0 border-r border-white/[0.08] bg-[#050a12]/92 p-4 backdrop-blur-xl xl:block">
      <div className="mb-6 flex items-center gap-3 px-1">
        <div className="flex h-9 w-9 items-center justify-center rounded-md bg-gradient-to-b from-blue-400/30 to-blue-700/20">
          <span className="h-6 w-1 rounded-full bg-blue-400 shadow-[0_0_20px_rgba(59,130,246,0.75)]" />
          <span className="ml-1 h-4 w-1 rounded-full bg-violet-400" />
          <span className="ml-1 h-7 w-1 rounded-full bg-cyan-300" />
        </div>
        <div>
          <p className="text-sm font-bold tracking-tight text-white">Trady</p>
          <p className="text-[11px] text-slate-500">IBKR stock bot</p>
        </div>
      </div>

      <nav className="space-y-1">
        {sidebarItems.map((item, index) => {
          const Icon = item.icon;
          const active = index === 0;
          return (
            <motion.button
              key={item.label}
              whileHover={{ x: 3 }}
              className={cn(
                "flex h-10 w-full items-center gap-3 rounded-md px-3 text-left text-sm transition",
                active
                  ? "bg-blue-500/18 text-white shadow-[inset_0_0_0_1px_rgba(59,130,246,0.28)]"
                  : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100",
              )}
            >
              <Icon className="h-4 w-4" />
              <span className="flex-1">{item.label}</span>
              {item.count ? (
                <span className="grid h-5 min-w-5 place-items-center rounded-full bg-blue-500/70 px-1.5 text-[10px] font-bold text-white">
                  {item.count}
                </span>
              ) : null}
            </motion.button>
          );
        })}
      </nav>

      <div className="mt-8 rounded-lg border border-white/[0.08] bg-white/[0.035] p-4">
        <div className="mb-3 grid h-8 w-8 place-items-center rounded-md bg-blue-500/15 text-blue-300">
          <Sparkles className="h-4 w-4" />
        </div>
        <p className="text-sm font-semibold text-slate-100">Trady Control</p>
        <p className="mt-1 text-xs leading-5 text-slate-500">
          10 internal portfolios sharing one IBKR paper account.
        </p>
      </div>

      <div className="mt-4 flex items-center justify-between rounded-lg border border-white/[0.08] bg-white/[0.03] p-3">
        <span className="flex items-center gap-2 text-xs font-medium text-slate-300">
          <Moon className="h-4 w-4 text-slate-500" />
          Dark Theme
        </span>
        <span className="relative h-5 w-9 rounded-full bg-blue-500">
          <span className="absolute right-0.5 top-0.5 h-4 w-4 rounded-full bg-white" />
        </span>
      </div>

      <div className="absolute bottom-5 left-4 right-4 text-[11px] text-slate-500">
        v2.4.1 <span className="mx-1 text-emerald-400">●</span> All systems operational
      </div>
    </aside>
  );
}