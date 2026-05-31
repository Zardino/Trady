// Formatter unici della UI (locale it-IT). Fonte unica per currency/age/percent:
// sostituisce formatBalance/ageText duplicati nelle card e i formatter sparsi.

export function formatCurrency(value: number, currency?: string | null): string {
  const cur = currency && /^[A-Z]{3}$/.test(currency) ? currency : "USD";
  try {
    return new Intl.NumberFormat("it-IT", {
      style: "currency",
      currency: cur,
      maximumFractionDigits: 0,
    }).format(value);
  } catch {
    return `${new Intl.NumberFormat("it-IT", { maximumFractionDigits: 0 }).format(value)} ${cur}`;
  }
}

export function formatAge(seconds: number | null | undefined): string {
  if (seconds == null) return "";
  if (seconds < 60) return `${Math.round(seconds)}s fa`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m fa`;
  return `${Math.round(seconds / 3600)}h fa`;
}

export function formatPercent(value: number): string {
  return `${value >= 0 ? "+" : ""}${new Intl.NumberFormat("it-IT", {
    maximumFractionDigits: 2,
  }).format(value)}%`;
}
