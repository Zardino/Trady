import { BrokerSnapshotProvider } from "@/lib/hooks/use-broker-snapshot";
import { Sidebar } from "@/components/dashboard/sidebar";
import { Topbar } from "@/components/dashboard/topbar";
import { KpiGrid } from "@/components/dashboard/kpi-grid";
import { PortfolioPerformanceCard } from "@/components/dashboard/portfolio-performance-card";
import { RecentTrades } from "@/components/dashboard/recent-trades";
import { PortfolioCard } from "@/components/dashboard/portfolio-card";
import { RightRail } from "@/components/dashboard/right-rail";

/* ============================================================================
 * Trady Dashboard — composizione della home.
 *
 * CONTENUTI placeholder: @/config/dashboard. COMPONENTI: @/components/dashboard/*.
 * Solo Total Balance e Open Positions usano dati reali IBKR (read-only) tramite
 * <BrokerSnapshotProvider> + useBrokerSnapshot. Il resto è ancora placeholder.
 * ========================================================================== */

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
