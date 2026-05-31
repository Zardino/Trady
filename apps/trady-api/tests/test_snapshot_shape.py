"""Verifica che il CONTRATTO di /broker/snapshot resti stabile quando IBKR è
assente (poller mai connesso). Nessuna connessione reale: istanzia un poller
fresco e legge lo stato di fallback. Protegge il frontend da rotture di forma.
"""
from ibkr_client import GatewayPoller

EXPECTED_KEYS = {
    "status",
    "stale",
    "account_id",
    "currency",
    "metrics",
    "positions",
    "updated_at",
    "last_update_age_seconds",
}

EXPECTED_METRIC_KEYS = {
    "net_liquidation",
    "total_cash",
    "buying_power",
    "unrealized_pnl",
    "realized_pnl",
    "gross_position_value",
    "exposure_pct",
    "leverage",
}


def test_snapshot_shape_when_no_ib_data():
    poller = GatewayPoller()  # mai avviato: nessun dato, nessuna connessione IB
    snap = poller.get_snapshot()

    assert set(snap.keys()) == EXPECTED_KEYS
    assert snap["status"] == "disconnected"
    assert snap["stale"] is False
    assert snap["currency"] is None
    assert snap["positions"] == []
    assert snap["last_update_age_seconds"] is None
    assert set(snap["metrics"].keys()) == EXPECTED_METRIC_KEYS
    assert all(value is None for value in snap["metrics"].values())
    assert isinstance(snap["account_id"], str) and snap["account_id"]
