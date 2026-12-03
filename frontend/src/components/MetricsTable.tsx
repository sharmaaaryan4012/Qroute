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

/** Column headings for the stacked phone layout, where three full names do not fit. */
const COMPACT_LABELS: Record<string, string> = {
  sc_16: "Supercond.",
  ion_16: "Trap. Ion",
  na_16: "Neut. Atom",
};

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
    return `-${pct}% vs Greedy`;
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
              <span className="ml-2 text-[#7d8590] font-normal">({delta})</span>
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

  const renderCompactCell = (rowLabel: string, entry: CompareEntry) => {
    if (rowLabel !== "SWAPs Inserted") {
      return rows.find((r) => r.label === rowLabel)!.renderCell(entry);
    }
    const delta = getSwapDeltaText(entry);
    return (
      <span className="flex flex-col">
        <span>{entry.swap_count}</span>
        {delta && <span className="text-[10px] text-[#7d8590]">{delta}</span>}
      </span>
    );
  };

  return (
    <section className="bg-[#111317] min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 border-b border-[#23262c] px-3 sm:px-4 py-2.5">
        <h2 className="text-[11px] font-semibold uppercase tracking-wider font-mono text-[#7d8590]">
          <span className="sm:hidden">COMPILATION METRICS</span>
          <span className="hidden sm:inline">CROSS-MODALITY COMPILATION METRICS</span>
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

      {/* Phone layout: one block per metric, three hardware columns, no sideways scroll */}
      <div className="sm:hidden">
        <div className="grid grid-cols-3 min-[360px]:grid-cols-[6.25rem_repeat(3,minmax(0,1fr))] gap-x-2 border-b border-[#23262c] bg-[#0b0c0e] px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-[#e6e8ec]">
          <span className="hidden min-[360px]:block text-[#7d8590]">METRIC</span>
          {COLUMN_ORDER.map((id) => (
            <span key={id} className={`truncate ${id === winnerId ? "text-[#22c55e]" : ""}`}>
              {COMPACT_LABELS[id]}
            </span>
          ))}
        </div>
        <dl className="divide-y divide-[#23262c]">
          {rows.map((row) => (
            <div
              key={row.label}
              className="grid grid-cols-3 min-[360px]:grid-cols-[6.25rem_repeat(3,minmax(0,1fr))] items-start gap-x-2 gap-y-1 px-3 py-2.5"
            >
              <dt className="col-span-3 min-[360px]:col-span-1 min-w-0">
                <span className="block text-xs text-[#7d8590] leading-snug">{row.label}</span>
                <span className="block font-mono text-[10px] tabular-nums text-[#525866]">
                  Original {row.original}
                </span>
              </dt>
              {COLUMN_ORDER.map((id) => {
                const entry = byId[id];
                return (
                  <dd key={id} className="min-w-0 font-mono text-xs tabular-nums text-[#e6e8ec]">
                    {showSkeleton ? (
                      <div className="mt-0.5 h-3.5 w-12 bg-[#1a1d24] animate-pulse" />
                    ) : entry ? (
                      renderCompactCell(row.label, entry)
                    ) : (
                      "--"
                    )}
                  </dd>
                );
              })}
            </div>
          ))}
        </dl>
      </div>

      <div className="hidden sm:block w-full overflow-x-auto">
        <table className="w-full min-w-[600px] text-left border-collapse">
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
