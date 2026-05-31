// Client HTTP unico verso il backend (same-origin: i path /broker, /dashboard, ...
// sono proxati dai rewrite di next.config.ts). Tutte le chiamate UI passano da qui.

export class ApiError extends Error {
  status: number;

  constructor(path: string, status: number) {
    super(`Request to ${path} failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
  }
}

export type ApiFetchOptions = {
  signal?: AbortSignal;
  /** Se >0 aborta la richiesta dopo N ms (combinandosi con un eventuale signal). */
  timeoutMs?: number;
};

export async function apiFetch<T>(path: string, opts: ApiFetchOptions = {}): Promise<T> {
  const { signal, timeoutMs } = opts;
  let controller: AbortController | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let effectiveSignal = signal;

  if (timeoutMs && timeoutMs > 0) {
    controller = new AbortController();
    timer = setTimeout(() => controller?.abort(), timeoutMs);
    signal?.addEventListener("abort", () => controller?.abort(), { once: true });
    effectiveSignal = controller.signal;
  }

  try {
    const res = await fetch(path, { signal: effectiveSignal, cache: "no-store" });
    if (!res.ok) throw new ApiError(path, res.status);
    return (await res.json()) as T;
  } finally {
    if (timer) clearTimeout(timer);
  }
}
