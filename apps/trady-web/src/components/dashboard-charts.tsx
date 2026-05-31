"use client";

import type { SVGProps } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Camera, Expand, Maximize2, Settings2, SlidersHorizontal, Star } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import type { EquityPoint, PortfolioSummary } from "@/lib/mock-data";
import { formatCompactCurrency, formatCurrency } from "@/lib/utils";

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;

  return (
    <div className="rounded-lg border border-white/[0.1] bg-[#050b13]/95 px-3 py-2 shadow-card backdrop-blur-xl">
      <p className="text-xs text-slate-500">{label}</p>
      {payload.map((item: any) => (
        <p key={item.dataKey} className="mt-1 text-sm font-semibold" style={{ color: item.color }}>
          {item.name}: {item.dataKey === "volume" ? `${item.value}K` : formatCurrency(item.value)}
        </p>
      ))}
    </div>
  );
}

export function PortfolioPerformanceChart({
  portfolio,
  data,
}: {
  portfolio: PortfolioSummary;
  data: EquityPoint[];
}) {
  const latest = data[data.length - 1]?.equity ?? portfolio.allocatedCapital;
  const first = data[0]?.equity ?? portfolio.allocatedCapital;
  const delta = latest - first;
  const deltaPct = (delta / first) * 100;

  return (
    <Card className="overflow-hidden border-white/[0.08] bg-[#07111c]/82">
      <CardContent className="p-0">
        <div className="flex min-h-12 items-center justify-between border-b border-white/[0.07] px-4">
          <div className="flex min-w-0 items-center gap-3">
            <span className="grid h-8 w-8 place-items-center text-blue-400">
              <SlidersHorizontal className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <p className="truncate text-sm font-semibold text-slate-100">{portfolio.name}</p>
                <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
              </div>
              <p className="text-xs text-slate-500">
                {portfolio.model} · {portfolio.timeframe} · {portfolio.topTickers.join(", ")}
              </p>
            </div>
          </div>

          <div className="hidden items-center gap-1 md:flex">
            {["1D", "1W", "1M", "3M", "YTD"].map((item) => (
              <button
                key={item}
                className={item === "YTD" ? "rounded-md bg-white/[0.08] px-2 py-1 text-xs text-white" : "rounded-md px-2 py-1 text-xs text-slate-500 hover:bg-white/[0.04] hover:text-slate-200"}
              >
                {item}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 text-slate-500">
            <Settings2 className="h-4 w-4" />
            <Expand className="h-4 w-4" />
            <Camera className="h-4 w-4" />
          </div>
        </div>

        <div className="grid lg:grid-cols-[42px_minmax(0,1fr)]">
          <div className="hidden border-r border-white/[0.07] py-4 text-slate-500 lg:grid">
            {[Maximize2, SlidersHorizontal, ActivityIcon, Settings2].map((Icon, index) => (
              <span key={index} className="grid h-9 place-items-center">
                <Icon className="h-4 w-4" />
              </span>
            ))}
          </div>

          <div>
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div>
                <p className="text-xs text-slate-500">Selected portfolio equity</p>
                <div className="mt-1 flex flex-wrap items-baseline gap-2">
                  <strong className="text-xl font-semibold text-slate-100">{formatCurrency(latest)}</strong>
                  <span className={delta >= 0 ? "text-xs font-semibold text-emerald-400" : "text-xs font-semibold text-rose-400"}>
                    {delta >= 0 ? "+" : ""}{formatCompactCurrency(delta)} ({deltaPct.toFixed(2)}%)
                  </span>
                </div>
              </div>
              <div className="flex flex-wrap gap-3 text-xs">
                <span className="text-blue-300">Equity</span>
                <span className="text-violet-300">Benchmark</span>
                <span className="text-slate-500">Volume</span>
              </div>
            </div>

            <div className="h-[360px] px-2 pb-3">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={data}>
                  <defs>
                    <linearGradient id="portfolioFill" x1="0" x2="0" y1="0" y2="1">
                      <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.38} />
                      <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="rgba(148,163,184,0.09)" vertical={false} />
                  <XAxis dataKey="date" stroke="#64748b" tickLine={false} axisLine={false} />
                  <YAxis yAxisId="left" stroke="#64748b" tickLine={false} axisLine={false} width={74} tickFormatter={(value) => formatCompactCurrency(Number(value))} />
                  <YAxis yAxisId="right" orientation="right" stroke="#334155" tickLine={false} axisLine={false} width={34} />
                  <Tooltip content={<ChartTooltip />} />
                  <Bar yAxisId="right" name="Volume" dataKey="volume" fill="rgba(34,197,94,0.24)" radius={[3, 3, 0, 0]} />
                  <Area yAxisId="left" name="Equity" type="monotone" dataKey="equity" stroke="#3b82f6" strokeWidth={2.4} fill="url(#portfolioFill)" />
                  <Line yAxisId="left" name="Benchmark" type="monotone" dataKey="benchmark" stroke="#8b5cf6" strokeWidth={2} dot={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function ActivityIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" {...props}>
      <path d="M3 12h4l3 8 4-16 3 8h4" />
    </svg>
  );
}

export function MiniAreaChart({ data }: { data: EquityPoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={42}>
      <AreaChart data={data}>
        <defs>
          <linearGradient id="miniFill" x1="0" x2="0" y1="0" y2="1">
            <stop offset="5%" stopColor="#22c55e" stopOpacity={0.32} />
            <stop offset="95%" stopColor="#22c55e" stopOpacity={0} />
          </linearGradient>
        </defs>
        <Area type="monotone" dataKey="equity" stroke="#22c55e" strokeWidth={2} fill="url(#miniFill)" />
      </AreaChart>
    </ResponsiveContainer>
  );
}