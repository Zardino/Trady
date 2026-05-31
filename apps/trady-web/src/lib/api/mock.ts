// Layer MOCK — usato SOLO come fallback per gli endpoint /dashboard/* che il
// backend non implementa ancora. Spostato verbatim da lib/trady-api.ts.
// Quando il backend esporrà questi endpoint, fetchResource userà i dati reali.

const NOW = new Date().toISOString();
const NO_BROKER_MSG =
  "No broker executions available; using Virtual Portfolio Engine trades if available";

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

// Stessa logica di smistamento dell'ex fetchJson: per-path, con fallback "empty".
export function mockResponse(path: string): unknown {
  const clean = path.split("?")[0];
  if (clean.startsWith("/portfolios/summary")) {
    return MOCK_PORTFOLIO_SUMMARY;
  }
  if (clean in MOCK) {
    return MOCK[clean];
  }
  return { status: "empty", data: null, message: "No data" };
}
