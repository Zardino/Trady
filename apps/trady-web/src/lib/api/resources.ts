import { apiFetch } from "@/lib/api/client";
import { mockResponse } from "@/lib/api/mock";
import type { ResourceResponse } from "@/lib/types";

// Fetch generico per le risorse /dashboard/*: prova l'endpoint REALE (rewrite ->
// backend); se non disponibile (404 / errore di rete) ricade sul mock, così la UI
// resta identica finché il backend non implementa quegli endpoint. Predisposto ai
// dati reali: appena il backend risponde, fetchResource usa quelli.
export async function fetchResource<T>(path: string, signal?: AbortSignal): Promise<T> {
  try {
    return await apiFetch<T>(path, { signal });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    return mockResponse(path) as T;
  }
}

export function emptyResource<T>(data: T, message = ""): ResourceResponse<T> {
  return { status: "empty", data, message };
}

export function errorResource<T>(data: T, message = "Data unavailable"): ResourceResponse<T> {
  return { status: "error", data, message };
}
