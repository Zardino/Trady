import { describe, expect, it } from "vitest";
import { summarizePositions } from "@/lib/positions";

describe("summarizePositions", () => {
  it("vuoto / null / undefined", () => {
    expect(summarizePositions(undefined)).toEqual({ total: 0, longs: 0, shorts: 0 });
    expect(summarizePositions(null)).toEqual({ total: 0, longs: 0, shorts: 0 });
    expect(summarizePositions([])).toEqual({ total: 0, longs: 0, shorts: 0 });
  });

  it("ignora quantità nulle o non numeriche", () => {
    expect(
      summarizePositions([
        { symbol: "A", quantity: 0 },
        { symbol: "B", quantity: null },
        { symbol: "C" },
      ]),
    ).toEqual({ total: 0, longs: 0, shorts: 0 });
  });

  it("conta long e short dal segno della quantity", () => {
    expect(
      summarizePositions([
        { symbol: "NVDA", quantity: 4900 },
        { symbol: "SHORT", quantity: -100 },
        { symbol: "LONG2", quantity: 10 },
      ]),
    ).toEqual({ total: 3, longs: 2, shorts: 1 });
  });
});
