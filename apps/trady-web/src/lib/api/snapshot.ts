import { apiFetch } from "@/lib/api/client";
import type { BrokerSnapshot } from "@/lib/types";

// Unico punto di accesso allo snapshot IBKR (read-only). Usato dall'hook
// condiviso useBrokerSnapshot — nessun componente fa fetch diretta.
export function fetchBrokerSnapshot(signal?: AbortSignal): Promise<BrokerSnapshot> {
  return apiFetch<BrokerSnapshot>("/broker/snapshot", { signal });
}
