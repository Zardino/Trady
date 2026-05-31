import { describe, expect, it } from "vitest";
import { formatAge, formatCurrency, formatPercent } from "@/lib/format";

describe("formatCurrency", () => {
  it("usa la valuta passata (EUR -> simbolo €)", () => {
    expect(formatCurrency(1116424, "EUR")).toContain("€");
  });
  it("default USD se valuta mancante o non valida", () => {
    expect(formatCurrency(1000, null)).toMatch(/USD|\$/);
    expect(formatCurrency(1000, "EURO")).toMatch(/USD|\$/);
  });
  it("nessun decimale (maximumFractionDigits 0)", () => {
    expect(formatCurrency(1116424.99, "EUR")).not.toContain(",99");
  });
});

describe("formatAge", () => {
  it("stringa vuota se null/undefined", () => {
    expect(formatAge(null)).toBe("");
    expect(formatAge(undefined)).toBe("");
  });
  it("secondi / minuti / ore", () => {
    expect(formatAge(45)).toBe("45s fa");
    expect(formatAge(120)).toBe("2m fa");
    expect(formatAge(7200)).toBe("2h fa");
  });
});

describe("formatPercent", () => {
  it("segno + per valori >= 0", () => {
    expect(formatPercent(12.5)).toBe("+12,5%");
    expect(formatPercent(0)).toBe("+0%");
  });
  it("valori negativi", () => {
    expect(formatPercent(-3)).toContain("-3");
  });
});
