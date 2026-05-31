import { ChevronRight, MoreHorizontal, Plus } from "lucide-react";
import { allocation, systemItems, systemNote, topTradesEmpty } from "@/config/dashboard";

export function RightRail() {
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
