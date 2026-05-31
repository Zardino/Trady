"use client";

import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import type { LucideIcon } from "lucide-react";
import {
  Bot,
  BriefcaseBusiness,
  ChevronDown,
  Menu,
  Plus,
  Radio,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import { PortfolioPerformanceChart } from "@/components/dashboard-charts";
import { DashboardHeader } from "@/components/dashboard-header";
import { LiveLogs } from "@/components/live-logs";
import { Sidebar } from "@/components/sidebar";
import { TradesTable } from "@/components/trades-table";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  allocation,
  equityForPortfolio,
  kpiIcons,
  portfolioSummaries,
  riskOverview,
  sharedCapital,
  systemStatus,
  watchlist,
} from "@/lib/mock-data";
import { cn, formatCompactCurrency, formatCurrency, formatPercent } from "@/lib/utils";

export function DashboardShell() {
  const [selectedPortfolioId, setSelectedPortfolioId] = useState(1);
  const selectedPortfolio = portfolioSummaries.find((portfolio) => portfolio.id === selectedPortfolioId) ?? portfolioSummaries[0];
  const selectedEquity = useMemo(() => equityForPortfolio(selectedPortfolio.id), [selectedPortfolio.id]);
  const totalOpenPositions = portfolioSummaries.reduce((total, portfolio) => total + portfolio.openPositions, 0);

  const kpis = [
    {
      label: "Total Balance",
      value: formatCurrency(sharedCapital.totalBalance),
      detail: `${formatPercent(2.35)} from last week`,
      icon: kpiIcons.balance,
      tone: "success",
    },
    {
      label: "Daily P&L",
      value: formatCurrency(sharedCapital.dailyPnl),
      detail: formatPercent(sharedCapital.dailyPnlPct),
      icon: kpiIcons.pnl,
      tone: "success",
    },
    {
      label: "Selected Return",
      value: formatCurrency(selectedPortfolio.pnlToday),
      detail: `${formatPercent(selectedPortfolio.pnlTodayPct)} today`,
      icon: kpiIcons.return,
      tone: selectedPortfolio.pnlToday >= 0 ? "success" : "danger",
    },
    {
      label: "Open Positions",
      value: String(totalOpenPositions),
      detail: `${selectedPortfolio.longPositions} Long · ${selectedPortfolio.shortPositions} Short selected`,
      icon: kpiIcons.positions,
      tone: "default",
    },
  ] as const;

  return (
    <div className="min-h-screen overflow-hidden bg-[#02060d] text-slate-200">
      <div className="fixed inset-0 -z-10 bg-[radial-gradient(circle_at_32%_0%,rgba(37,99,235,0.2),transparent_30%),radial-gradient(circle_at_78%_12%,rgba(124,58,237,0.16),transparent_32%)]" />
      <div className="flex min-h-screen">
        <Sidebar />

        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex items-center gap-3 border-b border-white/[0.07] bg-[#050a12]/90 px-4 py-3 backdrop-blur-xl xl:hidden">
            <Button variant="outline" size="icon" aria-label="Open navigation" className="border-white/[0.08] bg-white/[0.035]">
              <Menu className="h-4 w-4" />
            </Button>
            <div>
              <p className="text-sm font-semibold">Trady</p>
              <p className="text-xs text-slate-500">IBKR stock bot</p>
            </div>
          </div>

          <DashboardHeader />

          <main className="grid gap-4 p-4 2xl:grid-cols-[minmax(0,1fr)_380px]">
            <section className="min-w-0 space-y-4">
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                {kpis.map((kpi, index) => (
                  <KpiCard key={kpi.label} {...kpi} index={index} />
                ))}
              </div>

              <div className="grid gap-4 xl:grid-cols-[260px_minmax(0,1fr)]">
                <PortfolioSelector selectedId={selectedPortfolio.id} onSelect={setSelectedPortfolioId} />
                <PortfolioPerformanceChart portfolio={selectedPortfolio} data={selectedEquity} />
              </div>

              <section className="grid gap-4 xl:grid-cols-[minmax(0,1.1fr)_minmax(360px,0.9fr)]">
                <TradesTable />
                <RiskOverview />
              </section>
            </section>

            <RightRail />

            <section className="2xl:col-span-2">
              <LiveLogs />
            </section>
          </main>
        </div>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  detail,
  icon: Icon,
  tone,
  index,
}: {
  label: string;
  value: string;
  detail: string;
  icon: LucideIcon;
  tone: "success" | "danger" | "default";
  index: number;
}) {
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.04 }}>
      <Card className="overflow-hidden border-white/[0.08] bg-[#07111c]/82">
        <CardContent className="p-4">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">{label}</p>
              <p className="mt-2 text-2xl font-semibold tracking-tight text-white">{value}</p>
              <p className={cn("mt-1 text-xs font-semibold", tone === "success" ? "text-emerald-400" : tone === "danger" ? "text-rose-400" : "text-blue-300")}>
                {detail}
              </p>
            </div>
            <div className={cn("grid h-10 w-10 place-items-center rounded-md border bg-white/[0.035]", tone === "success" ? "border-emerald-400/20 text-emerald-400" : tone === "danger" ? "border-rose-400/20 text-rose-400" : "border-blue-400/20 text-blue-400")}>
              <Icon className="h-5 w-5" />
            </div>
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
}

function PortfolioSelector({
  selectedId,
  onSelect,
}: {
  selectedId: number;
  onSelect: (id: number) => void;
}) {
  return (
    <Card className="border-white/[0.08] bg-[#07111c]/82">
      <CardHeader className="border-b border-white/[0.07] p-4">
        <div>
          <CardTitle>Trady Portfolios</CardTitle>
          <p className="mt-1 text-xs text-slate-500">Shared capital split internally</p>
        </div>
        <ChevronDown className="h-4 w-4 text-slate-500" />
      </CardHeader>
      <CardContent className="max-h-[440px] space-y-2 overflow-y-auto p-3">
        {portfolioSummaries.map((portfolio) => {
          const active = portfolio.id === selectedId;
          return (
            <button
              key={portfolio.id}
              onClick={() => onSelect(portfolio.id)}
              className={cn(
                "w-full rounded-md border p-3 text-left transition",
                active
                  ? "border-blue-400/35 bg-blue-500/12"
                  : "border-white/[0.06] bg-white/[0.025] hover:border-white/[0.12] hover:bg-white/[0.04]",
              )}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-100">{portfolio.name}</p>
                  <p className="mt-1 truncate text-[11px] text-slate-500">{portfolio.model}</p>
                </div>
                <Badge tone={portfolio.pnlToday >= 0 ? "success" : "danger"} className="h-6 shrink-0">
                  {formatPercent(portfolio.pnlTodayPct)}
                </Badge>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2 text-[11px]">
                <span className="rounded bg-white/[0.035] px-2 py-1 text-slate-400">{Math.round(portfolio.capitalWeight * 100)}%</span>
                <span className="rounded bg-white/[0.035] px-2 py-1 text-slate-400">{portfolio.openPositions} pos.</span>
                <span className="rounded bg-white/[0.035] px-2 py-1 text-slate-400">{portfolio.lastSignal}</span>
              </div>
            </button>
          );
        })}
      </CardContent>
    </Card>
  );
}

function RightRail() {
  return (
    <aside className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-1">
      <WatchlistPanel />
      <AllocationPanel />
      <SystemStatusPanel />
    </aside>
  );
}

function WatchlistPanel() {
  return (
    <Card className="border-white/[0.08] bg-[#07111c]/82">
      <CardHeader className="border-b border-white/[0.07] p-4">
        <CardTitle>Stock Watchlist</CardTitle>
        <Plus className="h-4 w-4 text-slate-500" />
      </CardHeader>
      <CardContent className="p-0">
        <div className="grid grid-cols-[1fr_72px_76px] border-b border-white/[0.07] px-4 py-2 text-[11px] font-semibold text-slate-500">
          <span>Symbol</span>
          <span className="text-right">Price</span>
          <span className="text-right">Change</span>
        </div>
        {watchlist.map((item) => (
          <div key={item.symbol} className="grid grid-cols-[1fr_72px_76px] items-center px-4 py-2.5 text-xs">
            <span>
              <span className="block font-semibold text-slate-200">{item.symbol}</span>
              <span className="block text-[10px] text-slate-500">{item.name}</span>
            </span>
            <span className="text-right text-slate-300">{item.price.toFixed(2)}</span>
            <span className={item.changePct >= 0 ? "text-right font-semibold text-emerald-400" : "text-right font-semibold text-rose-400"}>
              {formatPercent(item.changePct)}
            </span>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function AllocationPanel() {
  const gradient = `conic-gradient(${allocation.map((item, index) => `${item.color} ${allocation.slice(0, index).reduce((sum, entry) => sum + entry.value, 0)}% ${allocation.slice(0, index + 1).reduce((sum, entry) => sum + entry.value, 0)}%`).join(", ")})`;

  return (
    <Card className="border-white/[0.08] bg-[#07111c]/82">
      <CardHeader className="border-b border-white/[0.07] p-4">
        <CardTitle>Capital Allocation</CardTitle>
        <button className="text-xs font-medium text-blue-400">View Details</button>
      </CardHeader>
      <CardContent className="grid gap-4 p-4 sm:grid-cols-[140px_1fr] 2xl:grid-cols-[140px_1fr]">
        <div className="relative mx-auto h-32 w-32 rounded-full" style={{ background: gradient }}>
          <div className="absolute inset-4 grid place-items-center rounded-full bg-[#07111c] text-center">
            <span className="text-[10px] text-slate-500">Total</span>
            <strong className="text-sm text-white">{formatCompactCurrency(sharedCapital.totalBalance)}</strong>
          </div>
        </div>
        <div className="space-y-2">
          {allocation.map((item) => (
            <div key={item.label} className="flex items-center justify-between gap-3 text-xs">
              <span className="flex min-w-0 items-center gap-2 text-slate-400">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: item.color }} />
                <span className="truncate">{item.label}</span>
              </span>
              <strong className="text-slate-200">{item.value}%</strong>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function SystemStatusPanel() {
  return (
    <Card className="border-white/[0.08] bg-[#07111c]/82 lg:col-span-2 2xl:col-span-1">
      <CardHeader className="border-b border-white/[0.07] p-4">
        <CardTitle>System Status</CardTitle>
        <ShieldCheck className="h-4 w-4 text-emerald-400" />
      </CardHeader>
      <CardContent className="grid gap-2 p-4 sm:grid-cols-2">
        {systemStatus.map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.label} className="rounded-md border border-white/[0.07] bg-white/[0.025] p-3">
              <div className="flex items-start gap-3">
                <Icon className="mt-0.5 h-4 w-4 text-blue-400" />
                <div>
                  <p className="text-xs text-slate-500">{item.label}</p>
                  <p className="mt-0.5 text-sm font-semibold text-emerald-400">{item.value}</p>
                  <p className="text-[11px] text-slate-500">{item.detail}</p>
                </div>
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}

function RiskOverview() {
  const riskColor = riskOverview.score > 80 ? "#ef4444" : riskOverview.score > 60 ? "#f59e0b" : "#22c55e";

  return (
    <Card className="border-white/[0.08] bg-[#07111c]/82">
      <CardHeader className="border-b border-white/[0.07] p-4">
        <CardTitle>Risk Overview</CardTitle>
        <Badge tone="warning" className="h-6">{riskOverview.label}</Badge>
      </CardHeader>
      <CardContent className="grid gap-5 p-4 md:grid-cols-[170px_1fr]">
        <div className="relative mx-auto grid h-36 w-36 place-items-center rounded-full" style={{ background: `conic-gradient(${riskColor} ${riskOverview.score}%, rgba(255,255,255,0.07) 0)` }}>
          <div className="grid h-24 w-24 place-items-center rounded-full bg-[#07111c] text-center">
            <div>
              <strong className="block text-3xl text-white">{riskOverview.score}</strong>
              <span className="text-xs font-semibold text-amber-400">{riskOverview.label}</span>
            </div>
          </div>
        </div>
        <div className="space-y-3 text-sm">
          <RiskRow label="Risk Score" value={`${riskOverview.score} / 100`} />
          <RiskRow label="Portfolio VaR (1D)" value={formatCurrency(riskOverview.varOneDay)} />
          <RiskRow label="Max Drawdown" value={`${riskOverview.maxDrawdown}%`} />
          <RiskRow label="Leverage Used" value={`${riskOverview.leverage}x`} />
          <RiskRow label="Exposure" value={`${riskOverview.exposure}%`} />
        </div>
      </CardContent>
    </Card>
  );
}

function RiskRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
      <span className="text-slate-500">{label}</span>
      <strong className="text-slate-200">{value}</strong>
    </div>
  );
}