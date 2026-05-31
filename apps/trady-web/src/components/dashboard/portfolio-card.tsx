import type { CSSProperties } from "react";
import { paper } from "@/config/dashboard";

export function PortfolioCard() {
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
