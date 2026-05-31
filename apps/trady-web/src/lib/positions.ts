import type { Position } from "@/lib/types";

export type PositionsSummary = { total: number; longs: number; shorts: number };

// Logica pura: dalle posizioni IBKR (quantity firmata) ricava totale aperte e
// split long/short. Quantità nulle o non numeriche sono ignorate. Usata da
// OpenPositionsCard ed esercitata dai test.
export function summarizePositions(positions: Position[] | undefined | null): PositionsSummary {
  const open = (positions ?? []).filter((p) => typeof p.quantity === "number" && p.quantity !== 0);
  const longs = open.filter((p) => (p.quantity as number) > 0).length;
  const shorts = open.filter((p) => (p.quantity as number) < 0).length;
  return { total: open.length, longs, shorts };
}
