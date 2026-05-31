"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft } from "lucide-react";
import { errorResource, fetchResource } from "@/lib/api/resources";
import type { ResourceResponse, TradeRecord } from "@/lib/types";

function formatValue(value: number | null) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Unavailable";
  return new Intl.NumberFormat("it-IT", { style: "currency", currency: "EUR", maximumFractionDigits: 2 }).format(value);
}

export default function TradesPage() {
  const [trades, setTrades] = useState<ResourceResponse<TradeRecord[]> | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchResource<ResourceResponse<TradeRecord[]>>("/dashboard/trades", controller.signal)
      .then(setTrades)
      .catch((error) => {
        if ((error as Error).name !== "AbortError") setTrades(errorResource<TradeRecord[]>([], "Broker trades unavailable"));
      });
    return () => controller.abort();
  }, []);

  return (
    <main className="premium-page">
      <header className="premium-page-header">
        <Link href="/"><ChevronLeft size={18} /> Dashboard</Link>
        <div>
          <span>Trady</span>
          <h1>All Trades</h1>
        </div>
      </header>
      <section className="premium-table-panel">
        <table>
          <thead>
            <tr><th>Date</th><th>Symbol</th><th>Portfolio</th><th>Side</th><th>Entry</th><th>Exit</th><th>P&L</th><th>%</th><th>Status</th></tr>
          </thead>
          <tbody>
            {trades?.status === "ready" ? trades.data.map((trade) => (
              <tr key={trade.id}>
                <td>{trade.date || "Unavailable"}</td>
                <td>{trade.symbol}</td>
                <td>{trade.portfolio || "Unavailable"}</td>
                <td>{trade.side}</td>
                <td>{typeof trade.entry === "number" ? trade.entry.toFixed(2) : "Unavailable"}</td>
                <td>{typeof trade.exit === "number" ? trade.exit.toFixed(2) : "Unavailable"}</td>
                <td className={(trade.pnl ?? 0) >= 0 ? "up" : "down"}>{formatValue(trade.pnl)}</td>
                <td>{typeof trade.pnl_pct === "number" ? `${trade.pnl_pct.toFixed(2)}%` : "Unavailable"}</td>
                <td>{trade.status}</td>
              </tr>
            )) : (
              <tr><td colSpan={9} className="table-state">{trades?.message || "Loading real trades..."}</td></tr>
            )}
          </tbody>
        </table>
      </section>
    </main>
  );
}
