import type {
  BenchmarkCircuit,
  BenchmarkInfo,
  CompareResponse,
  HardwareProfile,
  RoutingStrategy,
} from "./types";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export const TARGET_HARDWARE_IDS = ["sc_16", "ion_16", "na_16"] as const;

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
  } catch {
    // ignore JSON parse errors
  }
  return `Request failed with status ${res.status}`;
}

/** Render free instances can take close to a minute to wake, so allow that much. */
const REQUEST_TIMEOUT_MS = 90_000;

/** After this much silence the free server has likely gone back to sleep. */
export const SERVER_IDLE_MS = 10 * 60_000;

let lastContactAt = 0;

/** Milliseconds since the server last answered, or Infinity if it never has. */
export function msSinceLastContact(): number {
  return lastContactAt === 0 ? Infinity : Date.now() - lastContactAt;
}

function markContact() {
  lastContactAt = Date.now();
}

/** Thrown when the server could not be reached at all, as opposed to a rejected request. */
export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NetworkError";
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      cache: "no-store",
      ...init,
      signal: controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new NetworkError(
        "The compiler server took too long to answer. Tap Try again."
      );
    }
    throw new NetworkError(
      typeof navigator !== "undefined" && !navigator.onLine
        ? "Your device is offline. Reconnect and tap Try again."
        : "Could not reach the compiler server. Tap Try again."
    );
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    // 502/503/504 come from the host while the server is still waking up.
    if (res.status >= 502 && res.status <= 504) {
      throw new NetworkError("The compiler server is still waking up. Tap Try again.");
    }
    markContact();
    throw new Error(await parseErrorDetail(res));
  }
  markContact();
  return res.json();
}

/**
 * Single GET /health probe. Rejects on network failure, a non-2xx status,
 * or when no answer arrives within `timeoutMs`.
 */
export async function pingHealth(timeoutMs: number): Promise<void> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_BASE_URL}/health`, {
      cache: "no-store",
      signal: controller.signal,
    });
    if (!res.ok) {
      throw new Error(`Health check returned status ${res.status}.`);
    }
    markContact();
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error(`No answer from the server within ${Math.round(timeoutMs / 1000)} seconds.`);
    }
    if (err instanceof Error && err.message.startsWith("Health check")) throw err;
    throw new Error(`Could not reach the server at ${API_BASE_URL}.`);
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Keeps probing /health until the server answers or `budgetMs` runs out.
 * Used before a compile when the server has probably fallen asleep.
 */
export async function wakeServer(budgetMs = 75_000): Promise<boolean> {
  const start = Date.now();
  while (Date.now() - start < budgetMs) {
    const remaining = budgetMs - (Date.now() - start);
    try {
      await pingHealth(Math.min(30_000, remaining));
      return true;
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 2_000));
    }
  }
  return false;
}

export function fetchHardwareProfiles(): Promise<HardwareProfile[]> {
  return apiFetch<HardwareProfile[]>("/hardware");
}

export function fetchBenchmarks(): Promise<BenchmarkInfo[]> {
  return apiFetch<BenchmarkInfo[]>("/benchmarks");
}

export function fetchBenchmarkCircuit(id: string): Promise<BenchmarkCircuit> {
  return apiFetch<BenchmarkCircuit>(`/benchmarks/${encodeURIComponent(id)}`);
}

export function compareCircuitAcrossModalities(
  qasm: string,
  strategy: RoutingStrategy
): Promise<CompareResponse> {
  return apiFetch<CompareResponse>("/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      qasm,
      hardware_ids: [...TARGET_HARDWARE_IDS],
      routing_strategy: strategy,
      optimize: true,
      seed: 42,
    }),
  });
}
