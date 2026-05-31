import type { CSSProperties } from "react";
import {
  Bell,
  Briefcase,
  Camera,
  ChevronDown,
  ChevronRight,
  Database,
  Eye,
  LineChart,
  Maximize,
  MessageSquare,
  MoreHorizontal,
  Plus,
  Search,
  Settings,
  Shield,
  Star,
  Trophy,
  UserRound,
  WalletCards,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { TotalBalanceCard } from "@/components/total-balance-card";
import { OpenPositionsCard } from "@/components/open-positions-card";
import { BrokerSnapshotProvider } from "@/lib/hooks/use-broker-snapshot";

/* ============================================================================
 * Trady Dashboard — replica statica 1:1 dello screenshot di riferimento.
 *
 * NOTA: questa pagina e' SOLO grafica. Nessun pulsante e' collegato, nessun
 * dato e' reale. Tutti i testi/valori visibili sono PLACEHOLDER raccolti nelle
 * costanti qui sotto: modificali liberamente quando collegheremo i dati veri.
 * ========================================================================== */

const account = {
  name: "IBKR Paper Account",
  id: "DUN049578",
  dateLabel: "25 mag 2026, 11:39:02",
  version: "v1.0.8",
  searchPlaceholder: "Search stocks, assets, strategies...",
};

type NavItem = { id: string; label: string; icon: LucideIcon; badge?: string; active?: boolean };

const navItems: NavItem[] = [
  { id: "dashboard", label: "Dashboard", icon: WalletCards, active: true },
  { id: "markets", label: "Markets", icon: LineChart },
  { id: "portfolio", label: "Portfolio", icon: Briefcase },
  { id: "orders", label: "Orders", icon: Database },
  { id: "signals", label: "Signals", icon: Zap, badge: "3" },
  { id: "risk", label: "Risk", icon: Shield },
  { id: "settings", label: "Settings", icon: Settings },
];

type Kpi = { label: string; value: string; detail: string; icon: LucideIcon; tone: "blue" | "green" | "purple" | "orange"; eye?: boolean };

// Riga KPI (4 card, ordine sinistra→destra):
//   1 · Total Balance    — dati reali IBKR (componente <TotalBalanceCard/>)
//   2 · Daily P&L        — placeholder (sotto)
//   3 · Open Positions   — dati reali IBKR (componente <OpenPositionsCard/>)
//   4 · Best Portfolio   — placeholder strutturato (sotto)
const dailyPnl: Kpi = { label: "Daily P&L", value: "0 €", detail: "0.00% internal P&L", icon: LineChart, tone: "green" };

// Best Portfolio — portafoglio col miglior rendimento storico di sempre.
// Per ora placeholder: quando esisterà l'endpoint dedicato (es.
// /portfolios/all-time-best) basterà sostituire name/returnPct con i dati veri.
const bestPortfolio = {
  label: "Best Portfolio",
  name: "Momentum Core",
  returnPct: "143.8%",
  caption: "all-time return",
  icon: Trophy,
  tone: "purple" as const,
};

const chart = {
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

const topTradesEmpty = "No broker executions available; using Virtual Portfolio Engine trades if available";

const recentTradesEmpty = "No broker executions available; using Virtual Portfolio Engine trades if available";

const paper = {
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

const allocation = {
  total: "1.071.400 €",
  gradient: "conic-gradient(#f59e0b 0% 100%)",
  items: [{ label: "NVDA", weight: "100.0%", color: "#f59e0b" }],
};

type SystemTone = "ok" | "warning" | "error" | "unavailable";
const systemItems: { label: string; value: string; detail: string; icon: LucideIcon; tone: SystemTone }[] = [
  { label: "VPS", value: "Online", detail: "28.5% CPU · 3.5% disk", icon: Database, tone: "ok" },
  { label: "Broker", value: "Connected", detail: "Connected to IBKR paper API", icon: LineChart, tone: "ok" },
  { label: "Strategy Engine", value: "Active", detail: "active", icon: Zap, tone: "ok" },
  { label: "Data Feed", value: "Live", detail: "active", icon: Database, tone: "ok" },
];
const systemNote = "No system issues detected";

// Pattern decorativo dei candlestick del grafico (placeholder, non dati reali).
const candles: ReadonlyArray<readonly [number, number, number, "up" | "down"]> = [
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

const chartTools = [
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

export default function Home() {
  return (
    <div className="viewport">
      <div className="stage">
        <BrokerSnapshotProvider>
        <main className="app theme-dark" aria-label="Trady dashboard">
          <Sidebar />
          <section className="app-main">
            <Topbar />
            <KpiGrid />
            <section className="content-row">
              <div className="content-left">
                <PortfolioPerformanceCard />
                <section className="bottom-row">
                  <RecentTrades />
                  <PortfolioCard />
                </section>
              </div>
              <RightRail />
            </section>
          </section>
        </main>
        </BrokerSnapshotProvider>
      </div>
    </div>
  );
}

function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-bars"><i /><i /><i /></span>
        <span>Trady</span>
      </div>
      <nav className="nav-list">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <button
              className={`nav-item${item.active ? " nav-item--active" : ""}`}
              key={item.id}
              type="button"
              aria-current={item.active ? "page" : undefined}
              tabIndex={-1}
            >
              <Icon size={20} />
              <span>{item.label}</span>
              {item.badge ? <b>{item.badge}</b> : null}
            </button>
          );
        })}
      </nav>
      <div className="upgrade-card">
        <span className="upgrade-icon">✶</span>
        <strong>Auction disabled</strong>
        <p>Advanced modules will appear here when configured on the VPS.</p>
        <button type="button" aria-disabled="true" tabIndex={-1}>Not configured</button>
      </div>
      <button className="theme-toggle" type="button" role="switch" aria-checked="true" aria-label="Dark theme" tabIndex={-1}>
        <span>☾</span>
        <strong>Dark Theme</strong>
        <i />
      </button>
      <p className="version">{account.version} <span>•</span> Account ID: {account.id}</p>
    </aside>
  );
}

function Topbar() {
  return (
    <header className="topbar">
      <label className="search-box">
        <Search size={18} />
        <input placeholder={account.searchPlaceholder} disabled />
        <span>⌘&nbsp; K</span>
      </label>
      <button className="date-btn" type="button" tabIndex={-1}>
        <Database size={16} />
        {account.dateLabel}
        <ChevronDown size={15} />
      </button>
      <div className="top-actions">
        <button type="button" className="top-icon" tabIndex={-1}>
          <Bell size={19} />
        </button>
        <button type="button" className="top-icon" tabIndex={-1}>
          <MessageSquare size={19} />
        </button>
        <button type="button" className="profile-btn" tabIndex={-1}>
          <span><UserRound size={22} /><i /></span>
          <strong>{account.name}</strong>
          <em>Account ID: {account.id}</em>
          <ChevronDown size={15} />
        </button>
      </div>
    </header>
  );
}

function KpiGrid() {
  return (
    <section className="kpi-grid">
      {/* 1 · Total Balance — dati reali IBKR (read-only) */}
      <TotalBalanceCard />
      {/* 2 · Daily P&L — placeholder */}
      <StaticKpiCard kpi={dailyPnl} />
      {/* 3 · Open Positions — dati reali IBKR (totale + split long/short) */}
      <OpenPositionsCard />
      {/* 4 · Best Portfolio — placeholder (miglior rendimento storico) */}
      <BestPortfolioCard />
    </section>
  );
}

// Card KPI statica generica (stessa struttura visiva delle card reali).
function StaticKpiCard({ kpi }: { kpi: Kpi }) {
  const Icon = kpi.icon;
  return (
    <article className="kpi-card">
      <p>{kpi.label}{kpi.eye ? <Eye size={16} /> : null}</p>
      <strong>{kpi.value}</strong>
      <span>{kpi.detail}</span>
      <Icon className={`kpi-art kpi-art--${kpi.tone}`} size={38} />
    </article>
  );
}

// Card "Best Portfolio": nome del portafoglio migliore come valore principale,
// rendimento % in evidenza nel sottotesto (verde, con la freccia "↑" delle KPI).
function BestPortfolioCard() {
  const Icon = bestPortfolio.icon;
  return (
    <article className="kpi-card">
      <p>{bestPortfolio.label}</p>
      <strong>{bestPortfolio.name}</strong>
      <span>{bestPortfolio.returnPct} {bestPortfolio.caption}</span>
      <Icon className={`kpi-art kpi-art--${bestPortfolio.tone}`} size={38} />
    </article>
  );
}

function PortfolioPerformanceCard() {
  return (
    <section className="chart-panel">
      <div className="chart-toolbar">
        <div className="tool-stack" aria-label="Chart tools">
          {chartTools.map((tool) => (
            <button key={tool.id} type="button" title={tool.label} aria-label={tool.label} tabIndex={-1}>
              {tool.glyph}
            </button>
          ))}
        </div>
        <div className="market-tabs">
          <strong>{chart.title}</strong>
          <Star size={15} fill="#fbbf24" />
          {chart.timeframes.map((item) => (
            <button key={item} className={item === chart.activeTimeframe ? "active" : ""} type="button" tabIndex={-1}>{item}</button>
          ))}
          <button type="button" tabIndex={-1}>All</button>
          <button className="indicators" type="button" tabIndex={-1}>Portfolio selector <ChevronDown size={13} /></button>
        </div>
        <div className="chart-actions">
          <button type="button" title="Chart settings" aria-label="Chart settings" tabIndex={-1}><Settings size={18} /></button>
          <button type="button" title="Fullscreen chart" aria-label="Fullscreen chart" tabIndex={-1}><Maximize size={18} /></button>
          <button type="button" title="Capture chart" aria-label="Capture chart" tabIndex={-1}><Camera size={18} /></button>
          <button type="button" title="Snapshot layout" aria-label="Snapshot layout" tabIndex={-1}><Camera size={18} /></button>
        </div>
      </div>
      <div className="ohlc">
        <strong>{chart.ohlcTitle}</strong>
        <span><b>{chart.ohlcStatus}</b></span>
      </div>
      <div className="indicator-labels">
        <p>Selected portfolios <b className="orange">{chart.selectedPortfolios}</b></p>
        <p>Timeframe <b className="blue">{chart.timeframeLabel}</b></p>
        <p>Status <b className="red">{chart.statusLabel}</b></p>
        <button type="button" tabIndex={-1}>⌃</button>
      </div>
      <ChartSvg />
      <div className="disabled-chart-state">
        <strong>{chart.overlayTitle}</strong>
        <span>{chart.overlayDetail}</span>
      </div>
      <div className="volume-label">Capital flow <b>{chart.capitalFlow}</b></div>
      <div className="tv-mark">TV</div>
      <div className="chart-footer">Portfolio view <span>%</span> <span>log</span> <span>auto</span></div>
    </section>
  );
}

function ChartSvg() {
  return (
    <svg className="chart-svg" viewBox="0 0 949 326" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="chartBlue" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="#1d4ed8" stopOpacity="0.16" />
          <stop offset="100%" stopColor="#1d4ed8" stopOpacity="0.02" />
        </linearGradient>
      </defs>
      {Array.from({ length: 11 }).map((_, i) => <line key={`v-${i}`} x1={i * 94.9} x2={i * 94.9} y1="0" y2="326" className="grid-line" />)}
      {Array.from({ length: 8 }).map((_, i) => <line key={`h-${i}`} x1="0" x2="949" y1={i * 46.5} y2={i * 46.5} className="grid-line" />)}
      <path className="bb-fill" d="M30 250 C150 210 190 170 290 76 C380 160 510 180 600 220 C720 190 760 90 850 75 C890 70 910 75 932 80 L932 150 C850 142 760 174 680 206 C570 255 430 235 340 220 C230 190 150 240 30 286 Z" />
      <path className="bb-line" d="M30 250 C150 210 190 170 290 76 C380 160 510 180 600 220 C720 190 760 90 850 75 C890 70 910 75 932 80" />
      <path className="bb-line bb-line--low" d="M30 286 C150 240 230 190 340 220 C430 235 570 255 680 206 C760 174 850 142 932 150" />
      <path className="ma-orange" d="M30 272 C150 242 220 205 300 150 C380 168 470 205 585 220 C710 206 780 156 932 128" />
      <path className="ma-blue" d="M30 266 C150 228 250 188 330 112 C430 150 530 215 620 226 C735 210 808 130 932 132" />
      {candles.map(([x, y, h, tone]) => (
        <g key={`${x}-${y}`} className={tone === "up" ? "candle-up" : "candle-down"}>
          <line x1={x + 5} x2={x + 5} y1={y - 12} y2={y + h + 10} />
          <rect x={x} y={y} width="10" height={h} rx="1" />
        </g>
      ))}
      {Array.from({ length: 44 }).map((_, index) => {
        const height = 14 + ((index * 17) % 42);
        const tone = index % 4 === 0 || index % 5 === 0 ? "down" : "up";
        return <rect key={index} className={tone === "up" ? "vol-up" : "vol-down"} x={28 + index * 20} y={318 - height} width="9" height={height} />;
      })}
      {chart.priceAxis.map((tick) => (
        <text key={tick.label} x="914" y={tick.y} className="price-axis">{tick.label}</text>
      ))}
      <text x="80" y="323" className="date-axis">15</text>
      <text x="190" y="323" className="date-axis">Feb</text>
      <text x="285" y="323" className="date-axis">15</text>
      <text x="430" y="323" className="date-axis">Mar</text>
      <text x="535" y="323" className="date-axis">15</text>
      <text x="650" y="323" className="date-axis">Apr</text>
      <text x="790" y="323" className="date-axis">May</text>
      <text x="890" y="323" className="date-axis">15</text>
    </svg>
  );
}

function RecentTrades() {
  return (
    <section className="trades-panel bottom-panel">
      <h2>Recent Trades</h2>
      <table>
        <thead><tr><th>Symbol</th><th>Side</th><th>Entry</th><th>Exit</th><th>P&amp;L</th><th>Status</th></tr></thead>
        <tbody>
          <tr><td colSpan={6} className="table-state">{recentTradesEmpty}</td></tr>
        </tbody>
      </table>
      <a className="trades-link" aria-disabled="true">View All Trades <ChevronRight size={16} /></a>
    </section>
  );
}

function PortfolioCard() {
  return (
    <section className="portfolio-card bottom-panel">
      <header className="portfolio-card-head">
        <div>
          <h2>{paper.title}</h2>
        </div>
        <b className="portfolio-status--ready">{paper.badge}</b>
      </header>
      <div className="portfolio-balance">
        <span>{paper.balanceLabel}</span>
        <strong>{paper.balance}</strong>
        <em className="up">{paper.totalPnl}</em>
      </div>
      <div className="portfolio-ring" style={{ "--portfolio-exposure": paper.exposure } as CSSProperties}>
        <span>{paper.exposure}<b>Exposure</b></span>
      </div>
      <div className="portfolio-metrics">
        {paper.metrics.map((metric) => (
          <p key={metric.label}>
            <span>{metric.label}</span>
            <b className={metric.tone}>{metric.value}</b>
          </p>
        ))}
      </div>
      <div className="portfolio-foot">
        {paper.foot.map((row) => (
          <p key={row.label}><span>{row.label}</span><b>{row.value}</b></p>
        ))}
      </div>
    </section>
  );
}

function RightRail() {
  return (
    <aside className="right-rail">
      <TopTrades />
      <Allocation />
      <SystemStatus />
    </aside>
  );
}

function TopTrades() {
  return (
    <section className="watch-panel rail-panel">
      <header className="panel-head">
        <h2>Top Trade</h2>
        <span><Plus size={18} /><MoreHorizontal size={20} /></span>
      </header>
      <div className="watch-head top-trade-head"><span>Rank</span><span>Symbol</span><span>P&amp;L</span><span>%</span></div>
      <p className="rail-state">{topTradesEmpty}</p>
    </section>
  );
}

function Allocation() {
  return (
    <section className="allocation-panel rail-panel">
      <header className="panel-head">
        <h2>Portfolio Allocation</h2>
        <button type="button" tabIndex={-1}>View Details <ChevronRight size={15} /></button>
      </header>
      <div className="donut" style={{ background: allocation.gradient }}>
        <span>Total<br /><b>{allocation.total}</b></span>
      </div>
      <ul className="allocation-list">
        {allocation.items.map((item) => (
          <li key={item.label}><i className="alloc-dot" style={{ background: item.color }} />{item.label} {item.weight}</li>
        ))}
      </ul>
    </section>
  );
}

function SystemStatus() {
  return (
    <section className="system-panel rail-panel">
      <header className="panel-head">
        <h2>System Status</h2>
      </header>
      <div className="system-grid">
        {systemItems.map((item) => {
          const Icon = item.icon;
          return (
            <article key={item.label} className={`system-card--${item.tone}`}>
              <Icon size={25} />
              <div><strong>{item.label}</strong><b>{item.value}</b><span>{item.detail}</span></div>
            </article>
          );
        })}
      </div>
      <p className="system-issue-line">{systemNote}</p>
      <a className="system-logs" aria-disabled="true">View System Logs <ChevronRight size={16} /></a>
    </section>
  );
}
