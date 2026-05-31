import { ChevronRight } from "lucide-react";
import { recentTradesEmpty } from "@/config/dashboard";

export function RecentTrades() {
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
