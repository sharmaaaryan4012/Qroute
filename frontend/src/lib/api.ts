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

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      cache: "no-store",
      ...init,
    });
  } catch {
    throw new Error(
      `Cannot reach QRoute backend at ${API_BASE_URL}. Ensure the FastAPI server is running.`
    );
  }
  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }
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
