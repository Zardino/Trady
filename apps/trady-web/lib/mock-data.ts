import {
  Activity,
  BarChart3,
  Bot,
  BriefcaseBusiness,
  Cpu,
  Database,
  Gauge,
  HardDrive,
  LineChart,
  Radio,
  Settings,
  Shield,
  Signal,
  Wallet,
  Wifi,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export type Tone = "success" | "warning" | "danger" | "default" | "muted";

export type PortfolioSummary = {
  id: number;
  name: string;
  model: string;
  timeframe: string;
  capitalWeight: number;
  allocatedCapital: number;
  pnlToday: number;
  pnlTodayPct: number;
  totalReturnPct: number;
  openPositions: number;
  longPositions: number;
  shortPositions: number;
  lastSignal: "BUY" | "SELL" | "HOLD";
  status: "Active" | "Paused";
  topTickers: string[];
};

export type EquityPoint = {
  date: string;
  equity: number;
  benchmark: number;
  volume: number;
};

export type Trade = {
  date: string;
  ticker: string;
  portfolio: string;
  action: "BUY" | "SELL";
  entry: number;
  exit: number | null;
  quantity: number;
  pnl: number;
  status: "Closed" | "Open" | "Queued";
};

export type WatchlistItem = {
  symbol: string;
  name: string;
  price: number;
  change: number;
  changePct: number;
};

export type AllocationItem = {
  label: string;
  value: number;
  color: string;
};

export type SystemStatusItem = {
  label: string;
  value: string;
  detail: string;
  tone: Tone;
  icon: LucideIcon;
};

export type LogEntry = {
  timestamp: string;
  level: "INFO" | "WARN" | "ERROR";
  message: string;
};

export const sharedCapital = {
  totalBalance: 124_580.75,
  dailyPnl: 2342.18,
  dailyPnlPct: 1.89,
  weeklyReturn: 8642.33,
  weeklyReturnPct: 7.48,
};

export const sidebarItems = [
  { label: "Dashboard", icon: BarChart3 },
  { label: "Portfolios", icon: BriefcaseBusiness },
  { label: "IBKR", icon: Wifi },
  { label: "Orders", icon: Wallet },
  { label: "Signals", icon: Signal, count: 3 },
  { label: "Risk", icon: Shield },
  { label: "Logs", icon: Database },
  { label: "Settings", icon: Settings },
];

export const portfolioSummaries: PortfolioSummary[] = [
  { id: 1, name: "Momentum Score", model: "XGBoost Classifier", timeframe: "daily", capitalWeight: 0.15, allocatedCapital: 18687.11, pnlToday: 421.5, pnlTodayPct: 2.25, totalReturnPct: 12.4, openPositions: 7, longPositions: 6, shortPositions: 1, lastSignal: "BUY", status: "Active", topTickers: ["NVDA", "MSFT", "AMD"] },
  { id: 2, name: "Mean Reversion", model: "Z-Score + Logistic Regression", timeframe: "daily", capitalWeight: 0.1, allocatedCapital: 12458.08, pnlToday: 118.2, pnlTodayPct: 0.95, totalReturnPct: 5.8, openPositions: 5, longPositions: 3, shortPositions: 2, lastSignal: "HOLD", status: "Active", topTickers: ["AAPL", "META", "CRM"] },
  { id: 3, name: "Trend Following", model: "LSTM PyTorch", timeframe: "daily", capitalWeight: 0.15, allocatedCapital: 18687.11, pnlToday: 506.8, pnlTodayPct: 2.71, totalReturnPct: 15.2, openPositions: 8, longPositions: 7, shortPositions: 1, lastSignal: "BUY", status: "Active", topTickers: ["AVGO", "LLY", "COST"] },
  { id: 4, name: "Pairs Trading", model: "Cointegration + OLS", timeframe: "daily", capitalWeight: 0.1, allocatedCapital: 12458.08, pnlToday: -63.4, pnlTodayPct: -0.51, totalReturnPct: 3.6, openPositions: 4, longPositions: 2, shortPositions: 2, lastSignal: "SELL", status: "Active", topTickers: ["XOM", "CVX", "COP"] },
  { id: 5, name: "Breakout Intraday", model: "Random Forest + Volume", timeframe: "5min", capitalWeight: 0.1, allocatedCapital: 12458.08, pnlToday: 289.1, pnlTodayPct: 2.32, totalReturnPct: 8.9, openPositions: 6, longPositions: 5, shortPositions: 1, lastSignal: "BUY", status: "Active", topTickers: ["TSLA", "AMD", "NFLX"] },
  { id: 6, name: "Factor Investing", model: "Ridge Regression Multi-Factor", timeframe: "weekly", capitalWeight: 0.1, allocatedCapital: 12458.08, pnlToday: 44.9, pnlTodayPct: 0.36, totalReturnPct: 4.8, openPositions: 10, longPositions: 10, shortPositions: 0, lastSignal: "HOLD", status: "Active", topTickers: ["BRK.B", "JPM", "UNH"] },
  { id: 7, name: "Sentiment NLP", model: "FinBERT fine-tuned", timeframe: "daily", capitalWeight: 0.1, allocatedCapital: 12458.08, pnlToday: 172.2, pnlTodayPct: 1.38, totalReturnPct: 6.7, openPositions: 5, longPositions: 4, shortPositions: 1, lastSignal: "BUY", status: "Active", topTickers: ["GOOGL", "AMZN", "META"] },
  { id: 8, name: "Volatility Targeting", model: "GARCH + Rules", timeframe: "daily", capitalWeight: 0.05, allocatedCapital: 6229.04, pnlToday: 33.6, pnlTodayPct: 0.54, totalReturnPct: 2.9, openPositions: 3, longPositions: 3, shortPositions: 0, lastSignal: "HOLD", status: "Active", topTickers: ["SPY", "QQQ", "IWM"] },
  { id: 9, name: "RL Intraday Allocator", model: "PPO Agent", timeframe: "5min", capitalWeight: 0.1, allocatedCapital: 12458.08, pnlToday: 361.7, pnlTodayPct: 2.9, totalReturnPct: 10.6, openPositions: 7, longPositions: 6, shortPositions: 1, lastSignal: "BUY", status: "Active", topTickers: ["NVDA", "TSLA", "SMCI"] },
  { id: 10, name: "Ensemble Voting", model: "Voting Ensemble", timeframe: "daily", capitalWeight: 0.05, allocatedCapital: 6229.04, pnlToday: 459.5, pnlTodayPct: 7.38, totalReturnPct: 18.1, openPositions: 9, longPositions: 8, shortPositions: 1, lastSignal: "BUY", status: "Active", topTickers: ["MSFT", "NVDA", "AVGO"] },
];

export function equityForPortfolio(portfolioId: number): EquityPoint[] {
  const portfolio = portfolioSummaries.find((item) => item.id === portfolioId) ?? portfolioSummaries[0];
  const drift = portfolio.totalReturnPct / 100;
  return [
    { date: "Jan", equity: portfolio.allocatedCapital * (1 - drift * 0.56), benchmark: portfolio.allocatedCapital * 0.98, volume: 18 },
    { date: "Feb", equity: portfolio.allocatedCapital * (1 - drift * 0.28), benchmark: portfolio.allocatedCapital * 1.01, volume: 24 },
    { date: "Mar", equity: portfolio.allocatedCapital * (1 + drift * 0.08), benchmark: portfolio.allocatedCapital * 1.03, volume: 31 },
    { date: "Apr", equity: portfolio.allocatedCapital * (1 + drift * 0.02), benchmark: portfolio.allocatedCapital * 1.02, volume: 22 },
    { date: "May", equity: portfolio.allocatedCapital * (1 + drift * 0.34), benchmark: portfolio.allocatedCapital * 1.05, volume: 36 },
    { date: "Jun", equity: portfolio.allocatedCapital * (1 + drift * 0.52), benchmark: portfolio.allocatedCapital * 1.06, volume: 29 },
    { date: "Jul", equity: portfolio.allocatedCapital * (1 + drift * 0.72), benchmark: portfolio.allocatedCapital * 1.08, volume: 42 },
    { date: "Aug", equity: portfolio.allocatedCapital * (1 + drift), benchmark: portfolio.allocatedCapital * 1.09, volume: 47 },
  ].map((point) => ({
    ...point,
    equity: Math.round(point.equity),
    benchmark: Math.round(point.benchmark),
  }));
}

export const watchlist: WatchlistItem[] = [
  { symbol: "NVDA", name: "NVIDIA", price: 942.2, change: 18.45, changePct: 1.99 },
  { symbol: "MSFT", name: "Microsoft", price: 428.14, change: 5.32, changePct: 1.26 },
  { symbol: "AAPL", name: "Apple", price: 191.48, change: -1.84, changePct: -0.95 },
  { symbol: "AMZN", name: "Amazon", price: 184.02, change: 2.14, changePct: 1.18 },
  { symbol: "META", name: "Meta Platforms", price: 501.33, change: 7.05, changePct: 1.43 },
  { symbol: "TSLA", name: "Tesla", price: 182.36, change: -4.18, changePct: -2.24 },
  { symbol: "AVGO", name: "Broadcom", price: 1368.7, change: 20.6, changePct: 1.53 },
];

export const allocation: AllocationItem[] = [
  { label: "Momentum", value: 15, color: "#3b82f6" },
  { label: "Trend", value: 15, color: "#8b5cf6" },
  { label: "Intraday", value: 20, color: "#06b6d4" },
  { label: "Core Factors", value: 20, color: "#22c55e" },
  { label: "Stat Arb", value: 10, color: "#f59e0b" },
  { label: "Other", value: 20, color: "#64748b" },
];

export const recentTrades: Trade[] = [
  { date: "13:42", ticker: "NVDA", portfolio: "Momentum Score", action: "SELL", entry: 912.4, exit: 942.2, quantity: 8, pnl: 238.4, status: "Closed" },
  { date: "12:58", ticker: "MSFT", portfolio: "Ensemble Voting", action: "BUY", entry: 428.14, exit: null, quantity: 12, pnl: 0, status: "Open" },
  { date: "11:34", ticker: "AAPL", portfolio: "Mean Reversion", action: "SELL", entry: 193.21, exit: 191.48, quantity: 20, pnl: 34.6, status: "Closed" },
  { date: "10:15", ticker: "AMD", portfolio: "Breakout Intraday", action: "BUY", entry: 163.72, exit: null, quantity: 30, pnl: 0, status: "Queued" },
  { date: "09:47", ticker: "TSLA", portfolio: "RL Intraday Allocator", action: "SELL", entry: 189.56, exit: 182.36, quantity: 10, pnl: 72, status: "Closed" },
];

export const riskOverview = {
  score: 72,
  label: "Moderate",
  varOneDay: 3210.45,
  maxDrawdown: 11.3,
  leverage: 2.45,
  exposure: 68.7,
};

export const systemStatus: SystemStatusItem[] = [
  { label: "VPS", value: "Online", detail: "32ms", tone: "success", icon: Radio },
  { label: "Broker", value: "Connected", detail: "IBKR paper", tone: "success", icon: Wifi },
  { label: "Strategy Engine", value: "Active", detail: "Trady v0.2", tone: "success", icon: Bot },
  { label: "Data Feed", value: "Live", detail: "High frequency", tone: "success", icon: Activity },
  { label: "CPU", value: "42%", detail: "stable", tone: "default", icon: Cpu },
  { label: "Disk", value: "51%", detail: "122 GB free", tone: "default", icon: HardDrive },
];

export const liveLogs: LogEntry[] = [
  { timestamp: "13:44:02", level: "INFO", message: "Trady received broker snapshot from IBKR paper gateway." },
  { timestamp: "13:43:58", level: "INFO", message: "Risk checks passed for selected portfolio rebalance." },
  { timestamp: "13:42:31", level: "INFO", message: "Order filled: SELL NVDA x8 @ 942.20." },
  { timestamp: "13:41:10", level: "WARN", message: "Momentum exposure is close to configured soft limit." },
  { timestamp: "13:39:44", level: "INFO", message: "Websocket heartbeat healthy, latency 34ms." },
];

export const kpiIcons = {
  balance: Wallet,
  pnl: Activity,
  return: LineChart,
  positions: BriefcaseBusiness,
  risk: Gauge,
};