// Dati/costanti placeholder della dashboard home. Estratti da app/page.tsx per
// separare i CONTENUTI (qui) dalla COMPOSIZIONE (page.tsx) e dai COMPONENTI
// (components/dashboard/*). Solo le card Total Balance e Open Positions usano
// dati reali (via useBrokerSnapshot); tutto il resto qui è placeholder.

import {
  Briefcase,
  Database,
  LineChart,
  Settings,
  Shield,
  Trophy,
  WalletCards,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export const account = {
  name: "IBKR Paper Account",
  id: "DUN049578",
  dateLabel: "25 mag 2026, 11:39:02",
  version: "v1.0.8",
  searchPlaceholder: "Search stocks, assets, strategies...",
};

export type NavItem = { id: string; label: string; icon: LucideIcon; badge?: string; active?: boolean };

export const navItems: NavItem[] = [
  { id: "dashboard", label: "Dashboard", icon: WalletCards, active: true },
  { id: "markets", label: "Markets", icon: LineChart },
  { id: "portfolio", label: "Portfolio", icon: Briefcase },
  { id: "orders", label: "Orders", icon: Database },
  { id: "signals", label: "Signals", icon: Zap, badge: "3" },
  { id: "risk", label: "Risk", icon: Shield },
  { id: "settings", label: "Settings", icon: Settings },
];

export type Kpi = {
  label: string;
  value: string;
  detail: string;
  icon: LucideIcon;
  tone: "blue" | "green" | "purple" | "orange";
  eye?: boolean;
};

// Riga KPI (4 card, ordine sinistra→destra):
//   1 · Total Balance    — dati reali IBKR (componente <TotalBalanceCard/>)
//   2 · Daily P&L        — placeholder (qui sotto)
//   3 · Open Positions   — dati reali IBKR (componente <OpenPositionsCard/>)
//   4 · Best Portfolio   — placeholder strutturato (qui sotto)
export const dailyPnl: Kpi = { label: "Daily P&L", value: "0 €", detail: "0.00% internal P&L", icon: LineChart, tone: "green" };

// Best Portfolio — portafoglio col miglior rendimento storico di sempre.
// Per ora placeholder: quando esisterà l'endpoint dedicato (es.
// /portfolios/all-time-best) basterà sostituire name/returnPct con i dati veri.
export const bestPortfolio = {
  label: "Best Portfolio",
  name: "Momentum Core",
  returnPct: "143.8%",
  caption: "all-time return",
  icon: Trophy,
  tone: "purple" as const,
};

export const chart = {
  title: "Portfolios",
  timeframes: ["1D", "1W", "1M", "3M", "YTD"] as const,
  activeTimeframe: "1M",
  ohlcTitle: "Portfolio performance · real history",
  ohlcStatus: "Portfolio performance history is not configured",
  selectedPortfolios: "All configured",
  timeframeLabel: "1M",
  statusLabel: "Data unavailable",
  overlayTitle: "Portfolio performance unavailable",
  overlayDetail: "Portfolio performance history is not configured",
  capitalFlow: "not configured",
  priceAxis: [
    { label: "72,000.00", y: 90 },
    { label: "68,000.00", y: 125 },
    { label: "60,000.00", y: 170 },
    { label: "56,000.00", y: 213 },
    { label: "52,000.00", y: 256 },
    { label: "48,000.00", y: 300 },
  ],
};

export const topTradesEmpty = "No broker executions available; using Virtual Portfolio Engine trades if available";

export const recentTradesEmpty = "No broker executions available; using Virtual Portfolio Engine trades if available";

export const paper = {
  title: "Paper Trading",
  badge: "Paper",
  balanceLabel: "Net Liquidation Value",
  balance: "1.116.424 €",
  totalPnl: "143.487 € total P&L",
  exposure: "82%",
  metrics: [
    { label: "Cash", value: "197.589 €" },
    { label: "Buying Power", value: "5.418.265 €" },
    { label: "Unrealized", value: "143.487 €", tone: "up" },
    { label: "Realized", value: "0 €" },
    { label: "Positions", value: "1 open" },
    { label: "Leverage", value: "0.82x" },
  ] as { label: string; value: string; tone?: "up" | "down" }[],
  foot: [
    { label: "Top allocation", value: "NVDA 100.0%" },
    { label: "Latest trade", value: "No broker executions available; using Virtual Portfolio Engine" },
    { label: "History", value: "Portfolio performance history is not configured" },
  ],
};

export const allocation = {
  total: "1.071.400 €",
  gradient: "conic-gradient(#f59e0b 0% 100%)",
  items: [{ label: "NVDA", weight: "100.0%", color: "#f59e0b" }],
};

export type SystemTone = "ok" | "warning" | "error" | "unavailable";
export const systemItems: { label: string; value: string; detail: string; icon: LucideIcon; tone: SystemTone }[] = [
  { label: "VPS", value: "Online", detail: "28.5% CPU · 3.5% disk", icon: Database, tone: "ok" },
  { label: "Broker", value: "Connected", detail: "Connected to IBKR paper API", icon: LineChart, tone: "ok" },
  { label: "Strategy Engine", value: "Active", detail: "active", icon: Zap, tone: "ok" },
  { label: "Data Feed", value: "Live", detail: "active", icon: Database, tone: "ok" },
];
export const systemNote = "No system issues detected";

// Pattern decorativo dei candlestick del grafico (placeholder, non dati reali).
export const candles: ReadonlyArray<readonly [number, number, number, "up" | "down"]> = [
  [64, 278, 16, "up"], [84, 265, 42, "down"], [104, 252, 54, "up"], [124, 246, 35, "down"],
  [144, 236, 57, "up"], [164, 226, 48, "up"], [184, 211, 73, "up"], [204, 199, 52, "down"],
  [224, 187, 67, "up"], [244, 174, 92, "up"], [264, 152, 70, "down"], [284, 120, 132, "up"],
  [304, 112, 102, "down"], [324, 128, 93, "down"], [344, 145, 68, "up"], [364, 161, 76, "down"],
  [384, 176, 58, "down"], [404, 182, 44, "up"], [424, 191, 40, "down"], [444, 196, 35, "up"],
  [464, 202, 31, "down"], [484, 208, 36, "down"], [504, 214, 42, "down"], [524, 218, 33, "up"],
  [544, 224, 37, "down"], [564, 229, 44, "down"], [584, 235, 36, "up"], [604, 224, 69, "up"],
  [624, 211, 84, "up"], [644, 196, 75, "up"], [664, 180, 91, "up"], [684, 159, 100, "up"],
  [704, 142, 110, "up"], [724, 121, 93, "down"], [744, 137, 72, "down"], [764, 153, 66, "up"],
  [784, 146, 61, "up"], [804, 134, 55, "up"], [824, 126, 62, "up"], [844, 119, 54, "up"],
];

export const chartTools = [
  { id: "cursor", label: "Cursor / selection", glyph: "+" },
  { id: "trendline", label: "Trendline", glyph: "⌁" },
  { id: "annotation", label: "Annotation", glyph: "≋" },
  { id: "zoom", label: "Zoom", glyph: "⌬" },
  { id: "reset", label: "Reset view", glyph: "⇄" },
  { id: "curve", label: "Curve tool", glyph: "⌒" },
  { id: "text", label: "Text note", glyph: "T" },
  { id: "indicator", label: "Indicators", glyph: "⊕" },
  { id: "layout", label: "Chart layout", glyph: "▱" },
  { id: "focus", label: "Focus mode", glyph: "⊙" },
  { id: "layers", label: "Layers", glyph: "▣" },
];
