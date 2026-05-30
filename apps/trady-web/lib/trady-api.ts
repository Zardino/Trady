"use client";

const configuredApiBases = [
  process.env.NEXT_PUBLIC_BROKER_API_BASE_URL,
  process.env.NEXT_PUBLIC_TRADY_API_BASE_URL,
  "",
  ...(process.env.NEXT_PUBLIC_TRADY_API_FALLBACKS ?? "").split(","),
  "http://127.0.0.1:8001",
  "http://localhost:8001",
  "http://127.0.0.1:8000",
  "http://localhost:8000",
];

function normalizeApiBase(value: string | undefined): string | null {
  if (value === undefined) {
    return null;
  }
  const trimmed = value.trim().replace(/\/+$/, "");
  return trimmed || "";
}

export const API_BASE_CANDIDATES = Array.from(
  new Set(configuredApiBases.map(normalizeApiBase).filter((value): value is string => value !== null)),
);

export const API_BASE_URL = API_BASE_CANDIDATES[0] ?? "";
const API_REQUEST_TIMEOUT_MS = Number(process.env.NEXT_PUBLIC_TRADY_API_TIMEOUT_MS ?? 2500);

export type ResourceStatus = "ready" | "loading" | "empty" | "error" | "not_configured" | "unavailable";

export type ResourceResponse<T> = {
  status: ResourceStatus;
  data: T;
  message?: string;
  generated_at?: string;
};

export type BrokerSnapshot = {
  status?: {
    connected?: boolean;
    message?: string;
    mode?: string;
  };
  stale?: boolean;
  generated_at?: string;
  managed_accounts?: string[];
  metrics?: {
    net_liquidation?: number;
    cash?: number;
    buying_power?: number;
    available_funds?: number;
    gross_position_value?: number;
    daily_pnl?: number;
    total_pnl?: number;
    unrealized_pnl?: number;
    realized_pnl?: number;
    leverage?: number;
    positions_count?: number;
    holdings_count?: number;
    open_orders_count?: number;
  };
  errors?: Array<{ section?: string; message?: string }>;
};

export type SystemStatus = {
  generated_at?: string;
  vps?: {
    uptime_seconds?: number | null;
    cpu_percent?: number | null;
    memory?: { used_percent?: number | null };
  };
  disk?: { used_percent?: number | null; free_bytes?: number | null };
  network?: { rx_bytes_per_second?: number | null; tx_bytes_per_second?: number | null };
  services?: Array<{ name: string; status: string }>;
  ibkr?: { connected?: boolean; message?: string; last_snapshot_at?: string | null; last_snapshot_stale?: boolean };
};

export type MarketSearchResult = {
  ticker: string;
  name: string;
  market?: string;
  locale?: string;
  currency?: string;
  logo_url?: string | null;
  price?: number | null;
  price_status?: string;
};

export type AccountProfile = {
  userId: string | null;
  accountId: string | null;
  provider: string | null;
  createdAt: string | null;
  remoteProfileId: string | null;
  displayName: string | null;
};

export type NotificationSummary = {
  unread: number;
  capped: number;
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

export type AllocationResponse = {
  total: number;
  items: Array<{ symbol: string; market_value: number; weight: number }>;
};

export type SystemIssue = {
  level: "ok" | "warning" | "error" | string;
  service: string;
  message: string;
};

export type SystemLog = {
  service: string;
  level: "info" | "warning" | "error" | string;
  message: string;
};

export class ApiFetchError extends Error {
  attempts: string[];

  constructor(path: string, attempts: string[]) {
    super(`Unable to fetch ${path}. Attempts: ${attempts.join(" | ")}`);
    this.name = "ApiFetchError";
    this.attempts = attempts;
  }
}

// ---------------------------------------------------------------------------
// MOCK DATA LAYER (solo UI, nessun backend).
// Valori statici che riproducono lo screenshot di riferimento. Nessuna chiamata
// di rete: fetchJson smista per path e restituisce dati placeholder coerenti.
// ---------------------------------------------------------------------------
const NOW = new Date().toISOString();
const NO_BROKER_MSG = "No broker executions available; using Virtual Portfolio Engine trades if available";

const MOCK: Record<string, unknown> = {
  "/broker/snapshot": {
    status: { connected: true, mode: "paper", message: "Connected to IBKR paper API" },
    stale: false,
    generated_at: NOW,
    managed_accounts: ["DUN049578"],
    metrics: {
      net_liquidation: 1116424,
      cash: 197589,
      buying_power: 5418260,
      available_funds: 5418260,
      gross_position_value: 918835,
      daily_pnl: 0,
      total_pnl: 143487,
      unrealized_pnl: 143487,
      realized_pnl: 0,
      leverage: 0.82,
      positions_count: 1,
      holdings_count: 1,
      open_orders_count: 0,
    },
    errors: [],
  },
  "/system/status": {
    generated_at: NOW,
    vps: { uptime_seconds: 1388692, cpu_percent: 28.5, memory: { used_percent: 6.0 } },
    disk: { used_percent: 3.5, free_bytes: 596886147072 },
    network: { rx_bytes_per_second: 0, tx_bytes_per_second: 0 },
    services: [
      { name: "Strategy Engine", status: "active" },
      { name: "Data Feed", status: "live" },
    ],
    ibkr: { connected: true, message: "Connected to IBKR paper API", last_snapshot_at: NOW, last_snapshot_stale: false },
  },
  "/dashboard/account": {
    status: "ready",
    data: { userId: null, accountId: "DUN049578", provider: "ibkr", createdAt: null, remoteProfileId: null, displayName: "IBKR Paper Account" },
    generated_at: NOW,
  },
  "/dashboard/notifications": { status: "ready", data: { unread: 0, capped: 0 }, generated_at: NOW },
  "/dashboard/trades": { status: "empty", data: [], message: NO_BROKER_MSG, generated_at: NOW },
  "/dashboard/top-trades": { status: "empty", data: [], message: NO_BROKER_MSG, generated_at: NOW },
  "/dashboard/allocation": {
    status: "ready",
    data: { total: 1071400, items: [{ symbol: "NVDA", market_value: 1071400, weight: 1.0 }] },
    generated_at: NOW,
  },
  "/dashboard/system-issues": { status: "ready", data: [], message: "No system issues detected", generated_at: NOW },
  "/dashboard/portfolio-performance": {
    status: "not_configured",
    data: { series: [], portfolios: [] },
    message: "Portfolio performance history is not configured",
    generated_at: NOW,
  },
  "/orders": [],
  "/portfolios": [
    {
      id: 1,
      portfolio_id: "momentum_core",
      name: "Momentum Core",
      strategy_name: "Momentum Core",
      display_name: "Momentum Core",
      model: "FULL_MODEL_CLASSIFIER",
      timeframe: "1d",
      capital_weight: 1.0,
      universe: ["NVDA"],
      enabled: true,
      mode: "paper",
      risk_profile: "balanced",
      pnl_today_pct: 0,
      open_positions: 1,
      last_signal: "BUY",
      status: "active",
      updated_at: NOW,
      starting_cash: 1000000,
      cash_available: 197589,
      cash_reserved: 0,
      realized_pnl: 0,
      unrealized_pnl: 143487,
      total_equity: 1116424,
      positions_value: 1071400,
      exposure_pct: 0.82,
      currency: "EUR",
      open_orders: 0,
      positions: [
        {
          id: "p1",
          portfolio_id: "momentum_core",
          symbol: "NVDA",
          quantity: 8000,
          average_price: 115.99,
          market_price: 133.9,
          market_value: 1071400,
          unrealized_pnl: 143487,
          realized_pnl: 0,
          updated_at: NOW,
          status: "open",
        },
      ],
      orders: [],
      trades: [],
    },
  ],
};

const MOCK_PORTFOLIO_SUMMARY = {
  selected_portfolio_id: "all",
  total_equity: 10000,
  cash_available: 10000,
  cash_reserved: 0,
  positions_value: 0,
  realized_pnl: 0,
  unrealized_pnl: 0,
  total_pnl: 0,
  exposure_pct: 0,
  open_positions: 0,
  open_orders: 0,
  currency: "EUR",
  generated_at: NOW,
};

export async function fetchJson<T>(path: string, _signal?: AbortSignal): Promise<T> {
  const clean = path.split("?")[0];
  if (clean.startsWith("/portfolios/summary")) {
    return MOCK_PORTFOLIO_SUMMARY as unknown as T;
  }
  if (clean in MOCK) {
    return MOCK[clean] as T;
  }
  // default: risorsa vuota generica
  return { status: "empty", data: null, message: "No data" } as unknown as T;
}

export function emptyResource<T>(data: T, message = ""): ResourceResponse<T> {
  return { status: "empty", data, message };
}

export function errorResource<T>(data: T, message = "Data unavailable"): ResourceResponse<T> {
  return { status: "error", data, message };
}

function buildApiUrl(base: string, path: string): string {
  if (/^https?:\/\//i.test(path)) {
    return path;
  }
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return base ? `${base}${normalizedPath}` : normalizedPath;
}

function baseLabel(base: string): string {
  return base || "same-origin";
}
