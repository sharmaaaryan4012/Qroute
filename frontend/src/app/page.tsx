"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { CircuitControls } from "@/components/CircuitControls";
import { MetricsTable } from "@/components/MetricsTable";
import { TopologyCard, TopologySkeleton } from "@/components/TopologyGraph";
import { WarmupScreen } from "@/components/WarmupScreen";
import {
  NetworkError,
  SERVER_IDLE_MS,
  TARGET_HARDWARE_IDS,
  compareCircuitAcrossModalities,
  fetchBenchmarkCircuit,
  fetchBenchmarks,
  fetchHardwareProfiles,
  msSinceLastContact,
  pingHealth,
  wakeServer,
} from "@/lib/api";
import type {
  BenchmarkInfo,
  CompareEntry,
  CompareResponse,
  HardwareProfile,
  RoutingStrategy,
} from "@/lib/types";
import { useBackendWarmup } from "@/lib/useBackendWarmup";

function sumPassTimings(results: CompareEntry[]): number {
  let total = 0;
  for (const entry of results) {
    for (const ms of Object.values(entry.pass_timings_ms)) {
      total += ms;
    }
  }
  return total;
}

/** What "Try again" repeats after a connection failure. */
type RetryAction =
  | { kind: "init" }
  | { kind: "compile"; qasm: string; strategy: RoutingStrategy }
  | { kind: "preset"; id: string }
  | { kind: "reset" };

/** Ping while the page is on screen so the free server does not fall asleep mid-demo. */
const KEEP_ALIVE_MS = 4 * 60_000;

const SKELETON_TITLES: Record<string, string> = {
  sc_16: "Superconducting (16q)",
  ion_16: "Trapped-Ion (16q)",
  na_16: "Neutral-Atom (16q)",
};

export default function QRouteDashboard() {
  const warmup = useBackendWarmup();
  const backendReady = warmup.status === "ready";
  const [benchmarks, setBenchmarks] = useState<BenchmarkInfo[]>([]);
  const [profiles, setProfiles] = useState<HardwareProfile[]>([]);
  const [activePresetId, setActivePresetId] = useState<string | null>("qft_5");
  const [strategy, setStrategy] = useState<RoutingStrategy>("lookahead");
  const [qasm, setQasm] = useState<string>("");
  const [comparison, setComparison] = useState<CompareResponse | null>(null);
  const [greedyBaseline, setGreedyBaseline] = useState<Record<string, CompareEntry>>({});
  const [isCompiling, setIsCompiling] = useState<boolean>(true);
  const [compileDurationMs, setCompileDurationMs] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isWaking, setIsWaking] = useState<boolean>(false);
  const [canRetry, setCanRetry] = useState<boolean>(false);
  const [initRun, setInitRun] = useState<number>(0);
  const retryRef = useRef<RetryAction | null>(null);

  /**
   * Runs a request, waking the server first if it has probably gone to sleep,
   * and once more after a wake if the first try could not reach it.
   */
  const withWake = useCallback(async <T,>(request: () => Promise<T>): Promise<T> => {
    if (msSinceLastContact() > SERVER_IDLE_MS) {
      setIsWaking(true);
      try {
        await wakeServer();
      } finally {
        setIsWaking(false);
      }
    }
    try {
      return await request();
    } catch (err) {
      if (!(err instanceof NetworkError)) throw err;
      setIsWaking(true);
      let awake = false;
      try {
        awake = await wakeServer();
      } finally {
        setIsWaking(false);
      }
      if (!awake) throw err;
      return request();
    }
  }, []);

  const runCompilation = useCallback(
    async (sourceQasm: string, targetStrategy: RoutingStrategy) => {
      retryRef.current = { kind: "compile", qasm: sourceQasm, strategy: targetStrategy };
      if (!sourceQasm.trim()) {
        setError("OpenQASM 2.0 circuit cannot be empty.");
        return;
      }

      setIsCompiling(true);
      setError(null);

      try {
        if (targetStrategy === "lookahead") {
          const [lookaheadRes, greedyRes] = await withWake(() =>
            Promise.all([
              compareCircuitAcrossModalities(sourceQasm, "lookahead"),
              compareCircuitAcrossModalities(sourceQasm, "greedy"),
            ])
          );
          setComparison(lookaheadRes);
          setCompileDurationMs(sumPassTimings(lookaheadRes.results));
          setGreedyBaseline(
            Object.fromEntries(greedyRes.results.map((entry) => [entry.hardware_id, entry]))
          );
        } else {
          const greedyRes = await withWake(() =>
            compareCircuitAcrossModalities(sourceQasm, "greedy")
          );
          setComparison(greedyRes);
          setCompileDurationMs(sumPassTimings(greedyRes.results));
          setGreedyBaseline(
            Object.fromEntries(greedyRes.results.map((entry) => [entry.hardware_id, entry]))
          );
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : "Compilation failed.";
        setCanRetry(err instanceof NetworkError);
        setError(message);
      } finally {
        setIsCompiling(false);
      }
    },
    [withWake]
  );

  // Once /health answers, fetch /benchmarks + /hardware and auto-compile qft_5 with lookahead
  useEffect(() => {
    if (!backendReady) return;
    let cancelled = false;

    async function initDashboard() {
      retryRef.current = { kind: "init" };
      try {
        const [hwList, benchList] = await withWake(() =>
          Promise.all([fetchHardwareProfiles(), fetchBenchmarks()])
        );
        if (cancelled) return;

        setProfiles(hwList);
        setBenchmarks(benchList);

        const initialId = benchList.find((b) => b.id === "qft_5")?.id ?? benchList[0]?.id;
        if (initialId) {
          setActivePresetId(initialId);
          const bench = await withWake(() => fetchBenchmarkCircuit(initialId));
          if (cancelled) return;
          setQasm(bench.qasm);
          await runCompilation(bench.qasm, "lookahead");
        }
      } catch (err) {
        if (!cancelled) {
          const message =
            err instanceof Error
              ? err.message
              : "Failed to connect to QRoute backend.";
          setCanRetry(true);
          setError(message);
          setIsCompiling(false);
        }
      }
    }

    initDashboard();
    return () => {
      cancelled = true;
    };
  }, [backendReady, runCompilation, withWake, initRun]);

  // Keep the server awake while the page is on screen, and wake it as soon as
  // the phone is unlocked or the tab comes back after a long break.
  useEffect(() => {
    if (!backendReady) return;
    const keepAlive = setInterval(() => {
      if (document.visibilityState === "visible") {
        pingHealth(15_000).catch(() => {});
      }
    }, KEEP_ALIVE_MS);
    const onVisible = () => {
      if (document.visibilityState !== "visible") return;
      if (msSinceLastContact() > SERVER_IDLE_MS) {
        setIsWaking(true);
        wakeServer().finally(() => setIsWaking(false));
      } else {
        pingHealth(15_000).catch(() => {});
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(keepAlive);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [backendReady]);

  const handleSelectPreset = async (benchmarkId: string) => {
    setActivePresetId(benchmarkId);
    setError(null);
    setIsCompiling(true);
    retryRef.current = { kind: "preset", id: benchmarkId };
    try {
      const bench = await withWake(() => fetchBenchmarkCircuit(benchmarkId));
      setQasm(bench.qasm);
      await runCompilation(bench.qasm, strategy);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to load preset.";
      setCanRetry(err instanceof NetworkError);
      setError(message);
      setIsCompiling(false);
    }
  };

  const handleResetDefault = async () => {
    setStrategy("lookahead");
    setActivePresetId("qft_5");
    setError(null);
    setIsCompiling(true);
    retryRef.current = { kind: "reset" };
    try {
      const bench = await withWake(() => fetchBenchmarkCircuit("qft_5"));
      setQasm(bench.qasm);
      await runCompilation(bench.qasm, "lookahead");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to load default preset.";
      setCanRetry(err instanceof NetworkError);
      setError(message);
      setIsCompiling(false);
    }
  };

  const handleChangeStrategy = async (nextStrategy: RoutingStrategy) => {
    if (nextStrategy === strategy) return;
    setStrategy(nextStrategy);
    if (qasm.trim()) {
      await runCompilation(qasm, nextStrategy);
    }
  };

  const handleChangeQasm = (nextQasm: string) => {
    setQasm(nextQasm);
    setActivePresetId(null);
  };

  const handleCompileCustom = async () => {
    await runCompilation(qasm, strategy);
  };

  const handleRetry = () => {
    const action = retryRef.current;
    if (!action) return;
    if (action.kind === "init") {
      setError(null);
      setIsCompiling(true);
      setInitRun((n) => n + 1);
    } else if (action.kind === "compile") {
      void runCompilation(action.qasm, action.strategy);
    } else if (action.kind === "preset") {
      void handleSelectPreset(action.id);
    } else {
      void handleResetDefault();
    }
  };

  const targetProfiles = TARGET_HARDWARE_IDS.map((id) =>
    profiles.find((p) => p.id === id)
  ).filter((p): p is HardwareProfile => Boolean(p));

  const resultsById = Object.fromEntries(
    (comparison?.results ?? []).map((entry) => [entry.hardware_id, entry])
  );

  if (!backendReady) {
    return <WarmupScreen warmup={warmup} />;
  }

  return (
    <div className="min-h-screen bg-[#0b0c0e] text-[#e6e8ec] px-3 py-3 sm:px-6 sm:py-4 lg:px-8 overflow-x-hidden">
      {/* Unified Swiss-Grid Instrument Frame */}
      <div className="mx-auto max-w-7xl border border-[#23262c] bg-[#111317] divide-y divide-[#23262c]">
        {/* Top Control Bar */}
        <CircuitControls
          benchmarks={benchmarks}
          activePresetId={activePresetId}
          strategy={strategy}
          qasm={qasm}
          isCompiling={isCompiling}
          isWaking={isWaking}
          compileDurationMs={compileDurationMs}
          error={error}
          onResetDefault={handleResetDefault}
          onSelectPreset={handleSelectPreset}
          onChangeStrategy={handleChangeStrategy}
          onChangeQasm={handleChangeQasm}
          onCompileQasm={handleCompileCustom}
          onRetry={canRetry ? handleRetry : undefined}
        />

        {/* Middle 3-Column Topology Grid */}
        <main>
          <section className="grid grid-cols-1 lg:grid-cols-3 divide-y lg:divide-y-0 lg:divide-x divide-[#23262c]">
            {targetProfiles.length > 0
              ? targetProfiles.map((profile) => (
                  <TopologyCard
                    key={profile.id}
                    profile={profile}
                    result={resultsById[profile.id]}
                    isLoading={isCompiling}
                  />
                ))
              : TARGET_HARDWARE_IDS.map((id) => (
                  <TopologySkeleton key={id} title={SKELETON_TITLES[id]} />
                ))}
          </section>
        </main>

        {/* Bottom Metrics Comparison Table */}
        <MetricsTable
          inputStats={comparison?.input_stats ?? null}
          results={comparison?.results ?? []}
          greedyBaseline={greedyBaseline}
          strategy={strategy}
          isLoading={isCompiling}
        />
      </div>
    </div>
  );
}
