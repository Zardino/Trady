"use client";

// Card "Total Balance" — unica card collegata a dati reali (IBKR paper, read-only).
// Legge GET /broker/snapshot (Next rewrite -> backend FastAPI -> IB Gateway).
// Stati: loading | ready | disconnected | error. Occhiolino per offuscare il
// saldo + animazione count-up. Nessuna logica di trading.

import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, EyeOff, WalletCards } from "lucide-react";

type Snapshot = {
  status: "ready" | "disconnected" | "error";
  account_id: string | null;
  currency: string | null;
  metrics: { net_liquidation: number | null } & Record<string, number | null>;
  positions: unknown[];
  updated_at: string;
};

const REFRESH_MS = 15000;
const HIDE_KEY = "trady-balance-hidden";

function formatBalance(value: number, currency: string | null): string {
  const cur = currency && /^[A-Z]{3}$/.test(currency) ? currency : "USD";
  try {
    return new Intl.NumberFormat("it-IT", { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(value);
  } catch {
    return `${new Intl.NumberFormat("it-IT", { maximumFractionDigits: 0 }).format(value)} ${cur}`;
  }
}

export function TotalBalanceCard() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [hidden, setHidden] = useState(false);
  const [display, setDisplay] = useState(0); // valore animato (count-up)
  const rafRef = useRef<number | null>(null);
  const fromRef = useRef(0);

  useEffect(() => {
    try {
      setHidden(window.localStorage.getItem(HIDE_KEY) === "1");
    } catch {
      /* localStorage non disponibile: ignora */
    }
  }, []);

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const res = await fetch("/broker/snapshot", { signal, cache: "no-store" });
      const data = (await res.json()) as Snapshot;
      setSnap(data);
    } catch (error) {
      if ((error as Error).name !== "AbortError") {
        setSnap((current) => current ?? {
          status: "error",
          account_id: null,
          currency: null,
          metrics: { net_liquidation: null },
          positions: [],
          updated_at: "",
        });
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

  const netLiq = snap?.status === "ready" ? snap.metrics.net_liquidation : null;

  // Count-up animation (easeOutCubic) quando il valore arriva o cambia.
  useEffect(() => {
    if (netLiq == null) {
      setDisplay(0);
      return;
    }
    const from = fromRef.current;
    const to = netLiq;
    const start = performance.now();
    const duration = 900;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setDisplay(from + (to - from) * eased);
      if (t < 1) {
        rafRef.current = requestAnimationFrame(tick);
      } else {
        fromRef.current = to;
      }
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [netLiq]);

  const toggle = () =>
    setHidden((current) => {
      const next = !current;
      try {
        window.localStorage.setItem(HIDE_KEY, next ? "1" : "0");
      } catch {
        /* ignora */
      }
      return next;
    });

  const connected = snap?.status === "ready" && netLiq != null;
  const VisibilityIcon = hidden ? EyeOff : Eye;

  let valueText: string;
  if (loading && !snap) valueText = "—";
  else if (connected) valueText = formatBalance(display, snap!.currency);
  else valueText = "Non connesso";

  const detail = connected
    ? `IBKR paper · ${snap!.account_id ?? ""}`.trim()
    : snap?.status === "error"
      ? "Backend non raggiungibile"
      : "IB Gateway non connesso";

  return (
    <article className="kpi-card tb-card">
      <p>
        Total Balance
        <button
          type="button"
          className="kpi-eye-button"
          aria-label={hidden ? "Mostra saldo" : "Nascondi saldo"}
          aria-pressed={hidden}
          onClick={toggle}
        >
          <VisibilityIcon size={16} />
        </button>
      </p>
      <strong
        className={`kpi-value tb-value${hidden && connected ? " kpi-value--blurred" : ""}${connected ? "" : " tb-value--muted"}`}
      >
        {valueText}
      </strong>
      <span className={`tb-detail ${connected ? "tb-detail--ok" : "tb-detail--warn"}`}>
        <i className={`tb-dot ${connected ? "tb-dot--ok" : "tb-dot--warn"}`} />
        {detail}
      </span>
      <WalletCards className="kpi-art kpi-art--blue" size={38} />
    </article>
  );
}
