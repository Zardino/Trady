"use client";

// Card "Total Balance" — unica card collegata a dati reali (IBKR paper, read-only).
// Legge GET /broker/snapshot (Next rewrite -> backend FastAPI -> IB Gateway).
// Stati: live (ready) | "Ultimo dato disponibile" (stale, ambra) | "Non connesso"
// (mai ricevuto) | "Errore". Occhiolino per offuscare + animazione count-up.
// Nessuna logica di trading.

import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, EyeOff, WalletCards } from "lucide-react";

type Snapshot = {
  status: "ready" | "stale" | "disconnected" | "error";
  stale?: boolean;
  account_id: string | null;
  currency: string | null;
  metrics: { net_liquidation: number | null } & Record<string, number | null>;
  positions: unknown[];
  updated_at: string;
  last_update_age_seconds?: number | null;
};

const REFRESH_MS = 10000;
const HIDE_KEY = "trady-balance-hidden";

function formatBalance(value: number, currency: string | null): string {
  const cur = currency && /^[A-Z]{3}$/.test(currency) ? currency : "USD";
  try {
    return new Intl.NumberFormat("it-IT", { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(value);
  } catch {
    return `${new Intl.NumberFormat("it-IT", { maximumFractionDigits: 0 }).format(value)} ${cur}`;
  }
}

function ageText(age: number | null | undefined): string {
  if (age == null) return "";
  if (age < 60) return `${Math.round(age)}s fa`;
  if (age < 3600) return `${Math.round(age / 60)}m fa`;
  return `${Math.round(age / 3600)}h fa`;
}

export function TotalBalanceCard() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [hidden, setHidden] = useState(false);
  const [display, setDisplay] = useState(0);
  const rafRef = useRef<number | null>(null);
  const fromRef = useRef(0);

  useEffect(() => {
    try {
      setHidden(window.localStorage.getItem(HIDE_KEY) === "1");
    } catch {
      /* ignora */
    }
  }, []);

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const res = await fetch("/broker/snapshot", { signal, cache: "no-store" });
      setSnap((await res.json()) as Snapshot);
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

  const status = snap?.status;
  const netLiq = status === "ready" || status === "stale" ? snap?.metrics?.net_liquidation ?? null : null;
  const hasValue = netLiq != null;
  const live = status === "ready" && hasValue;
  const isStale = status === "stale" && hasValue;

  // count-up (easeOutCubic) quando arriva/cambia un valore numerico
  useEffect(() => {
    if (netLiq == null) {
      setDisplay(0);
      return;
    }
    const from = fromRef.current;
    const to = netLiq;
    const start = performance.now();
    const duration = 900;
    let done = false;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setDisplay(from + (to - from) * eased);
      if (t < 1) {
        rafRef.current = requestAnimationFrame(tick);
      } else {
        done = true;
        fromRef.current = to;
      }
    };
    rafRef.current = requestAnimationFrame(tick);
    // rete di sicurezza: il valore finale deve comparire SEMPRE, anche se
    // requestAnimationFrame non gira (headless, tab in background, ecc.)
    const settle = window.setTimeout(() => {
      if (!done) {
        setDisplay(to);
        fromRef.current = to;
      }
    }, duration + 150);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      window.clearTimeout(settle);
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

  const VisibilityIcon = hidden ? EyeOff : Eye;

  let valueText: string;
  if (loading && !snap) valueText = "—";
  else if (hasValue) valueText = formatBalance(display, snap!.currency);
  else valueText = status === "error" ? "Errore" : "Non connesso";

  let detail: string;
  let tone: "ok" | "warn";
  if (live) {
    detail = `IBKR paper · ${snap!.account_id ?? ""}`.trim();
    tone = "ok";
  } else if (isStale) {
    detail = `Ultimo dato disponibile · ${ageText(snap!.last_update_age_seconds)}`.trim().replace(/·\s*$/, "").trim();
    tone = "warn";
  } else if (status === "error") {
    detail = "Backend non raggiungibile";
    tone = "warn";
  } else {
    detail = "IB Gateway non connesso";
    tone = "warn";
  }

  const valueClass =
    `kpi-value tb-value` +
    (hidden && hasValue ? " kpi-value--blurred" : "") +
    (hasValue ? "" : " tb-value--muted") +
    (isStale ? " tb-value--stale" : "");

  return (
    <article className={`kpi-card tb-card${isStale ? " tb-card--stale" : ""}`}>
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
        {isStale ? <span className="tb-badge">stale</span> : null}
      </p>
      <strong className={valueClass}>{valueText}</strong>
      <span className={`tb-detail tb-detail--${tone}`}>
        <i className={`tb-dot tb-dot--${tone}`} />
        {detail}
      </span>
      <WalletCards className="kpi-art kpi-art--blue" size={38} />
    </article>
  );
}
