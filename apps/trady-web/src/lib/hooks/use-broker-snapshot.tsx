"use client";

// Hook + Provider condivisi per lo snapshot IBKR (read-only).
// UNA sola fetch in polling (10s) condivisa da tutte le card, al posto delle
// due fetch duplicate che facevano TotalBalanceCard e OpenPositionsCard.
// Mantiene il comportamento attuale: tiene l'ultimo dato buono in caso di
// errore transitorio; espone {data,isLoading,error,lastUpdatedAt,isFallback,refetch}.

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { fetchBrokerSnapshot } from "@/lib/api/snapshot";
import type { BrokerSnapshot } from "@/lib/types";

const REFRESH_MS = 10000;

export type BrokerSnapshotState = {
  data: BrokerSnapshot | null;
  isLoading: boolean;
  error: Error | null;
  lastUpdatedAt: Date | null;
  isFallback: boolean;
  refetch: () => void;
};

const BrokerSnapshotContext = createContext<BrokerSnapshotState | null>(null);

export function BrokerSnapshotProvider({
  children,
  refreshMs = REFRESH_MS,
}: {
  children: ReactNode;
  refreshMs?: number;
}) {
  const [data, setData] = useState<BrokerSnapshot | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<Date | null>(null);
  const [nonce, setNonce] = useState(0);

  const refetch = useCallback(() => setNonce((n) => n + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      try {
        const snap = await fetchBrokerSnapshot(controller.signal);
        setData(snap);
        setError(null);
        setLastUpdatedAt(new Date());
      } catch (err) {
        // errore transitorio: NON azzero l'ultimo dato buono; segnalo l'errore
        // (le card mostrano "Backend non raggiungibile" solo se non c'è dato).
        if ((err as Error).name !== "AbortError") setError(err as Error);
      } finally {
        setIsLoading(false);
      }
    };
    load();
    const id = window.setInterval(load, refreshMs);
    return () => {
      controller.abort();
      window.clearInterval(id);
    };
  }, [refreshMs, nonce]);

  const value: BrokerSnapshotState = {
    data,
    isLoading,
    error,
    lastUpdatedAt,
    // lo snapshot non ha fallback mock (comportamento identico all'attuale):
    // riservato per coerenza d'interfaccia con il resto del data-layer.
    isFallback: false,
    refetch,
  };

  return (
    <BrokerSnapshotContext.Provider value={value}>{children}</BrokerSnapshotContext.Provider>
  );
}

export function useBrokerSnapshot(): BrokerSnapshotState {
  const ctx = useContext(BrokerSnapshotContext);
  if (!ctx) {
    throw new Error("useBrokerSnapshot deve essere usato dentro <BrokerSnapshotProvider>");
  }
  return ctx;
}
