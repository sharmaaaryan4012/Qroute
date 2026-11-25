"use client";

import type { CircuitStats, CompareEntry, RoutingStrategy } from "@/lib/types";

interface MetricsTableProps {
  inputStats: CircuitStats | null;
  results: CompareEntry[];
  greedyBaseline: Record<string, CompareEntry>;
  strategy: RoutingStrategy;
  isLoading: boolean;
}

const COLUMN_ORDER = ["sc_16", "ion_16", "na_16"];

const SHORT_LABELS: Record<string, string> = {
  sc_16: "Superconducting",
  ion_16: "Trapped-Ion",
  na_16: "Neutral-Atom",
};

function formatUs(ns: number): string {
  const us = ns / 1000.0;
  if (us >= 1000) {
    return `${us.toLocaleString("en-US", { maximumFractionDigits: 0 })} µs`;
  }
  if (us >= 10) {
    return `${us.toLocaleString("en-US", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    })} µs`;
  }
  return `${us.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} µs`;
}

export function MetricsTable({
  inputStats,
  results,
  greedyBaseline,
  strategy,
  isLoading,
}: MetricsTableProps) {
  const byId = Object.fromEntries(results.map((r) => [r.hardware_id, r]));
  const orderedResults = COLUMN_ORDER.map((id) => byId[id]).filter(Boolean);
  const showSkeleton = isLoading && orderedResults.length === 0;

  let winnerId: string | null = null;
  let bestEsp = -1;
  for (const entry of orderedResults) {
    if (entry.noise_estimate.estimated_fidelity > bestEsp) {
      bestEsp = entry.noise_estimate.estimated_fidelity;
      winnerId = entry.hardware_id;
    }
  }

  const getSwapDeltaText = (entry: CompareEntry): string | null => {
    if (strategy !== "lookahead") return null;
    const greedy = greedyBaseline[entry.hardware_id];
    if (!greedy || greedy.swap_count <= 0) return null;
    const diff = entry.swap_count - greedy.swap_count;
    if (diff >= 0) return null;
    const pct = Math.round((Math.abs(diff) / greedy.swap_count) * 100);
    if (pct <= 0) return null;
    return `(-${pct}% vs Greedy)`;
  };

  const rows = [
    {
      label: "Circuit Depth",
      original: inputStats ? String(inputStats.depth) : "--",
      renderCell: (entry: CompareEntry) => (
        <span>{entry.compiled_stats.depth}</span>
      ),
    },
    {
      label: "1Q Gate Count",
      original: inputStats ? String(inputStats.single_qubit_gates) : "--",
      renderCell: (entry: CompareEntry) => (
        <span>{entry.compiled_stats.single_qubit_gates}</span>
      ),
    },
    {
      label: "2Q Gate Count",
      original: inputStats ? String(inputStats.two_qubit_gates) : "--",
      renderCell: (entry: CompareEntry) => (
        <span>{entry.compiled_stats.two_qubit_gates}</span>
      ),
    },
    {
      label: "SWAPs Inserted",
      original: "0",
      renderCell: (entry: CompareEntry) => {
        const delta = getSwapDeltaText(entry);
        return (
          <span className="whitespace-nowrap">
            {entry.swap_count}
            {delta && (
              <span className="ml-2 text-[#7d8590] font-normal">{delta}</span>
            )}
          </span>
        );
      },
    },
    {
      label: "Est. Runtime (µs)",
      original: "--",
      renderCell: (entry: CompareEntry) => (
        <span className="whitespace-nowrap">
          {formatUs(entry.noise_estimate.total_duration_ns)}
        </span>
      ),
    },
    {
      label: "Est. Fidelity (ESP %)",
      original: "100.0%",
      renderCell: (entry: CompareEntry) => {
        const isWinner = entry.hardware_id === winnerId;
        const espPct = (entry.noise_estimate.estimated_fidelity * 100).toFixed(1);
        return (
          <span className={isWinner ? "text-[#22c55e] font-semibold" : "text-[#e6e8ec]"}>
            {espPct}%
          </span>
        );
      },
    },
  ];

  return (
    <section className="bg-[#111317] min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#23262c] px-4 py-2.5">
        <h2 className="text-[11px] font-semibold uppercase tracking-wider font-mono text-[#7d8590]">
          CROSS-MODALITY COMPILATION METRICS
        </h2>
        {winnerId && (
          <span className="font-mono text-[11px] uppercase tracking-wider tabular-nums text-[#7d8590]">
            HIGHEST ESP:{" "}
            <span className="text-[#22c55e]">
              {SHORT_LABELS[winnerId] ?? winnerId} ({(bestEsp * 100).toFixed(1)}%)
            </span>
          </span>
        )}
      </div>

      <div className="w-full overflow-x-auto">
        <table className="w-full min-w-[640px] text-left border-collapse">
          <thead>
            <tr className="border-b border-[#23262c] bg-[#0b0c0e] text-[11px] font-mono uppercase tracking-wider text-[#7d8590]">
              <th className="py-2.5 px-4 font-medium">METRIC</th>
              <th className="py-2.5 px-4 font-medium">ORIGINAL</th>
              {COLUMN_ORDER.map((id) => (
                <th key={id} className="py-2.5 px-4 font-medium text-[#e6e8ec]">
                  {SHORT_LABELS[id]}
                </th>
              ))}
            </tr>
          </thead>

          <tbody className="divide-y divide-[#23262c] font-mono text-xs tabular-nums">
            {rows.map((row) => (
              <tr key={row.label} className="hover:bg-[#181b20]">
                <td className="py-2 px-4 text-[#7d8590] font-sans whitespace-nowrap">
                  {row.label}
                </td>
                <td className="py-2 px-4 text-[#7d8590]">{row.original}</td>
                {showSkeleton
                  ? COLUMN_ORDER.map((id) => (
                      <td key={id} className="py-2 px-4">
                        <div className="h-3.5 w-16 bg-[#1a1d24] animate-pulse" />
                      </td>
                    ))
                  : COLUMN_ORDER.map((id) => {
                      const entry = byId[id];
                      return (
                        <td key={id} className="py-2 px-4 text-[#e6e8ec]">
                          {entry ? row.renderCell(entry) : "--"}
                        </td>
                      );
                    })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
