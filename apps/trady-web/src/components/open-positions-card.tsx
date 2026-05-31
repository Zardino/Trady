"use client";

// Card "Open Positions" — dati reali IBKR (paper, read-only) via hook condiviso
// useBrokerSnapshot (NESSUNA fetch diretta; stessa fonte della Total Balance).
// Dal campo positions: [{ symbol, quantity, avg_cost }] deriva:
//   - totale posizioni aperte = quantity != 0
//   - long  = quantity > 0   ·   short = quantity < 0
// Stati: live (ready) | stale (ambra) | non connesso | errore.

import { Briefcase } from "lucide-react";
import { useBrokerSnapshot } from "@/lib/hooks/use-broker-snapshot";

export function OpenPositionsCard() {
  const { data: snap, isLoading: loading, error } = useBrokerSnapshot();

  // status effettivo: dal JSON se c'è dato; "error" su fetch fallita senza dato
  const status = snap?.status ?? (error ? "error" : undefined);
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
