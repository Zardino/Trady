import { Camera, ChevronDown, Maximize, Settings, Star } from "lucide-react";
import { candles, chart, chartTools } from "@/config/dashboard";

export function PortfolioPerformanceCard() {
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
