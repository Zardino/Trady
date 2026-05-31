"use client";

// Card "Total Balance" — dati reali IBKR (paper, read-only) via hook condiviso
// useBrokerSnapshot (NESSUNA fetch diretta). Mantiene occhiolino (hide/show con
// localStorage), animazione count-up e stati live/stale/non-connesso/errore.

import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, EyeOff, WalletCards } from "lucide-react";
import { useBrokerSnapshot } from "@/lib/hooks/use-broker-snapshot";
import { formatAge, formatCurrency } from "@/lib/format";

const HIDE_KEY = "trady-balance-hidden";

export function TotalBalanceCard() {
  const { data: snap, isLoading: loading, error } = useBrokerSnapshot();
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

  // status effettivo: dal JSON se c'è dato; "error" su fetch fallita senza dato
  const status = snap?.status ?? (error ? "error" : undefined);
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

  const toggle = useCallback(
    () =>
      setHidden((current) => {
        const next = !current;
        try {
          window.localStorage.setItem(HIDE_KEY, next ? "1" : "0");
        } catch {
          /* ignora */
        }
        return next;
      }),
    [],
  );

  const VisibilityIcon = hidden ? EyeOff : Eye;

  let valueText: string;
  if (loading && !snap) valueText = "—";
  else if (hasValue) valueText = formatCurrency(display, snap!.currency);
  else valueText = status === "error" ? "Errore" : "Non connesso";

  let detail: string;
  let tone: "ok" | "warn";
  if (live) {
    detail = `IBKR paper · ${snap!.account_id ?? ""}`.trim();
    tone = "ok";
  } else if (isStale) {
    detail = `Ultimo dato disponibile · ${formatAge(snap!.last_update_age_seconds)}`.trim().replace(/·\s*$/, "").trim();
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
