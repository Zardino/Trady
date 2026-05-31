import { Eye } from "lucide-react";
import { TotalBalanceCard } from "@/components/total-balance-card";
import { OpenPositionsCard } from "@/components/open-positions-card";
import { bestPortfolio, dailyPnl, type Kpi } from "@/config/dashboard";

export function KpiGrid() {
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
