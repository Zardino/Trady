"use client";

// Card "Open Positions" — seconda card collegata a dati reali (IBKR paper, read-only).
// Stessa fonte della Total Balance: GET /broker/snapshot (Next rewrite -> FastAPI -> IB Gateway).
// Il backend espone positions: [{ symbol, quantity, avg_cost }]. Da qui deriviamo:
//   - totale posizioni aperte = quantity != 0
//   - long  = quantity > 0
//   - short = quantity < 0
// Stati: live (ready) | stale (ambra) | non connesso | errore. Nessuna logica di trading.

import { useCallback, useEffect, useState } from "react";
import { Briefcase } from "lucide-react";

type Position = { symbol?: string | null; quantity?: number | null; avg_cost?: number | null };

type Snapshot = {
  status: "ready" | "stale" | "disconnected" | "error";
  positions: Position[];
  last_update_age_seconds?: number | null;
};

const REFRESH_MS = 10000;

export function OpenPositionsCard() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const res = await fetch("/broker/snapshot", { signal, cache: "no-store" });
      setSnap((await res.json()) as Snapshot);
    } catch (error) {
      if ((error as Error).name !== "AbortError") {
        setSnap((current) => current ?? { status: "error", positions: [] });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    const id = window.setInterval(() => load(), REFRESH_MS);
    return () => {
      controller.abort();
      window.clearInterval(id);
    };
  }, [load]);

  const status = snap?.status;
  const hasData = status === "ready" || status === "stale";

  // posizioni effettivamente aperte (quantità non nulla) + split per segno
  const open = (snap?.positions ?? []).filter((p) => typeof p.quantity === "number" && p.quantity !== 0);
  const longs = open.filter((p) => (p.quantity as number) > 0).length;
  const shorts = open.filter((p) => (p.quantity as number) < 0).length;
  const total = open.length;

  const tone: "ok" | "warn" = status === "ready" ? "ok" : "warn";

  let valueText: string;
  if (loading && !snap) valueText = "—";
  else if (hasData) valueText = String(total);
  else valueText = "—";

  const valueClass = "kpi-value" + (hasData ? "" : " op-value--muted");

  return (
    <article className="kpi-card op-card">
      <p>Open Positions</p>
      <strong className={valueClass}>{valueText}</strong>
      <span className={`op-detail op-detail--${tone}`}>
        <i className={`tb-dot tb-dot--${tone}`} />
        {hasData ? (
          <span className="op-split">
            <b>{longs}</b> long
            <i className="op-split-sep">·</i>
            <b>{shorts}</b> short
          </span>
        ) : status === "error" ? (
          "Backend non raggiungibile"
        ) : (
          "IB Gateway non connesso"
        )}
      </span>
      <Briefcase className="kpi-art kpi-art--orange" size={38} />
    </article>
  );
}
