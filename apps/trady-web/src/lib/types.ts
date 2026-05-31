// Tipi di dominio della dashboard — UNICA fonte di verità.
// Consolidati da lib/trady-api.ts e dai tipi "Snapshot" duplicati nelle card.

export type ResourceStatus =
  | "ready"
  | "loading"
  | "empty"
  | "error"
  | "not_configured"
  | "unavailable";

export type ResourceResponse<T> = {
  status: ResourceStatus;
  data: T;
  message?: string;
  generated_at?: string;
};

// Forma REALE restituita da GET /broker/snapshot (FastAPI -> IB Gateway).
// Da non modificare senza aggiornare il backend (contratto condiviso).
export type SnapshotStatus = "ready" | "stale" | "disconnected" | "error";

export type Position = {
  symbol?: string | null;
  quantity?: number | null;
  avg_cost?: number | null;
};

export type BrokerMetrics = {
  net_liquidation: number | null;
} & Record<string, number | null>;

export type BrokerSnapshot = {
  status: SnapshotStatus;
  stale?: boolean;
  account_id: string | null;
  currency: string | null;
  metrics: BrokerMetrics;
  positions: Position[];
  updated_at: string;
  last_update_age_seconds?: number | null;
};

export type TradeRecord = {
  id: string;
  symbol: string;
  side: string;
  entry: number | null;
  exit: number | null;
  pnl: number | null;
  pnl_pct: number | null;
  status: string;
  date: string | null;
  portfolio: string | null;
  quantity: number | null;
  fees: number | null;
};

export type SystemLog = {
  service: string;
  level: "info" | "warning" | "error" | string;
  message: string;
};
